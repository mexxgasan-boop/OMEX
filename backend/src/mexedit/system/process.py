"""Запуск внешних программ. Только список аргументов, никогда через командную оболочку."""

from __future__ import annotations

import ctypes
import logging
import subprocess
import sys
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

import psutil

log = logging.getLogger("mexedit.system")

if sys.platform == "win32":
    NO_WINDOW = subprocess.CREATE_NO_WINDOW
else:
    NO_WINDOW = 0

_running: set[subprocess.Popen[bytes]] = set()
_guard = threading.Lock()


@contextmanager
def tool_process(
    executable: Path, args: Sequence[str], *, stderr: int = subprocess.PIPE
) -> Iterator[subprocess.Popen[bytes]]:
    """Программа, которая не переживёт ни выхода из блока, ни остановки backend."""
    process = subprocess.Popen(
        [str(executable), *args],
        # Наш stdin — канал управления от Electron, дочерний процесс не должен его унаследовать.
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=stderr,
        creationflags=NO_WINDOW,
    )
    with _guard:
        _running.add(process)
    try:
        with process:
            try:
                yield process
            finally:
                process.kill()
    finally:
        with _guard:
            _running.discard(process)


def run_tool(executable: Path, args: Sequence[str], *, timeout: float) -> subprocess.CompletedProcess[bytes]:
    with tool_process(executable, args) as process:
        stdout, stderr = process.communicate(timeout=timeout)
        return subprocess.CompletedProcess(process.args, process.returncode, stdout, stderr)


def stop_tools() -> None:
    """Прерывает всё, что ещё работает: без этого выход ждал бы, пока закончит самая долгая программа."""
    with _guard:
        for process in _running:
            process.kill()


def restrain(process: subprocess.Popen[bytes], *, cpu_percent: int, lowest: bool) -> None:
    """Фоновая работа не должна мешать игре и трансляции: меньше ядер, ниже приоритет процессора и диска."""
    try:
        target = psutil.Process(process.pid)
        if sys.platform == "win32":
            target.nice(psutil.IDLE_PRIORITY_CLASS if lowest else psutil.BELOW_NORMAL_PRIORITY_CLASS)
            target.ionice(psutil.IOPRIO_VERYLOW if lowest else psutil.IOPRIO_LOW)
        else:
            target.nice(19 if lowest else 10)
        cores = target.cpu_affinity() or []
        # Игры и OBS занимают прежде всего первые ядра, поэтому фону достаются последние.
        target.cpu_affinity(cores[-max(1, round(len(cores) * cpu_percent / 100)) :])
    except psutil.NoSuchProcess:
        pass
    except (psutil.Error, OSError) as exc:
        log.info("Не удалось ограничить фоновый процесс: %s", exc)


if sys.platform == "win32":
    from ctypes import wintypes

    _EXTENDED_LIMIT_INFORMATION = 9
    _KILL_ON_JOB_CLOSE = 0x2000

    class _BasicLimits(ctypes.Structure):
        """JOBOBJECT_BASIC_LIMIT_INFORMATION."""

        _fields_ = (
            ("process_time", wintypes.LARGE_INTEGER),
            ("job_time", wintypes.LARGE_INTEGER),
            ("flags", wintypes.DWORD),
            ("min_working_set", ctypes.c_size_t),
            ("max_working_set", ctypes.c_size_t),
            ("active_processes", wintypes.DWORD),
            ("affinity", ctypes.c_size_t),
            ("priority_class", wintypes.DWORD),
            ("scheduling_class", wintypes.DWORD),
        )

    class _ExtendedLimits(ctypes.Structure):
        """JOBOBJECT_EXTENDED_LIMIT_INFORMATION."""

        _fields_ = (
            ("basic", _BasicLimits),
            ("io", ctypes.c_ulonglong * 6),
            ("process_memory", ctypes.c_size_t),
            ("job_memory", ctypes.c_size_t),
            ("peak_process_memory", ctypes.c_size_t),
            ("peak_job_memory", ctypes.c_size_t),
        )

    def tie_tools_to_this_process() -> None:
        """Если backend убьют, Windows сама завершит FFmpeg, и он не останется работать без присмотра.

        Описатель задания намеренно не закрывается: его закроет система вместе с нашим процессом.
        """
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.SetInformationJobObject.argtypes = (
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        )
        kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        limits = _ExtendedLimits()
        limits.basic.flags = _KILL_ON_JOB_CLOSE
        job = kernel32.CreateJobObjectW(None, None)
        if not (
            job
            and kernel32.SetInformationJobObject(
                job, _EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits), ctypes.sizeof(limits)
            )
            and kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess())
        ):
            log.warning(
                "Программы не привязаны к backend: %s", ctypes.WinError(ctypes.get_last_error()).strerror
            )

else:

    def tie_tools_to_this_process() -> None:
        """Нужно только в Windows, единственной системе, где работает приложение."""
