"""Проверка готовности компьютера: выполняется при запуске и по кнопке (разделы 2.1 и 16 ТЗ).

Результат — код, а не готовый текст: интерфейс показывает его на языке пользователя.
"""

from __future__ import annotations

import logging
import threading
from typing import Literal

from pydantic import Field

from mexedit.core.schema import OutputModel
from mexedit.settings.folders import inspect_folder
from mexedit.settings.schema import StorageSettings
from mexedit.system.ffmpeg import FfmpegTools
from mexedit.system.hardware import SystemInfo

log = logging.getLogger("mexedit.system")

GIB = 1024**3
WINDOWS_10_22H2 = 19045
"""Самая старая сборка Windows, для которой собирается поставляемый FFmpeg."""
_RECOMMENDED_MEMORY = 8 * GIB
_RECOMMENDED_FREE_SPACE = 20 * GIB

CheckId = Literal["os", "memory", "gpu", "ffmpeg", "nvenc", "storage"]


class Check(OutputModel):
    id: CheckId
    status: Literal["ok", "warning", "error"]
    code: str
    details: dict[str, str | int | None] = Field(default_factory=dict)


class SystemChecks:
    """Кэширует результат: проба NVENC и первый запуск FFmpeg занимают секунды."""

    def __init__(self, info: SystemInfo, tools: FfmpegTools | None) -> None:
        self._info = info
        self._tools = tools
        self._lock = threading.Lock()
        self._media: list[Check] | None = None

    def run(self, storage: StorageSettings, *, refresh: bool = False) -> list[Check]:
        with self._lock:
            if self._media is None or refresh:
                self._media = self._check_media()
            media = self._media
        checks = [self._check_os(), self._check_memory(), self._check_gpu(), *media, _check_storage(storage)]
        for check in checks:
            if check.status != "ok":
                log.info("Проверка %s: %s (%s) %s", check.id, check.status, check.code, check.details)
        return checks

    def _check_os(self) -> Check:
        info = self._info
        details: dict[str, str | int | None] = {"name": info.os_name, "build": info.os_build}
        if info.os_build is None:
            return Check(id="os", status="warning", code="unsupported", details=details)
        if info.os_build < WINDOWS_10_22H2:
            return Check(id="os", status="warning", code="outdated", details=details)
        return Check(id="os", status="ok", code="ok", details=details)

    def _check_memory(self) -> Check:
        total = self._info.memory_bytes
        # Часть памяти забирают устройства: у компьютера с 8 ГБ система видит немного меньше.
        enough = total >= _RECOMMENDED_MEMORY * 0.9
        return Check(
            id="memory",
            status="ok" if enough else "warning",
            code="ok" if enough else "low",
            details={"bytes": total},
        )

    def _check_gpu(self) -> Check:
        for gpu in self._info.gpus:
            if gpu.vendor == "nvidia":
                details: dict[str, str | int | None] = {"name": gpu.name, "driver": gpu.driver_version}
                return Check(id="gpu", status="ok", code="nvidia", details=details)
        if self._info.gpus:
            return Check(
                id="gpu", status="warning", code="not_nvidia", details={"name": self._info.gpus[0].name}
            )
        return Check(id="gpu", status="warning", code="none")

    def _check_media(self) -> list[Check]:
        if self._tools is None:
            return [Check(id="ffmpeg", status="error", code="missing")]
        version = self._tools.version()
        if version is None:
            return [
                Check(id="ffmpeg", status="error", code="broken", details={"path": str(self._tools.ffmpeg)})
            ]
        nvenc = self._tools.can_encode("h264_nvenc")
        return [
            Check(id="ffmpeg", status="ok", code="ok", details={"version": version}),
            Check(id="nvenc", status="ok" if nvenc else "warning", code="ok" if nvenc else "unavailable"),
        ]


def _check_storage(storage: StorageSettings) -> Check:
    states = [inspect_folder(path) for _, path in storage]
    for state in states:
        if state.status != "ready":
            return Check(id="storage", status="error", code=state.status, details={"path": str(state.path)})
    synced = next((state for state in states if state.cloud), None)
    if synced:
        details: dict[str, str | int | None] = {"path": str(synced.path), "cloud": synced.cloud}
        return Check(id="storage", status="warning", code="cloud", details=details)
    known = [state for state in states if state.free_bytes is not None]
    if not known:
        return Check(id="storage", status="ok", code="ok", details={"free_bytes": None})
    tightest = min(known, key=lambda state: state.free_bytes or 0)
    low = (tightest.free_bytes or 0) < _RECOMMENDED_FREE_SPACE
    return Check(
        id="storage",
        status="warning" if low else "ok",
        code="low_space" if low else "ok",
        details={"path": str(tightest.path), "free_bytes": tightest.free_bytes},
    )
