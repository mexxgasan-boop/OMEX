"""Записи для проверок. Их делает сам FFmpeg: в публичном репозитории видео быть не должно."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

from mexedit.system.ffmpeg import FfmpegTools

H264 = ("-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-g", "20")
AAC = ("-c:a", "aac")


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
        """Так выглядит MKV, если программа записи закрылась аварийно: нет ни длительности, ни указателя."""
        path = self.folder / name
        with path.open("wb") as file:
            command = [str(self.tools.ffmpeg), "-v", "error", "-nostdin", "-i", str(source), "-c", "copy"]
            command += ["-f", "matroska", "-live", "1", "pipe:1"]
            subprocess.run(command, stdout=file, check=True)
        data = path.read_bytes()
        path.write_bytes(data[: len(data) * 3 // 4])
        return path

    def damaged(self, name: str, source: Path) -> Path:
        """Середина файла испорчена, как бывает при сбое диска."""
        path = self.folder / name
        data = bytearray(source.read_bytes())
        middle, length = len(data) // 2, len(data) // 20
        data[middle : middle + length] = bytes(length)
        path.write_bytes(data)
        return path
