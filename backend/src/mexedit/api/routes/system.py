from __future__ import annotations

import time

from fastapi import APIRouter

from mexedit import __version__
from mexedit.api.models import Context
from mexedit.core.schema import OutputModel
from mexedit.system.checks import Check
from mexedit.system.hardware import SystemInfo

router = APIRouter(prefix="/api", tags=["system"])

_started = time.monotonic()


class Health(OutputModel):
    version: str
    uptime_seconds: float


@router.get("/health")
def health() -> Health:
    return Health(version=__version__, uptime_seconds=round(time.monotonic() - _started, 1))


@router.get("/system")
def system_info(context: Context) -> SystemInfo:
    return context.hardware.info()


@router.get("/system/checks")
def system_checks(context: Context) -> list[Check]:
    return context.checks.run(context.settings.current.storage)


@router.post("/system/checks")
def rerun_system_checks(context: Context) -> list[Check]:
    return context.checks.run(context.settings.current.storage, refresh=True)
