"""Видеокарты: NVML для NVIDIA (модель, драйвер, загрузка), DXGI для остальных."""

from __future__ import annotations

import logging
import sys
from typing import Literal

import pynvml

from mexedit.core.schema import OutputModel

log = logging.getLogger("mexedit.gpu")

Vendor = Literal["nvidia", "amd", "intel", "other"]
_VENDOR_IDS: dict[int, Vendor] = {0x10DE: "nvidia", 0x1002: "amd", 0x1022: "amd", 0x8086: "intel"}


class GpuInfo(OutputModel):
    name: str
    vendor: Vendor
    memory_bytes: int | None = None
    driver_version: str | None = None


class Nvml:
    """NVML ставится вместе с драйвером NVIDIA. Если его нет, все запросы просто дают пустой ответ."""

    def __init__(self) -> None:
        self._ready = False
        try:
            pynvml.nvmlInit()
            self._ready = True
        except pynvml.NVMLError as exc:
            log.info("NVML недоступен: %s", exc)

    def gpus(self) -> list[GpuInfo]:
        if not self._ready:
            return []
        try:
            driver = _text(pynvml.nvmlSystemGetDriverVersion())
            handles = [pynvml.nvmlDeviceGetHandleByIndex(i) for i in range(pynvml.nvmlDeviceGetCount())]
            return [
                GpuInfo(
                    name=_text(pynvml.nvmlDeviceGetName(handle)),
                    vendor="nvidia",
                    memory_bytes=int(pynvml.nvmlDeviceGetMemoryInfo(handle).total),
                    driver_version=driver,
                )
                for handle in handles
            ]
        except pynvml.NVMLError as exc:
            log.warning("NVML не ответил: %s", exc)
            return []

    def load_percent(self) -> float | None:
        """Загрузка самой занятой карты NVIDIA."""
        if not self._ready:
            return None
        try:
            count = pynvml.nvmlDeviceGetCount()
            loads = [
                float(pynvml.nvmlDeviceGetUtilizationRates(pynvml.nvmlDeviceGetHandleByIndex(i)).gpu)
                for i in range(count)
            ]
        except pynvml.NVMLError as exc:
            log.debug("NVML не ответил: %s", exc)
            return None
        return max(loads, default=None)

    def close(self) -> None:
        if self._ready:
            self._ready = False
            pynvml.nvmlShutdown()


def _text(value: str | bytes) -> str:
    return value.decode() if isinstance(value, bytes) else value


def find_gpus(nvml: Nvml) -> list[GpuInfo]:
    nvidia = nvml.gpus()
    # NVML знает о картах NVIDIA больше, чем DXGI, поэтому из DXGI берутся только остальные.
    others = [gpu for gpu in _dxgi_gpus() if not (nvidia and gpu.vendor == "nvidia")]
    return nvidia + others


def _dxgi_gpus() -> list[GpuInfo]:
    if sys.platform != "win32":
        return []
    from mexedit.system import dxgi

    return [
        GpuInfo(
            name=adapter.name,
            vendor=_VENDOR_IDS.get(adapter.vendor_id, "other"),
            memory_bytes=adapter.memory_bytes or None,
        )
        for adapter in dxgi.adapters()
    ]
