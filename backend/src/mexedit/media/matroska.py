"""Находит конец оборванной записи MKV.

Если программа записи закрылась аварийно, в файле нет ни длительности, ни указателя для перемотки, а
FFmpeg длительность таких файлов не вычисляет. Искать её чтением всего файла долго: он занимает десятки
гигабайт. Но данные лежат кластерами, и у каждого записано его время, поэтому хватает последнего кластера.
"""

from __future__ import annotations

from pathlib import Path

_HEADER = b"\x1a\x45\xdf\xa3"
_SEGMENT = b"\x18\x53\x80\x67"
_TIMESTAMP_SCALE = b"\x2a\xd7\xb1"
_CLUSTER = b"\x1f\x43\xb6\x75"
_TIMESTAMP = 0xE7
_FILLERS = (0xBF, 0xEC)
"""Контрольная сумма и пустое место: могут стоять перед временем кластера."""

_HEAD = 64 * 1024
_TAIL = 32 * 1024 * 1024
"""Кластеры FFmpeg и OBS не длиннее 5 МБ, поэтому начало последнего сюда попадёт с запасом."""


def interrupted_at(path: Path) -> int | None:
    """Время последних данных в миллисекундах или None, если файл дописан как положено."""
    length = path.stat().st_size
    with path.open("rb") as file:
        head = file.read(_HEAD)
        try:
            if not head.startswith(_HEADER) or _is_complete(head, length):
                return None
        except IndexError:
            return None
        file.seek(max(0, length - _TAIL))
        tail = file.read(_TAIL)
    position = tail.rfind(_CLUSTER)
    while position >= 0:
        time = _cluster_time(tail, position + len(_CLUSTER))
        if time is not None:
            return time * _scale_ns(head) // 1_000_000
        # Те же четыре байта встретились внутри самого видео.
        position = tail.rfind(_CLUSTER, 0, position)
    return None


def _is_complete(head: bytes, length: int) -> bool:
    size, offset = _size(head, len(_HEADER))
    segment = offset + (size or 0)
    if head[segment : segment + 4] != _SEGMENT:
        return True
    size, offset = _size(head, segment + 4)
    return size is not None and offset + size <= length


def _cluster_time(data: bytes, offset: int) -> int | None:
    try:
        _, offset = _size(data, offset)
        while data[offset] in _FILLERS:
            size, offset = _size(data, offset + 1)
            offset += size or 0
        if data[offset] != _TIMESTAMP:
            return None
        size, offset = _size(data, offset + 1)
    except IndexError:
        return None
    return int.from_bytes(data[offset : offset + size]) if size and size <= 8 else None


def _scale_ns(head: bytes) -> int:
    """Единица времени файла, обычно миллисекунда."""
    position = head.find(_TIMESTAMP_SCALE)
    if position < 0:
        return 1_000_000
    size, offset = _size(head, position + len(_TIMESTAMP_SCALE))
    return int.from_bytes(head[offset : offset + (size or 0)]) or 1_000_000


def _size(data: bytes, offset: int) -> tuple[int | None, int]:
    """Длина элемента и место, где начинается содержимое. None — длина осталась незаписанной."""
    width = 9 - data[offset].bit_length()
    limit = (1 << (7 * width)) - 1
    value = int.from_bytes(data[offset : offset + width]) & limit
    return (None if value == limit else value), offset + width
