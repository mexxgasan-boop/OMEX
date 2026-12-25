"""Список видеоадаптеров через DXGI. Работает только в Windows.

Реестр для этого не подходит: в нём остаются записи и о давно удалённых картах.
"""

from __future__ import annotations

import ctypes
import logging
import sys
from dataclasses import dataclass

log = logging.getLogger("mexedit.gpu")


@dataclass(frozen=True, slots=True)
class Adapter:
    name: str
    vendor_id: int
    memory_bytes: int


if sys.platform == "win32":
    from ctypes import wintypes
    from typing import Any

    class _Guid(ctypes.Structure):
        _fields_ = (
            ("d1", wintypes.DWORD),
            ("d2", wintypes.WORD),
            ("d3", wintypes.WORD),
            ("d4", ctypes.c_ubyte * 8),
        )

    class _AdapterDesc(ctypes.Structure):
        """DXGI_ADAPTER_DESC1."""

        _fields_ = (
            ("description", ctypes.c_wchar * 128),
            ("vendor_id", wintypes.UINT),
            ("device_id", wintypes.UINT),
            ("sub_sys_id", wintypes.UINT),
            ("revision", wintypes.UINT),
            ("dedicated_video_memory", ctypes.c_size_t),
            ("dedicated_system_memory", ctypes.c_size_t),
            ("shared_system_memory", ctypes.c_size_t),
            ("luid_low", wintypes.DWORD),
            ("luid_high", wintypes.LONG),
            ("flags", wintypes.UINT),
        )

    # IDXGIFactory1: 770aae78-f26f-4dba-a829-253c83d1b387
    _FACTORY_ID = _Guid(
        0x770AAE78, 0xF26F, 0x4DBA, (ctypes.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87)
    )
    # Номера методов в таблицах COM-интерфейсов IUnknown, IDXGIAdapter1 и IDXGIFactory1.
    _RELEASE, _GET_DESC1, _ENUM_ADAPTERS1 = 2, 10, 12
    _SOFTWARE = 2
    # Программная отрисовка Windows. На компьютере без видеокарты признака _SOFTWARE у неё нет.
    _BASIC_RENDER = (0x1414, 0x8C)

    def _method(obj: ctypes.c_void_p, index: int, *arg_types: Any) -> Any:
        table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        prototype = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *arg_types)
        return prototype(table[index])

    def adapters() -> list[Adapter]:
        factory = ctypes.c_void_p()
        try:
            create = ctypes.WinDLL("dxgi").CreateDXGIFactory1
        except (OSError, AttributeError) as exc:
            log.warning("DXGI недоступен: %s", exc)
            return []
        create.argtypes = (ctypes.POINTER(_Guid), ctypes.POINTER(ctypes.c_void_p))
        create.restype = ctypes.c_long
        result = create(ctypes.byref(_FACTORY_ID), ctypes.byref(factory))
        if result != 0:
            log.warning("DXGI недоступен: 0x%08X", result & 0xFFFFFFFF)
            return []

        found: list[Adapter] = []
        try:
            enumerate_next = _method(factory, _ENUM_ADAPTERS1, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p))
            index = 0
            while True:
                adapter = ctypes.c_void_p()
                if enumerate_next(factory, index, ctypes.byref(adapter)) != 0:
                    return found
                index += 1
                try:
                    desc = _AdapterDesc()
                    status = _method(adapter, _GET_DESC1, ctypes.POINTER(_AdapterDesc))(
                        adapter, ctypes.byref(desc)
                    )
                    if status != 0:
                        continue
                    if desc.flags & _SOFTWARE or (desc.vendor_id, desc.device_id) == _BASIC_RENDER:
                        continue
                    found.append(Adapter(desc.description, desc.vendor_id, desc.dedicated_video_memory))
                finally:
                    _method(adapter, _RELEASE)(adapter)
        finally:
            _method(factory, _RELEASE)(factory)
