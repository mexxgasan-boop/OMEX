"""Настоящий процесс backend: рукопожатие, завершение, отказы при запуске."""

from __future__ import annotations

import http.client
import json
import secrets
import socket
import sqlite3
import struct
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

import psutil
import pytest
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import ClientConnection, connect

from samples import Samples
from support import ORIGIN

START_LIMIT_S = 60


class Backend:
    """Управляет процессом так же, как это делает Electron."""

    def __init__(self, tmp_path: Path, **overrides: object) -> None:
        self.token = secrets.token_urlsafe(32)
        self.data_dir = tmp_path / "Данные 100%"
        self.config = {
            "token": self.token,
            "data_dir": str(self.data_dir),
            "videos_dir": str(tmp_path / "Видео"),
            "allowed_origins": [ORIGIN],
            **overrides,
        }
        self.process = subprocess.Popen(
            [sys.executable, "-I", "-X", "utf8", "-m", "mexedit"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self.port = 0

    def write(self, line: bytes) -> None:
        assert self.process.stdin
        self.process.stdin.write(line + b"\n")
        self.process.stdin.flush()

    def start(self) -> dict:
        self.write(json.dumps(self.config).encode())
        assert self.process.stdout
        line = self.process.stdout.readline()
        assert line, self.process.stderr.read().decode()  # type: ignore[union-attr]
        event = json.loads(line)
        self.port = event.get("port", 0)
        return event

    def get(self, path: str, token: str | None = None) -> tuple[int, str]:
        return self.ask("GET", path, token=token)

    def ask(
        self, method: str, path: str, body: object = None, *, token: str | None = None
    ) -> tuple[int, str]:
        headers = {"Authorization": f"Bearer {token or self.token}", "Content-Type": "application/json"}
        with closing(http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)) as connection:
            connection.request(method, path, json.dumps(body) if body else None, headers)
            answer = connection.getresponse()
            return answer.status, answer.read().decode()

    def logs(self) -> str:
        return "".join(p.read_text(encoding="utf-8") for p in (self.data_dir / "logs").iterdir())


@pytest.fixture
def launch_backend(tmp_path: Path):
    started: list[Backend] = []

    def launch(**overrides: object) -> Backend:
        backend = Backend(tmp_path, **overrides)
        started.append(backend)
        return backend

    yield launch
    for backend in started:
        if backend.process.poll() is None:
            backend.process.kill()
        backend.process.communicate()


def test_handshake_then_shutdown_by_command(launch_backend):
    backend = launch_backend()
    ready = backend.start()
    assert ready["event"] == "ready"
    launched = psutil.Process(backend.process.pid)
    # В Windows python.exe из venv лишь запускает интерпретатор, и сервер работает в дочернем процессе.
    assert ready["pid"] in {process.pid for process in [launched, *launched.children(recursive=True)]}
    assert backend.get("/api/health")[0] == 200
    assert backend.get("/api/health", token="w" * 43)[0] == 401

    backend.write(b'{"cmd": "shutdown"}')
    assert backend.process.wait(START_LIMIT_S) == 0
    assert backend.process.stdout.read() == b"", "в канал управления не попадает ничего лишнего"
    log = backend.logs()
    assert "Завершение: команда Electron" in log
    assert "Backend остановлен" in log
    assert backend.token not in log


def test_listens_only_on_this_computer(launch_backend):
    backend = launch_backend()
    ready = backend.start()
    addresses = {
        c.laddr.ip for c in psutil.Process(ready["pid"]).net_connections("inet") if c.status == "LISTEN"
    }
    assert addresses == {"127.0.0.1"}


def test_aborted_connections_do_not_deafen_the_server(launch_backend):
    """Любая программа может подключиться и тут же оборвать связь. Сервер обязан остаться доступным."""
    backend = launch_backend()
    backend.start()
    # Нулевое ожидание превращает закрытие в сброс соединения.
    reset = struct.pack("HH" if sys.platform == "win32" else "ii", 1, 0)
    for _ in range(100):
        with socket.create_connection(("127.0.0.1", backend.port), timeout=30) as connection:
            connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, reset)
    assert backend.get("/api/health")[0] == 200


