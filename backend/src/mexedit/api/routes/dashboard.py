"""Числа и последние экспорты для главного экрана. Всё считается по базе.

Последние проекты и активные задачи окно берёт из списка проектов: он обновляется событиями.
"""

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
    SourceVideo,
)

router = APIRouter(prefix="/api", tags=["dashboard"])

_RECENT = 5


class RecentExport(OutputModel):
    id: int
    title: str
    path: str
    finished_at: datetime


class Dashboard(OutputModel):
    clips_found: int
    clips_ready: int
    exports_completed: int
    analyzed_ms: int
    """Суммарная длительность полностью проанализированных записей."""
    recent_exports: list[RecentExport]


@router.get("/dashboard")
def dashboard(context: Context) -> Dashboard:
    with context.db.session() as session:

        def count(entity: type, *conditions: object) -> int:
            return session.scalar(select(func.count()).select_from(entity).where(*conditions)) or 0  # type: ignore[arg-type]

        analyzed = select(AnalysisJob.source_video_id).where(
            AnalysisJob.kind == JobKind.ANALYSIS, AnalysisJob.status == JobStatus.COMPLETED
        )
        exports = session.execute(
            select(ExportJob.id, Clip.title, ExportJob.output_path, ExportJob.finished_at)
            .join(Clip)
            .where(ExportJob.status == JobStatus.COMPLETED)
            .order_by(ExportJob.finished_at.desc())
            .limit(_RECENT)
        )
        return Dashboard(
            clips_found=count(Clip),
            clips_ready=count(Clip, Clip.status == ClipStatus.READY),
            exports_completed=count(ExportJob, ExportJob.status == JobStatus.COMPLETED),
            analyzed_ms=session.scalar(
                select(func.coalesce(func.sum(SourceVideo.duration_ms), 0)).where(
                    SourceVideo.id.in_(analyzed)
                )
            )
            or 0,
            recent_exports=[
                RecentExport(id=i, title=t, path=p, finished_at=f) for i, t, p, f in exports if p and f
            ],
        )
