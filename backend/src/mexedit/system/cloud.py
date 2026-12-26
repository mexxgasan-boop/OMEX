"""Облачные папки: их содержимое уходит в интернет само, без участия приложения (раздел 16 ТЗ)."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

log = logging.getLogger("mexedit.storage")

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    # Объявления из cfapi.h.
    _PROVIDER = 2
    _ORDINARY = (0x80070186, 0x80070001)
    """Обычная папка и папка на диске, где облачных не бывает: он в другой файловой системе или съёмный."""

    class _ProviderInfo(ctypes.Structure):
        _fields_ = (
            ("status", wintypes.DWORD),
            ("name", wintypes.WCHAR * 256),
            ("version", wintypes.WCHAR * 256),
        )

    def cloud_provider(folder: Path) -> str | None:
        """Название облака, с которым Windows синхронизирует эту папку, например OneDrive.

        Папку «Видео» OneDrive умеет забирать к себе сам, и пользователь может об этом не знать.
        """
        info = _ProviderInfo()
        try:
            result = ctypes.WinDLL("cldapi").CfGetSyncRootInfoByPath(
                ctypes.c_wchar_p(str(folder)), _PROVIDER, ctypes.byref(info), ctypes.sizeof(info), None
            )
        except OSError as exc:
            log.info("Облачные папки не определяются: %s", exc)
            return None
        if result == 0:
            return info.name or "?"
        if result & 0xFFFFFFFF not in _ORDINARY:
            log.info("Не удалось узнать, облачная ли папка %s: 0x%08X", folder, result & 0xFFFFFFFF)
        return None

else:

    def cloud_provider(folder: Path) -> str | None:  # noqa: ARG001 - есть только в Windows
        return None
