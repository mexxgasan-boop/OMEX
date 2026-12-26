"""База: схема, целостность связей и сохранность данных при сбоях."""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, StatementError

from mexedit.core.config import AppPaths
from mexedit.core.errors import StartupError
from mexedit.db.base import Base
from mexedit.db.database import MIGRATIONS, Database, open_database
from mexedit.db.models import (
    Clip,
    ClipSegment,
    DetectedEvent,
    EventType,
    JobKind,
    Project,
    SignalKind,
    SourceVideo,
    TextOverlay,
    TextOverlayKind,
    UserSetting,
)

SPEC_ENTITIES = {
    "projects", "source_videos", "analysis_jobs", "detected_events", "clips", "clip_segments",
    "text_overlays", "image_overlays", "audio_tracks", "export_jobs", "user_settings",
    "twitch_accounts", "asset_library", "templates",
}  # fmt: skip

HEAD = ScriptDirectory(str(MIGRATIONS)).get_current_head()


@pytest.fixture
def db(paths: AppPaths):
    database = open_database(paths.database, paths.backups)
    yield database
    database.close()


def add_source(db: Database, name: str = "Стрим") -> tuple[int, int]:
    with db.session() as session:
        project = Project(name=name)
        project.sources.append(
            SourceVideo(
                path=r"D:\Записи\стрим.mp4", file_size=10, container="mp4", duration_ms=60_000,
                width=1920, height=1080, fps_num=60, fps_den=1,
                video_codec="h264", audio_codec="aac", audio_track_count=1,
            )
        )  # fmt: skip
        session.add(project)
        session.flush()
        return project.id, project.sources[0].id


def add_clip(db: Database, project_id: int, source_id: int) -> int:
    with db.session() as session:
        clip = Clip(
            project_id=project_id, source_video_id=source_id, event_type=EventType.LAUGHTER, title="Смех",
            start_ms=1000, end_ms=16_000, event_ms=8000, score=87.5, score_breakdown={"laughter": 25},
        )  # fmt: skip
        clip.segments.append(
            ClipSegment(source_video_id=source_id, position=0, source_start_ms=1000, source_end_ms=16_000)
        )
        clip.texts.append(
            TextOverlay(kind=TextOverlayKind.SUBTITLE, content="ахахаха", start_ms=0, end_ms=900)
        )
        session.add(clip)
        session.flush()
        return clip.id


def test_creates_every_entity_from_the_specification(db: Database):
    assert set(Base.metadata.tables) == SPEC_ENTITIES


def test_migrations_produce_exactly_the_models(db: Database):
    with db.engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        assert compare_metadata(context, Base.metadata) == []


def test_data_survives_reopening(paths: AppPaths):
    first = open_database(paths.database, paths.backups)
    project_id, _ = add_source(first, "Вечерний стрим")
    first.close()

    second = open_database(paths.database, paths.backups)
    with second.session() as session:
        assert session.get_one(Project, project_id).name == "Вечерний стрим"
    second.close()


def test_daily_copy_is_made_once_a_day(paths: AppPaths):
    first = open_database(paths.database, paths.backups)
    project_id, _ = add_source(first, "Вечерний стрим")
    first.close()
    assert list(paths.backups.iterdir()) == [], "в новой базе копировать было нечего"

    for _ in range(3):
        open_database(paths.database, paths.backups).close()
    (copy,) = paths.backups.iterdir()
    assert copy.name.endswith("-daily.db")
    with closing(sqlite3.connect(copy)) as raw:
        assert raw.execute("SELECT id, name FROM projects").fetchall() == [(project_id, "Вечерний стрим")]

    copy.unlink()
    for day in range(10, 20):
        (paths.backups / f"mexedit-202001{day}-120000-000000-daily.db").write_bytes(b"old")
    open_database(paths.database, paths.backups).close()
    kept = sorted(path.name for path in paths.backups.iterdir())
    assert len(kept) == 7
    assert kept[0].startswith("mexedit-20200114"), "удаляются самые старые"
    assert not kept[-1].startswith("mexedit-2020")


def test_failed_daily_copy_does_not_stop_the_launch(paths: AppPaths, tmp_path: Path, caplog):
    open_database(paths.database, paths.backups).close()
    (occupied := tmp_path / "занято").write_text("это файл, а не папка", encoding="utf-8")
    open_database(paths.database, occupied).close()
    assert "Ежедневная копия базы не сделана" in caplog.text


def test_deleting_clip_keeps_the_recording(db: Database):
    project_id, source_id = add_source(db)
    clip_id = add_clip(db, project_id, source_id)
    with db.session() as session:
        session.delete(session.get_one(Clip, clip_id))
    with db.session() as session:
        assert session.get(SourceVideo, source_id) is not None
        assert session.scalars(select(ClipSegment)).all() == []
        assert session.scalars(select(TextOverlay)).all() == []


