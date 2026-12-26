"""Просмотр записи: обложка, сам файл или его лёгкая копия «на лету»."""

from __future__ import annotations

import logging
import subprocess
from collections.abc import AsyncIterator
from io import BufferedReader
from pathlib import Path
from typing import cast

from anyio import to_thread
from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from mexedit.media.source import input_options
from mexedit.system.ffmpeg import FfmpegTools, reason
from mexedit.system.process import run_tool, tool_process

log = logging.getLogger("mexedit.video")

MEDIA_TYPES = {
    "mp4": "video/mp4",
    "mov": "video/quicktime",
    "mkv": "video/x-matroska",
    "webm": "video/webm",
}
"""Контейнеры, которые умеет открывать окно приложения. Проверено опытом в Electron 45."""
_WINDOW_VIDEO = {"h264", "hevc", "av1", "vp9", "vp8"}
"""HEVC окно показывает только с помощью видеокарты. Не получилось — оно само перейдёт на лёгкую копию."""
_WINDOW_AUDIO = {"aac", "mp3", "opus", "vorbis", "flac", "pcm_s16le", "pcm_s24le", "pcm_f32le", None}
"""С другими кодеками звука окно молча играет видео без него."""

_COVER_WIDTH = 480
_COVER_TIMEOUT_S = 60
_CHUNK = 64 * 1024
_PREROLL_S = 10


def window_can_play(container: str, video_codec: str, audio_codec: str | None, *, interrupted: bool) -> bool:
    """Стоит ли отдавать окну сам файл.

    Оборванная запись не подходит: без указателя для каждой перемотки её пришлось бы читать с начала.
    """
    return (
        container in MEDIA_TYPES
        and video_codec in _WINDOW_VIDEO
        and audio_codec in _WINDOW_AUDIO
        and not interrupted
    )


def take_cover(tools: FfmpegTools, path: Path, duration_ms: int, *, seekable: bool) -> bytes | None:
    """Кадр для списка записей или None, если ни один кадр не удалось прочитать."""
    tenth = duration_ms / 10_000
    # Без указателя перемотка — это чтение с начала, поэтому далеко не уходим.
    for start in dict.fromkeys((tenth if seekable else min(tenth, 60), 0)):
        # Из нескольких ключевых кадров фильтр выбирает самый показательный, а не чёрный экран.
        args = ["-v", "error", "-skip_frame", "nokey", "-noaccurate_seek", "-ss", f"{start:.3f}"]
        args += [*input_options(path), "-map", "0:V:0", "-frames:v", "1"]
        args += ["-vf", f"thumbnail=4,scale={_COVER_WIDTH}:-2", "-q:v", "4", "-f", "mjpeg", "pipe:1"]
        try:
            done = run_tool(tools.ffmpeg, args, timeout=_COVER_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            log.info("Обложка не получена за %s с: %s", _COVER_TIMEOUT_S, path)
            continue
        if done.stdout:
            return done.stdout
        log.info("Кадр с %.0f с не прочитан: %s: %s", start, path, reason(done.stderr))
    return None


class LightCopy(StreamingResponse):
    """Лёгкая копия записи с нужного места: перекодируется, пока её смотрят, и на диск не пишется.

    Вперёд FFmpeg убегает ненамного: окно перестаёт читать, канал заполняется, и он ждёт.
    """

    media_type = "video/x-matroska"

    def __init__(
        self, tools: FfmpegTools, path: Path, container: str, start_s: float, *, sound: bool
    ) -> None:
        super().__init__(iter(()), headers={"Accept-Ranges": "none", "Cache-Control": "no-store"})
        self._executable = tools.ffmpeg
        self._args = [*_open_at(path, container, start_s), *(_LIGHT_SOUND if sound else ()), *_LIGHT_PICTURE]

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Ошибки здесь никто не читает, а заполненный ими канал остановил бы FFmpeg. О повреждениях
        # рассказывает проверка записи.
        with tool_process(self._executable, self._args, stderr=subprocess.DEVNULL) as process:
            self.body_iterator = _chunks(cast("BufferedReader", process.stdout))
            await super().__call__(scope, receive, send)


def _open_at(path: Path, container: str, start_s: float) -> list[str]:
    # В этих контейнерах нет указателя ключевых кадров: FFmpeg попадает между ними и ждёт следующего.
    # Поэтому начинаем раньше, а лишнее отбрасываем уже после декодирования.
    preroll = min(start_s, _PREROLL_S) if container in ("ts", "mpg") else 0
    return ["-ss", f"{start_s - preroll:.3f}", *input_options(path), "-ss", f"{preroll:.3f}"]


_LIGHT_SOUND = ("-map", "0:a:0", "-c:a", "aac", "-b:a", "160k", "-ac", "2")
_LIGHT_PICTURE = (
    *("-map", "0:V:0", "-vf", "scale=-2:'min(720,ih)'", "-pix_fmt", "yuv420p"),
    *("-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-crf", "23", "-g", "60"),
    # Обычный MKV дописывается в конце. Здесь конца не будет, а длительность окно знает от backend.
    *("-f", "matroska", "-live", "1", "pipe:1"),
)


async def _chunks(output: BufferedReader) -> AsyncIterator[bytes]:
    # Когда зритель ушёл, чтение бросаем, не дожидаясь данных: сразу после этого завершится и FFmpeg.
    while chunk := await to_thread.run_sync(output.read1, _CHUNK, abandon_on_cancel=True):
        yield chunk
