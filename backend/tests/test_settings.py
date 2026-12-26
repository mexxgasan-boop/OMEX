"""Настройки: значения из ТЗ, сохранение, проверка и восстановление после порчи."""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from sqlalchemy import select

from mexedit.core.config import AppPaths, LaunchConfig
from mexedit.core.context import AppContext
from mexedit.core.errors import AppError
from mexedit.core.events import EventBus
from mexedit.db.database import open_database
from mexedit.db.models import UserSetting
from mexedit.settings.folders import inspect_folder, prepare_folder
from mexedit.settings.schema import Settings, default_settings
from mexedit.settings.service import SettingsInvalidError, SettingsService
from mexedit.system.known_folders import videos_folder


@pytest.fixture
def db(paths: AppPaths):
    database = open_database(paths.database, paths.backups)
    yield database
    database.close()


@pytest.fixture
def defaults(tmp_path: Path, paths: AppPaths) -> Settings:
    return default_settings(tmp_path / "Видео", paths.data_dir)


@pytest.fixture
def service(db, defaults) -> SettingsService:
    return SettingsService(db, defaults, EventBus())


def stored(db) -> dict[str, object]:
    with db.session() as session:
        return {row.key: row.value for row in session.scalars(select(UserSetting))}


def test_defaults_match_the_specification(defaults: Settings):
    assert defaults.interface.language == "ru"
    assert defaults.video.resolution == "1080x1920"
    assert defaults.ai.weights.model_dump() == {
        "laughter": 25, "streamer_reaction": 20, "chat": 20, "speech": 15, "visual": 10, "other_audio": 10,
    }  # fmt: skip
    live = defaults.live
    assert live.buffer_seconds == 120
    assert (live.pre_event_seconds, live.post_event_seconds) == (15, 45)
    assert (live.chat_min_messages, live.chat_min_users, live.chat_window_seconds) == (2, 2, 5)
    assert live.automation == "detect_only", "без согласия пользователя клипы не создаются"


def test_change_survives_restart_and_only_differences_are_stored(service, db, defaults):
    service.update(
        {"video": {"fps": 30}, "ai": {"weights": {"laughter": 40}}, "interface": {"language": "en"}}
    )
    assert set(stored(db)) == {"video.fps", "ai.weights", "interface.language"}

    reopened = SettingsService(db, defaults, EventBus()).current
    assert reopened.video.fps == 30
    assert reopened.interface.language == "en"
    assert reopened.ai.weights.laughter == 40
    assert reopened.ai.weights.chat == 20, "остальные веса не теряются"


def test_returning_to_default_removes_the_row(service, db):
    service.update({"video": {"fps": 30, "bitrate_mbps": 20}})
    service.update({"video": {"fps": 60, "bitrate_mbps": None}})
    assert stored(db) == {}


def test_invalid_change_is_rejected_as_a_whole(service, db):
    with pytest.raises(SettingsInvalidError) as caught:
        service.update({"video": {"fps": 30}, "ai": {"min_clip_score": 500}})
    assert caught.value.status == 422
    (field,) = caught.value.fields
    assert field["path"] == "ai.min_clip_score"
    assert field["code"] == "less_than_equal"
    assert field["params"] == {"le": 100}
    assert service.current.video.fps == 60
    assert stored(db) == {}


@pytest.mark.parametrize(
    ("patch", "path", "code"),
    [
        ({"video": {"fps": 24}}, "video.fps", "literal_error"),
        ({"video": {"unknown": 1}}, "video.unknown", "extra_forbidden"),
        ({"nonsense": {"x": 1}}, "nonsense", "extra_forbidden"),
        ({"live": {"buffer_seconds": 60}}, "live", "live_buffer_too_short"),
        ({"live": {"chat_min_users": 5}}, "live", "live_users_exceed_messages"),
        (
            {"ai": {"weights": dict.fromkeys(
                ("laughter", "streamer_reaction", "chat", "speech", "visual", "other_audio"), 0)}},
            "ai.weights", "weights_all_zero",
        ),
    ],
)  # fmt: skip
def test_explains_what_is_wrong(service, patch, path, code):
    with pytest.raises(SettingsInvalidError) as caught:
        service.update(patch)
    assert [(f["path"], f["code"]) for f in caught.value.fields] == [(path, code)]


