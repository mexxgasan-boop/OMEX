"""Выполняющаяся задача глазами её исполнителя."""

from __future__ import annotations

import subprocess
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from mexedit.db.base import JsonDict
from mexedit.db.models import JobKind
from mexedit.settings.schema import PerformanceSettings
from mexedit.system.process import restrain, tool_process

_ETA_AFTER_S = 2.0
_ETA_AFTER_PROGRESS = 0.01


class JobStoppedError(Exception):
    """Задачу остановили снаружи: пользователь или закрытие приложения."""


class Task:
    def __init__(self, job_id: int, limits: PerformanceSettings, report: Callable[[Task], None]) -> None:
        self.job_id = job_id
        self.kind = JobKind.CHECK
        self.source_id = 0
        self.project_id = 0
        self.progress = 0.0
        self.checkpoint: JsonDict = {}
        """Всё, что нужно, чтобы продолжить с этого места, а не с начала."""
        self.cancelled = False
        """Остановил пользователь. Иначе задачу прервало закрытие приложения, и она ещё продолжится."""
        self._limits = limits
        self._report = report
        self._stopped = threading.Event()
        self._guard = threading.Lock()
        self._process: subprocess.Popen[bytes] | None = None
        self._began = time.monotonic()
        self._began_from = 0.0

    def begin(self, progress: float, checkpoint: JsonDict) -> None:
        self.progress = self._began_from = progress
        self.checkpoint = checkpoint
        self._began = time.monotonic()

    def advance(self, progress: float, checkpoint: JsonDict) -> None:
        """Часть работы сделана. Остановка здесь её не теряет: место уже запомнено."""
        self.progress, self.checkpoint = progress, checkpoint
        self.raise_if_stopped()
        self._report(self)

    def raise_if_stopped(self) -> None:
        if self._stopped.is_set():
            raise JobStoppedError

    @contextmanager
    def tool(
        self, executable: Path, args: Sequence[str], *, stderr: int = subprocess.PIPE
    ) -> Iterator[subprocess.Popen[bytes]]:
        """Программа с фоновым приоритетом. Остановка задачи прерывает её сразу, не дожидаясь вывода."""
        with tool_process(executable, args, stderr=stderr) as process:
            restrain(
                process, cpu_percent=self._limits.cpu_limit_percent, lowest=self._limits.low_resource_mode
            )
            with self._guard:
                self._process = process
            try:
                self.raise_if_stopped()
                yield process
            finally:
                with self._guard:
                    self._process = None
        self.raise_if_stopped()

    def stop(self) -> None:
        self._stopped.set()
        with self._guard:
            if self._process:
                self._process.kill()

    def eta_seconds(self) -> int | None:
        """Оставшееся время по скорости этого запуска. None, пока судить о ней рано."""
        elapsed, done = time.monotonic() - self._began, self.progress - self._began_from
        if elapsed < _ETA_AFTER_S or done < _ETA_AFTER_PROGRESS:
            return None
        return round(elapsed * (1 - self.progress) / done)
