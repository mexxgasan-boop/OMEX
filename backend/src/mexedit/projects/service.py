"""Проекты: добавление записей, список, переименование, удаление, поиск перемещённых файлов."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, joinedload

from mexedit.core.errors import AppError
from mexedit.db.base import utcnow
from mexedit.db.database import Database
from mexedit.db.models import AnalysisJob, Clip, JobKind, JobStatus, Project, SourceStatus, SourceVideo
from mexedit.jobs.queue import JobQueue
from mexedit.media.preview import take_cover
from mexedit.media.probe import VideoInfo, probe
from mexedit.media.source import SourceFile, open_source
from mexedit.projects.schema import AddedProject, ProjectView, Recording, RelocatedProject
from mexedit.system.ffmpeg import FfmpegTools

log = logging.getLogger("mexedit.projects")

NAME_LENGTH = 200
_SAME_DURATION_MS = 1_000
_WHOLE = joinedload(Project.sources).joinedload(SourceVideo.jobs)
"""Проект читается одним запросом. Между двумя проверка успела бы закончиться, и получилось бы «готово»
без найденных повреждений."""


class ProjectService:
    def __init__(self, db: Database, jobs: JobQueue, tools: FfmpegTools | None, covers: Path) -> None:
        self._db = db
        self._jobs = jobs
        self._found_tools = tools
        self._covers = covers
        self._adding = threading.Lock()

    # --- Добавление -----------------------------------------------------------------------------

    def add(self, raw_path: str) -> AddedProject:
        """Создаёт проект для записи. Уже добавленную запись не дублирует."""
        file = open_source(raw_path)
        if known := self._find(file):
            return AddedProject(project=known, created=False)
        info, cover = self._examine(file)
        # Одну и ту же запись могли бросить в окно дважды подряд.
        with self._adding:
            if known := self._find(file):
                return AddedProject(project=known, created=False)
            with self._db.session() as session:
                source = SourceVideo(jobs=[AnalysisJob(kind=JobKind.CHECK)])
                _describe(source, file, info)
                project = Project(name=file.path.stem[:NAME_LENGTH], sources=[source])
                session.add(project)
                session.flush()
                project_id, job_id = project.id, source.jobs[0].id
                self._cover_file(project_id).write_bytes(cover)
        log.info("Добавлена запись %s: проект %s", file.path, project_id)
        self._jobs.submit(job_id)
        return AddedProject(project=self.get(project_id), created=True)

    def _find(self, file: SourceFile) -> ProjectView | None:
        with self._db.session() as session:
            source = session.scalar(
                select(SourceVideo).where(SourceVideo.fingerprint == file.fingerprint).limit(1)
            )
            if source is None:
                return None
            source_id, project_id, moved = source.id, source.project_id, not _is_in_place(source)
        if moved:
            self._move(source_id, file.path)
        return self.get(project_id)

    def _examine(self, file: SourceFile) -> tuple[VideoInfo, bytes]:
        tools = self._tools()
        info = probe(tools, file.path)
        cover = take_cover(tools, file.path, info)
        if cover is None:
            raise AppError(
                "video_undecodable",
                f"не удалось прочитать ни одного кадра: {file.path}",
                details={"path": str(file.path), "codec": info.video_codec},
            )
        return info, cover

    # --- Список и карточка ----------------------------------------------------------------------

    def all(self) -> list[ProjectView]:
        with self._db.session() as session:
            projects = session.scalars(
                select(Project).join(SourceVideo).options(_WHOLE).order_by(Project.id.desc())
            ).unique()
            counting = select(Clip.project_id, func.count()).group_by(Clip.project_id)
            clips = dict(session.execute(counting).all())
            return [_view(project, clips.get(project.id, 0)) for project in projects]

    def get(self, project_id: int) -> ProjectView:
        with self._db.session() as session:
            return _view(_load(session, project_id), _count_clips(session, project_id))

    def open(self, project_id: int) -> ProjectView:
        with self._db.session() as session:
            project = _load(session, project_id)
            project.last_opened_at = utcnow()
            return _view(project, _count_clips(session, project_id))

    def rename(self, project_id: int, name: str) -> ProjectView:
        with self._db.session() as session:
            project = _load(session, project_id)
            project.name = name
            return _view(project, _count_clips(session, project_id))

    def delete(self, project_id: int) -> None:
        """Удаляет проект из приложения. Сама запись на диске остаётся."""
        with self._db.session() as session:
            jobs = [job.id for source in _load(session, project_id).sources for job in source.jobs]
        for job_id in jobs:
            self._jobs.cancel(job_id)
        with self._db.session() as session:
            # Одной командой: по частям база не даст удалить запись, пока на ней держатся клипы.
            session.execute(delete(Project).where(Project.id == project_id))
        try:
            self._cover_file(project_id).unlink(missing_ok=True)
        except OSError as exc:
            # Windows не удаляет файл, который сейчас читают. Проекта уже нет, а обложка никому не мешает.
            log.info("Обложка проекта %s осталась на диске: %s", project_id, exc)
        log.info("Удалён проект %s", project_id)

    # --- Файлы ----------------------------------------------------------------------------------

    def relocate(self, project_id: int, raw_path: str) -> RelocatedProject:
        """Указывает новое место перемещённой записи. Другую запись вместо неё не принимает."""
        file = open_source(raw_path)
        with self._db.session() as session:
            source = _load(session, project_id).sources[0]
            source_id, old_path, known = source.id, Path(source.path), source.fingerprint
            expected = source.duration_ms, source.width, source.height
        if file.fingerprint == known:
            self._move(source_id, file.path)
        else:
            self._adopt(project_id, file, expected)
        others = self._find_neighbours(old_path.parent, file.path.parent)
        return RelocatedProject(project=self.get(project_id), others=others)

    def _move(self, source_id: int, path: Path) -> None:
        with self._db.session() as session:
            source = session.get_one(SourceVideo, source_id)
            log.info("Запись найдена на новом месте: %s -> %s", source.path, path)
            source.path, source.status = str(path), SourceStatus.AVAILABLE
            failed = [job.id for job in source.jobs if job.status is JobStatus.FAILED]
        for job_id in failed:
            self._jobs.resume(job_id)

    def _adopt(self, project_id: int, file: SourceFile, expected: tuple[int, int, int]) -> None:
        """Та же запись в другом виде: например, OBS переложил MKV в MP4. Найденное в ней остаётся верным."""
        info, cover = self._examine(file)
        same_length = abs(info.duration_ms - expected[0]) <= _SAME_DURATION_MS
        if not same_length or (info.width, info.height) != expected[1:]:
            raise AppError(
                "source_mismatch",
                f"это другая запись: {file.path}",
                details={"path": str(file.path), "duration_ms": info.duration_ms, "expected_ms": expected[0]},
            )
        with self._db.session() as session:
            source = _load(session, project_id).sources[0]
            _describe(source, file, info)
            checks = [job.id for job in source.jobs if job.kind is JobKind.CHECK]
        self._cover_file(project_id).write_bytes(cover)
        for job_id in checks:
            self._jobs.restart(job_id)

    def _find_neighbours(self, old: Path, new: Path) -> int:
        """Обычно переносят всю папку сразу: остальные её записи находятся без вопросов."""
        if old == new:
            return 0
        with self._db.session() as session:
            lost = [
                (source.id, new / Path(source.path).name, source.fingerprint)
                for source in session.scalars(select(SourceVideo))
                if Path(source.path).parent == old and not _is_in_place(source)
            ]
        found = 0
        for source_id, path, fingerprint in lost:
            try:
                file = open_source(path)
            except AppError:
                continue
            if file.fingerprint == fingerprint:
                self._move(source_id, path)
                found += 1
        return found

    def recording(self, project_id: int) -> Recording:
        """Запись, которая точно на месте."""
        recording = self.get(project_id).recording
        if recording.missing:
            raise AppError(
                "source_missing",
                f"записи нет на месте: {recording.path}",
                status=404,
                details={"path": recording.path},
            )
        return recording

    def cover(self, project_id: int) -> Path:
        path = self._cover_file(project_id)
        if not path.is_file():
            raise AppError("cover_missing", f"нет обложки проекта {project_id}", status=404)
        return path

    def _cover_file(self, project_id: int) -> Path:
        return self._covers / f"{project_id}.jpg"

    def _tools(self) -> FfmpegTools:
        if self._found_tools is None:
            raise AppError("ffmpeg_missing", "в поставке нет FFmpeg", status=503)
        return self._found_tools


def _load(session: Session, project_id: int) -> Project:
    project = session.get(Project, project_id, options=[_WHOLE])
    if project is None or not project.sources:
        raise AppError("project_not_found", f"нет проекта {project_id}", status=404)
    return project


def _count_clips(session: Session, project_id: int) -> int:
    return session.scalar(select(func.count(Clip.id)).where(Clip.project_id == project_id)) or 0


def _view(project: Project, clips: int) -> ProjectView:
    """Заодно проверяет, на месте ли запись: файл могли перенести в любую минуту."""
    source = project.sources[0]
    source.status = SourceStatus.AVAILABLE if _is_in_place(source) else SourceStatus.MISSING
    return ProjectView.of(project, clips)


def _is_in_place(source: SourceVideo) -> bool:
    """Файл другого размера — это уже другая запись, даже если имя совпало."""
    try:
        return Path(source.path).stat().st_size == source.file_size
    except OSError:
        return False


def _describe(source: SourceVideo, file: SourceFile, info: VideoInfo) -> None:
    source.path = str(file.path)
    source.status = SourceStatus.AVAILABLE
    source.file_size = file.size
    source.fingerprint = file.fingerprint
    source.container = info.container
    source.duration_ms = info.duration_ms
    source.width, source.height = info.width, info.height
    source.fps_num, source.fps_den = info.fps.numerator, info.fps.denominator
    source.video_codec, source.audio_codec = info.video_codec, info.audio_codec
    source.audio_track_count = info.audio_track_count
    source.interrupted = info.interrupted
    source.damage = []
    source.probe = info.answer
