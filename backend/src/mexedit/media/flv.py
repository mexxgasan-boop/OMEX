"""Устройство FLV: файл состоит из тегов со своим временем, а указателя для перемотки у него нет.

Длительность записывается в начало файла, только когда запись остановлена. Без неё FFmpeg смотрит на
последний тег, а у оборванной записи он неполный, и длительность остаётся неизвестной.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

_AUDIO, _VIDEO, _SCRIPT = 8, 9, 18
_HEADER = 11
_AAC, _NEW_AUDIO = 10, 9
_NEEDS_DESCRIPTION = (7, 12)
"""H.264 и H.265: без описания из начала файла их кадры не раскодировать."""

_HEAD = 1024 * 1024
_TAIL = 32 * 1024 * 1024
"""Один тег — это один кадр, поэтому последний целый сюда попадёт с запасом."""


@dataclass(frozen=True, slots=True)
class _Tag:
    start: int
    end: int
    kind: int
    time_ms: int
    describes: bool
    """Описание дорожки, а не сами данные."""

    @property
    def is_data(self) -> bool:
        return self.kind != _SCRIPT and not self.describes


def measure(path: Path) -> tuple[int, bool] | None:
    """Длительность в миллисекундах и оборвана ли запись. None, если тегов в файле не нашлось."""
    length = path.stat().st_size
    with path.open("rb") as file:
        begins = next((tag.time_ms for tag in _tags(file.read(_HEAD)) if tag.is_data), None)
        file.seek(max(0, length - _TAIL))
        tail = file.read(_TAIL)
    last_ms, end = None, 0
    for tag in _tags(tail):
        end = tag.end
        if tag.is_data:
            last_ms = tag.time_ms
    if begins is None or last_ms is None:
        return None
    return last_ms - begins, end != len(tail)


def find_tag(data: bytes, start: int) -> tuple[int, int] | None:
    """Место и время ближайшего тега."""
    tag = _search(data, start)
    return (tag.start, tag.time_ms) if tag else None


def first_tag(head: bytes) -> tuple[int, int] | None:
    """Место и время первых данных: перед ними описаны дорожки. None, если описание есть и дальше."""
    first, described = None, set[int]()
    for tag in _tags(head):
        if tag.describes and first is not None and tag.kind not in described:
            return None
        if tag.describes:
            described.add(tag.kind)
        elif tag.is_data and first is None:
            first = tag.start, tag.time_ms
    return first


def _tags(data: bytes) -> Iterator[_Tag]:
    """Теги по порядку. Испорченные места пропускаются."""
    position = 0
    while tag := _tag_at(data, position) or _search(data, position):
        yield tag
        position = tag.end


def _search(data: bytes, start: int) -> _Tag | None:
    # В заголовке тега восьмой, девятый и десятый байты всегда нулевые.
    zeros = data.find(b"\0\0\0", start + 8)
    while zeros >= 0:
        if tag := _tag_at(data, zeros - 8):
            return tag
        zeros = data.find(b"\0\0\0", zeros + 1)
    return None


def _tag_at(data: bytes, start: int) -> _Tag | None:
    """Тег, если он начинается именно здесь: сразу за ним записана его длина."""
    header = data[start : start + _HEADER + 2]
    if len(header) < _HEADER + 2 or header[0] not in (_AUDIO, _VIDEO, _SCRIPT):
        return None
    length = _HEADER + int.from_bytes(header[1:4])
    end = start + length + 4
    if data[start + length : end] != length.to_bytes(4):
        return None
    time_ms = int.from_bytes(header[4:7]) | header[7] << 24
    return _Tag(start, end, header[0], time_ms, _describes(header[0], *header[_HEADER:]))


def _describes(kind: int, first: int, second: int) -> bool:
    if kind == _AUDIO:
        codec, packet = first >> 4, first & 0x0F
        return (codec == _AAC and second == 0) or (codec == _NEW_AUDIO and packet == 0)
    if kind == _VIDEO:
        codec = first & 0x0F
        return codec == 0 if first & 0x80 else codec in _NEEDS_DESCRIPTION and second == 0
    return False
