from __future__ import annotations

import logging
import secrets
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mexedit.api.app import create_app
from mexedit.core.config import AppPaths, LaunchConfig
from mexedit.core.context import AppContext
from support import ORIGIN, PORT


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
