"""Загрузка GPU из счётчиков производительности Windows — тех же, что у Диспетчера задач.

Нужна для видеокарт AMD и Intel: NVML есть только у NVIDIA.
"""

from __future__ import annotations

import ctypes
import logging
import re
import sys

log = logging.getLogger("mexedit.gpu")

_ENGINE = re.compile(r"luid_\w+?_\w+?_phys_\d+_eng_\d+")


def busiest_engine(samples: list[tuple[str, float]]) -> float | None:
    """Складывает нагрузку процессов по каждому блоку GPU и возвращает самый занятый блок.

    Имя экземпляра выглядит так: pid_4_luid_0x00000000_0x0000D3F5_phys_0_eng_0_engtype_3D.
    """
    engines: dict[str, float] = {}
    for name, value in samples:
        if match := _ENGINE.search(name):
            engines[match.group()] = engines.get(match.group(), 0.0) + value
    return min(max(engines.values()), 100.0) if engines else None


if sys.platform == "win32":
    from ctypes import wintypes

    _PATH = r"\GPU Engine(*)\Utilization Percentage"
    _FORMAT_DOUBLE = 0x00000200
    _MORE_DATA = 0x800007D2

    class _Value(ctypes.Structure):
        """PDH_FMT_COUNTERVALUE, вариант doubleValue."""

        _fields_ = (("status", wintypes.DWORD), ("number", ctypes.c_double))

    class _Item(ctypes.Structure):
        """PDH_FMT_COUNTERVALUE_ITEM_W."""

        _fields_ = (("name", wintypes.LPWSTR), ("value", _Value))

    class GpuLoadCounter:
        def __init__(self) -> None:
            self._query = ctypes.c_void_p()
            self._counter = ctypes.c_void_p()
            self._pdh: ctypes.WinDLL | None = None
            try:
                pdh = ctypes.WinDLL("pdh")
            except OSError as exc:
                log.info("Счётчики производительности недоступны: %s", exc)
                return
            for name in ("PdhOpenQueryW", "PdhAddEnglishCounterW", "PdhCollectQueryData", "PdhCloseQuery"):
                getattr(pdh, name).restype = wintypes.DWORD
            pdh.PdhGetFormattedCounterArrayW.restype = wintypes.DWORD
            pdh.PdhCollectQueryData.argtypes = (ctypes.c_void_p,)
            pdh.PdhCloseQuery.argtypes = (ctypes.c_void_p,)
            if pdh.PdhOpenQueryW(None, None, ctypes.byref(self._query)) != 0:
                return
            status = pdh.PdhAddEnglishCounterW(self._query, _PATH, None, ctypes.byref(self._counter))
            if status != 0:
                log.info("Счётчик загрузки GPU недоступен: 0x%08X", status)
                pdh.PdhCloseQuery(self._query)
                return
            self._pdh = pdh
            # Загрузка — это разность двух замеров, первый нужен как точка отсчёта.
            pdh.PdhCollectQueryData(self._query)

        def load_percent(self) -> float | None:
            pdh = self._pdh
            if pdh is None or pdh.PdhCollectQueryData(self._query) != 0:
                return None
            size, count = wintypes.DWORD(0), wintypes.DWORD(0)
            read = pdh.PdhGetFormattedCounterArrayW
            status = read(self._counter, _FORMAT_DOUBLE, ctypes.byref(size), ctypes.byref(count), None)
            if status != _MORE_DATA or not size.value:
                return None
            buffer = ctypes.create_string_buffer(size.value)
            if read(self._counter, _FORMAT_DOUBLE, ctypes.byref(size), ctypes.byref(count), buffer) != 0:
                return None
            items = ctypes.cast(buffer, ctypes.POINTER(_Item))
            valid = (items[i] for i in range(count.value))
            return busiest_engine(
                [(item.name, item.value.number) for item in valid if item.value.status in (0, 1)]
            )

        def close(self) -> None:
            if self._pdh is not None:
                self._pdh.PdhCloseQuery(self._query)
                self._pdh = None