def test_recording_with_clips_cannot_be_deleted_alone(db: Database):
    project_id, source_id = add_source(db)
    add_clip(db, project_id, source_id)
    with pytest.raises(IntegrityError), db.session() as session:
        session.delete(session.get_one(SourceVideo, source_id))


def test_deleting_project_removes_everything_inside(db: Database):
    project_id, source_id = add_source(db)
    add_clip(db, project_id, source_id)
    with db.session() as session:
        session.add(
            DetectedEvent(
                source_video_id=source_id, signal=SignalKind.LAUGHTER, start_ms=0, end_ms=10, confidence=0.9
            )
        )
    with db.session() as session:
        session.delete(session.get_one(Project, project_id))
    with db.session() as session:
        for entity in (Project, SourceVideo, DetectedEvent, Clip, ClipSegment, TextOverlay):
            assert session.scalars(select(entity)).all() == [], entity.__name__


@pytest.mark.parametrize(("field", "value"), [("score", 101), ("score", -1), ("end_ms", 1000)])
def test_rejects_impossible_clips(db: Database, field: str, value: int):
    project_id, source_id = add_source(db)
    clip_id = add_clip(db, project_id, source_id)
    with pytest.raises(IntegrityError), db.session() as session:
        setattr(session.get_one(Clip, clip_id), field, value)


def test_time_is_stored_in_utc_and_never_naive(db: Database):
    project_id, _ = add_source(db)
    baku = datetime(2026, 12, 25, 15, 0, tzinfo=timezone(timedelta(hours=4)))
    with db.session() as session:
        session.get_one(Project, project_id).last_opened_at = baku
    with db.session() as session:
        stored = session.get_one(Project, project_id).last_opened_at
    assert stored == baku
    assert stored.tzinfo is UTC
    with pytest.raises(StatementError, match="без часового пояса"), db.session() as session:
        session.get_one(Project, project_id).last_opened_at = datetime(2026, 1, 1)


def test_setting_keeps_explicit_null(db: Database):
    with db.session() as session:
        session.add(UserSetting(key="video.bitrate_mbps", value=None))
    with db.session() as session:
        assert session.get_one(UserSetting, "video.bitrate_mbps").value is None


def test_failed_change_is_rolled_back(db: Database):
    def interrupted() -> None:
        with db.session() as session:
            session.add(Project(name="не должен сохраниться"))
            session.flush()
            raise RuntimeError

    with pytest.raises(RuntimeError):
        interrupted()
    with db.session() as session:
        assert session.scalars(select(Project)).all() == []


# --- Сбои при открытии -------------------------------------------------------------------------


def test_garbage_file_is_reported_and_left_untouched(paths: AppPaths):
    garbage = "это не база данных".encode() * 500
    paths.database.write_bytes(garbage)
    with pytest.raises(StartupError) as caught:
        open_database(paths.database, paths.backups)
    assert caught.value.code == "database_corrupted"
    assert paths.database.read_bytes() == garbage


def test_damaged_pages_are_detected(paths: AppPaths):
    database = open_database(paths.database, paths.backups)
    for index in range(300):
        add_source(database, f"Проект {index} " + "x" * 150)
    with database.engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
    database.close()
    raw = bytearray(paths.database.read_bytes())
    middle = len(raw) // 2 // 4096 * 4096
    raw[middle : middle + 8192] = b"\xff" * 8192
    paths.database.write_bytes(raw)
    with pytest.raises(StartupError) as caught:
        open_database(paths.database, paths.backups)
    assert caught.value.code == "database_corrupted"


def test_database_from_newer_version_is_refused(paths: AppPaths):
    open_database(paths.database, paths.backups).close()
    with closing(sqlite3.connect(paths.database)) as raw, raw:
        raw.execute("UPDATE alembic_version SET version_num = '9999'")
    with pytest.raises(StartupError) as caught:
        open_database(paths.database, paths.backups)
    assert caught.value.code == "database_newer"
    assert caught.value.details["schema"] == "9999"


def test_foreign_database_is_not_overwritten(paths: AppPaths):
    with closing(sqlite3.connect(paths.database)) as raw, raw:
        raw.execute("CREATE TABLE notes (text TEXT)")
    with pytest.raises(StartupError) as caught:
        open_database(paths.database, paths.backups)
    assert caught.value.code == "database_corrupted"


def test_unwritable_location_is_reported(tmp_path: Path):
    with pytest.raises(StartupError) as caught:
        open_database(tmp_path / "нет такой папки" / "mexedit.db", tmp_path / "backups")
    assert caught.value.code == "database_unavailable"


