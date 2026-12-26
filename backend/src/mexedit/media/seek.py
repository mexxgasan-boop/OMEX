"""Чтение записи с нужного места.

Обычно место находит сам FFmpeg. Но в оборванном MKV и во FLV нет указателя ключевых кадров, поэтому такой
файл он читает с начала: у пятичасовой записи это больше минуты. При этом каждый кластер MKV и каждый тег
FLV хранит своё время, и нужное место находится делением пополам. FFmpeg получает начало файла, где
описаны дорожки, и сразу за ним — данные с этого места.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from mexedit.media import flv, fmp4, matroska
from mexedit.media.source import CONTAINERS, input_options, piece

_PREROLL_MS = 10_000
"""Найденное место почти всегда между ключевыми кадрами, а раскодировать можно только со следующего."""
_NEAR = 2 * 1024 * 1024
_WINDOW = 1024 * 1024
_LONGEST_GAP = 32 * 1024 * 1024
"""Кластеры и теги намного короче. Если дальше ничего не нашлось, это место испорчено."""

_Find = Callable[[bytes, int], tuple[int, int] | None]
"""Ищет в данных ближайшее место, у которого известно время."""


@dataclass(frozen=True, slots=True)
class Opening:
    """Как открыть запись, чтобы FFmpeg начал с нужного места."""

    options: list[str]
    start_ms: int
    """Время записи, которое FFmpeg посчитает нулём. Не позже запрошенного."""


def open_at(path: Path, container: str, moment_ms: int, *, interrupted: bool) -> Opening:
    early_ms = max(0, moment_ms - _PREROLL_MS)
    # Чертой разделяются части составного адреса. В именах файлов Windows её не бывает.
    has_no_index = (container == "flv" or interrupted) and "|" not in str(path)
    if has_no_index and early_ms and (cut := _cut(path, container, early_ms)):
        return cut
    # Здесь FFmpeg находит место сам, но попадает между ключевыми кадрами.
    start_ms = early_ms if container in ("ts", "mpg") else moment_ms
    parts = fmp4.read(path)
    target_ms = parts.seek_target(start_ms) if parts else start_ms
    options = ["-ss", f"{target_ms / 1000:.3f}", *input_options(path, parts)]
    if target_ms != start_ms:
        # Время всё равно отсчитывается от нужного места, и кадры до него FFmpeg отбрасывает.
        options = ["-itsoffset", f"{(target_ms - start_ms) / 1000:.3f}", *options]
    return Opening(options, start_ms)


def _cut(path: Path, container: str, moment_ms: int) -> Opening | None:
    size = path.stat().st_size
    with path.open("rb") as file:
        head = file.read(_WINDOW)
        if container == "flv":
            find, unit_ns, first = flv.find_tag, 1_000_000, flv.first_tag(head)
        else:
            find, unit_ns, first = matroska.find_cluster, matroska.unit_ns(head), matroska.first_cluster(head)
        if first is None:
            return None
        # Запись трансляции, начатая с середины, отсчитывает время не с нуля.
        data_start, begins = first
        found = _nearest(file, find, (data_start, size), begins + moment_ms * 1_000_000 // unit_ns)
    if found is None:
        return None
    offset, time = found
    parts = (piece(path, 0, data_start), piece(path, offset, size))
    options = ["-protocol_whitelist", "file,subfile,concat", "-format_whitelist", CONTAINERS]
    return Opening([*options, "-i", "concat:" + "|".join(parts)], (time - begins) * unit_ns // 1_000_000)


def _nearest(file: BinaryIO, find: _Find, between: tuple[int, int], moment: int) -> tuple[int, int] | None:
    """Место незадолго до нужного времени или None, если оно и так в самом начале."""
    low, high = between
    best = None
    while high - low > _NEAR:
        middle = (low + high) // 2
        found = _next(file, find, middle, high)
        if found is None or found[1] > moment:
            high = middle
        else:
            best = found
            low = found[0] + 1
    return best


def _next(file: BinaryIO, find: _Find, start: int, limit: int) -> tuple[int, int] | None:
    data = b""
    file.seek(start)
    while len(data) < min(limit - start, _LONGEST_GAP) and (more := file.read(_WINDOW)):
        data += more
        if found := find(data, 0):
            return start + found[0], found[1]
    return None