def test_exits_when_electron_disappears(launch_backend):
    """Электрон убит: команды не было, но канал закрыла операционная система."""
    backend = launch_backend()
    backend.start()
    backend.process.stdin.close()
    assert backend.process.wait(START_LIMIT_S) == 0
    assert "Electron закрыл канал" in backend.logs()
    backend.process.stdin = None


def test_open_event_stream_does_not_block_shutdown(launch_backend):
    backend = launch_backend()
    backend.start()
    with listen(backend) as events:
        assert json.loads(events.recv(timeout=20))["type"] == "system.metrics"
        started = time.monotonic()
        backend.write(b'{"cmd": "shutdown"}')
        assert backend.process.wait(START_LIMIT_S) == 0
        assert time.monotonic() - started < 10
        with pytest.raises(ConnectionClosed):
            read_until_closed(events)


def listen(backend: Backend) -> ClientConnection:
    headers = {"Authorization": f"Bearer {backend.token}"}
    return connect(f"ws://127.0.0.1:{backend.port}/api/events", additional_headers=headers, origin=ORIGIN)


def read_until_closed(events: ClientConnection) -> None:
    while True:
        events.recv(timeout=5)


def test_window_closing_during_shutdown_is_not_an_error(launch_backend):
    """Окно закрывает поток событий в то же время, когда backend получает команду завершиться."""
    backend = launch_backend()
    backend.start()
    streams = [open_events(backend) for _ in range(40)]
    backend.write(b'{"cmd": "shutdown"}')
    for stream in streams:
        stream.sendall(CLOSE_FRAME)
        time.sleep(0.003)
    assert backend.process.wait(START_LIMIT_S) == 0
    for stream in streams:
        stream.close()
    errors = backend.data_dir / "logs" / "errors.log"
    assert not errors.exists(), errors.read_text(encoding="utf-8")


CLOSE_FRAME = b"\x88\x82\x00\x00\x00\x00\x03\xe9"
"""Прощание WebSocket с кодом 1001: «страница закрывается»."""


def open_events(backend: Backend) -> socket.socket:
    stream = open_stream(
        backend,
        "/api/events",
        "Connection: Upgrade",
        "Upgrade: websocket",
        "Sec-WebSocket-Version: 13",
        "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==",
    )
    assert stream.recv(4096).startswith(b"HTTP/1.1 101")
    return stream


def open_stream(backend: Backend, path: str, *headers: str) -> socket.socket:
    """Соединение с уже отправленным запросом. Читать ответ или нет, решает проверка."""
    stream = socket.create_connection(("127.0.0.1", backend.port), timeout=30)
    lines = (
        f"GET {path} HTTP/1.1",
        f"Host: 127.0.0.1:{backend.port}",
        f"Authorization: Bearer {backend.token}",
        f"Origin: {ORIGIN}",
        *headers,
    )
    stream.sendall("\r\n".join([*lines, "", ""]).encode())
    return stream


def test_unknown_commands_are_ignored(launch_backend):
    backend = launch_backend()
    backend.start()
    for line in (b"", b"garbage", b"[]", b'{"cmd": "format disk"}'):
        backend.write(line)
    time.sleep(0.5)
    assert backend.get("/api/health")[0] == 200


def test_settings_survive_restart_of_the_process(launch_backend, tmp_path):
    first = launch_backend()
    first.start()
    change = {"storage": {"exports_dir": str(tmp_path / "Готовое")}, "interface": {"language": "en"}}
    assert first.ask("PATCH", "/api/settings", change)[0] == 200
    first.process.kill()  # аварийное завершение сразу после изменения
    first.process.wait()

    second = launch_backend()
    second.start()
    values = json.loads(second.get("/api/settings")[1])["values"]
    assert values["storage"]["exports_dir"] == str(tmp_path / "Готовое")
    assert values["interface"]["language"] == "en"


@pytest.mark.parametrize(
    ("line", "problem"),
    [(b"not json", "?"), (b"{}", "token"), (b'{"token": "short-secret"}', "token")],
)
def test_bad_launch_parameters_are_fatal_and_secret(launch_backend, line, problem):
    backend = launch_backend()
    backend.write(line)
    event = json.loads(backend.process.stdout.readline())
    assert (event["event"], event["code"]) == ("fatal", "bad_launch")
    assert problem in event["message"]
    assert "short-secret" not in json.dumps(event)
    assert backend.process.wait(START_LIMIT_S) == 3


