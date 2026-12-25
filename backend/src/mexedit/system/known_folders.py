"""Системная папка «Видео»."""

from __future__ import annotations

import ctypes
import logging
import sys
from pathlib import Path
from uuid import UUID

log = logging.getLogger("mexedit.storage")

if sys.platform == "win32":
    # FOLDERID_Videos и KF_FLAG_DONT_VERIFY из KnownFolders.h и ShlObj_core.h.
    _VIDEOS = UUID("18989b1d-99b5-455b-841c-ab7c74e4ddfc")
    _DONT_VERIFY = 0x4000

    def videos_folder() -> Path:
        """Папка «Видео» этого пользователя, даже если она на отключённом диске.

        Electron в таком случае вместо пути бросает исключение, поэтому папку ищет backend.
        """
        path = ctypes.c_wchar_p()
        folder = ctypes.create_string_buffer(_VIDEOS.bytes_le, 16)
        try:
            result = ctypes.windll.shell32.SHGetKnownFolderPath(
                folder, _DONT_VERIFY, None, ctypes.byref(path)
            )
            if result == 0 and path.value:
                return Path(path.value)
            log.warning("Windows не сообщила папку «Видео»: 0x%08X", result & 0xFFFFFFFF)
            return Path.home() / "Videos"
        finally:
            ctypes.windll.ole32.CoTaskMemFree(path)

else:

    def videos_folder() -> Path:
        return Path.home() / "Videos"