def test_live_buffer_error_tells_the_required_length(service):
    with pytest.raises(SettingsInvalidError) as caught:
        service.update({"live": {"pre_event_seconds": 60, "post_event_seconds": 90}})
    assert caught.value.fields[0]["params"] == {"needed": 160}


def test_reset_one_section_or_everything(service, db):
    service.update({"video": {"fps": 30}, "ai": {"min_clip_score": 80}})
    service.reset("video")
    assert service.current.video.fps == 60
    assert service.current.ai.min_clip_score == 80
    service.reset()
    assert service.current == service.defaults
    assert stored(db) == {}


def test_reset_does_not_share_objects_with_defaults(service):
    service.reset()
    service.update({"video": {"fps": 30}})
    assert service.defaults.video.fps == 60


def write_rows(db, **rows):
    with db.session() as session:
        for key, value in rows.items():
            session.merge(UserSetting(key=key.replace("__", "."), value=value))


def test_damaged_values_do_not_break_the_rest(db, defaults):
    write_rows(db, video__fps="много", video__quality="max", ai__min_clip_score=80, removed__option=1)
    loaded = SettingsService(db, defaults, EventBus()).current
    assert loaded.video.fps == 60
    assert loaded.video.quality == "max"
    assert loaded.ai.min_clip_score == 80


def test_contradictory_section_falls_back_without_touching_others(db, defaults):
    write_rows(db, live__buffer_seconds=30, live__score_threshold=90, video__fps=30)
    loaded = SettingsService(db, defaults, EventBus()).current
    assert loaded.live == defaults.live
    assert loaded.video.fps == 30


def test_dependent_values_load_together(service, db, defaults):
    """Длинный клип допустим только с длинным буфером: порядок чтения строк не должен мешать."""
    service.update({"live": {"buffer_seconds": 400, "pre_event_seconds": 100, "post_event_seconds": 150}})
    assert SettingsService(db, defaults, EventBus()).current.live.post_event_seconds == 150


# --- Папки --------------------------------------------------------------------------------------


def test_choosing_a_folder_creates_and_remembers_it(service, db, defaults, tmp_path):
    chosen = tmp_path / "Мои клипы 100%" / "2026"
    service.update({"storage": {"clips_dir": str(chosen)}})
    assert chosen.is_dir()
    assert SettingsService(db, defaults, EventBus()).current.storage.clips_dir == chosen


def test_folder_path_is_normalized(tmp_path):
    messy = f"  {tmp_path}{os.sep}a{os.sep}..{os.sep}b{os.sep}  "
    assert prepare_folder(messy) == tmp_path / "b"


@pytest.mark.parametrize("raw", ["", "   ", "клипы", "./клипы", "../клипы", "a\0b", r"\\.\C:", r"\\?\C:\x"])
def test_rejects_paths_that_are_not_absolute_folders(raw):
    with pytest.raises(AppError) as caught:
        prepare_folder(raw)
    assert caught.value.code == "folder_invalid"


def test_rejects_a_file_instead_of_a_folder(tmp_path):
    file = tmp_path / "видео.mp4"
    file.write_bytes(b"x")
    with pytest.raises(AppError) as caught:
        prepare_folder(file)
    assert caught.value.code == "folder_not_a_folder"
    assert file.read_bytes() == b"x"


def test_rejects_system_and_application_folders():
    system = os.environ["SYSTEMROOT"] if sys.platform == "win32" else "/etc"
    for path in (system, str(Path(system) / "MEXEDIT"), sys.prefix):
        with pytest.raises(AppError) as caught:
            prepare_folder(path)
        assert caught.value.code == "folder_protected"
    assert not (Path(system) / "MEXEDIT").exists()


def test_failed_folder_choice_changes_nothing(service, db, tmp_path):
    file = tmp_path / "занято"
    file.write_text("x")
    before = service.current.storage.clips_dir
    with pytest.raises(AppError):
        service.update({"storage": {"clips_dir": str(file)}, "video": {"fps": 30}})
    assert service.current.storage.clips_dir == before
    assert service.current.video.fps == 60
    assert stored(db) == {}


def test_system_videos_folder_is_known(caplog):
    assert videos_folder().is_absolute()
    assert not caplog.records