def test_damaged_database_is_reported_to_electron(launch_backend):
    backend = launch_backend()
    backend.data_dir.mkdir(parents=True)
    database = backend.data_dir / "mexedit.db"
    database.write_bytes(b"broken" * 1000)
    event = backend.start()
    assert (event["event"], event["code"]) == ("fatal", "database_corrupted")
    assert event["details"]["path"] == str(database)
    assert backend.process.wait(START_LIMIT_S) == 3
    assert database.read_bytes() == b"broken" * 1000
    assert "database_corrupted" in backend.logs()


def test_unusable_data_folder_is_reported(launch_backend, tmp_path):
    (tmp_path / "занято").write_text("файл")
    event = launch_backend(data_dir=str(tmp_path / "занято")).start()
    assert (event["event"], event["code"]) == ("fatal", "data_dir_unavailable")


# --- Работа с записями --------------------------------------------------------------------------


def start_check(launch_backend, samples: Samples) -> tuple[Backend, dict]:
    """Backend, который прямо сейчас проверяет многочасовую запись: FFmpeg запущен, и часть уже готова."""
    recording = samples.long("три часа.mkv")
    backend = launch_backend(ffmpeg_dir=str(samples.tools.ffmpeg.parent))
    ready = backend.start()
    with listen(backend) as events:
        status, answer = backend.ask("POST", "/api/projects", {"path": str(recording)})
        assert status == 200, answer
        deadline = time.monotonic() + START_LIMIT_S
        while True:
            event = json.loads(events.recv(timeout=20))
            if event["type"] == "job.updated" and event["data"]["progress"] > 0:
                assert event["data"]["status"] == "running"
                return backend, ready
            assert time.monotonic() < deadline, event


def wait_for_check(backend: Backend, status: str) -> dict:
    deadline = time.monotonic() + START_LIMIT_S
    while True:
        (project,) = json.loads(backend.get("/api/projects")[1])
        if project["check"]["status"] == status:
            return project
        assert time.monotonic() < deadline, project["check"]
        time.sleep(0.02)


def test_interrupted_check_continues_after_restart(launch_backend, samples: Samples):
    first, _ = start_check(launch_backend, samples)
    first.write(b'{"cmd": "shutdown"}')
    assert first.process.wait(START_LIMIT_S) == 0
    with closing(sqlite3.connect(first.data_dir / "mexedit.db")) as raw:
        ((status, progress),) = raw.execute("SELECT status, progress FROM analysis_jobs").fetchall()
    assert status == "queued", "закрытие не ждёт конца проверки и не отменяет её"
    assert 0 < progress < 1

    second = launch_backend(ffmpeg_dir=str(samples.tools.ffmpeg.parent))
    second.start()
    project = wait_for_check(second, "completed")
    assert project["recording"]["damage"] == []
    assert "Продолжаются прерванные задачи: [1]" in second.logs()
    errors = second.data_dir / "logs" / "errors.log"
    assert not errors.exists(), errors.read_text(encoding="utf-8")


@pytest.mark.parametrize("content", ["video", "preview"])
def test_unwatched_recording_does_not_hold_the_process(launch_backend, samples: Samples, content: str):
    """Окно открыло запись и дальше не читает: так бывает на паузе."""
    backend, _ = start_check(launch_backend, samples)
    with open_stream(backend, f"/api/projects/1/{content}") as viewer:
        assert viewer.recv(12) in (b"HTTP/1.1 200", b"HTTP/1.1 206")
        time.sleep(0.5)
        started = time.monotonic()
        backend.write(b'{"cmd": "shutdown"}')
        assert backend.process.wait(START_LIMIT_S) == 0
        assert time.monotonic() - started < 10
    assert "Cancel 1 running task(s)" in backend.logs()
    errors = backend.data_dir / "logs" / "errors.log"
    assert not errors.exists(), errors.read_text(encoding="utf-8")


@pytest.mark.skipif(sys.platform != "win32", reason="за этим следит Windows")
def test_ffmpeg_does_not_outlive_killed_backend(launch_backend, samples: Samples):
    _, ready = start_check(launch_backend, samples)
    server = psutil.Process(ready["pid"])
    (ffmpeg,) = (child for child in server.children() if child.name() == "ffmpeg.exe")
    server.kill()
    ffmpeg.wait(10)
