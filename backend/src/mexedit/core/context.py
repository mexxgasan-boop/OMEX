"""Сборка приложения: создаёт сервисы в правильном порядке и закрывает их в обратном."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from mexedit.core.config import AppPaths, LaunchConfig
from mexedit.core.errors import AppError
from mexedit.core.events import EventBus
from mexedit.db.database import Database, open_database
from mexedit.db.models import JobKind
from mexedit.jobs.check import RecordingCheck
from mexedit.jobs.queue import JobQueue
from mexedit.projects.service import ProjectService
from mexedit.settings.folders import prepare_folder
from mexedit.settings.schema import default_settings
from mexedit.settings.service import SettingsService
from mexedit.system.checks import SystemChecks
from mexedit.system.ffmpeg import FfmpegTools, find_ffmpeg
from mexedit.system.hardware import Hardware
from mexedit.system.known_folders import videos_folder
from mexedit.system.process import stop_tools

log = logging.getLogger("mexedit")


@dataclass(frozen=True, slots=True)
class AppContext:
    config: LaunchConfig
    paths: AppPaths
    events: EventBus
    db: Database
    settings: SettingsService
    hardware: Hardware
    checks: SystemChecks
    ffmpeg: FfmpegTools | None
    jobs: JobQueue
    projects: ProjectService

    @classmethod
    def start(cls, config: LaunchConfig, paths: AppPaths) -> AppContext:
        events = EventBus()
        db = open_database(paths.database, paths.backups)
        defaults = default_settings(config.videos_dir or videos_folder(), paths.data_dir)
        settings = SettingsService(db, defaults, events)
        _create_default_folders(settings)
        hardware = Hardware()
        ffmpeg = find_ffmpeg(config.ffmpeg_dir)
        checks = SystemChecks(hardware.info(), ffmpeg)
        jobs = JobQueue(db, events, settings, {JobKind.CHECK: RecordingCheck(db, events, ffmpeg)})
        projects = ProjectService(db, jobs, ffmpeg, paths.covers)
        return cls(config, paths, events, db, settings, hardware, checks, ffmpeg, jobs, projects)

    def close(self) -> None:
        self.jobs.stop()
        stop_tools()
        self.hardware.close()
        self.db.close()


def _create_default_folders(settings: SettingsService) -> None:
    """Создаёт только стандартные папки.

    Пропавшая папка, которую выбрал пользователь, — это обычно отключённый диск. Молча создать
    на её месте пустую нельзя: о пропаже нужно сообщить.
    """
    for name, path in settings.current.storage:
        if path == getattr(settings.defaults.storage, name):
            try:
                prepare_folder(path)
            except AppError as exc:
                log.warning("Стандартная папка %s недоступна: %s", name, exc)
