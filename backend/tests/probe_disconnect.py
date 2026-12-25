# ruff: noqa
"""ВРЕМЕННО: какой разрыв соединения вызывает ошибку asyncio в Windows. Без исправления в server.py."""

import json
import re
import socket
import struct
import sys
import tempfile
import time
from pathlib import Path

from support import ORIGIN
from test_process import Backend
from websockets.sync.client import connect

LINGER = struct.pack("HH" if sys.platform == "win32" else "ii", 1, 0)


def reset(connection):
    connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, LINGER)
    connection.close()


def finish(connection):
    connection.close()


def goodbye(connection):
    # кадр Close с кодом 1001: так прощается окно
    connection.sendall(b"\x88\x82\x00\x00\x00\x00\x03\xe9")


def request(backend, path="/api/health", method="GET"):
    connection = socket.create_connection(("127.0.0.1", backend.port))
    connection.sendall(
        f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{backend.port}\r\n"
        f"Authorization: Bearer {backend.token}\r\nContent-Length: 0\r\n\r\n".encode()
    )
    return connection


def stream(backend):
    connection = socket.create_connection(("127.0.0.1", backend.port))
    connection.sendall(
        f"GET /api/events HTTP/1.1\r\nHost: 127.0.0.1:{backend.port}\r\nAuthorization: Bearer {backend.token}\r\n"
        f"Origin: {ORIGIN}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
        "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n".encode()
    )
    return connection


def impatient(end, path="/api/health", method="GET", count=100):
    def play(backend):
        for index in range(count):
            connection = request(backend, path, method)
            time.sleep((index % 10) / 1000)
            end(connection)

    return play


def streams(end, count=60):
    def play(backend):
        for index in range(count):
            connection = stream(backend)
            time.sleep((index % 12) / 1000)
            end(connection)

    return play


def at_shutdown(end, make, count=40):
    def play(backend):
        connections = [make(backend) for _ in range(count)]
        time.sleep(0.5)
        backend.write(b'{"cmd": "shutdown"}')
        for connection in connections:
            end(connection)
            time.sleep(0.003)

    return play


SCENARIOS = {
    "остановка: потоки прощаются 1": at_shutdown(goodbye, stream),
    "остановка: потоки прощаются 2": at_shutdown(goodbye, stream),
    "остановка: потоки прощаются 3": at_shutdown(goodbye, stream),
    "запрос, сразу закрытие": impatient(finish),
    "запрос, сразу сброс": impatient(reset),
    "долгий запрос, закрытие": impatient(finish, "/api/system/checks", "POST", 30),
    "долгий запрос, сброс": impatient(reset, "/api/system/checks", "POST", 30),
    "поток событий, закрытие": streams(finish),
    "поток событий, сброс": streams(reset),
    "остановка: запросы закрываются": at_shutdown(finish, request),
    "остановка: запросы сбрасываются": at_shutdown(reset, request),
    "остановка: потоки закрываются": at_shutdown(finish, stream),
    "остановка: потоки сбрасываются": at_shutdown(reset, stream),
}

for name, play in SCENARIOS.items():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        backend = Backend(Path(folder))
        assert backend.start()["event"] == "ready"
        with connect(
            f"ws://127.0.0.1:{backend.port}/api/events",
            additional_headers={"Authorization": f"Bearer {backend.token}"},
            origin=ORIGIN,
        ) as events:
            json.loads(events.recv(timeout=20))
        play(backend)
        try:
            backend.write(b'{"cmd": "shutdown"}')
        except OSError:
            pass
        code = backend.process.wait(60)
        backend.process.communicate()
        path = backend.data_dir / "logs" / "errors.log"
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        print(
            f"=== {name}: код {code}, ошибок {len(re.findall(r'\| (?:ERROR|CRITICAL) ', text))}", flush=True
        )
        for kind in sorted(set(re.findall(r"^\w+(?:Error|Exception)\b.*$", text, re.M))):
            print("   ", kind)
        if text:
            print(text[:2600], flush=True)
