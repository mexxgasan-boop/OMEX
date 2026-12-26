"""Сведения о записи: контейнер, длительность, кадр, кодеки, звуковые дорожки (раздел 3.3 ТЗ)."""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from mexedit.core.errors import AppError
from mexedit.media.matroska import interrupted_at
from mexedit.media.source import input_options
from mexedit.system.ffmpeg import FfmpegTools, reason
from mexedit.system.process import run_tool

log = logging.getLogger("mexedit.video")

_TIMEOUT_S = 180
"""Обычно хватает долей секунды. Но у MP4, который OBS пишет частями, оглавление разбросано по всему
файлу, и жёсткий диск собирает его минуту и дольше."""
_MAX_FPS = 1000
UNKNOWN_CODEC = "unknown"


@dataclass(frozen=True, slots=True)
class VideoInfo:
    container: str
    duration_ms: int
    width: int
    height: int
    fps: Fraction
    """0, если частота кадров в файле не указана."""
    video_codec: str
    audio_codec: str | None
    audio_track_count: int
    interrupted: bool
    """Запись оборвана: конец не дописан, указателя для перемотки нет."""
    answer: dict[str, Any]
    """Полный ответ ffprobe."""


class _Stream(BaseModel):
    codec_type: str = ""
    codec_name: str = ""
    width: int = 0
    height: int = 0
    avg_frame_rate: str = "0/0"
    r_frame_rate: str = "0/0"
    duration: float | None = None
    disposition: dict[str, int] = Field(default_factory=dict)
    side_data_list: list[dict[str, Any]] = Field(default_factory=list)


class _Format(BaseModel):
    format_name: str
    duration: float | None = None


class _Answer(BaseModel):
    streams: list[_Stream] = Field(default_factory=list)
    format: _Format


def probe(tools: FfmpegTools, path: Path) -> VideoInfo:
    details = {"path": str(path)}
    args = ["-v", "error", *input_options(path), "-show_format", "-show_streams", "-of", "json"]
    try:
        done = run_tool(tools.ffprobe, args, timeout=_TIMEOUT_S)
    except subprocess.TimeoutExpired as exc:
        raise AppError("video_timeout", f"файл читается слишком долго: {path}", details=details) from exc
    if done.returncode != 0:
        raise _refusal(path, reason(done.stderr))
    text = done.stdout.decode("utf-8", "replace")
    try:
        answer = _Answer.model_validate_json(text)
    except ValidationError as exc:
        raise _refusal(path, f"непонятный ответ ffprobe: {exc}") from exc

    # Обложка внутри файла для FFmpeg — тоже видеопоток.
    pictures = [
        stream
        for stream in answer.streams
        if stream.codec_type == "video" and not stream.disposition.get("attached_pic")
    ]
    if not pictures:
        raise AppError("video_no_picture", f"в файле нет видео: {path}", details=details)
    picture = pictures[0]
    if not picture.codec_name or not picture.width or not picture.height:
        raise AppError("video_undecodable", f"кодек видео неизвестен: {path}", details=details)
    sounds = [stream for stream in answer.streams if stream.codec_type == "audio"]
    container = _container(answer.format.format_name, path.suffix.lower())
    # Длительность в заголовке оборванной записи может быть и неверной: её заранее пишут некоторые программы.
    cut = interrupted_at(path) if container in ("mkv", "webm") else None
    duration = cut if cut is not None else round((answer.format.duration or picture.duration or 0) * 1000)
    if duration <= 0:
        raise _refusal(path, "длительность неизвестна")
    turned = any(abs(int(data.get("rotation", 0))) % 180 == 90 for data in picture.side_data_list)
    width, height = (picture.height, picture.width) if turned else (picture.width, picture.height)
    return VideoInfo(
        container=container,
        duration_ms=duration,
        width=width,
        height=height,
        fps=_fps(picture),
        video_codec=picture.codec_name,
        audio_codec=sounds[0].codec_name or UNKNOWN_CODEC if sounds else None,
        audio_track_count=len(sounds),
        interrupted=cut is not None,
        answer=json.loads(text),
    )


def has_sound(audio_codec: str | None) -> bool:
    """Есть ли звук, который можно раскодировать. С незнакомым кодеком FFmpeg не начнёт работу вовсе."""
    return audio_codec not in (None, UNKNOWN_CODEC)


def _refusal(path: Path, why: str) -> AppError:
    log.info("Файл не прочитан: %s: %s", path, why)
    if "moov atom not found" in why:
        code = "video_unfinished"
    elif "not on whitelist" in why:
        code = "video_format_unsupported"
    else:
        code = "video_unreadable"
    return AppError(code, f"файл не читается: {path}", details={"path": str(path), "reason": why})


def _container(names: str, suffix: str) -> str:
    """Привычное имя: FFmpeg называет MP4 и MOV одним списком «mov,mp4,m4a,3gp,3g2,mj2»."""
    family = names.split(",")
    if suffix.removeprefix(".") in family:
        return suffix.removeprefix(".")
    usual = {"matroska": "mkv", "mov": "mp4", "mpegts": "ts", "mpeg": "mpg", "asf": "wmv"}
    return usual.get(family[0], family[0])


def _fps(stream: _Stream) -> Fraction:
    """Частота, на которую запись рассчитана.

    Средняя отличается от неё, если часть кадров пропущена. Но у записи с переменной частотой расчётная
    бывает и бессмысленной, например 90000: тогда верна средняя.
    """
    nominal, average = _rate(stream.r_frame_rate), _rate(stream.avg_frame_rate)
    if average == 0 or (nominal and abs(nominal - average) <= nominal / 20):
        return nominal
    return average.limit_denominator(1001)


def _rate(text: str) -> Fraction:
    try:
        rate = Fraction(text)
    except (ValueError, ZeroDivisionError):
        return Fraction(0)
    return rate if 0 < rate <= _MAX_FPS else Fraction(0)
