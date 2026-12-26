"""Проект в том виде, в каком его получает интерфейс."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import Field

from mexedit.core.schema import OutputModel
from mexedit.db.models import JobKind, Project, SourceStatus, SourceVideo
from mexedit.jobs.queue import JobView
from mexedit.media.preview import window_can_play
from mexedit.media.probe import UNKNOWN_CODEC
from mexedit.media.scan import Damage


class AudioTrack(OutputModel):
    codec: str
    channels: int
    title: str | None
    language: str | None


class Recording(OutputModel):
    path: str
    file_name: str
    file_size: int
    version: str
    """Приметы содержимого. Входят в адрес видео, чтобы браузер не показал под ним другую запись."""
    missing: bool
    """На прежнем месте файла нет или там теперь другой файл."""
    container: str
    duration_ms: int
    width: int
    height: int
    fps: float
    video_codec: str
    audio_tracks: list[AudioTrack]
    bit_rate: int | None
    interrupted: bool
    damage: list[Damage]
    playable: bool
    """Окно может открыть сам файл. Остальным нужна лёгкая копия."""

    @classmethod
    def of(cls, source: SourceVideo) -> Recording:
        path = Path(source.path)
        streams: list[dict[str, Any]] = source.probe.get("streams", [])
        rate = source.probe.get("format", {}).get("bit_rate")
        return cls(
            path=source.path,
            file_name=path.name,
            file_size=source.file_size,
            version=(source.fingerprint or "")[:16],
            missing=source.status is SourceStatus.MISSING,
            container=source.container,
            duration_ms=source.duration_ms,
            width=source.width,
            height=source.height,
            fps=round(source.fps_num / source.fps_den, 3),
            video_codec=source.video_codec,
            audio_tracks=[_audio(stream) for stream in streams if stream.get("codec_type") == "audio"],
            bit_rate=int(rate) if rate else None,
            interrupted=source.interrupted,
            damage=[Damage.model_validate(item) for item in source.damage],
            playable=window_can_play(
                source.container, source.video_codec, source.audio_codec, interrupted=source.interrupted
            ),
        )


def _audio(stream: dict[str, Any]) -> AudioTrack:
    tags = {name.lower(): value for name, value in stream.get("tags", {}).items()}
    language = tags.get("language")
    return AudioTrack(
        codec=stream.get("codec_name", UNKNOWN_CODEC),
        channels=stream.get("channels", 0),
        title=tags.get("title"),
        language=None if language == "und" else language,
    )


class ProjectView(OutputModel):
    id: int
    name: str
    created_at: datetime
    last_opened_at: datetime | None
    recording: Recording
    check: JobView | None
    clips: int

    @classmethod
    def of(cls, project: Project, clips: int) -> ProjectView:
        source = project.sources[0]
        checks = [job for job in source.jobs if job.kind is JobKind.CHECK]
        return cls(
            id=project.id,
            name=project.name,
            created_at=project.created_at,
            last_opened_at=project.last_opened_at,
            recording=Recording.of(source),
            check=JobView.of(checks[-1]) if checks else None,
            clips=clips,
        )


class AddedProject(OutputModel):
    project: ProjectView
    created: bool
    """False — эта запись уже была добавлена раньше."""


class RelocatedProject(OutputModel):
    project: ProjectView
    others: int = Field(default=0)
    """Сколько ещё пропавших записей нашлось в той же новой папке."""
