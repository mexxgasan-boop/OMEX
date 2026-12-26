"""Запуск сервера: рукопожатие с Electron, работа, корректное завершение."""

from __future__ import annotations

import asyncio
import logging
import os
import socket
import sys

import uvicorn

from mexedit import __version__
from mexedit.api.app import create_app
from mexedit.core.config import AppPaths
from mexedit.core.context import AppContext
from mexedit.core.control import ControlChannel
from mexedit.core.errors import StartupError
from mexedit.core.logs import register_secret, setup_logging
from mexedit.system.process import tie_tools_to_this_process

log = logging.getLogger("mexedit")

EXIT_OK, EXIT_FATAL = 0, 3


class _Abandoned(logging.Filter):
    """Запрос, который не успел закончиться до завершения, — не ошибка: ответа уже никто не ждёт."""

    def filter(self, record: logging.LogRecord) -> bool:
        cancelled = record.exc_info and isinstance(record.exc_info[1], asyncio.CancelledError)
        if cancelled or str(record.msg).startswith("Cancel %s running task(s)"):
            record.levelno, record.levelname = logging.INFO, logging.getLevelName(logging.INFO)
            record.exc_info = None
        return True


class _Server(uvicorn.Server):
    def __init__(self, config: uvicorn.Config, channel: ControlChannel, port: int) -> None:
        super().__init__(config)
        self._channel = channel
        self._port = port

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        if self.started:
            log.info("Backend готов, порт %s", self._port)
            self._channel.send("ready", port=self._port, version=__version__, pid=os.getpid())

    def stop(self, reason: str) -> None:
        log.info("Завершение: %s", reason)
        self.should_exit = True


def run(channel: ControlChannel) -> int:
    try:
        config = channel.read_config()
        register_secret(config.token.get_secret_value())
        paths = AppPaths(config.data_dir)
        try:
            paths.create()
            setup_logging(paths.logs, config.log_level)
        except OSError as exc:
            raise StartupError(
                "data_dir_unavailable",
                f"папка данных недоступна: {exc}",
                details={"path": str(paths.data_dir)},
            ) from exc
        log.info("MEXEDIT backend %s, Python %s, PID %s", __version__, sys.version.split()[0], os.getpid())
        logging.getLogger("uvicorn.error").addFilter(_Abandoned())
        tie_tools_to_this_process()
        context = AppContext.start(config, paths)
    except StartupError as exc:
        log.critical("Запуск невозможен: %s (%s)", exc.message, exc.code)
        channel.send("fatal", code=exc.code, message=exc.message, details=exc.details)
        return EXIT_FATAL

    try:
        with _bind() as listener:
            port = listener.getsockname()[1]
            server = _Server(
                uvicorn.Config(
                    create_app(context, port),
                    log_config=None,
                    # Proactor, обычный для Windows, не годится. Одно оборванное соединение может навсегда
                    # закрыть приём новых, а если окно закрылось во время остановки, uvicorn падает.
                    # Цена Selector: в нём нет процессов asyncio, программы запускает subprocess в потоке.
                    loop="asyncio:SelectorEventLoop",
                    access_log=False,
                    server_header=False,
                    lifespan="on",
                    # Открытый WebSocket или недосмотренное видео не должны удерживать процесс.
                    timeout_graceful_shutdown=3,
                ),
                channel,
                port,
            )
            channel.watch(server.stop)
            server.run(sockets=[listener])
    finally:
        context.close()
        log.info("Backend остановлен")
    return EXIT_OK


def _bind() -> socket.socket:
    """Свободный порт на 127.0.0.1. Извне компьютера он недоступен."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform == "win32":
        # Без этого флага другая программа могла бы занять тот же порт и перехватывать запросы.
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    listener.bind(("127.0.0.1", 0))
    return listener
