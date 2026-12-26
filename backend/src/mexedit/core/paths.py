"""Пути, которые приходят из интерфейса."""

from __future__ import annotations

import os
from pathlib import Path


def absolute_path(raw: str | Path) -> Path | None:
    r"""Нормализованный полный путь или None. Имена устройств (\\.\, \\?\) путём к файлу не считаются."""
    text = str(raw).strip()
    if not text or "\0" in text or text.startswith(("\\\\?\\", "\\\\.\\")):
        return None
    path = Path(os.path.normpath(text))
    return path if path.is_absolute() else None
