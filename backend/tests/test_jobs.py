"""Очередь задач: порядок, предел, отмена, продолжение после закрытия и сбоя."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

import pytest

from mexedit.core.context import AppContext
from mexedit.core.errors import AppError
from mexedit.db.models import AnalysisJob, JobKind, JobStatus, Project, SourceVideo
from mexedit.jobs.queue import JobQueue, JobView
from mexedit.jobs.task import Task
from mexedit.settings.schema import PerformanceSettings

LIMIT_S = 20


def eventually(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + LIMIT_S
    while not condition():
        assert time.monotonic() < deadline, "не дождались"
        time.sleep(0.005)


class Work:
    """Исполнитель, которым управляет тест: сто шагов, каждый ждёт разрешения."""

    def __init__(self) -> None:
        self.allowed = threading.Event()
        self.started: list[int] = []
        self.steps: dict[int, list[int]] = {}

    def __call__(self, task: Task) -> None:
        self.started.append(task.job_id)
        steps = self.steps.setdefault(task.job_id, [])
        for step in range(int(task.checkpoint.get("step", 0)), 100):
            while not self.allowed.wait(0.005):
                task.raise_if_stopped()
            steps.append(step)
            task.advance((step + 1) / 100, {"step": step + 1})


@pytest.fixture
def work() -> Work:
    return Work()


@pytest.fixture
def make_queue(context: AppContext, work: Work):
    opened: list[JobQueue] = []

    def make(runner: Callable[[Task], None] = work) -> JobQueue:
        queue = JobQueue(context.db, context.events, context.settings, {JobKind.CHECK: runner})
        opened.append(queue)
        queue.start()
        return queue

    yield make
    for queue in opened:
        queue.stop()


def add_job(context: AppContext) -> int:
    with context.db.session() as session:
        job = AnalysisJob(kind=JobKind.CHECK)
        source = SourceVideo(
            path="/видео.mp4", file_size=1, container="mp4", duration_ms=1000, width=1920, height=1080,
            fps_num=60, fps_den=1, video_codec="h264", jobs=[job],
        )  # fmt: skip
        session.add(Project(name="Стрим", sources=[source]))
        session.flush()
        return job.id


def job(context: AppContext, job_id: int) -> JobView:
    with context.db.session() as session:
        return JobView.of(session.get_one(AnalysisJob, job_id))


def status(context: AppContext, job_id: int) -> JobStatus:
    return job(context, job_id).status


def allow_parallel(context: AppContext, count: int) -> None:
    context.settings.update({"performance": {"max_parallel_jobs": count}})


def test_jobs_run_one_after_another(context: AppContext, make_queue, work: Work):
    queue = make_queue()
    jobs = [add_job(context) for _ in range(3)]
    for job_id in jobs:
        queue.submit(job_id)
    eventually(lambda: work.started == jobs[:1])
    assert [status(context, j) for j in jobs[1:]] == [JobStatus.QUEUED] * 2
    work.allowed.set()
    eventually(lambda: all(status(context, j) is JobStatus.COMPLETED for j in jobs))
    assert work.started == jobs
    assert job(context, jobs[0]).progress == 1
    assert job(context, jobs[0]).finished_at is not None


def test_raising_the_limit_starts_waiting_jobs_at_once(context: AppContext, make_queue, work: Work):
    queue = make_queue()
    jobs = [add_job(context) for _ in range(4)]
    for job_id in jobs:
        queue.submit(job_id)
    allow_parallel(context, 3)
    eventually(lambda: sorted(work.started) == jobs[:3])
    time.sleep(0.05)
    assert status(context, jobs[3]) is JobStatus.QUEUED


def test_cancelled_job_frees_the_queue_and_continues_later(context: AppContext, make_queue, work: Work):
    queue = make_queue()
    first, second, third = (add_job(context) for _ in range(3))
    for job_id in (first, second, third):
        queue.submit(job_id)
    eventually(lambda: work.started == [first])
    assert queue.cancel(second).status is JobStatus.CANCELLED, "ещё не начатую"
    assert queue.cancel(first).status is JobStatus.CANCELLED, "уже идущую"
    eventually(lambda: work.started == [first, third])
    assert queue.cancel(first).status is JobStatus.CANCELLED, "повторная отмена ничего не меняет"

    assert queue.resume(second).status is JobStatus.QUEUED
    work.allowed.set()
    eventually(lambda: status(context, second) is JobStatus.COMPLETED)
    assert work.steps[second] == list(range(100))
    assert first not in work.started[1:]


def test_nothing_is_done_twice(context: AppContext, make_queue, work: Work):
    """Отменённая задача продолжается с того места, где остановилась."""
    queue = make_queue()
    job_id = add_job(context)

    def stop_in_the_middle(task: Task) -> None:
        for step in range(int(task.checkpoint.get("step", 0)), 100):
            work.steps.setdefault(job_id, []).append(step)
            task.advance((step + 1) / 100, {"step": step + 1})
            if step == 40:
                threading.Thread(target=queue.cancel, args=(job_id,)).start()
                eventually(lambda: task.cancelled)

    queue._runners = {JobKind.CHECK: stop_in_the_middle}
    queue.submit(job_id)
    eventually(lambda: status(context, job_id) is JobStatus.CANCELLED)
    assert 0.4 < job(context, job_id).progress < 0.5
    queue.resume(job_id)
    eventually(lambda: status(context, job_id) is JobStatus.COMPLETED)
    assert work.steps[job_id] == list(range(100))


def test_cancelled_job_can_be_continued_at_once(context: AppContext, make_queue, work: Work):
    """Задача уже отменена, но её поток ещё не закончился."""
    queue = make_queue()
    change, job_id = queue._change, add_job(context)

    def change_slowly(job_id: int, **values: object) -> None:
        change(job_id, **values)
        time.sleep(0.2 * (values["status"] is JobStatus.CANCELLED))

    queue._change = change_slowly
    queue.submit(job_id)
    eventually(lambda: work.started == [job_id])
    threading.Thread(target=queue.cancel, args=(job_id,)).start()
    eventually(lambda: status(context, job_id) is JobStatus.CANCELLED)
    queue.resume(job_id)
    work.allowed.set()
    eventually(lambda: status(context, job_id) is JobStatus.COMPLETED)


def test_finished_job_can_be_repeated_from_the_start(context: AppContext, make_queue, work: Work):
    work.allowed.set()
    queue = make_queue()
    job_id = add_job(context)
    queue.submit(job_id)
    eventually(lambda: status(context, job_id) is JobStatus.COMPLETED)
    queue.resume(job_id)
    eventually(lambda: len(work.started) == 2 and status(context, job_id) is JobStatus.COMPLETED)
    assert work.steps[job_id] == [*range(100), *range(100)]


def test_closing_the_application_is_not_a_cancellation(context: AppContext, make_queue, work: Work):
    first = make_queue()
    running, waiting = add_job(context), add_job(context)
    first.submit(running)
    first.submit(waiting)
    eventually(lambda: work.started == [running])
    first.stop()
    assert [status(context, j) for j in (running, waiting)] == [JobStatus.QUEUED] * 2
    assert job(context, running).finished_at is None

    work.allowed.set()
    make_queue()
    eventually(lambda: all(status(context, j) is JobStatus.COMPLETED for j in (running, waiting)))
    assert work.started == [running, running, waiting]


def test_job_survives_a_crash(context: AppContext, make_queue, work: Work):
    """Питание отключили: в базе осталась «выполняющаяся» задача с последним сохранённым местом."""
    job_id = add_job(context)
    with context.db.session() as session:
        record = session.get_one(AnalysisJob, job_id)
        record.status, record.progress, record.checkpoint = JobStatus.RUNNING, 0.7, {"step": 70}
    work.allowed.set()
    make_queue()
    eventually(lambda: status(context, job_id) is JobStatus.COMPLETED)
    assert work.steps[job_id] == list(range(70, 100))


def test_failure_is_explained_and_does_not_stop_others(context: AppContext, make_queue, caplog):
    def fail(task: Task) -> None:
        task.advance(0.3, {"step": 30})
        if task.job_id == expected:
            raise AppError("source_missing", "записи нет на месте")
        raise RuntimeError("деталь только для журнала")

    expected, crashed = add_job(context), add_job(context)
    queue = make_queue(fail)
    eventually(lambda: status(context, crashed) is JobStatus.FAILED)
    assert job(context, expected).error_code == "source_missing"
    assert job(context, crashed).error_code == "internal_error"
    assert "деталь только для журнала" in caplog.text
    assert job(context, crashed).progress == 0.3

    queue._runners = {JobKind.CHECK: lambda task: None}
    assert queue.resume(expected).error_code is None
    eventually(lambda: status(context, expected) is JobStatus.COMPLETED)


def test_deleted_job_disappears_quietly(context: AppContext, make_queue, work: Work, caplog):
    queue = make_queue()
    job_id = add_job(context)
    queue.submit(job_id)
    eventually(lambda: work.started == [job_id])
    with context.db.session() as session:
        session.delete(session.get_one(AnalysisJob, job_id))
    work.allowed.set()
    eventually(lambda: not queue._running)
    queue.submit(job_id)
    eventually(lambda: not queue._running)
    assert "Traceback" not in caplog.text


def test_remaining_time_follows_the_speed_of_this_run(monkeypatch):
    now = 1000.0
    monkeypatch.setattr(time, "monotonic", lambda: now)
    task = Task(1, PerformanceSettings(), lambda task: None)
    task.begin(0.5, {})
    assert task.eta_seconds() is None
    now += 1
    task.advance(0.6, {})
    assert task.eta_seconds() is None, "за секунду о скорости судить рано"
    now += 9
    task.advance(0.75, {})
    assert task.eta_seconds() == 10, "четверть за 10 секунд, осталась ещё четверть"


def test_progress_is_published_and_saved(context: AppContext, make_queue, monkeypatch):
    monkeypatch.setattr("mexedit.jobs.queue._PUBLISH_EVERY_S", 0)
    monkeypatch.setattr("mexedit.jobs.queue._SAVE_EVERY_S", 0)
    events: list[tuple[str, JobView]] = []
    monkeypatch.setattr(context.events, "publish", lambda kind, data: events.append((kind, data)))
    saved: list[float] = []

    def runner(task: Task) -> None:
        for step in (0.25, 0.5):
            task.advance(step, {"at": step})
            saved.append(job(context, job_id).progress)

    queue = make_queue(runner)
    job_id = add_job(context)
    queue.submit(job_id)
    eventually(lambda: status(context, job_id) is JobStatus.COMPLETED)
    assert saved == [0.25, 0.5]
    assert {kind for kind, _ in events} == {"job.updated"}
    assert [(view.status, view.progress) for _, view in events] == [
        ("running", 0), ("running", 0.25), ("running", 0.5), ("completed", 1),
    ]  # fmt: skip
