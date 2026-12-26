"""Проекты, исходные записи и результаты их анализа."""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from mexedit.db.base import Base, JsonDict, JsonList, Timestamps, enum_type


class SourceKind(enum.StrEnum):
    IMPORTED = "imported"
    LIVE = "live"


class SourceStatus(enum.StrEnum):
    AVAILABLE = "available"
    MISSING = "missing"


class JobStatus(enum.StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class JobKind(enum.StrEnum):
    CHECK = "check"
    """Проверка записи на повреждения: начинается сама после добавления."""
    ANALYSIS = "analysis"


class SignalKind(enum.StrEnum):
    """Источник сигнала интересности, раздел 5.5 ТЗ."""

    LAUGHTER = "laughter"
    LOUD_REACTION = "loud_reaction"
    SPEECH = "speech"
    FACE_REACTION = "face_reaction"
    CHAT = "chat"
    VISUAL = "visual"
    OTHER_AUDIO = "other_audio"


class Project(Timestamps, Base):
    __tablename__ = "projects"
    # По номеру проекта окно помнит место просмотра, а на диске лежит обложка. Номер удалённого проекта
    # не должен достаться следующему, а без этой настройки SQLite отдаёт его сразу же.
    __table_args__ = ({"sqlite_autoincrement": True},)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    settings: Mapped[JsonDict] = mapped_column(default=dict)
    """Отличия от общих настроек, действующие только в этом проекте."""
    last_opened_at: Mapped[datetime | None]

    sources: Mapped[list[SourceVideo]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )


class SourceVideo(Timestamps, Base):
    """Ссылка на запись пользователя. Удаление строки никогда не удаляет сам файл."""

    __tablename__ = "source_videos"
    __table_args__ = (CheckConstraint("duration_ms >= 0", name="duration_not_negative"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[SourceKind] = mapped_column(enum_type(SourceKind), default=SourceKind.IMPORTED)
    status: Mapped[SourceStatus] = mapped_column(enum_type(SourceStatus), default=SourceStatus.AVAILABLE)
    path: Mapped[str]
    file_size: Mapped[int]
    fingerprint: Mapped[str | None] = mapped_column(String(64), index=True)
    """Хеш размера, начала и конца файла: узнаёт запись после переноса в другую папку."""
    container: Mapped[str] = mapped_column(String(16))
    duration_ms: Mapped[int]
    width: Mapped[int]
    height: Mapped[int]
    fps_num: Mapped[int]
    fps_den: Mapped[int]
    video_codec: Mapped[str] = mapped_column(String(32))
    audio_codec: Mapped[str | None] = mapped_column(String(32))
    audio_track_count: Mapped[int] = mapped_column(default=0)
    interrupted: Mapped[bool] = mapped_column(default=False)
    """Программа записи закрылась аварийно: файл не дописан, быстрой перемотки в нём нет."""
    damage: Mapped[JsonList] = mapped_column(default=list)
    """Места, которые не удалось прочитать при проверке."""
    probe: Mapped[JsonDict] = mapped_column(default=dict)
    """Полный ответ ffprobe."""
    webcam_region: Mapped[JsonDict | None]
    """Область веб-камеры и способ её определения: автоматически или вручную."""

    project: Mapped[Project] = relationship(back_populates="sources")
    jobs: Mapped[list[AnalysisJob]] = relationship(
        back_populates="source", cascade="all, delete-orphan", passive_deletes=True
    )
    events: Mapped[list[DetectedEvent]] = relationship(
        back_populates="source", cascade="all, delete-orphan", passive_deletes=True
    )


class AnalysisJob(Timestamps, Base):
    __tablename__ = "analysis_jobs"
    __table_args__ = (CheckConstraint("progress BETWEEN 0 AND 1", name="progress_range"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source_video_id: Mapped[int] = mapped_column(
        ForeignKey("source_videos.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[JobKind] = mapped_column(enum_type(JobKind), default=JobKind.ANALYSIS)
    status: Mapped[JobStatus] = mapped_column(enum_type(JobStatus), default=JobStatus.QUEUED, index=True)
    stage: Mapped[str | None] = mapped_column(String(64))
    progress: Mapped[float] = mapped_column(default=0.0)
    params: Mapped[JsonDict] = mapped_column(default=dict)
    checkpoint: Mapped[JsonDict] = mapped_column(default=dict)
    """Уже обработанные интервалы по этапам: прерванный анализ продолжается с этого места."""
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]

    source: Mapped[SourceVideo] = relationship(back_populates="jobs")


class DetectedEvent(Base):
    __tablename__ = "detected_events"
    __table_args__ = (
        CheckConstraint("end_ms > start_ms", name="interval_order"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
        Index("ix_detected_events_timeline", "source_video_id", "start_ms"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_video_id: Mapped[int] = mapped_column(ForeignKey("source_videos.id", ondelete="CASCADE"))
    analysis_job_id: Mapped[int | None] = mapped_column(
        ForeignKey("analysis_jobs.id", ondelete="SET NULL"), index=True
    )
    signal: Mapped[SignalKind] = mapped_column(enum_type(SignalKind))
    label: Mapped[str | None] = mapped_column(String(64))
    """Уточнение внутри сигнала, например класс звука или вид реакции лица."""
    start_ms: Mapped[int]
    end_ms: Mapped[int]
    confidence: Mapped[float]
    data: Mapped[JsonDict] = mapped_column(default=dict)

    source: Mapped[SourceVideo] = relationship(back_populates="events")
