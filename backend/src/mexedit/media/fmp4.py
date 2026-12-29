"""Устройство MP4 и MOV, записанных частями (fMP4).

Так OBS пишет «Фрагментированный MP4», чтобы сбой не стоил всей записи. За описанием дорожек идут части:
оглавление и сразу за ним данные. Чтобы открыть такой файл, FFmpeg обходит все части, а в многочасовой
записи их тысячи. Но дописанный файл кончается указателем: по нему нужная часть находится сразу. У
оборванной записи указателя нет, и её длительность видна по последней части.

Если испорчено оглавление одной из частей, FFmpeg об этом молчит, поэтому части проверяются и здесь.
"""

from __future__ import annotations

import contextlib
import io
import struct
from bisect import bisect_left, bisect_right
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import islice, pairwise
from pathlib import Path
from typing import BinaryIO, ClassVar, NamedTuple

_PART = b"moof\0\0\0\x10mfhd"
"""Так начинается каждая часть. Перед этими байтами стоит только длина её оглавления."""
_INDEX_END = b"\0\0\0\x10mfro"

_WINDOW = 8 * 1024 * 1024
_LONGEST_PART = 1024**3
"""Часть тянется от одного ключевого кадра до другого. Даже у записи без потерь это меньше гигабайта."""
_LONGEST_MS = 30 * 24 * 3600 * 1000
"""Месяц подряд никто не записывает. Если длительность больше, испорчено само время."""
_LARGEST_TABLE = 64 * 1024 * 1024
"""Настоящие оглавления намного меньше. Если длина больше, испорчен сам заголовок."""
_ENOUGH = 100
"""Сколько блоков или частей просмотреть, прежде чем признать, что устройство файла незнакомо."""
_COMPARED = 4
_REORDER_MS = 500
"""Насколько время показа кадра обгоняет время декодирования. На деле это несколько кадров."""


class _Box(NamedTuple):
    name: bytes
    start: int
    body: int
    end: int


class _Track(NamedTuple):
    clock: int
    """Единиц времени в секунде."""
    duration: int
    """Длительность кадра, если в части она не указана."""
    size: int
    """Размер кадра в байтах, если в части он не указан."""


class _Layout(NamedTuple):
    """Что одинаково во всей записи: по этому видно, цела ли часть."""

    tracks: dict[int, _Track]
    exact: bool
    """Размеры кадров в оглавлении складываются ровно в размер данных. Так пишут почти все программы."""


class _Part(NamedTuple):
    begin_ms: int
    end_ms: int
    data: int
    stop: int
    """Где кончаются данные. У оборванной части это дальше конца файла."""
    exact: bool


