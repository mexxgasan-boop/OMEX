"""Сводка для главного экрана. Все числа считаются по базе."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter
from sqlalchemy import func, select

from mexedit.api.models import Context
from mexedit.core.schema import OutputModel
from mexedit.db.models import (
    AnalysisJob,
    Clip,
    ClipStatus,
    ExportJob,
    JobKind,
    JobStatus,
    Project,
    SourceVideo,
)

router = APIRouter(prefix="/api", tags=["dashboard"])

_RECENT = 5
_ACTIVE = (JobStatus.QUEUED, JobStatus.RUNNING)


class RecentProject(OutputModel):
    id: int
    name: str
    updated_at: datetime
    clips: int


class RecentExport(OutputModel):
    id: int
    title: str
    path: str
    finished_at: datetime


class Dashboard(OutputModel):
    projects: int
    clips_found: int
    clips_ready: int
    exports_completed: int
    analyzed_ms: int
    """Суммарная длительность полностью проанализированных записей."""
    active_jobs: int
    recent_projects: list[RecentProject]
    recent_exports: list[RecentExport]


@router.get("/dashboard")
def dashboard(context: Context) -> Dashboard:
    with context.db.session() as session:

        def count(entity: type, *conditions: object) -> int:
            return session.scalar(select(func.count()).select_from(entity).where(*conditions)) or 0  # type: ignore[arg-type]

        analyzed = select(AnalysisJob.source_video_id).where(
            AnalysisJob.kind == JobKind.ANALYSIS, AnalysisJob.status == JobStatus.COMPLETED
        )
        clips = select(func.count(Clip.id)).where(Clip.project_id == Project.id).scalar_subquery()
        projects = session.execute(
            select(Project.id, Project.name, Project.updated_at, clips)
            .order_by(Project.updated_at.desc(), Project.id.desc())
            .limit(_RECENT)
        )
        exports = session.execute(
            select(ExportJob.id, Clip.title, ExportJob.output_path, ExportJob.finished_at)
            .join(Clip)
            .where(ExportJob.status == JobStatus.COMPLETED)
            .order_by(ExportJob.finished_at.desc())
            .limit(_RECENT)
        )
        return Dashboard(
            projects=count(Project),
            clips_found=count(Clip),
            clips_ready=count(Clip, Clip.status == ClipStatus.READY),
            exports_completed=count(ExportJob, ExportJob.status == JobStatus.COMPLETED),
            analyzed_ms=session.scalar(
                select(func.coalesce(func.sum(SourceVideo.duration_ms), 0)).where(
                    SourceVideo.id.in_(analyzed)
                )
            )
            or 0,
            active_jobs=count(AnalysisJob, AnalysisJob.status.in_(_ACTIVE))
            + count(ExportJob, ExportJob.status.in_(_ACTIVE)),
            recent_projects=[RecentProject(id=i, name=n, updated_at=u, clips=c) for i, n, u, c in projects],
            recent_exports=[
                RecentExport(id=i, title=t, path=p, finished_at=f) for i, t, p, f in exports if p and f
            ],
        )
