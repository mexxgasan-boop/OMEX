"""Файл пользователя: допустимый ли это путь, доступен ли он сейчас, та ли это запись."""

from __future__ import annotations

import ctypes
import hashlib
import logging
import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

from mexedit.core.errors import AppError
from mexedit.core.paths import absolute_path
from mexedit.media import fmp4

log = logging.getLogger("mexedit.video")

_SAMPLE = 1024 * 1024

CONTAINERS = (
    "matroska,webm,mov,mp4,avi,flv,live_flv,kux,mpegts,mpeg,asf,ogg,mxf,gxf,nut,rm,wtv,dv,ivf,nsv,dhav"
)


@dataclass(frozen=True, slots=True)
class SourceFile:
    path: Path
    size: int
    fingerprint: str


def input_options(path: Path, parts: fmp4.Fragments | None = None) -> list[str]:
    """Входной файл для FFmpeg: только сам видеофайл и только на этом компьютере (раздел 19 ТЗ).

    Файл с именем video.mp4 может оказаться списком воспроизведения, который заставит FFmpeg
    прочитать другие файлы или обратиться в сеть. Поэтому перечислены контейнеры, где лежит само видео.
    """
    protocols, address = "file", f"file:{path}"
    options = ["-format_whitelist", CONTAINERS]
    if parts := parts or fmp4.read(path):
        if parts.places:
            # Без первой просьбы FFmpeg обходит все части, без второй за звуком заходит в предыдущую. По
            # указателю звук идёт на 20 мс раньше картинки.
            options += ["-use_mfra_for", "pts", "-seek_streams_individually", "0"]
        if parts.cut_at is not None:
            protocols, address = "file,subfile", piece(path, 0, parts.cut_at)
    return ["-protocol_whitelist", protocols, *options, "-i", address]


def piece(path: Path, start: int, end: int) -> str:
    """Адрес куска файла для FFmpeg."""
    return f"subfile,,start,{start},end,{end},,:file:{path}"


def open_source(raw: str | Path) -> SourceFile:
    """Проверяет файл и читает его приметы. Сам файл не меняется."""
    path = absolute_path(raw)
    if path is None:
        raise AppError("file_invalid", "недопустимый путь", details={"path": str(raw).replace("\0", "")})
    details = {"path": str(path)}
    try:
        info = path.stat()
        if stat.S_ISDIR(info.st_mode):
            raise AppError("file_is_folder", f"это папка: {path}", details=details)
        if not stat.S_ISREG(info.st_mode):
            raise AppError("file_invalid", f"это не обычный файл: {path}", details=details)
        if info.st_size == 0:
            raise AppError("file_empty", f"файл пуст: {path}", details=details)
        if _is_online_only(info):
            raise AppError("file_online_only", f"файл хранится только в облаке: {path}", details=details)
        if _is_being_written(path):
            raise AppError("file_busy", f"файл ещё записывается: {path}", details=details)
        return SourceFile(path, info.st_size, _fingerprint(path, info.st_size))
    except FileNotFoundError as exc:
        raise AppError("file_not_found", f"файл не найден: {path}", status=404, details=details) from exc
    except OSError as exc:
        log.warning("Файл не открывается: %s", exc)
        raise AppError("file_access_denied", f"файл не открывается: {exc}", details=details) from exc


def _fingerprint(path: Path, size: int) -> str:
    """Узнаёт запись после переноса. Читать ради этого весь файл долго: он занимает десятки гигабайт."""
    digest = hashlib.sha256(str(size).encode())
    with path.open("rb") as file:
        digest.update(file.read(_SAMPLE))
        file.seek(max(0, size - _SAMPLE))
        digest.update(file.read(_SAMPLE))
    return digest.hexdigest()


if sys.platform == "win32":
    from ctypes import wintypes

    _RECALL = 0x00001000 | 0x00400000
    """FILE_ATTRIBUTE_OFFLINE и RECALL_ON_DATA_ACCESS: чтение такого файла начнёт загрузку из сети."""
    _GENERIC_READ = 0x80000000
    _SHARE_READ_AND_DELETE = 0x1 | 0x4
    _OPEN_EXISTING = 3
    _SHARING_VIOLATION = 32

    def _is_online_only(info: os.stat_result) -> bool:
        return bool(info.st_file_attributes & _RECALL)

    def _is_being_written(path: Path) -> bool:
        """Windows не откроет файл без общего доступа на запись, если его прямо сейчас кто-то пишет."""
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateFileW.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel32.CreateFileW(
            str(path), _GENERIC_READ, _SHARE_READ_AND_DELETE, None, _OPEN_EXISTING, 0, None
        )
        if handle == wintypes.HANDLE(-1).value:
            return ctypes.get_last_error() == _SHARING_VIOLATION
        kernel32.CloseHandle(handle)
        return False

else:

    def _is_online_only(info: os.stat_result) -> bool:  # noqa: ARG001 - есть только в Windows
        return False

    def _is_being_written(path: Path) -> bool:  # noqa: ARG001 - есть только в Windows
        return False
