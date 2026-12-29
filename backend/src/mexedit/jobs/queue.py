"""Очередь фоновых задач (раздел 4 ТЗ).

Очередь лежит в базе, поэтому переживает и закрытие приложения, и сбой: при запуске прерванные задачи
продолжаются с сохранённого места. Тяжёлую работу выполняют отдельные программы, поток здесь только
следит за ними.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

from sqlalchemy import select, update

from mexedit.core.errors import AppError
from mexedit.core.events import EventBus
from mexedit.core.schema import OutputModel
from mexedit.db.base import utcnow
from mexedit.db.database import Database
from mexedit.db.models import AnalysisJob, JobKind, JobStatus
from mexedit.jobs.task import JobStoppedError, Task
from mexedit.settings.service import SettingsService

log = logging.getLogger("mexedit.jobs")

_PUBLISH_EVERY_S = 0.5
_SAVE_EVERY_S = 5.0
_STOP_WAIT_S = 5.0

Runner = Callable[[Task], None]


class JobView(OutputModel):
    id: int
    project_id: int
    kind: JobKind
    status: JobStatus
    progress: float
    eta_seconds: int | None = None
    error_code: str | None = None
    finished_at: datetime | None = None

    @classmethod
    def of(cls, job: AnalysisJob) -> JobView:
        return cls(
            id=job.id,
            project_id=job.source.project_id,
            kind=job.kind,
            status=job.status,
            progress=job.progress,
            error_code=job.error_code,
            finished_at=job.finished_at,
        )


class _Worker:
    """Поток, который выполняет задачу, и время последних отчётов о ней."""

    def __init__(self, task: Task, thread: threading.Thread) -> None:
        self.task = task
        self.thread = thread
        self.published = 0.0
        self.saved = time.monotonic()


class JobQueue:
    def __init__(
        self, db: Database, events: EventBus, settings: SettingsService, runners: Mapping[JobKind, Runner]
    ) -> None:
        self._db = db
        self._events = events
        self._settings = settings
        self._runners = runners
        self._lock = threading.RLock()
        self._waiting: deque[int] = deque()
        self._running: dict[int, _Worker] = {}
        self._open = False
        settings.on_change(self._fill)

    def start(self) -> None:
        with self._db.session() as session:
            unfinished = AnalysisJob.status.in_((JobStatus.QUEUED, JobStatus.RUNNING))
            jobs = list(session.scalars(select(AnalysisJob.id).where(unfinished).order_by(AnalysisJob.id)))
        if jobs:
            log.info("Продолжаются прерванные задачи: %s", jobs)
        with self._lock:
            self._open = True
            self._waiting.extend(jobs)
            self._fill()

    def stop(self) -> None:
        """Закрытие приложения. Незаконченное продолжится при следующем запуске."""
        with self._lock:
            self._open = False
            self._waiting.clear()
            workers = list(self._running.values())
        for worker in workers:
            worker.task.stop()
        for worker in workers:
            worker.thread.join(_STOP_WAIT_S)

    def submit(self, job_id: int) -> None:
        with self._lock:
            self._waiting.append(job_id)
            self._fill()

    def cancel(self, job_id: int) -> JobView:
        with self._lock:
            worker = self._running.get(job_id)
            if worker:
                worker.task.cancelled = True
            elif job_id in self._waiting:
                self._waiting.remove(job_id)
                self._change(job_id, status=JobStatus.CANCELLED, finished_at=utcnow())
        if worker:
            worker.task.stop()
            worker.thread.join(_STOP_WAIT_S)
        return self._view(job_id)

    def resume(self, job_id: int) -> JobView:
        """Продолжает прерванную задачу с сохранённого места, а законченную выполняет заново."""
        if self._view(job_id).status is JobStatus.COMPLETED:
            return self.restart(job_id)
        with self._lock:
            if job_id not in self._waiting and job_id not in self._running:
                self._enqueue(job_id)
        return self._view(job_id)

    def restart(self, job_id: int) -> JobView:
        self.cancel(job_id)
        with self._lock:
            self._enqueue(job_id, progress=0.0, checkpoint={})
        return self._view(job_id)

    def _enqueue(self, job_id: int, **values: Any) -> None:
        fresh = {"error_code": None, "error_message": None, "finished_at": None}
        self._change(job_id, status=JobStatus.QUEUED, **fresh, **values)
        self.submit(job_id)

    def _fill(self) -> None:
        with self._lock:
            limits = self._settings.current.performance
            while self._open and self._waiting and len(self._running) < limits.max_parallel_jobs:
                task = Task(self._waiting.popleft(), limits, self._on_progress)
                name = f"job-{task.job_id}"
                worker = _Worker(
                    task, threading.Thread(target=self._run, args=(task,), name=name, daemon=True)
                )
                self._running[task.job_id] = worker
                worker.thread.start()

    def _run(self, task: Task) -> None:
        status, error = JobStatus.COMPLETED, None
        try:
            if self._begin(task):
                self._runners[task.kind](task)
        except JobStoppedError:
            status = JobStatus.CANCELLED if task.cancelled else JobStatus.QUEUED
        except AppError as exc:
            log.info("Задача %s не выполнена: %s (%s)", task.job_id, exc.message, exc.code)
            status, error = JobStatus.FAILED, exc
        except Exception:
            log.exception("Сбой задачи %s", task.job_id)
            status, error = JobStatus.FAILED, AppError("internal_error", "внутренняя ошибка")
        # Итог и место в очереди меняются вместе. Иначе задача уже отменена, а продолжить её ещё нельзя.
        with self._lock:
            try:
                self._change(
                    task.job_id,
                    status=status,
                    progress=1.0 if status is JobStatus.COMPLETED else task.progress,
                    checkpoint=task.checkpoint,
                    finished_at=None if status is JobStatus.QUEUED else utcnow(),
                    error_code=error.code if error else None,
                    error_message=error.message if error else None,
                )
            finally:
                del self._running[task.job_id]
                self._fill()

    def _begin(self, task: Task) -> bool:
        with self._db.session() as session:
            job = session.get(AnalysisJob, task.job_id)
            if job is None:
                return False
            job.status, job.started_at = JobStatus.RUNNING, utcnow()
            task.kind, task.source_id, task.project_id = job.kind, job.source_video_id, job.source.project_id
            task.begin(job.progress, dict(job.checkpoint))
            view = JobView.of(job)
        self._events.publish("job.updated", view)
        return True

    def _on_progress(self, task: Task) -> None:
        worker, now = self._running[task.job_id], time.monotonic()
        if now - worker.saved >= _SAVE_EVERY_S:
            worker.saved = now
            with self._db.session() as session:
                saved = {"progress": task.progress, "checkpoint": task.checkpoint}
                session.execute(update(AnalysisJob).where(AnalysisJob.id == task.job_id).values(saved))
        if now - worker.published >= _PUBLISH_EVERY_S:
            worker.published = now
            view = JobView(
                id=task.job_id,
                project_id=task.project_id,
                kind=task.kind,
                status=JobStatus.RUNNING,
                progress=task.progress,
                eta_seconds=task.eta_seconds(),
            )
            self._events.publish("job.updated", view)

    def _change(self, job_id: int, **values: Any) -> None:
        """Проект вместе с задачей уже могли удалить: тогда менять нечего."""
        with self._db.session() as session:
            job = session.get(AnalysisJob, job_id)
            if job is None:
                return
            for name, value in values.items():
                setattr(job, name, value)
            session.flush()
            view = JobView.of(job)
        self._events.publish("job.updated", view)

    def _view(self, job_id: int) -> JobView:
        with self._db.session() as session:
            job = session.get(AnalysisJob, job_id)
            if job is None:
                raise AppError("job_not_found", f"нет задачи {job_id}", status=404)
            return JobView.of(job)