def next_migration(tmp_path: Path, body: str) -> Path:
    """Копия миграций с ещё одной, как будто вышла новая версия приложения."""
    migrations = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS, migrations, ignore=shutil.ignore_patterns("__pycache__"))
    (migrations / "versions" / "next.py").write_text(
        "import sqlalchemy as sa\nfrom alembic import op\n"
        f"revision = 'next'\ndown_revision = '{HEAD}'\nbranch_labels = None\ndepends_on = None\n"
        f"def upgrade():\n{body}\n\ndef downgrade():\n    pass\n",
        encoding="utf-8",
    )
    return migrations


def test_database_of_version_0_1_is_upgraded(paths: AppPaths, tmp_path: Path):
    first_release = tmp_path / "0.1"
    shutil.copytree(MIGRATIONS, first_release, ignore=shutil.ignore_patterns("__pycache__", "0002_*"))
    open_database(paths.database, paths.backups, migrations=first_release).close()
    now = "2026-12-25 12:00:00.000000"
    rows = {
        "projects": {"id": 7, "name": "Стрим", "settings": "{}"},
        "source_videos": {
            "id": 8, "project_id": 7, "kind": "imported", "path": "/стрим.mp4", "status": "available",
            "file_size": 1, "duration_ms": 1000, "width": 1920, "height": 1080, "fps_num": 60, "fps_den": 1,
            "video_codec": "h264", "audio_track_count": 1, "probe": "{}",
        },
        "analysis_jobs": {
            "id": 9, "source_video_id": 8, "status": "completed", "progress": 1, "checkpoint": "{}",
            "params": "{}",
        },
    }  # fmt: skip
    with closing(sqlite3.connect(paths.database)) as raw, raw:
        for table, row in rows.items():
            row |= {"created_at": now, "updated_at": now}
            marks = ", ".join(f":{name}" for name in row)
            raw.execute(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({marks})", row)  # noqa: S608

    database = open_database(paths.database, paths.backups)
    with database.session() as session:
        source = session.get_one(Project, 7).sources[0]
        assert (source.id, source.path, source.interrupted, source.damage) == (8, "/стрим.mp4", False, [])
        assert [(job.id, job.kind) for job in source.jobs] == [(9, JobKind.ANALYSIS)]
        session.delete(source.project)
    assert add_source(database)[0] == 8, "номер удалённого проекта не используется повторно"
    database.close()


def test_upgrade_keeps_data_and_makes_a_backup(paths: AppPaths, tmp_path: Path):
    old = open_database(paths.database, paths.backups)
    project_id, _ = add_source(old, "До обновления")
    old.close()

    migrations = next_migration(tmp_path, "    op.add_column('projects', sa.Column('note', sa.String()))")
    new = open_database(paths.database, paths.backups, migrations=migrations)
    with new.engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT name, note FROM projects").all() == [
            ("До обновления", None)
        ]
    new.close()

    (backup,) = paths.backups.glob("*-schema-*.db")
    assert f"schema-{HEAD}" in backup.name
    with closing(sqlite3.connect(backup)) as raw:
        assert raw.execute("SELECT id, name FROM projects").fetchall() == [(project_id, "До обновления")]


@pytest.mark.parametrize(
    "body",
    [
        "    op.execute('DROP TABLE clips')\n    raise RuntimeError('сбой')",
        "    op.execute('DELETE FROM projects')",
    ],
    ids=["сбой", "записи без проектов"],
)
def test_failed_upgrade_restores_the_previous_database(paths: AppPaths, tmp_path: Path, body: str):
    old = open_database(paths.database, paths.backups)
    add_source(old, "Ценный проект")
    old.close()

    with pytest.raises(StartupError) as caught:
        open_database(paths.database, paths.backups, migrations=next_migration(tmp_path, body))
    assert caught.value.code == "database_migration_failed"

    restored = open_database(paths.database, paths.backups)
    with restored.session() as session:
        assert session.scalars(select(Project.name)).all() == ["Ценный проект"]
        assert session.scalars(select(Clip)).all() == []
    restored.close()


def test_only_recent_backups_are_kept(paths: AppPaths, tmp_path: Path):
    open_database(paths.database, paths.backups).close()
    for index in range(8):
        (paths.backups / f"mexedit-2020010{index}-000000-000000-schema-0001.db").write_bytes(b"old")
    migrations = next_migration(tmp_path, "    pass")
    open_database(paths.database, paths.backups, migrations=migrations).close()
    kept = sorted(p.name for p in paths.backups.glob("*-schema-*.db"))
    assert len(kept) == 5
    assert f"schema-{HEAD}" in kept[-1]
    assert not kept[-1].startswith("mexedit-2020")
