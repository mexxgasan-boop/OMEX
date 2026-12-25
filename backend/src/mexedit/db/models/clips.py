"""Клипы, их монтажная структура и экспорт."""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from mexedit.db.base import Base, JsonDict, JsonList, Timestamps, enum_type
from mexedit.db.models.projects import JobStatus


class ClipOrigin(enum.StrEnum):
    ANALYSIS = "analysis"
    LIVE = "live"
    MANUAL = "manual"


class ClipStatus(enum.StrEnum):
    DETECTED = "detected"
    RENDERING = "rendering"
    READY = "ready"
    FAILED = "failed"


class EventType(enum.StrEnum):
    """Тип события клипа, раздел 12 ТЗ."""

    LAUGHTER = "laughter"
    EMOTIONAL_REACTION = "emotional_reaction"
    PHRASE = "phrase"
    CHAT_REACTION = "chat_reaction"
    GAME_MOMENT = "game_moment"
    COMBINED = "combined"


class TextOverlayKind(enum.StrEnum):
    TEXT = "text"
    SUBTITLE = "subtitle"


class AudioTrackKind(enum.StrEnum):
    SOURCE = "source"
    MUSIC = "music"
    EFFECT = "effect"


class Clip(Timestamps, Base):
    __tablename__ = "clips"
    __table_args__ = (
        CheckConstraint("end_ms > start_ms", name="interval_order"),
        CheckConstraint("score BETWEEN 0 AND 100", name="score_range"),
        Index("ix_clips_project_score", "project_id", "score"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    # Без CASCADE намеренно: пока на записи держатся клипы, база не даст удалить её по отдельности.
    # Удаление проекта целиком при этом работает, потому что проверка идёт в конце операции.
    source_video_id: Mapped[int] = mapped_column(ForeignKey("source_videos.id"), index=True)
    template_id: Mapped[int | None] = mapped_column(ForeignKey("templates.id", ondelete="SET NULL"))
    origin: Mapped[ClipOrigin] = mapped_column(enum_type(ClipOrigin), default=ClipOrigin.ANALYSIS)
    status: Mapped[ClipStatus] = mapped_column(enum_type(ClipStatus), default=ClipStatus.DETECTED)
    event_type: Mapped[EventType] = mapped_column(enum_type(EventType))
    title: Mapped[str] = mapped_column(String(200))
    start_ms: Mapped[int]
    end_ms: Mapped[int]
    event_ms: Mapped[int]
    """Момент самого события в исходной записи."""
    score: Mapped[float]
    score_breakdown: Mapped[JsonDict] = mapped_column(default=dict)
    """Вклад каждого сигнала: пользователь видит, почему выбран именно этот момент."""
    layout: Mapped[JsonDict] = mapped_column(default=dict)
    thumbnail_path: Mapped[str | None]

    segments: Mapped[list[ClipSegment]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="ClipSegment.position"
    )
    texts: Mapped[list[TextOverlay]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    images: Mapped[list[ImageOverlay]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    audio_tracks: Mapped[list[AudioTrack]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    exports: Mapped[list[ExportJob]] = relationship(
        back_populates="clip", cascade="all, delete-orphan", passive_deletes=True
    )


class ClipSegment(Base):
    """Кусок исходной записи на видеодорожке. Порядок задаёт position, пустот между кусками нет."""

    __tablename__ = "clip_segments"
    __table_args__ = (
        CheckConstraint("source_end_ms > source_start_ms", name="interval_order"),
        CheckConstraint("speed > 0", name="speed_positive"),
        UniqueConstraint("clip_id", "position"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clip_id: Mapped[int] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"))
    source_video_id: Mapped[int] = mapped_column(ForeignKey("source_videos.id"), index=True)
    position: Mapped[int]
    source_start_ms: Mapped[int]
    source_end_ms: Mapped[int]
    speed: Mapped[float] = mapped_column(default=1.0)
    volume: Mapped[float] = mapped_column(default=1.0)
    muted: Mapped[bool] = mapped_column(default=False)
    transform: Mapped[JsonDict] = mapped_column(default=dict)
    effects: Mapped[JsonList] = mapped_column(default=list)


class _Overlay:
    """Общее для элементов поверх видео. Координаты — доли кадра, поэтому не зависят от разрешения."""

    start_ms: Mapped[int]
    end_ms: Mapped[int]
    layer: Mapped[int] = mapped_column(default=0)
    x: Mapped[float] = mapped_column(default=0.5)
    y: Mapped[float] = mapped_column(default=0.5)
    rotation: Mapped[float] = mapped_column(default=0.0)
    opacity: Mapped[float] = mapped_column(default=1.0)


class TextOverlay(_Overlay, Base):
    __tablename__ = "text_overlays"
    __table_args__ = (CheckConstraint("end_ms > start_ms", name="interval_order"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    clip_id: Mapped[int] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"), index=True)
    kind: Mapped[TextOverlayKind] = mapped_column(enum_type(TextOverlayKind))
    content: Mapped[str]
    style: Mapped[JsonDict] = mapped_column(default=dict)
    words: Mapped[JsonList] = mapped_column(default=list)
    """Время каждого слова субтитра для пословного выделения."""


class ImageOverlay(_Overlay, Base):
    __tablename__ = "image_overlays"
    __table_args__ = (CheckConstraint("end_ms > start_ms", name="interval_order"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    clip_id: Mapped[int] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"), index=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("asset_library.id"), index=True)
    width: Mapped[float]
    height: Mapped[float]


class AudioTrack(Base):
    __tablename__ = "audio_tracks"
    __table_args__ = (CheckConstraint("end_ms > start_ms", name="interval_order"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    clip_id: Mapped[int] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"), index=True)
    kind: Mapped[AudioTrackKind] = mapped_column(enum_type(AudioTrackKind))
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("asset_library.id"), index=True)
    source_stream: Mapped[int | None]
    """Номер аудиодорожки исходной записи: OBS умеет писать микрофон и игру раздельно."""
    start_ms: Mapped[int]
    end_ms: Mapped[int]
    offset_ms: Mapped[int] = mapped_column(default=0)
    volume: Mapped[float] = mapped_column(default=1.0)
    muted: Mapped[bool] = mapped_column(default=False)
    fade_in_ms: Mapped[int] = mapped_column(default=0)
    fade_out_ms: Mapped[int] = mapped_column(default=0)


class ExportJob(Timestamps, Base):
    __tablename__ = "export_jobs"
    __table_args__ = (CheckConstraint("progress BETWEEN 0 AND 1", name="progress_range"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    clip_id: Mapped[int] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"), index=True)
    status: Mapped[JobStatus] = mapped_column(enum_type(JobStatus), default=JobStatus.QUEUED, index=True)
    progress: Mapped[float] = mapped_column(default=0.0)
    params: Mapped[JsonDict] = mapped_column(default=dict)
    output_path: Mapped[str | None]
    file_size: Mapped[int | None]
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]

    clip: Mapped[Clip] = relationship(back_populates="exports")
