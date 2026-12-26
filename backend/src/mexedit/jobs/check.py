"""Проверка записи на повреждения: идёт в фоне сразу после добавления."""

from __future__ import annotations

import io
import logging
import subprocess
from pathlib import Path
from typing import BinaryIO, cast

from mexedit.core.errors import AppError
from mexedit.core.events import EventBus
from mexedit.core.schema import OutputModel
from mexedit.db.database import Database
from mexedit.db.models import SourceVideo
from mexedit.jobs.task import Task
from mexedit.media.probe import has_sound
from mexedit.media.scan import WARM_UP_MS, Damage, Scan, reaches, scan_args
from mexedit.media.seek import open_at
from mexedit.system.ffmpeg import FfmpegTools

log = logging.getLogger("mexedit.jobs")


class ProjectChanged(OutputModel):
    """Событие: сведения о записи уточнились, проект нужно перечитать."""

    id: int


class RecordingCheck:
    def __init__(self, db: Database, events: EventBus, tools: FfmpegTools | None) -> None:
        self._db = db
        self._events = events
        self._tools = tools

    def __call__(self, task: Task) -> None:
        if self._tools is None:
            raise AppError("ffmpeg_missing", "в поставке нет FFmpeg")
        with self._db.session() as session:
            source = session.get_one(SourceVideo, task.source_id)
            path, container = Path(source.path), source.container
            duration_ms, interrupted = source.duration_ms, source.interrupted
            sound = has_sound(source.audio_codec)
        _require(path)

        start_ms = int(task.checkpoint.get("position_ms", 0))
        found = [Damage.model_validate(item) for item in task.checkpoint.get("damage", [])]
        opening = open_at(path, container, max(0, start_ms - WARM_UP_MS), interrupted=interrupted)
        scan = Scan(duration_ms, start_ms, found, opening.start_ms)
        args = scan_args(opening, sound=sound)
        with (
            task.tool(self._tools.ffmpeg, args, stderr=subprocess.STDOUT) as process,
            io.TextIOWrapper(cast("BinaryIO", process.stdout), "utf-8", "replace") as output,
        ):
            for position_ms in scan.read(output):
                damage = [item.model_dump() for item in scan.damage]
                task.advance(
                    min(position_ms / duration_ms, 0.99), {"position_ms": position_ms, "damage": damage}
                )
            code = process.wait()
        # Картинка бывает короче звука. Конец потерян, только если там не читается вообще ничего.
        last_ms = None if interrupted or code else scan.missing_from()
        end_lost = last_ms is not None and not reaches(self._tools, path, last_ms)
        # Диск отключили во время проверки: недочитанный конец записи — не повреждение.
        _require(path)
        if code != 0:
            raise AppError("check_failed", f"FFmpeg завершился с кодом {code}: {scan.last_error}")

        actual_ms = scan.finish(interrupted=interrupted, end_lost=end_lost)
        with self._db.session() as session:
            source = session.get_one(SourceVideo, task.source_id)
            source.duration_ms = actual_ms
            source.damage = [item.model_dump() for item in scan.damage]
        log.info("Запись проверена: %s, повреждённых мест: %s", path, len(scan.damage))
        self._events.publish("project.changed", ProjectChanged(id=task.project_id))


def _require(path: Path) -> None:
    if not path.is_file():
        raise AppError("source_missing", f"записи нет на месте: {path}")