def test_starts_without_the_videos_folder(launch: LaunchConfig, paths, tmp_path, monkeypatch):
    """Папку «Видео» перенесли на другой диск, а он отключён. Место для файлов не подменяется молча."""
    unavailable = tmp_path / "диск"
    unavailable.write_text("здесь нельзя создать папку")
    monkeypatch.setattr("mexedit.core.context.videos_folder", lambda: unavailable)
    context = AppContext.start(launch.model_copy(update={"videos_dir": None}), paths)
    try:
        assert context.settings.current.storage.projects_dir == unavailable / "MEXEDIT" / "Projects"
    finally:
        context.close()


def test_missing_folder_is_reported_with_free_space(tmp_path):
    state = inspect_folder(tmp_path / "ещё" / "нет")
    assert state.status == "missing"
    assert state.free_bytes
    assert not (tmp_path / "ещё").exists(), "проверка не должна создавать папки"


def test_probe_leaves_no_files_behind(tmp_path):
    assert inspect_folder(tmp_path).status == "ready"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.skipif(sys.platform != "win32", reason="буквы дисков есть только в Windows")
def test_unplugged_drive_is_reported():
    free_letter = next(c for c in "ZYXWVUQ" if not Path(f"{c}:\\").exists())
    assert inspect_folder(Path(f"{free_letter}:\\Клипы")).status == "drive_missing"


@pytest.mark.skipif(sys.platform != "win32", reason="права доступа проверяются списками ACL Windows")
def test_folder_without_write_permission_is_reported(tmp_path):
    import subprocess

    locked = tmp_path / "только чтение"
    locked.mkdir()
    user = os.environ["USERNAME"]
    subprocess.run(["icacls", str(locked), "/deny", f"{user}:(W)"], check=True, capture_output=True)
    try:
        assert inspect_folder(locked).status == "not_writable"
        with pytest.raises(AppError) as caught:
            prepare_folder(locked)
        assert caught.value.code == "folder_not_writable"
    finally:
        subprocess.run(["icacls", str(locked), "/remove:d", user], check=True, capture_output=True)


@pytest.mark.skipif(sys.platform != "win32", reason="облачные папки определяет Windows")
def test_synchronized_folder_is_recognized(tmp_path):
    root = tmp_path / "OneDrive — Личное"
    (root / "Видео").mkdir(parents=True)
    with registered_cloud(root):
        assert inspect_folder(root / "Видео").cloud == "OneDrive"
        assert inspect_folder(root / "Видео" / "ещё" / "нет").cloud == "OneDrive"
        assert inspect_folder(tmp_path).cloud is None


@contextmanager
def registered_cloud(root: Path) -> Iterator[None]:
    """Объявляет папку облачной через cfapi.h, как это делает клиент OneDrive."""
    import ctypes
    from ctypes import wintypes

    class Registration(ctypes.Structure):
        _fields_ = (
            ("size", wintypes.ULONG),
            ("provider", wintypes.LPCWSTR),
            ("version", wintypes.LPCWSTR),
            ("root_identity", ctypes.c_void_p),
            ("root_identity_size", wintypes.DWORD),
            ("file_identity", ctypes.c_void_p),
            ("file_identity_size", wintypes.DWORD),
            ("provider_id", ctypes.c_byte * 16),
        )

    class Policies(ctypes.Structure):
        _fields_ = (
            ("size", wintypes.ULONG),
            ("hydration", wintypes.USHORT * 2),
            ("population", wintypes.USHORT * 2),
            ("in_sync", wintypes.DWORD),
            ("hard_links", wintypes.DWORD),
            ("placeholders", wintypes.DWORD),
        )

    always_full = (wintypes.USHORT * 2)(3, 0)
    registration = Registration(ctypes.sizeof(Registration), "OneDrive", "1.0")
    policies = Policies(ctypes.sizeof(Policies), always_full, always_full)
    cldapi, path = ctypes.OleDLL("cldapi"), ctypes.c_wchar_p(str(root))
    cldapi.CfRegisterSyncRoot(path, ctypes.byref(registration), ctypes.byref(policies), 0)
    try:
        yield
    finally:
        cldapi.CfUnregisterSyncRoot(path)
