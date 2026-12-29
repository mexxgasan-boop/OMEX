"""Оглавление AVI: где в файле лежит каждый кадр.

Времени в самих данных нет, и FFmpeg просто считает кадры. Испорченный кусок он обходит молча, поэтому по его
выводу пропажу не видно. Но оглавление перечисляет все кадры, и каждый можно поискать на его месте.
"""

from __future__ import annotations

import contextlib
import math
import struct
from array import array
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from itertools import islice
from pathlib import Path
from typing import BinaryIO, ClassVar, NamedTuple

_HEADER = 8
_LARGEST_TABLE = 64 * 1024 * 1024
"""Настоящие оглавления намного меньше. Если длина больше, испорчен сам заголовок."""
_ENOUGH = 100
"""Сколько блоков просмотреть, прежде чем признать, что устройство файла незнакомо."""


class _Chunk(NamedTuple):
    name: bytes
    """У списка — его собственное имя, а не общее для всех LIST."""
    body: int
    end: int


@dataclass(frozen=True, slots=True)
class Frames:
    keeps_time: ClassVar[bool] = False

    path: Path
    track: bytes
    """Номер дорожки. С этих двух цифр начинается заголовок каждого кадра."""
    frame_ms: Fraction
    places: array[int]
    """0 — кадр пропущен при записи, и данных у него нет."""

    def broken(self, start_ms: int, end_ms: int) -> list[tuple[int, int]]:
        """Кадры между этими моментами, которых нет на месте: начало и конец каждого пропуска."""
        first, last = (math.ceil(moment / self.frame_ms) for moment in (start_ms, end_ms))
        holes: list[list[int]] = []
        # Если файл исчез, об этом скажет тот, кто его читает.
        with contextlib.suppress(OSError), self.path.open("rb", buffering=0) as file:
            for number in range(first, min(last, len(self.places))):
                if self.has(file, number):
                    continue
                if holes and holes[-1][1] == number:
                    holes[-1][1] += 1
                else:
                    holes.append([number, number + 1])
        return [(round(begin * self.frame_ms), round(end * self.frame_ms)) for begin, end in holes]

    def has(self, file: BinaryIO, number: int) -> bool:
        place = self.places[number]
        if place:
            file.seek(place)
        return not place or file.read(2) == self.track


def read(path: Path) -> Frames | None:
    """None — это не AVI, оглавления в нём нет или устройство файла незнакомо."""
    try:
        with path.open("rb") as file:
            head = file.read(12)
            if head[:4] != b"RIFF" or head[8:] != b"AVI ":
                return None
            chunks = _named(_chunks(file, 12, path.stat().st_size))
            if b"hdrl" not in chunks or b"movi" not in chunks:
                return None
            streams = [item for item in _inside(file, chunks[b"hdrl"]) if item.name == b"strl"]
            for number, stream in enumerate(streams):
                parts = _named(_inside(file, stream))
                header = _load(file, parts.get(b"strh"))
                if header[:4] != b"vids" or len(header) < 28:
                    continue
                scale, rate = struct.unpack_from("<II", header, 20)
                track = b"%02d" % number
                # Когда файл больше гигабайта, оглавление у него в каждой части своё, а здесь их список.
                if b"indx" in parts:
                    places = _several(file, _load(file, parts[b"indx"]))
                else:
                    places = _single(file, _load(file, chunks.get(b"idx1")), track, chunks[b"movi"].body)
                if not scale or not rate or not places:
                    return None
                frames = Frames(path, track, Fraction(scale * 1000, rate), places)
                first = next((number for number, place in enumerate(places) if place), None)
                # Если неверен даже первый кадр, верить оглавлению нельзя.
                return frames if first is not None and frames.has(file, first) else None
    except (OSError, OverflowError, ValueError):
        pass
    return None


def _single(file: BinaryIO, table: bytes, track: bytes, data: int) -> array[int]:
    rows = [
        (place, size)
        for name, _flags, place, size in struct.iter_unpack("<4sIII", table[: len(table) // 16 * 16])
        if name[:2] == track and name[2:] != b"pc"
    ]
    # Одни программы считают место от начала данных, другие — от начала файла.
    first = next((place for place, size in rows if size), 0)
    file.seek(first)
    zero = 0 if file.read(2) == track else data
    return array("q", [zero + place if size else 0 for place, size in rows])


def _several(file: BinaryIO, table: bytes) -> array[int]:
    places = array("q")
    for start, _size, _duration in struct.iter_unpack("<QII", _rows(table, 16)):
        part = _load(file, next(_chunks(file, start, start + _HEADER), None))
        rows = _rows(part, 8)
        if not rows:
            # Без одной части у всех следующих кадров было бы неверное время.
            return array("q")
        zero = int.from_bytes(part[12:20], "little") - _HEADER
        # Старший бит размера отмечает кадры, которые не ключевые.
        places.extend(
            zero + place if size & 0x7FFFFFFF else 0 for place, size in struct.iter_unpack("<II", rows)
        )
    return places


def _rows(table: bytes, size: int) -> bytes:
    """Строки оглавления. Перед ними 24 байта: длина строки в четвёрках байтов, вид, число строк и прочее."""
    count = int.from_bytes(table[4:8], "little")
    rows = table[24 : 24 + count * size]
    return rows if table[:2] == (size // 4).to_bytes(2, "little") and len(rows) == count * size else b""


def _named(chunks: Iterator[_Chunk]) -> dict[bytes, _Chunk]:
    return {chunk.name: chunk for chunk in islice(chunks, _ENOUGH)}


def _chunks(file: BinaryIO, start: int, limit: int) -> Iterator[_Chunk]:
    """Блоки по порядку. Читаются только заголовки."""
    while start + _HEADER <= limit:
        file.seek(start)
        header = file.read(_HEADER + 4)
        body, end = start + _HEADER, start + _HEADER + int.from_bytes(header[4:8], "little")
        yield _Chunk(header[8:] if header[:4] == b"LIST" else header[:4], body, end)
        start = end + end % 2


def _inside(file: BinaryIO, chunk: _Chunk) -> Iterator[_Chunk]:
    """Содержимое списка: в его первых четырёх байтах — имя."""
    return islice(_chunks(file, chunk.body + 4, chunk.end), _ENOUGH)


def _load(file: BinaryIO, chunk: _Chunk | None) -> bytes:
    """Блок без заголовка или ничего, если его нет, он оборван либо его длина испорчена."""
    if chunk is None or not 0 < chunk.end - chunk.body <= _LARGEST_TABLE:
        return b""
    file.seek(chunk.body)
    data = file.read(chunk.end - chunk.body)
    return data if len(data) == chunk.end - chunk.body else b""
