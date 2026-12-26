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

from mexedit.media.probe import VideoInfo
from mexedit.media.seek import Opening, open_at
from mexedit.system.ffmpeg import FfmpegTools, reason
from mexedit.system.process import run_tool, tool_process

log = logging.getLogger("mexedit.video")

MEDIA_TYPES = {
    "mp4": "video/mp4",
    "mov": "video/quicktime",
    "mkv": "video/x-matroska",
    "webm": "video/webm",
}
"""Контейнеры, которые умеет открывать окно приложения. Проверено опытом в Electron 45.

MP4, записанный частями, оно тоже открывает, но сначала обходит их все: первый кадр записи на 2,5 часа
появляется через 24 с. Лёгкая копия начинается сразу.
"""
_WINDOW_VIDEO = {"h264", "hevc", "av1", "vp9", "vp8"}
"""HEVC окно показывает только с помощью видеокарты. Не получилось — оно само перейдёт на лёгкую копию."""
_WINDOW_AUDIO = {"aac", "mp3", "opus", "vorbis", "flac", "pcm_s16le", "pcm_s24le", "pcm_f32le", None}
"""С другими кодеками звука окно молча играет видео без него."""

_COVER_WIDTH = 480
_COVER_TIMEOUT_S = 60
_CHUNK = 64 * 1024


def window_can_play(container: str, video_codec: str, audio_codec: str | None, *, interrupted: bool) -> bool:
    """Стоит ли отдавать окну сам файл. Оборванную запись окно перематывать не умеет: в ней нет указателя."""
    return (
        container in MEDIA_TYPES
        and video_codec in _WINDOW_VIDEO
        and audio_codec in _WINDOW_AUDIO
        and not interrupted
    )


def take_cover(tools: FfmpegTools, path: Path, info: VideoInfo) -> bytes | None:
    """Кадр для списка записей или None, если ни один кадр не удалось прочитать."""
    # Первые секунды стрима — обычно заставка, поэтому кадр берётся не с самого начала.
    for moment_ms in dict.fromkeys((info.duration_ms // 10, 0)):
        opening = open_at(path, info.container, moment_ms, interrupted=info.interrupted)
        args = ["-v", "error", "-skip_frame", "nokey", "-noaccurate_seek", *opening.options]
        # Из нескольких ключевых кадров фильтр выбирает самый показательный, а не чёрный экран.
        args += ["-map", "0:V:0", "-vf", f"thumbnail=4,scale={_COVER_WIDTH}:-2", "-frames:v", "1"]
        # Ключевой кадр часто стоит раньше запрошенного места. Без passthrough FFmpeg его отбросил бы.
        args += ["-fps_mode", "passthrough", "-q:v", "4", "-f", "mjpeg", "pipe:1"]
        try:
            done = run_tool(tools.ffmpeg, args, timeout=_COVER_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            log.info("Обложка не получена за %s с: %s", _COVER_TIMEOUT_S, path)
            continue
        if done.stdout:
            return done.stdout
        log.info("Кадр с %s мс не прочитан: %s: %s", moment_ms, path, reason(done.stderr))
    return None


class LightCopy(StreamingResponse):
    """Лёгкая копия записи с нужного места: перекодируется, пока её смотрят, и на диск не пишется.

    Вперёд FFmpeg убегает ненамного: окно перестаёт читать, канал заполняется, и он ждёт.
    """

    media_type = "video/x-matroska"

    def __init__(self, tools: FfmpegTools, opening: Opening, start_ms: int, *, sound: bool) -> None:
        super().__init__(iter(()), headers={"Accept-Ranges": "none", "Cache-Control": "no-store"})
        self._executable = tools.ffmpeg
        # Запись открыта раньше нужного места: лишнее отбрасывается уже после декодирования.
        skipped = f"{(start_ms - opening.start_ms) / 1000:.3f}"
        self._args = [*opening.options, "-ss", skipped, *(_LIGHT_SOUND if sound else ()), *_LIGHT_PICTURE]

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Ошибки здесь никто не читает, а заполненный ими канал остановил бы FFmpeg. О повреждениях
        # рассказывает проверка записи.
        with tool_process(self._executable, self._args, stderr=subprocess.DEVNULL) as process:
            self.body_iterator = _chunks(cast("BufferedReader", process.stdout))
            await super().__call__(scope, receive, send)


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
