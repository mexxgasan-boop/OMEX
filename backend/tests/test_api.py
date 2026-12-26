"""API: защита от посторонних, содержимое ответов, вид ошибок."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from mexedit import __version__
from mexedit.db.models import (
    AnalysisJob,
    Clip,
    ClipStatus,
    EventType,
    ExportJob,
    JobStatus,
    Project,
    SourceVideo,
)
from support import ORIGIN, PORT

ROUTES = ("/api/health", "/api/system", "/api/settings", "/api/storage", "/api/dashboard")


# --- Защита -------------------------------------------------------------------------------------


@pytest.mark.parametrize("route", ROUTES)
def test_every_route_requires_the_token(client: TestClient, route: str):
    assert client.get(route).status_code == 200
    for value in ("", "Bearer ", "Bearer wrong", "Basic abc", client.headers["Authorization"] + "x"):
        answer = client.get(route, headers={"Authorization": value})
        assert answer.status_code == 401, value
        assert answer.json()["error"]["code"] == "forbidden"


def test_unknown_routes_do_not_reveal_themselves_without_token(client: TestClient):
    assert client.get("/api/nothing", headers={"Authorization": ""}).status_code == 401
    assert client.get("/api/nothing").status_code == 404


@pytest.mark.parametrize("host", [f"evil.example:{PORT}", f"localhost:{PORT}", "127.0.0.1:1", "127.0.0.1"])
def test_foreign_host_is_refused_even_with_the_token(client: TestClient, host: str):
    assert client.get("/api/health", headers={"Host": host}).status_code == 403


@pytest.mark.parametrize(
    "origin", ["https://evil.example", "null", "app://other", f"http://127.0.0.1:{PORT}"]
)
def test_foreign_web_page_is_refused_even_with_the_token(client: TestClient, origin: str):
    assert client.get("/api/health", headers={"Origin": origin}).status_code == 403


def test_preflight_works_only_for_the_application(client: TestClient):
    ask = {"Access-Control-Request-Method": "PATCH", "Access-Control-Request-Headers": "content-type"}
    allowed = client.options("/api/settings", headers={"Origin": ORIGIN, "Authorization": "", **ask})
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == ORIGIN
    foreign = client.options(
        "/api/settings", headers={"Origin": "https://evil.example", "Authorization": "", **ask}
    )
    assert foreign.status_code == 403
    assert "access-control-allow-origin" not in foreign.headers


def test_options_without_origin_needs_the_token(context, client: TestClient):
    anonymous = TestClient(client.app, base_url=f"http://127.0.0.1:{PORT}")
    assert anonymous.options("/api/settings").status_code == 401


def test_event_stream_requires_the_token(client: TestClient):
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(
            f"ws://127.0.0.1:{PORT}/api/events", headers={"Authorization": "Bearer wrong"}
        ),
    ):
        pass


def test_api_description_is_not_published(client: TestClient):
    for route in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(route).status_code == 404


# --- Содержимое ---------------------------------------------------------------------------------


def test_health_reports_the_version(client: TestClient):
    assert client.get("/api/health").json()["version"] == __version__


def test_system_describes_this_computer(client: TestClient):
    info = client.get("/api/system").json()
    assert info["os_name"]
    assert info["cpu_name"]
    assert info["cpu_threads"] >= info["cpu_cores"] >= 1
    assert info["memory_bytes"] > 1024**3


def test_checks_cover_every_requirement(client: TestClient):
    checks = {check["id"]: check for check in client.post("/api/system/checks").json()}
    assert {"os", "memory", "gpu", "ffmpeg", "storage"} <= checks.keys()
    assert checks["storage"]["code"] in ("ok", "low_space")
    if checks["ffmpeg"]["status"] == "ok":
        assert checks["ffmpeg"]["details"]["version"]
        assert "nvenc" in checks


def test_settings_change_through_the_api(client: TestClient):
    view = client.patch("/api/settings", json={"video": {"fps": 30}}).json()
    assert view["values"]["video"]["fps"] == 30
    assert view["defaults"]["video"]["fps"] == 60
    assert client.get("/api/settings").json() == view
    assert (
        client.post("/api/settings/reset", json={"section": "video"}).json()["values"]["video"]["fps"] == 60
    )


def test_invalid_setting_names_the_field(client: TestClient):
    answer = client.patch("/api/settings", json={"ai": {"min_clip_score": 101}})
    assert answer.status_code == 422
    error = answer.json()["error"]
    assert error["code"] == "settings_invalid"
    assert [(f["path"], f["params"]) for f in error["fields"]] == [("ai.min_clip_score", {"le": 100})]


def test_malformed_requests_are_explained(client: TestClient):
    for body in (b"{", b"[]", b'{"unknown_section": {"x": 1}}'):
        answer = client.patch("/api/settings", content=body, headers={"Content-Type": "application/json"})
        assert answer.status_code == 422, body
        assert answer.json()["error"]["code"] == "request_invalid"


def test_default_folders_exist_after_start(client: TestClient, context):
    state = client.get("/api/storage").json()
    assert set(state) == set(type(context.settings.current.storage).model_fields)
    assert {folder["status"] for folder in state.values()} == {"ready"}
    assert all(folder["free_bytes"] > 0 for folder in state.values())


def test_missing_folder_can_be_recreated(client: TestClient, context):
    context.settings.current.storage.clips_dir.rmdir()
    assert client.get("/api/storage").json()["clips_dir"]["status"] == "missing"
    assert client.post("/api/storage/clips_dir").json()["status"] == "ready"
    assert context.settings.current.storage.clips_dir.is_dir()


def test_unknown_folder_key_is_refused(client: TestClient):
    assert client.post("/api/storage/..%2F..%2Fetc").status_code in (404, 422)
    assert client.post("/api/storage/__class__").status_code == 422


def test_dashboard_is_empty_at_first(client: TestClient):
    board = client.get("/api/dashboard").json()
    assert board.pop("recent_projects") == board.pop("recent_exports") == []
    assert set(board.values()) == {0}


def test_dashboard_counts_real_records(client: TestClient, context):
    with context.db.session() as session:
        project = Project(name="Стрим 25 декабря")
        for minutes, status in ((60, JobStatus.COMPLETED), (30, JobStatus.RUNNING)):
            source = SourceVideo(
                path=f"/видео/{minutes}.mp4", file_size=1, container="mp4", duration_ms=minutes * 60_000,
                width=1920, height=1080, fps_num=60, fps_den=1, video_codec="h264",
            )  # fmt: skip
            source.jobs.append(AnalysisJob(status=status))
            if status is JobStatus.COMPLETED:  # повторный анализ не должен удваивать длительность
                source.jobs.append(AnalysisJob(status=status))
            project.sources.append(source)
        session.add(project)
        session.flush()
        for index, status in enumerate((ClipStatus.READY, ClipStatus.DETECTED)):
            clip = Clip(
                project_id=project.id, source_video_id=project.sources[0].id, event_type=EventType.LAUGHTER,
                title=f"Клип {index}", start_ms=0, end_ms=1, event_ms=0, score=50, status=status,
            )  # fmt: skip
            session.add(clip)
            session.flush()
            finished = datetime(2026, 12, 25, 12, index, tzinfo=UTC)
            session.add(
                ExportJob(
                    clip_id=clip.id,
                    status=JobStatus.COMPLETED,
                    output_path=f"/{index}.mp4",
                    finished_at=finished,
                )
            )
        session.add(Project(name="Пустой"))
    board = client.get("/api/dashboard").json()
    assert (board["projects"], board["clips_found"], board["clips_ready"]) == (2, 2, 1)
    assert (board["exports_completed"], board["active_jobs"]) == (2, 1)
    assert board["analyzed_ms"] == 60 * 60_000
    assert {p["name"]: p["clips"] for p in board["recent_projects"]} == {"Стрим 25 декабря": 2, "Пустой": 0}
    assert [e["title"] for e in board["recent_exports"]] == ["Клип 1", "Клип 0"]


def test_unexpected_failure_is_readable_and_logged(client: TestClient, context, monkeypatch, caplog):
    def explode():
        raise RuntimeError("деталь только для журнала")

    monkeypatch.setattr(type(context.hardware), "info", lambda self: explode())
    answer = client.get("/api/system")
    assert answer.status_code == 500
    assert answer.headers["access-control-allow-origin"] == ORIGIN, "иначе интерфейс не прочитает причину"
    error = answer.json()["error"]
    assert error["code"] == "internal_error"
    assert "деталь" not in answer.text
    assert error["details"]["number"] in caplog.text
    assert "деталь только для журнала" in caplog.text


# --- События ------------------------------------------------------------------------------------


def test_events_deliver_metrics_and_setting_changes(client: TestClient):
    with client.websocket_connect(f"ws://127.0.0.1:{PORT}/api/events") as socket:
        seen: dict[str, dict] = {}
        client.patch("/api/settings", json={"video": {"fps": 30}})
        while {"system.metrics", "settings.changed"} - seen.keys():
            event = socket.receive_json()
            seen[event["type"]] = event["data"]
    assert seen["settings.changed"]["video"]["fps"] == 30
    assert 0 <= seen["system.metrics"]["memory_percent"] <= 100
