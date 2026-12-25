"""Проверка папок, которые выбирает пользователь (раздел 15.1 ТЗ)."""

from __future__ import annotations

import logging
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Literal

from mexedit.core.errors import AppError
from mexedit.core.schema import OutputModel

log = logging.getLogger("mexedit.storage")

FolderStatus = Literal["ready", "missing", "drive_missing", "not_a_folder", "not_writable"]


class FolderState(OutputModel):
    path: Path
    status: FolderStatus
    free_bytes: int | None = None
    total_bytes: int | None = None


def inspect_folder(path: Path) -> FolderState:
    """Текущее состояние папки. Ничего не создаёт, кроме временного файла для пробы записи."""
    anchor = Path(path.anchor)
    if not anchor.exists():
        return FolderState(path=path, status="drive_missing")
    existing = path
    while not existing.exists() and existing != anchor:
        existing = existing.parent
    free: int | None = None
    total: int | None = None
    try:
        usage = shutil.disk_usage(existing)
        free, total = usage.free, usage.total
    except OSError as exc:
        log.warning("Не удалось узнать свободное место для %s: %s", path, exc)

    status: FolderStatus
    if not path.exists():
        status = "missing"
    elif not path.is_dir():
        status = "not_a_folder"
    else:
        status = "ready" if _can_write(path) else "not_writable"
    return FolderState(path=path, status=status, free_bytes=free, total_bytes=total)


def prepare_folder(raw: str | Path) -> Path:
    """Проверяет выбранную папку и при необходимости создаёт её. Возвращает нормализованный путь."""
    path = _normalize(raw)
    details = {"path": str(path)}
    if any(path == root or path.is_relative_to(root) for root in _protected_roots()):
        raise AppError("folder_protected", f"системная папка: {path}", details=details)
    state = inspect_folder(path)
    if state.status == "missing":
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            log.warning("Не удалось создать папку %s: %s", path, exc)
            raise AppError(
                "folder_not_writable", f"не удалось создать папку: {path}", details=details
            ) from exc
        state = inspect_folder(path)
    if state.status != "ready":
        raise AppError(
            f"folder_{state.status}", f"папка недоступна ({state.status}): {path}", details=details
        )
    return path


def _normalize(raw: str | Path) -> Path:
    text = str(raw).strip()
    if not text or "\0" in text or text.startswith(("\\\\?\\", "\\\\.\\")):
        raise AppError("folder_invalid", "недопустимый путь", details={"path": text.replace("\0", "")})
    path = Path(os.path.normpath(text))
    if not path.is_absolute():
        raise AppError("folder_invalid", f"нужен полный путь: {text}", details={"path": text})
    return path


def _can_write(path: Path) -> bool:
    """Права в Windows складываются из многих правил, поэтому надёжна только настоящая запись."""
    try:
        with tempfile.NamedTemporaryFile(dir=path, prefix=".mexedit-", suffix=".tmp") as probe:
            probe.write(b"mexedit")
            probe.flush()
    except OSError as exc:
        log.info("В папку %s нельзя писать: %s", path, exc)
        return False
    return True


def _protected_roots() -> list[Path]:
    if sys.platform == "win32":
        names = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData")
        roots = [Path(value) for name in names if (value := os.environ.get(name))]
    else:
        roots = [
            Path(name) for name in ("/bin", "/boot", "/dev", "/etc", "/lib", "/proc", "/sbin", "/sys", "/usr")
        ]
    # Папка самого приложения перезаписывается при обновлении.
    return [*roots, Path(sys.prefix)]
