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

WINDOWS_11 = 22000  # номер первой сборки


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


if sys.platform == "win32":
    import winreg

    def _registry(path: str, name: str) -> str | None:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
                return " ".join(str(winreg.QueryValueEx(key, name)[0]).split())
        except OSError as exc:
            log.debug("Значение реестра %s не прочитано: %s", name, exc)
            return None


def windows_name(product: str, build: int) -> str:
    # В Windows 11 реестр по-прежнему называет систему Windows 10.
    return product.replace("Windows 10", "Windows 11") if build >= WINDOWS_11 else product


def _os_name() -> tuple[str, int | None]:
    if sys.platform == "win32":
        build = sys.getwindowsversion().build
        product = _registry(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "ProductName")
        return windows_name(product or f"Windows {platform.release()}", build), build
    return platform.platform(terse=True), None


def _cpu_name() -> str:
    name = None
    if sys.platform == "win32":
        name = _registry(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")
    else:
        cpuinfo = Path("/proc/cpuinfo")
        if cpuinfo.exists():
            for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    return name or platform.processor() or platform.machine()


class CpuLoad:
    """Загрузка процессора с прошлого замера.

    psutil.cpu_percent не подходит: точку отсчёта он хранит для каждого потока отдельно, а замеры идут
    из разных, и часть показаний оказывается нулевой.
    """

    def __init__(self) -> None:
        self._busy, self._total = _cpu_seconds()

    def percent(self) -> float:
        busy, total = _cpu_seconds()
        spent, passed = busy - self._busy, total - self._total
        self._busy, self._total = busy, total
        return round(min(max(100 * spent / passed, 0.0), 100.0), 1) if passed > 0 else 0.0


def _cpu_seconds() -> tuple[float, float]:
    """Сколько секунд ядра были заняты и сколько прошло всего."""
    times = psutil.cpu_times()
    busy = times.user + times.system
    return busy, busy + times.idle


class Hardware:
    """Держит открытыми источники показаний, чтобы не создавать их при каждом замере."""

    def __init__(self) -> None:
        self._nvml = Nvml()
        self._gpus = find_gpus(self._nvml)
        self._cpu = CpuLoad()
        self._counter = None
        if sys.platform == "win32" and self._gpus and not self._nvml.gpus():
            from mexedit.system.pdh import GpuLoadCounter

            self._counter = GpuLoadCounter()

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
            cpu_percent=self._cpu.percent(),
            memory_percent=psutil.virtual_memory().percent,
            gpu_percent=gpu,
        )

    def close(self) -> None:
        self._nvml.close()
        if self._counter is not None:
            self._counter.close()