@dataclass(frozen=True, slots=True)
class Fragments:
    keeps_time: ClassVar[bool] = True

    path: Path
    layout: _Layout
    duration_ms: int
    interrupted: bool
    cut_at: int | None
    """Где кончается последняя целая часть, если после неё лежит обрывок следующей.

    На оборванном оглавлении FFmpeg отказался бы от всей записи.
    """
    places: list[int]
    """Где начинается каждая часть. Пусто, если указателя в файле нет."""
    begins: list[int]
    """В какую миллисекунду она начинается."""

    def broken(self, start_ms: int, end_ms: int) -> list[tuple[int, int]]:
        """Испорченные части, которые начинаются между этими моментами: у каждой начало и конец.

        Одни FFmpeg пропускает, на других останавливается, как будто запись кончилась. Но всегда молча.
        """
        numbers = range(bisect_left(self.begins, start_ms), bisect_left(self.begins, end_ms))
        lost = [number for number, part in self._parts(numbers) if part is None]
        ends = [*self.begins, self.duration_ms] if lost else []
        return [(self.begins[number], ends[number + 1]) for number in lost]

    def after_hole(self, moment_ms: int) -> int | None:
        """Начало первой целой части после испорченной. None — с этого места всё цело или целого больше нет.

        Ответ всегда позже самого момента, поэтому чтение, начатое по нему, не пойдёт по кругу.
        """
        broken = False
        for number, part in self._parts(range(self._number_at(moment_ms), len(self.begins))):
            if part is None:
                broken = True
            elif broken:
                return self.begins[number]
        return None

    def seek_target(self, moment_ms: int) -> int:
        """Какое время назвать FFmpeg, чтобы он начал с целой части: той, где нужное место, или ближайшей.

        На испорченной части он бросает указатель и раскодирует запись с самого начала. В первые кадры
        части он тоже не попадает, потому что ищет место по времени декодирования.
        """
        here = self._number_at(moment_ms)
        for number, part in self._parts([*range(here, len(self.begins)), *range(here - 1, -1, -1)]):
            if part:
                target_ms = self.begins[number] + min(_REORDER_MS, (part.end_ms - part.begin_ms) // 2)
                return max(target_ms, moment_ms) if number >= here else target_ms
        return moment_ms

    def _number_at(self, moment_ms: int) -> int:
        """В какой части лежит этот момент."""
        return max(0, bisect_right(self.begins, moment_ms) - 1)

    def _parts(self, numbers: Sequence[int]) -> Iterator[tuple[int, _Part | None]]:
        if not numbers:
            return
        # Если файл исчез, об этом скажет тот, кто его читает.
        with contextlib.suppress(OSError), self.path.open("rb") as file:
            length = file.seek(0, io.SEEK_END)
            for number in numbers:
                yield number, _part(file, self.places[number], length, self.layout)


def read(path: Path) -> Fragments | None:
    """Разбирает запись частями. None — это обычный файл, или его устройство незнакомо."""
    try:
        with path.open("rb") as file:
            length = file.seek(0, io.SEEK_END)
            moov = first = None
            for box in islice(_boxes(file, 0, length), _ENOUGH):
                if box.name == b"moov":
                    moov = box
                elif box.name == b"moof":
                    first = box.start
                    break
                elif box.name == b"mdat":
                    break
            if moov is None or first is None:
                return None
            found = _measure(path, file, length, _Layout(_tracks(file, moov), exact=False), first)
    except OSError:
        return None
    return found if found and 0 < found.duration_ms < _LONGEST_MS else None


def _measure(path: Path, file: BinaryIO, length: int, layout: _Layout, first: int) -> Fragments | None:
    opening = _part(file, first, length, layout)
    if opening is None:
        return None
    layout = layout._replace(exact=opening.exact)
    # Запись трансляции, начатая с середины, отсчитывает время не с нуля.
    zero = opening.begin_ms
    places, times = _index(file, length, layout.tracks)
    if _is_complete(file, places, first, length) and times == sorted(times):
        begins = [max(0, time - zero) for time in times]
        last = _part(file, places[-1], length, layout)
        duration_ms = last.end_ms - zero if last else begins[-1]
        return Fragments(path, layout, duration_ms, False, None, places, begins)
    for place in islice(_from_end(file, first, length), _ENOUGH):
        if last := _part(file, place, length, layout):
            interrupted = not _is_finished(file, last.stop, length)
            duration_ms = last.end_ms - zero
            if last.stop > length:
                # Сколько успело записаться из последней части, видно по доле её данных.
                missing = (last.stop - length) / (last.stop - last.data)
                duration_ms -= round((last.end_ms - last.begin_ms) * missing)
            cut_at = last.stop if interrupted and last.stop <= length else None
            return Fragments(path, layout, duration_ms, interrupted, cut_at, places=[], begins=[])
    return None


def _boxes(file: BinaryIO, start: int, limit: int) -> Iterator[_Box]:
    """Блоки по порядку. Читаются только заголовки, поэтому последний может выходить за предел."""
    while start + 8 <= limit:
        file.seek(start)
        header = file.read(16)
        size, body = int.from_bytes(header[:4]), start + 8
        if size == 1:
            size, body = int.from_bytes(header[8:]), start + 16
        if size < body - start:
            return
        yield _Box(header[4:8], start, body, start + size)
        start += size


def _load(file: BinaryIO, box: _Box) -> bytes:
    """Блок целиком или ничего, если он оборван либо его длина испорчена."""
    size = box.end - box.start
    if size > _LARGEST_TABLE:
        return b""
    file.seek(box.start)
    data = file.read(size)
    return data if len(data) == size else b""


def _tracks(file: BinaryIO, moov: _Box) -> dict[int, _Track]:
    data = _load(file, moov)
    table = io.BytesIO(data)

    def inside(box: _Box) -> dict[bytes, _Box]:
        return {item.name: item for item in _boxes(table, box.body, box.end)}

    def number(box: _Box) -> int:
        """Номер дорожки в tkhd или её часы в mdhd: место одно и зависит только от версии блока."""
        place = box.body + (20 if data[box.body : box.body + 1] == b"\1" else 12)
        return int.from_bytes(data[place : place + 4])

    clocks: dict[int, int] = {}
    usual: dict[int, tuple[int, int]] = {}
    for box in _boxes(table, moov.body - moov.start, len(data)):
        if box.name == b"trak":
            track = inside(box)
            media = inside(track[b"mdia"]) if b"mdia" in track else {}
            if b"tkhd" in track and b"mdhd" in media:
                clocks[number(track[b"tkhd"])] = number(media[b"mdhd"])
        elif box.name == b"mvex":
            for item in _boxes(table, box.body, box.end):
                if item.name == b"trex":
                    values = data[item.body : item.end]
                    usual[int.from_bytes(values[4:8])] = struct.unpack(">II", values[12:20].ljust(8, b"\0"))
    return {track: _Track(clock, *usual.get(track, (0, 0))) for track, clock in clocks.items() if clock}


def _part(file: BinaryIO, start: int, length: int, layout: _Layout) -> _Part | None:
    """Разбирает часть. None — её оглавление оборвано или испорчено."""
    boxes = [*islice(_boxes(file, start, length), 2)]
    if [box.name for box in boxes] != [b"moof", b"mdat"]:
        return None
    data = _load(file, boxes[0])
    found = [_track(data, box, layout.tracks) for box in _inside(data, 8, len(data)) if box.name == b"traf"]
    whole = [track for track in found if track]
    if not whole or len(whole) < len(found):
        return None
    begins, ends, sizes = zip(*whole, strict=True)
    exact = sum(sizes) == boxes[1].end - boxes[1].body
    if layout.exact and not exact:
        return None
    return _Part(min(begins), max(ends), boxes[1].body, boxes[1].end, exact)


def _inside(data: bytes, start: int, end: int) -> list[_Box]:
    """Всё содержимое блока. Пусто, если вложенные блоки не заполняют его целиком: значит, он испорчен."""
    boxes = [*_boxes(io.BytesIO(data), start, end)]
    return boxes if boxes and boxes[-1].end == end else []


def _track(table: bytes, traf: _Box, tracks: dict[int, _Track]) -> tuple[int, int, int] | None:
    """Когда в этой части начинается и кончается одна из дорожек и сколько байтов она занимает."""
    track, begin, duration, size = None, None, 0, 0
    for box in _inside(table, traf.body, traf.end):
        data = table[box.body : box.end]
        flags = int.from_bytes(data[1:4])
        if box.name == b"tfhd":
            track = tracks.get(int.from_bytes(data[4:8]))
            place = 8 + 8 * bool(flags & 0x1) + 4 * bool(flags & 0x2)
            if track and flags & 0x8:
                track = track._replace(duration=int.from_bytes(data[place : place + 4]))
                place += 4
            if track and flags & 0x10:
                track = track._replace(size=int.from_bytes(data[place : place + 4]))
        elif box.name == b"tfdt":
            begin = int.from_bytes(data[4:12] if data[:1] == b"\1" else data[4:8])
        elif box.name == b"trun":
            count = int.from_bytes(data[4:8])
            place = 8 + 4 * bool(flags & 0x1) + 4 * bool(flags & 0x4)
            # У каждого кадра до четырёх чисел подряд, длительность и размер — первые из них.
            has_duration, has_size = bool(flags & 0x100), bool(flags & 0x200)
            step = (flags >> 8 & 0xF).bit_count()
            if track is None or place + count * step * 4 > len(data):
                return None
            numbers = struct.unpack_from(f">{count * step}I", data, place)
            duration += sum(numbers[::step]) if has_duration else count * track.duration
            size += sum(numbers[has_duration::step]) if has_size else count * track.size
    if track is None or begin is None:
        return None
    return begin * 1000 // track.clock, (begin + duration) * 1000 // track.clock, size


def _index(file: BinaryIO, length: int, tracks: dict[int, _Track]) -> tuple[list[int], list[int]]:
    """Указатель: где и когда начинается каждая часть. В последних байтах файла записана его длина."""
    file.seek(max(0, length - 16))
    tail = file.read(16)
    start = length - int.from_bytes(tail[12:])
    if not tail.startswith(_INDEX_END) or start < 0:
        return [], []
    data = _load(file, _Box(b"mfra", start, start + 8, length))
    starts: dict[int, int] = {}
    for box in _boxes(io.BytesIO(data), 8, len(data)):
        if box.name != b"tfra" or box.end - box.body < 16:
            continue
        head = data[box.body : box.body + 16]
        # За временем и местом идут три номера, у каждого своя длина.
        rest = sum((head[11] >> bits & 3) + 1 for bits in (0, 2, 4))
        row = struct.Struct(f">{'QQ' if head[0] else 'II'}{rest}x")
        count = int.from_bytes(head[12:])
        rows = data[box.body + 16 : box.end]
        track = tracks.get(int.from_bytes(head[4:8]))
        if track is None or len(rows) != count * row.size:
            return [], []
        for time, place in row.iter_unpack(rows):
            starts.setdefault(place, time * 1000 // track.clock)
    places = sorted(starts)
    return places, [starts[place] for place in places]


def _is_complete(file: BinaryIO, places: list[int], first: int, length: int) -> bool:
    """Частей, которых нет в указателе, FFmpeg не увидит, поэтому пропусков в нём быть не должно."""
    if not places or places[0] != first or places[-1] >= length:
        return False
    neighbours = [*pairwise(places[:_COMPARED]), (places[-1], length)]
    return all(
        sum(box.name == b"moof" for box in islice(_boxes(file, start, stop), _ENOUGH)) <= 1
        for start, stop in neighbours
    )


def _from_end(file: BinaryIO, first: int, length: int) -> Iterator[int]:
    """Начала частей, от последней к первой."""
    end = length
    while end > max(first, length - _LONGEST_PART):
        start = max(first, end - _WINDOW)
        file.seek(start)
        # Начало части могло попасть на границу двух окон.
        data = file.read(end - start + len(_PART) - 1)
        position = data.rfind(_PART)
        while position >= 0:
            yield start + position - 4
            position = data.rfind(_PART, 0, position)
        end = start


def _is_finished(file: BinaryIO, stop: int, length: int) -> bool:
    """Кончается ли файл ровно там, где кончается его последний блок."""
    for box in islice(_boxes(file, stop, length), _ENOUGH):
        if box.name == b"moof":
            return False
        stop = box.end
    return stop == length
