"""Сущности раздела 17 ТЗ.

Все отметки времени внутри видео — целые миллисекунды: они точно сравниваются и сортируются,
а кадру при 60 FPS (16,7 мс) такой точности достаточно.
"""

from mexedit.db.models.accounts import TwitchAccount, UserSetting
from mexedit.db.models.clips import (
    AudioTrack,
    AudioTrackKind,
    Clip,
    ClipOrigin,
    ClipSegment,
    ClipStatus,
    EventType,
    ExportJob,
    ImageOverlay,
    TextOverlay,
    TextOverlayKind,
)
from mexedit.db.models.library import Asset, AssetKind, Template
from mexedit.db.models.projects import (
    AnalysisJob,
    DetectedEvent,
    JobKind,
    JobStatus,
    Project,
    SignalKind,
    SourceKind,
    SourceStatus,
    SourceVideo,
)

__all__ = [
    "AnalysisJob",
    "Asset",
    "AssetKind",
    "AudioTrack",
    "AudioTrackKind",
    "Clip",
    "ClipOrigin",
    "ClipSegment",
    "ClipStatus",
    "DetectedEvent",
    "EventType",
    "ExportJob",
    "ImageOverlay",
    "JobKind",
    "JobStatus",
    "Project",
    "SignalKind",
    "SourceKind",
    "SourceStatus",
    "SourceVideo",
    "Template",
    "TextOverlay",
    "TextOverlayKind",
    "TwitchAccount",
    "UserSetting",
]
