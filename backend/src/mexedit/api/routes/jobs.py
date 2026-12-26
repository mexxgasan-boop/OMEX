"""Управление фоновыми задачами. Об их ходе интерфейс узнаёт из потока событий."""

from __future__ import annotations

from fastapi import APIRouter

from mexedit.api.models import Context
from mexedit.jobs.queue import JobView

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.post("/{job_id}/cancel")
def cancel_job(job_id: int, context: Context) -> JobView:
    return context.jobs.cancel(job_id)


@router.post("/{job_id}/resume")
def resume_job(job_id: int, context: Context) -> JobView:
    return context.jobs.resume(job_id)
