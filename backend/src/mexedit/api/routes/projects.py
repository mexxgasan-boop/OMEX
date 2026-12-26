"""Проекты и просмотр их записей.

Файл отдаётся только по номеру проекта, поэтому прочитать через API произвольный путь нельзя.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, StringConstraints

from mexedit.api.models import Context
from mexedit.core.errors import AppError
from mexedit.media.preview import MEDIA_TYPES, LightCopy
from mexedit.media.probe import has_sound
from mexedit.media.seek import open_at
from mexedit.projects.schema import AddedProject, ProjectView, RelocatedProject
from mexedit.projects.service import NAME_LENGTH

router = APIRouter(prefix="/api/projects", tags=["projects"])

_NOT_STORED = {"Cache-Control": "no-store"}
"""Иначе браузер складывал бы куски записей в свой кэш, и они остались бы на диске после удаления проекта."""


class FileRequest(BaseModel):
    path: str


class RenameRequest(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=NAME_LENGTH)]


@router.get("")
def list_projects(context: Context) -> list[ProjectView]:
    return context.projects.all()


@router.post("")
def add_project(request: FileRequest, context: Context) -> AddedProject:
    return context.projects.add(request.path)


@router.get("/{project_id}")
def read_project(project_id: int, context: Context) -> ProjectView:
    return context.projects.get(project_id)


@router.post("/{project_id}/open")
def open_project(project_id: int, context: Context) -> ProjectView:
    return context.projects.open(project_id)


@router.patch("/{project_id}")
def rename_project(project_id: int, request: RenameRequest, context: Context) -> ProjectView:
    return context.projects.rename(project_id, request.name)


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: int, context: Context) -> None:
    context.projects.delete(project_id)


@router.post("/{project_id}/relocate")
def relocate_recording(project_id: int, request: FileRequest, context: Context) -> RelocatedProject:
    return context.projects.relocate(project_id, request.path)


@router.get("/{project_id}/cover", response_class=FileResponse)
def cover(project_id: int, context: Context) -> FileResponse:
    path = context.projects.cover(project_id)
    return FileResponse(path, media_type="image/jpeg", headers=_NOT_STORED)


@router.get("/{project_id}/video", response_class=FileResponse)
def video(project_id: int, context: Context) -> FileResponse:
    """Сам файл записи, с любого места."""
    recording = context.projects.recording(project_id)
    if recording.container not in MEDIA_TYPES:
        raise AppError("video_not_playable", f"окно не открывает формат {recording.container}")
    media_type = MEDIA_TYPES[recording.container]
    return FileResponse(recording.path, media_type=media_type, headers=_NOT_STORED)


@router.get("/{project_id}/preview", response_class=StreamingResponse)
def preview(project_id: int, context: Context, start: Annotated[float, Query(ge=0)] = 0) -> LightCopy:
    """Лёгкая копия с указанной секунды для записей, которые окно само не открывает."""
    if context.ffmpeg is None:
        raise AppError("ffmpeg_missing", "в поставке нет FFmpeg", status=503)
    recording = context.projects.recording(project_id)
    sound = bool(recording.audio_tracks) and has_sound(recording.audio_tracks[0].codec)
    start_ms = round(start * 1000)
    opening = open_at(Path(recording.path), recording.container, start_ms, interrupted=recording.interrupted)
    return LightCopy(context.ffmpeg, opening, start_ms, sound=sound)
