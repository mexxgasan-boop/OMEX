from __future__ import annotations

import logging
import os
import re
import secrets
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mexedit.api.app import create_app
from mexedit.core.config import AppPaths, LaunchConfig
from mexedit.core.context import AppContext
from mexedit.system.ffmpeg import find_ffmpeg
from samples import Samples
from support import FFMPEG_DIR, ORIGIN, PORT

os.environ.setdefault("MALLOC_PERTURB_", "90")
"""В Linux программы получают чистую память, а в Windows — с остатками прежних данных. Так ошибки FFmpeg
с незаполненной памятью видны и здесь."""

_OLDEST_FFMPEG = 7
"""Более старые отмеряют ход по самому быстрому потоку, а не по отстающему. В поставке — версия 8."""


@pytest.fixture(scope="session")
def samples(tmp_path_factory: pytest.TempPathFactory) -> Samples:
    tools = find_ffmpeg(FFMPEG_DIR)
    version = re.match(r"n?(\d+)", tools.version() or "") if tools else None
    if tools is None or version is None or int(version.group(1)) < _OLDEST_FFMPEG:
        problem = f"нужен FFmpeg не старше {_OLDEST_FFMPEG}-й версии: задайте FFMPEG_DIR"
        # На сборочном сервере пропуск выглядел бы как успешная проверка.
        assert not os.environ.get("CI"), problem
        pytest.skip(problem)
    return Samples(tools, tmp_path_factory.mktemp("Записи 100%"))


@pytest.fixture
def paths(tmp_path: Path) -> AppPaths:
    # Кириллица, пробел и процент в пути — обычное дело для имени пользователя Windows.
    paths = AppPaths(tmp_path / "Данные 100% приложения")
    paths.create()
    return paths


@pytest.fixture
def launch(paths: AppPaths, tmp_path: Path) -> LaunchConfig:
    return LaunchConfig(
        token=secrets.token_urlsafe(32),
        data_dir=paths.data_dir,
        videos_dir=tmp_path / "Видео",
        ffmpeg_dir=FFMPEG_DIR,
        allowed_origins=(ORIGIN,),
    )


@pytest.fixture
def context(launch: LaunchConfig, paths: AppPaths) -> Iterator[AppContext]:
    context = AppContext.start(launch, paths)
    yield context
    context.close()


@pytest.fixture
def client(context: AppContext) -> Iterator[TestClient]:
    """Клиент ведёт себя как окно приложения: тот же источник и токен."""
    headers = {"Authorization": f"Bearer {context.config.token.get_secret_value()}", "Origin": ORIGIN}
    app = create_app(context, PORT)
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}", headers=headers) as client:
        yield client


@pytest.fixture
def clean_logging() -> Iterator[None]:
    """Возвращает журнал в исходное состояние после теста, который его настраивал."""
    root = logging.getLogger()
    before, level = root.handlers[:], root.level
    yield
    for handler in root.handlers[:]:
        if handler not in before:
            root.removeHandler(handler)
            handler.close()
    root.setLevel(level)
    logging.captureWarnings(False)
