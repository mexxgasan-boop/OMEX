from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel

from mexedit.api.models import Context
from mexedit.core.schema import OutputModel
from mexedit.settings.folders import FolderState, inspect_folder, prepare_folder
from mexedit.settings.schema import SectionName, Settings

router = APIRouter(prefix="/api", tags=["settings"])

FolderKey = Literal["projects_dir", "originals_dir", "clips_dir", "exports_dir", "images_dir", "models_dir"]


class SettingsView(OutputModel):
    values: Settings
    defaults: Settings


class StorageState(OutputModel):
    projects_dir: FolderState
    originals_dir: FolderState
    clips_dir: FolderState
    exports_dir: FolderState
    images_dir: FolderState
    models_dir: FolderState


class ResetRequest(BaseModel):
    section: SectionName | None = None


@router.get("/settings")
def read_settings(context: Context) -> SettingsView:
    return SettingsView(values=context.settings.current, defaults=context.settings.defaults)


@router.patch("/settings")
def change_settings(patch: dict[SectionName, dict[str, Any]], context: Context) -> SettingsView:
    values = context.settings.update({str(section): changes for section, changes in patch.items()})
    return SettingsView(values=values, defaults=context.settings.defaults)


@router.post("/settings/reset")
def reset_settings(request: ResetRequest, context: Context) -> SettingsView:
    return SettingsView(values=context.settings.reset(request.section), defaults=context.settings.defaults)


@router.get("/storage")
def storage_state(context: Context) -> StorageState:
    return StorageState(**{name: inspect_folder(path) for name, path in context.settings.current.storage})


@router.post("/storage/{key}")
def create_folder(key: FolderKey, context: Context) -> FolderState:
    """Создаёт выбранную ранее папку, если она пропала."""
    return inspect_folder(prepare_folder(getattr(context.settings.current.storage, key)))
