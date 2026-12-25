"""Все настройки приложения (раздел 15 ТЗ) с допустимыми значениями.

Описание едино для backend и интерфейса: типы TypeScript генерируются из этих моделей.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError

from mexedit.core.schema import OutputModel

Percent = Annotated[int, Field(ge=0, le=100)]

LIVE_BUFFER_MARGIN_S = 10
"""Запас буфера сверх длины клипа: столько уходит на обнаружение события и начало сохранения."""


class _Section(OutputModel):
    model_config = ConfigDict(extra="forbid")


class InterfaceSettings(_Section):
    language: Literal["ru", "en"] = "ru"


class StorageSettings(_Section):
    projects_dir: Path
    originals_dir: Path
    clips_dir: Path
    exports_dir: Path
    images_dir: Path
    models_dir: Path


class VideoSettings(_Section):
    resolution: Literal["1080x1920", "720x1280"] = "1080x1920"
    fps: Literal[30, 60] = 60
    container: Literal["mp4"] = "mp4"
    codec: Literal["h264"] = "h264"
    quality: Literal["standard", "high", "max"] = "high"
    bitrate_mbps: Annotated[int, Field(ge=2, le=80)] | None = None
    """None — битрейт подбирается по качеству."""
    encoder: Literal["auto", "nvenc", "cpu"] = "auto"
    export_mode: Literal["fast", "balanced", "best"] = "balanced"


class SignalWeights(_Section):
    """Начальные веса из раздела 5.5 ТЗ. При расчёте нормируются, поэтому сумма может быть любой."""

    laughter: Percent = 25
    streamer_reaction: Percent = 20
    chat: Percent = 20
    speech: Percent = 15
    visual: Percent = 10
    other_audio: Percent = 10

    @model_validator(mode="after")
    def _something_counts(self) -> Self:
        if not any(self.model_dump().values()):
            raise PydanticCustomError("weights_all_zero", "хотя бы один вес должен быть больше нуля")
        return self


class AiSettings(_Section):
    speech_model: Literal["auto", "base", "small", "medium", "large-v3-turbo"] = "auto"
    speech_language: Literal["auto", "ru", "en"] = "auto"
    laughter_sensitivity: Percent = 50
    visual_sensitivity: Percent = 50
    min_clip_score: Percent = 60
    min_event_seconds: Annotated[float, Field(ge=0.2, le=10)] = 1.0
    merge_window_seconds: Annotated[float, Field(ge=0, le=60)] = 8.0
    weights: SignalWeights = Field(default_factory=SignalWeights)


class LiveSettings(_Section):
    autostart: bool = False
    automation: Literal["detect_only", "create", "create_and_style"] = "detect_only"
    buffer_seconds: Annotated[int, Field(ge=30, le=600)] = 120
    pre_event_seconds: Annotated[int, Field(ge=0, le=120)] = 15
    post_event_seconds: Annotated[int, Field(ge=5, le=180)] = 45
    chat_min_messages: Annotated[int, Field(ge=1, le=100)] = 2
    chat_min_users: Annotated[int, Field(ge=1, le=100)] = 2
    chat_window_seconds: Annotated[int, Field(ge=1, le=60)] = 5
    score_threshold: Percent = 60
    video_source: str | None = None
    audio_source: str | None = None

    @model_validator(mode="after")
    def _values_agree(self) -> Self:
        needed = self.pre_event_seconds + self.post_event_seconds + LIVE_BUFFER_MARGIN_S
        if self.buffer_seconds < needed:
            raise PydanticCustomError(
                "live_buffer_too_short",
                "буфер должен вмещать весь клип с запасом: не меньше {needed} с",
                {"needed": needed},
            )
        if self.chat_min_users > self.chat_min_messages:
            raise PydanticCustomError(
                "live_users_exceed_messages", "зрителей не может требоваться больше, чем сообщений"
            )
        return self


class PerformanceSettings(_Section):
    use_gpu: bool = True
    cpu_limit_percent: Annotated[int, Field(ge=10, le=100)] = 75
    max_parallel_jobs: Annotated[int, Field(ge=1, le=4)] = 1
    max_memory_gb: Annotated[int, Field(ge=2, le=128)] | None = None
    """None — предел выбирается по объёму памяти компьютера."""
    nvenc_preset: Literal["p1", "p2", "p3", "p4", "p5", "p6", "p7"] = "p5"
    low_resource_mode: bool = False


class Settings(_Section):
    interface: InterfaceSettings = Field(default_factory=InterfaceSettings)
    storage: StorageSettings
    video: VideoSettings = Field(default_factory=VideoSettings)
    ai: AiSettings = Field(default_factory=AiSettings)
    live: LiveSettings = Field(default_factory=LiveSettings)
    performance: PerformanceSettings = Field(default_factory=PerformanceSettings)


SectionName = Literal["interface", "storage", "video", "ai", "live", "performance"]


def default_settings(videos_dir: Path, data_dir: Path) -> Settings:
    home = videos_dir / "MEXEDIT"
    return Settings(
        storage=StorageSettings(
            projects_dir=home / "Projects",
            originals_dir=home / "Originals",
            clips_dir=home / "Clips",
            exports_dir=home / "Exports",
            images_dir=home / "Images",
            # Модели занимают гигабайты и не нужны пользователю среди видео.
            models_dir=data_dir / "models",
        )
    )
