"""Поиск FFmpeg и проверка его возможностей."""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from mexedit.system.process import run_tool

log = logging.getLogger("mexedit.video")

_SUFFIX = ".exe" if sys.platform == "win32" else ""


@dataclass(frozen=True, slots=True)
class FfmpegTools:
    ffmpeg: Path
    ffprobe: Path

    def version(self) -> str | None:
        """Версия или None, если программа есть, но не запускается."""
        try:
            done = run_tool(self.ffmpeg, ["-hide_banner", "-version"], timeout=30)
        except (OSError, subprocess.TimeoutExpired) as exc:
            log.error("FFmpeg не запускается: %s", exc)
            return None
        match = re.match(r"ffmpeg version (\S+)", done.stdout.decode("utf-8", "replace"))
        if done.returncode != 0 or not match:
            log.error("FFmpeg не запускается (код %s): %s", done.returncode, reason(done.stderr))
            return None
        return match.group(1)

    def can_encode(self, encoder: str) -> bool:
        """Кодирует несколько кадров на самом деле.

        Наличия кодировщика в списке мало: h264_nvenc там есть всегда, а работает только
        с подходящей видеокартой и достаточно новым драйвером.
        """
        source = "color=black:size=256x256:rate=30"
        args = ["-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", source]
        args += ["-frames:v", "5", "-c:v", encoder, "-f", "null", "-"]
        try:
            done = run_tool(self.ffmpeg, args, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as exc:
            log.warning("Проверка кодировщика %s не выполнена: %s", encoder, exc)
            return False
        if done.returncode != 0:
            log.info("Кодировщик %s недоступен: %s", encoder, reason(done.stderr))
        return done.returncode == 0


def reason(stderr: bytes) -> str:
    """Причину FFmpeg называет первой, дальше идут её последствия."""
    return stderr.decode("utf-8", "replace").strip()[:500]


def find_ffmpeg(bundled: Path | None) -> FfmpegTools | None:
    """Сначала сборка из поставки приложения, затем PATH — он нужен только при разработке."""
    if bundled is not None:
        tools = FfmpegTools(bundled / f"ffmpeg{_SUFFIX}", bundled / f"ffprobe{_SUFFIX}")
        if tools.ffmpeg.is_file() and tools.ffprobe.is_file():
            return tools
        log.error("В поставке нет FFmpeg: %s", bundled)
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    return FfmpegTools(Path(ffmpeg), Path(ffprobe)) if ffmpeg and ffprobe else None
