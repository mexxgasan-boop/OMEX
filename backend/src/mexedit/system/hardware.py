"""Описание компьютера и его текущая загрузка."""

from __future__ import annotations

import logging
import os
import platform
import sys
from pathlib import Path

import psutil

from mexedit.core.schema import OutputModel
from mexedit.system.gpu import GpuInfo, Nvml, find_gpus

log = logging.getLogger("mexedit.system")


class SystemInfo(OutputModel):
    os_name: str
    os_build: int | None
    cpu_name: str
    cpu_cores: int
    cpu_threads: int
    memory_bytes: int
    gpus: list[GpuInfo]


class SystemMetrics(OutputModel):
    cpu_percent: float
    memory_percent: float
    gpu_percent: float | None
    """None — видеокарта не сообщает загрузку."""


def _os_name() -> tuple[str, int | None]:
    if sys.platform == "win32":
        edition = platform.win32_edition() or ""
        return f"Windows {platform.release()} {edition}".strip(), sys.getwindowsversion().build
    return platform.platform(terse=True), None


def _cpu_name() -> str:
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            ) as key:
                return " ".join(str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).split())
        except OSError as exc:
            log.debug("Название процессора не прочитано: %s", exc)
    else:
        cpuinfo = Path("/proc/cpuinfo")
        if cpuinfo.exists():
            for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    return platform.processor() or platform.machine()


class Hardware:
    """Держит открытыми источники показаний, чтобы не создавать их при каждом замере."""

    def __init__(self) -> None:
        self._nvml = Nvml()
        self._gpus = find_gpus(self._nvml)
        self._counter = None
        if sys.platform == "win32" and not self._nvml.gpus():
            from mexedit.system.pdh import GpuLoadCounter

            self._counter = GpuLoadCounter()
        # Первый вызов cpu_percent всегда возвращает 0: он только запоминает точку отсчёта.
        psutil.cpu_percent(interval=None)

    def info(self) -> SystemInfo:
        name, build = _os_name()
        threads = os.cpu_count() or 1
        return SystemInfo(
            os_name=name,
            os_build=build,
            cpu_name=_cpu_name(),
            cpu_cores=psutil.cpu_count(logical=False) or threads,
            cpu_threads=threads,
            memory_bytes=psutil.virtual_memory().total,
            gpus=self._gpus,
        )

    def metrics(self) -> SystemMetrics:
        gpu = self._nvml.load_percent()
        if gpu is None and self._counter is not None:
            gpu = self._counter.load_percent()
        return SystemMetrics(
            cpu_percent=psutil.cpu_percent(interval=None),
            memory_percent=psutil.virtual_memory().percent,
            gpu_percent=gpu,
        )

    def close(self) -> None:
        self._nvml.close()
        if self._counter is not None:
            self._counter.close()
