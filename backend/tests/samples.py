"""Записи для проверок. Их делает сам FFmpeg: в публичном репозитории видео быть не должно."""

from __future__ import annotations

import hashlib
import re
import struct
import subprocess
from pathlib import Path

from mexedit.media import fmp4
from mexedit.system.ffmpeg import FfmpegTools

H264 = ("-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-g", "20")
AAC = ("-c:a", "aac")
IN_PARTS = ("-movflags", "frag_keyframe+empty_moov+delay_moov")
"""Так OBS пишет «Фрагментированный MP4»."""
AVI = ("-c:v", "mpeg4", "-g", "20", "-c:a", "libmp3lame")


class Samples:
    def __init__(self, tools: FfmpegTools, folder: Path) -> None:
        self.tools = tools
        self.folder = folder

    def run(self, *args: str | Path) -> None:
        command = [str(self.tools.ffmpeg), "-v", "error", "-nostdin", "-y", *map(str, args)]
        done = subprocess.run(command, capture_output=True, check=False)
        assert done.returncode == 0, done.stderr.decode(errors="replace")

    def video(
        self, name: str, *codecs: str, seconds: float = 4, tracks: int = 1, size: str = "320x180"
    ) -> Path:
        """Запись с тестовой картинкой, 10 кадров в секунду. Сделанная однажды используется повторно."""
        path = self._place(name, codecs, seconds, tracks, size)
        if not path.exists():
            inputs = ["-f", "lavfi", "-i", f"testsrc2=size={size}:rate=10:duration={seconds}"]
            maps = ["-map", "0"]
            for track in range(tracks):
                tone = f"sine=frequency={440 * (track + 1)}:duration={seconds}"
                inputs += ["-f", "lavfi", "-i", tone]
                maps += ["-map", str(track + 1)]
            self.run(*inputs, *maps, *(codecs or (*H264, *AAC)), path)
        return path

    def _place(self, name: str, *settings: object) -> Path:
        """Своя папка для каждого набора настроек: записи с одним именем в разных тестах бывают разными."""
        folder = self.folder / hashlib.sha256(repr(settings).encode()).hexdigest()[:8]
        folder.mkdir(exist_ok=True)
        return folder / name

    def long(self, name: str, hours: int = 3) -> Path:
        """Многочасовая запись. Одна и та же минута повторяется без перекодирования, поэтому это быстро."""
        path = self._place(name, hours)
        if not path.exists():
            minute = self.video("minute.mp4", *H264, *AAC, "-ar", "8000", seconds=60, size="160x90")
            self.run("-stream_loop", str(hours * 60 - 1), "-i", minute, "-c", "copy", path)
        return path

    def interrupted(self, name: str, source: Path) -> Path:
        """Так выглядит запись, если программа закрылась аварийно: нет ни длительности, ни указателя."""
        path = self.folder / name
        if path.suffix == ".avi":
            data = bytearray(source.read_bytes())
            # Число кадров вписывается в начало файла последним: в общий заголовок и в каждую дорожку.
            for header in re.finditer(b"avih|strh", data[:8000]):
                place = header.end() + (20 if header[0] == b"avih" else 36)
                data[place : place + 4] = bytes(4)
        else:
            # В канал нельзя вернуться и дописать начало файла.
            containers = {".mkv": ("matroska", "-live", "1"), ".flv": ("flv",), ".mp4": ("mp4", *IN_PARTS)}
            container = containers[path.suffix]
            command = [str(self.tools.ffmpeg), "-v", "error", "-nostdin", "-i", str(source), "-c", "copy"]
            data = subprocess.run(
                [*command, "-f", *container, "pipe:1"], capture_output=True, check=True
            ).stdout
        path.write_bytes(data[: len(data) * 3 // 4])
        return path

    def minute_in_parts(self, name: str, *broken: int) -> Path:
        """Тридцать частей по две секунды. У перечисленных испорчено оглавление."""
        path = self.folder / name
        # Кадры со ссылками вперёд, как в настоящих записях: они показываются позже, чем декодируются.
        codecs = (*H264, "-bf", "2", *AAC)
        self.run("-i", self.video("минута.mp4", *codecs, seconds=60), "-c", "copy", *IN_PARTS, path)
        found = fmp4.read(path)
        assert found is not None
        assert len(found.places) == 30
        data, places = bytearray(path.read_bytes()), found.places
        for number in broken:
            data[places[number] : places[number] + 600] = b"\x55" * 600
        path.write_bytes(data)
        return path

    def large_avi(self, name: str, source: Path) -> Path:
        """AVI с таким оглавлением, как у файлов больше гигабайта: своё в каждой части и общий их список."""
        path = self.folder / name
        data = bytearray(source.read_bytes())
        usual, start = data.rindex(b"idx1"), data.index(b"movi")
        index = [*struct.iter_unpack("<4sIII", data[usual + 8 :])]
        for track in (b"00dc", b"01wb"):
            rows, entries = [row for row in index if row[0] == track], b""
            for part in (rows[: len(rows) // 2], rows[len(rows) // 2 :]):
                table = struct.pack("<HBBI4sQI", 2, 0, 1, len(part), track, start, 0)
                for _name, flags, place, size in part:
                    table += struct.pack("<II", place + 8, size if flags & 0x10 else size | 0x80000000)
                entries += struct.pack("<QII", len(data), len(table) + 8, len(part))
                data += b"ix" + track[:2] + struct.pack("<I", len(table)) + table
            # Место под общий список FFmpeg оставляет у каждой дорожки.
            common = data.index(b"JUNK")
            data[common : common + 4] = b"indx"
            data[common + 12 : common + 16] = struct.pack("<I", 2)
            data[common + 32 : common + 32 + len(entries)] = entries
        data[usual : usual + 4] = b"JUNK"
        path.write_bytes(data)
        return path

    def damaged(self, name: str, source: Path, *places: float) -> Path:
        """Испорчена двадцатая часть файла в его середине или в указанных долях, как бывает при сбое диска."""
        path = self.folder / name
        data = bytearray(source.read_bytes())
        for place in places or (0.5,):
            start, length = int(len(data) * place), len(data) // 20
            data[start : start + length] = bytes(length)
        path.write_bytes(data)
        return path
