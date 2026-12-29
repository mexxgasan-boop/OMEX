"""Проекты через API: добавление записей, просмотр, перенос и удаление."""

from __future__ import annotations

import itertools
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psutil
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, update

from mexedit.db.models import AnalysisJob, Clip, EventType, JobStatus, Project, SourceVideo
from mexedit.media import fmp4
from mexedit.system.process import run_tool
from samples import AAC, AVI, H264, IN_PARTS, Samples

LIMIT_S = 60


def add(client: TestClient, path: Path | str) -> dict:
    answer = client.post("/api/projects", json={"path": str(path)})
    assert answer.status_code == 200, answer.text
    return answer.json()


def refusal(answer) -> str:
    assert answer.status_code >= 400, answer.text
    return answer.json()["error"]["code"]


def checked(client: TestClient, project_id: int, status: str = "completed") -> dict:
    """Ждёт, пока фоновая проверка записи закончится."""
    deadline = time.monotonic() + LIMIT_S
    while time.monotonic() < deadline:
        project = client.get(f"/api/projects/{project_id}").json()
        if project["check"]["status"] == status:
            return project
        time.sleep(0.05)
    raise AssertionError(f"проверка не закончилась: {project['check']}")


@pytest.fixture
def video(samples: Samples, tmp_path: Path) -> Path:
    """Своя копия записи: тест может её перенести или испортить."""
    folder = tmp_path / "Записи"
    folder.mkdir()
    return Path(shutil.copy(samples.video("обычная.mp4"), folder / "Стрим 25 декабря.mp4"))


# --- Добавление ---------------------------------------------------------------------------------


def test_added_recording_is_described_and_checked(client: TestClient, video: Path):
    answer = add(client, video)
    assert answer["created"] is True
    project = answer["project"]
    assert project["name"] == "Стрим 25 декабря"
    assert project["check"]["status"] in ("queued", "running", "completed")
    recording = project["recording"]
    assert recording["path"] == str(video)
    assert recording["file_name"] == video.name
    assert recording["file_size"] == video.stat().st_size
    assert (recording["width"], recording["height"], recording["fps"]) == (320, 180, 10)
    assert recording["duration_ms"] == pytest.approx(4000, abs=100)
    assert (recording["container"], recording["video_codec"]) == ("mp4", "h264")
    assert [track["codec"] for track in recording["audio_tracks"]] == ["aac"]
    assert recording["bit_rate"] == pytest.approx(video.stat().st_size * 8 / 4, rel=0.03)
    assert (recording["playable"], recording["missing"], recording["interrupted"]) == (True, False, False)

    done = checked(client, project["id"])
    assert done["check"]["progress"] == 1
    assert done["recording"]["damage"] == []
    assert client.get("/api/projects").json() == [done]


@pytest.mark.parametrize("number", [1, 2, 3, 4])
@pytest.mark.parametrize("address", ["/api/projects", "/api/projects/1"])
def test_answer_describes_one_moment(client: TestClient, context, video: Path, address: str, number: int):
    """Проверка заканчивается, пока читается проект. «Готово» без найденных повреждений было бы неправдой."""
    checked(client, add(client, video)["project"]["id"])

    def become(status: JobStatus, damage: list[dict]) -> None:
        with context.db.session() as session:
            session.execute(update(AnalysisJob).values(status=status))
            session.execute(update(SourceVideo).values(damage=damage))

    reads = itertools.count(1)

    @event.listens_for(context.db.engine, "before_cursor_execute")
    def finish(_connection, _cursor, statement: str, *_rest) -> None:
        if statement.startswith("SELECT") and next(reads) == number:
            become(JobStatus.COMPLETED, [{"start_ms": 1000, "end_ms": 2000}])

    become(JobStatus.RUNNING, [])
    answer = client.get(address).json()
    project = answer[0] if isinstance(answer, list) else answer
    assert (project["check"]["status"] == "completed") == bool(project["recording"]["damage"])


def test_cover_is_a_picture(client: TestClient, video: Path):
    project_id = add(client, video)["project"]["id"]
    cover = client.get(f"/api/projects/{project_id}/cover")
    assert cover.headers["content-type"] == "image/jpeg"
    assert cover.headers["cache-control"] == "no-store"
    assert cover.content.startswith(b"\xff\xd8")


def test_sound_tracks_keep_their_names(client: TestClient, samples: Samples, tmp_path: Path):
    path = tmp_path / "obs.mkv"
    source = samples.video("микрофон отдельно.mkv", tracks=2)
    samples.run("-i", source, "-map", "0", "-c", "copy", "-metadata:s:a:0", "title=Всё вместе",
                "-metadata:s:a:1", "title=Микрофон", "-metadata:s:a:1", "language=rus", path)  # fmt: skip
    tracks = add(client, path)["project"]["recording"]["audio_tracks"]
    assert [(track["title"], track["language"]) for track in tracks] == [
        ("Всё вместе", None),
        ("Микрофон", "rus"),
    ]


def test_recording_without_sound_is_accepted(client: TestClient, samples: Samples):
    project = add(client, samples.video("без звука.mp4", *H264, tracks=0))["project"]
    assert project["recording"]["audio_tracks"] == []
    assert checked(client, project["id"])["recording"]["damage"] == []


def test_refused_file_leaves_no_project(client: TestClient, tmp_path: Path):
    (text := tmp_path / "видео.mp4").write_text("не видео", encoding="utf-8")
    for path, code in ((text, "video_unfinished"), (tmp_path, "file_is_folder"), ("a.mp4", "file_invalid")):
        answer = client.post("/api/projects", json={"path": str(path)})
        assert answer.status_code == 400
        assert refusal(answer) == code
        assert answer.json()["error"]["details"]["path"] == str(path)
    missing = client.post("/api/projects", json={"path": str(tmp_path / "нет.mp4")})
    assert (missing.status_code, refusal(missing)) == (404, "file_not_found")
    assert client.get("/api/projects").json() == []


def test_same_recording_is_not_added_twice(client: TestClient, video: Path):
    first = add(client, video)["project"]["id"]
    again = add(client, video)
    assert (again["created"], again["project"]["id"]) == (False, first)
    copy = add(client, shutil.copy(video, video.with_name("копия.mp4")))
    assert (copy["created"], copy["project"]["id"]) == (False, first)
    assert copy["project"]["recording"]["path"] == str(video), "исходный файл на месте, менять путь незачем"
    assert len(client.get("/api/projects").json()) == 1


def test_several_recordings_at_once(client: TestClient, samples: Samples, video: Path):
    paths = [samples.video(f"запись {index}.mp4", seconds=5 + index) for index in range(4)]
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda path: add(client, path), [*paths, video, video, video]))
    assert sum(answer["created"] for answer in answers) == 5
    projects = client.get("/api/projects").json()
    assert {p["name"] for p in projects} == {"запись 0", "запись 1", "запись 2", "запись 3", video.stem}
    for project in projects:
        checked(client, project["id"])


# --- Повреждённые и оборванные записи -----------------------------------------------------------


def test_damage_is_reported_after_the_check(client: TestClient, samples: Samples):
    broken = samples.damaged("испорчена.mp4", samples.video("минута.mp4", seconds=60))
    project = checked(client, add(client, broken)["project"]["id"])
    assert project["recording"]["damage"], "запись открывается, но о сбое нужно предупредить"
    assert client.get(f"/api/projects/{project['id']}/video").status_code == 200


def test_damage_in_avi_is_reported_too(client: TestClient, samples: Samples):
    """FFmpeg о нём молчит, и пропажу видно только по оглавлению файла."""
    broken = samples.damaged("испорчена.avi", samples.video("минута.avi", *AVI, seconds=60))
    recording = checked(client, add(client, broken)["project"]["id"])["recording"]
    assert recording["duration_ms"] == pytest.approx(60_000, abs=200)
    (damage,) = recording["damage"]
    assert 25_000 < damage["start_ms"] < damage["end_ms"] < 40_000


@pytest.mark.parametrize(
    ("numbers", "seconds", "expected"),
    [
        ((10,), 60, [(20, 22)]),
        # Две части подряд и ещё одна вдали от них.
        ((5, 6, 20), 60, [(10, 14), (40, 42)]),
        # Сколько длилась последняя часть, узнать уже неоткуда.
        ((29,), 58, [(58, 58)]),
        ((), 60, []),
    ],
)
def test_check_steps_over_broken_parts(
    client: TestClient, samples: Samples, numbers: tuple[int, ...], seconds: int, expected: list
):
    """На такой части FFmpeg останавливается без ошибки, хотя следующие целы."""
    path = samples.minute_in_parts(f"сбой диска {numbers}.mp4", *numbers)
    recording = checked(client, add(client, path)["project"]["id"])["recording"]
    assert recording["duration_ms"] == pytest.approx(seconds * 1000, abs=100)
    assert recording["bit_rate"] == pytest.approx(path.stat().st_size * 8 / seconds, rel=0.01)
    places = [(damage["start_ms"] / 1000, damage["end_ms"] / 1000) for damage in recording["damage"]]
    assert places == [pytest.approx(place, abs=0.6) for place in expected]


@pytest.mark.parametrize("filler", [b"\0", b"\x55", b"\xff"], ids=["нули", "мусор", "единицы"])
@pytest.mark.parametrize(
    "lost", ["сектор диска", "вся часть", "всё, кроме заголовка", "одна дорожка", "конец оглавления"]
)
def test_part_skipped_by_ffmpeg_is_reported(client: TestClient, samples: Samples, lost: str, filler: bytes):
    """Чаще всего сбой оставляет нули. Такую часть FFmpeg пропускает и ничего об этом не говорит."""
    path = samples.minute_in_parts(f"сбой: {lost} {filler[0]}.mp4")
    found = fmp4.read(path)
    assert found is not None
    data, (start, following) = bytearray(path.read_bytes()), found.places[10:12]
    tables_end = data.index(b"mdat", start) - 4
    first, last = {
        "сектор диска": (start, start + 4096),
        "вся часть": (start, following),
        "всё, кроме заголовка": (start + 8, tables_end),
        "одна дорожка": (data.rindex(b"traf", start, tables_end) - 4, tables_end),
        "конец оглавления": (start + 150, tables_end),
    }[lost]
    data[first:last] = filler * (last - first)
    path.write_bytes(data)
    recording = checked(client, add(client, path)["project"]["id"])["recording"]
    assert recording["duration_ms"] == pytest.approx(60_000, abs=100)
    (damage,) = recording["damage"]
    # Об этой порче FFmpeg сообщает сам, но раньше, чем покажет последние кадры до неё.
    early_ms = 1_600 if lost == "конец оглавления" else 600
    assert 20_000 - early_ms <= damage["start_ms"] <= 20_600
    assert damage["end_ms"] == pytest.approx(22_000, abs=600), "дальше запись цела"


def test_part_lost_in_interrupted_recording_is_reported(client: TestClient, samples: Samples):
    """Указателя нет, поэтому после испорченной части FFmpeg не читает ничего."""
    path = samples.minute_in_parts("сбой за сбоем.mp4", 10)
    path.write_bytes(path.read_bytes()[: path.stat().st_size * 3 // 4])
    recording = checked(client, add(client, path)["project"]["id"])["recording"]
    assert recording["interrupted"]
    assert recording["duration_ms"] == pytest.approx(45_000, abs=2_000)
    (damage,) = recording["damage"]
    assert damage["start_ms"] == pytest.approx(20_000, abs=600)
    assert damage["end_ms"] == recording["duration_ms"]


@pytest.mark.parametrize("suffix", ["mkv", "mp4"])
def test_interrupted_recording_is_usable(client: TestClient, samples: Samples, suffix: str):
    cut = samples.interrupted(f"obs закрылся.{suffix}", samples.video("двадцать секунд.mkv", seconds=20))
    project = checked(client, add(client, cut)["project"]["id"])
    recording = project["recording"]
    assert (recording["interrupted"], recording["playable"]) == (True, False)
    assert recording["damage"] == []
    assert 10_000 < recording["duration_ms"] < 17_000


# --- Просмотр -----------------------------------------------------------------------------------


def test_video_is_served_from_any_place(client: TestClient, video: Path):
    url = f"/api/projects/{add(client, video)['project']['id']}/video"
    data = video.read_bytes()
    whole = client.get(url)
    assert (whole.status_code, whole.headers["accept-ranges"]) == (200, "bytes")
    assert whole.headers["content-type"] == "video/mp4"
    assert whole.headers["cache-control"] == "no-store", "куски записи не должны оседать в кэше браузера"
    assert whole.content == data
    part = client.get(url, headers={"Range": "bytes=1000-1999"})
    assert (part.status_code, part.content) == (206, data[1000:2000])
    assert part.headers["content-range"] == f"bytes 1000-1999/{len(data)}"
    assert client.get(url, headers={"Range": f"bytes={len(data)}-"}).status_code == 416


@pytest.mark.parametrize("name", ["старая.avi", "трансляция.ts", "трансляция.flv", "частями.mp4"])
def test_light_copy_is_made_on_the_fly(client: TestClient, samples: Samples, tmp_path: Path, name: str):
    codecs = {".avi": ("-c:v", "mpeg4", "-c:a", "libmp3lame"), ".mp4": (*H264, *AAC, *IN_PARTS)}
    project = add(client, samples.video(name, *codecs.get(Path(name).suffix, (*H264, *AAC))))["project"]
    assert project["recording"]["playable"] is False
    assert refusal(client.get(f"/api/projects/{project['id']}/video")) == "video_not_playable"

    answer = client.get(f"/api/projects/{project['id']}/preview", params={"start": 1})
    assert (answer.status_code, answer.headers["content-type"]) == (200, "video/x-matroska")
    copy = tmp_path / "просмотр.mkv"
    copy.write_bytes(answer.content)
    # Окно получит видео ровно с первой секунды, поэтому и осталось его на три секунды.
    shown = checked_copy(samples, copy)
    assert shown == pytest.approx(3.0, abs=0.35)


def checked_copy(samples: Samples, path: Path) -> float:
    """Длительность видео в лёгкой копии. В её заголовке длительности нет, считаются кадры."""

    args = ["-v", "error", "-count_frames", "-select_streams", "v:0", "-of", "csv=p=0"]
    done = run_tool(
        samples.tools.ffprobe,
        [*args, "-show_entries", "stream=codec_name,nb_read_frames", str(path)],
        timeout=30,
    )
    codec, frames = done.stdout.decode().strip().split(",")
    assert codec == "h264"
    return int(frames) / 10


def test_viewer_who_left_does_not_leave_ffmpeg_working(client: TestClient, samples: Samples):
    project = add(client, samples.long("долгая.avi", hours=1))["project"]
    checked(client, project["id"])
    with client.stream("GET", f"/api/projects/{project['id']}/preview") as answer:
        assert next(answer.iter_raw())
    assert_no_ffmpeg()


def assert_no_ffmpeg() -> None:
    deadline = time.monotonic() + 10
    while left := [p for p in psutil.Process().children(recursive=True) if "ffmpeg" in p.name()]:
        assert time.monotonic() < deadline, left
        time.sleep(0.05)


def test_hours_long_recording(client: TestClient, samples: Samples):
    path = samples.long("три часа.mkv")
    started = time.monotonic()
    project = add(client, path)["project"]
    assert time.monotonic() - started < 10, "добавление не должно зависеть от длины записи"
    assert project["recording"]["duration_ms"] == pytest.approx(3 * 3600_000, abs=60_000)
    done = checked(client, project["id"])
    assert done["recording"]["damage"] == []
    started = time.monotonic()
    with client.stream("GET", f"/api/projects/{project['id']}/preview", params={"start": 9000}) as answer:
        assert next(answer.iter_raw())
    assert time.monotonic() - started < 10, "просмотр с третьего часа начинается сразу"


# --- Перенос файла ------------------------------------------------------------------------------


def test_moved_recording_is_noticed_and_can_be_shown_again(client: TestClient, video: Path, tmp_path: Path):
    before = checked(client, add(client, video)["project"]["id"])
    project_id = before["id"]
    moved = tmp_path / "Архив" / "стрим.mp4"
    moved.parent.mkdir()
    shutil.move(video, moved)

    assert client.get("/api/projects").json()[0]["recording"]["missing"] is True
    answer = client.get(f"/api/projects/{project_id}/video")
    assert (answer.status_code, refusal(answer)) == (404, "source_missing")
    assert refusal(client.get(f"/api/projects/{project_id}/preview")) == "source_missing"

    found = client.post(f"/api/projects/{project_id}/relocate", json={"path": str(moved)}).json()
    assert (found["project"]["recording"]["missing"], found["others"]) == (False, 0)
    assert found["project"]["recording"] == {
        **before["recording"],
        "path": str(moved),
        "file_name": moved.name,
    }
    assert client.get(f"/api/projects/{project_id}/video").status_code == 200


def test_another_recording_is_not_accepted_instead(client: TestClient, samples: Samples, video: Path):
    project_id = checked(client, add(client, video)["project"]["id"])["id"]
    video.unlink()
    other = samples.video("другая.mp4", seconds=9)
    answer = client.post(f"/api/projects/{project_id}/relocate", json={"path": str(other)})
    assert refusal(answer) == "source_mismatch"
    assert client.get(f"/api/projects/{project_id}").json()["recording"]["path"] == str(video)


def test_repacked_recording_is_accepted(client: TestClient, samples: Samples, video: Path):
    """OBS умеет перекладывать MKV в MP4 и предлагает удалить исходный файл."""
    before = checked(client, add(client, video)["project"]["id"])
    project_id = before["id"]
    repacked = video.with_suffix(".mkv")
    samples.run("-i", video, "-c", "copy", repacked)
    video.unlink()
    answer = client.post(f"/api/projects/{project_id}/relocate", json={"path": str(repacked)})
    after = answer.json()["project"]["recording"]
    assert after["container"] == "mkv"
    assert after["version"] != before["recording"]["version"], "браузер не должен помнить прежний файл"
    assert checked(client, project_id)["recording"]["damage"] == []


def test_whole_moved_folder_is_found_by_one_file(client: TestClient, samples: Samples, tmp_path: Path):
    folder = tmp_path / "Записи"
    folder.mkdir()
    ids = []
    for index in range(3):
        copy = shutil.copy(samples.video(f"запись {index}.mp4", seconds=5 + index), folder)
        ids.append(checked(client, add(client, copy)["project"]["id"])["id"])
    (tmp_path / "диск").mkdir()
    moved = Path(shutil.move(folder, tmp_path / "диск"))
    (moved / "запись 2.mp4").write_bytes(b"\0" * (moved / "запись 2.mp4").stat().st_size)

    answer = client.post(f"/api/projects/{ids[0]}/relocate", json={"path": str(moved / "запись 0.mp4")})
    assert answer.json()["others"] == 1, "третий файл того же размера, но с другим содержимым — не та запись"
    missing = {p["id"]: p["recording"]["missing"] for p in client.get("/api/projects").json()}
    assert missing == {ids[0]: False, ids[1]: False, ids[2]: True}


def test_adding_moved_recording_revives_its_project(client: TestClient, video: Path, tmp_path: Path):
    project_id = checked(client, add(client, video)["project"]["id"])["id"]
    moved = shutil.move(video, tmp_path / "новое место.mp4")
    answer = add(client, moved)
    assert (answer["created"], answer["project"]["id"]) == (False, project_id)
    assert answer["project"]["recording"]["path"] == str(moved)
    assert answer["project"]["recording"]["missing"] is False


def test_file_replaced_by_another_one_is_missing(client: TestClient, samples: Samples, video: Path):
    """OBS может перезаписать файл с тем же именем: в проекте не должна оказаться чужая запись."""
    project_id = add(client, video)["project"]["id"]
    shutil.copy(samples.video("другая.mp4", seconds=9), video)
    assert client.get(f"/api/projects/{project_id}").json()["recording"]["missing"] is True
    assert add(client, video)["created"] is True


# --- Переименование и удаление ------------------------------------------------------------------


def test_rename_and_open(client: TestClient, video: Path):
    project = add(client, video)["project"]
    url = f"/api/projects/{project['id']}"
    assert client.patch(url, json={"name": "  Лучший стрим  "}).json()["name"] == "Лучший стрим"
    for name in ("", "   ", "x" * 201):
        assert client.patch(url, json={"name": name}).status_code == 422
    assert project["last_opened_at"] is None
    assert client.post(f"{url}/open").json()["last_opened_at"] is not None
    assert client.get(url).json()["name"] == "Лучший стрим"


def test_deleting_project_keeps_the_recording(client: TestClient, context, video: Path):
    project_id = add(client, video)["project"]["id"]
    checked(client, project_id)
    with context.db.session() as session:
        source = session.get_one(Project, project_id).sources[0]
        session.add(
            Clip(project_id=project_id, source_video_id=source.id, event_type=EventType.LAUGHTER,
                 title="Клип", start_ms=0, end_ms=1000, event_ms=500, score=50)
        )  # fmt: skip
    before = video.read_bytes()
    assert client.delete(f"/api/projects/{project_id}").status_code == 204
    assert client.get("/api/projects").json() == []
    assert video.read_bytes() == before
    assert list(context.paths.covers.iterdir()) == []
    assert refusal(client.get(f"/api/projects/{project_id}")) == "project_not_found"


def test_project_is_deleted_even_while_its_cover_is_being_read(client: TestClient, context, video: Path):
    project_id = add(client, video)["project"]["id"]
    with (context.paths.covers / f"{project_id}.jpg").open("rb"):
        assert client.delete(f"/api/projects/{project_id}").status_code == 204
    assert client.get("/api/projects").json() == []


def test_number_of_deleted_project_goes_to_nobody_else(client: TestClient, video: Path):
    """По номеру окно помнит место просмотра и показанные кадры: у новой записи всё это должно быть своё."""
    first = add(client, video)["project"]["id"]
    client.delete(f"/api/projects/{first}")
    assert add(client, video)["project"]["id"] > first


def test_deleting_project_stops_its_check(client: TestClient, samples: Samples):
    project_id = add(client, samples.long("долгая.avi", hours=1))["project"]["id"]
    assert client.delete(f"/api/projects/{project_id}").status_code == 204
    assert_no_ffmpeg()


def test_unknown_project_is_not_found(client: TestClient):
    for request in ("GET ", "GET /cover", "GET /video", "GET /preview", "POST /open", "DELETE "):
        method, path = request.split(" ")
        answer = client.request(method, f"/api/projects/999{path}")
        assert answer.status_code == 404, request
    assert client.get("/api/projects/..%2F..%2Fetc%2Fpasswd").status_code in (404, 422)
    assert refusal(client.post("/api/jobs/999/cancel")) == "job_not_found"


def test_without_ffmpeg_the_reason_is_clear(client: TestClient, context, video: Path, monkeypatch):
    monkeypatch.setattr(context.projects, "_found_tools", None)
    answer = client.post("/api/projects", json={"path": str(video)})
    assert (answer.status_code, refusal(answer)) == (503, "ffmpeg_missing")


# --- Проверка, прерванная закрытием приложения --------------------------------------------------


def test_cancelled_check_continues_from_the_same_place(client: TestClient, context, samples: Samples):
    project = add(client, samples.long("долгая.avi", hours=1))["project"]
    job = project["check"]["id"]
    cancelled = client.post(f"/api/jobs/{job}/cancel").json()
    if cancelled["status"] == JobStatus.COMPLETED:
        pytest.skip("компьютер проверил запись быстрее, чем пришла отмена")
    assert cancelled["status"] == JobStatus.CANCELLED
    assert client.get(f"/api/projects/{project['id']}").json()["check"]["status"] == JobStatus.CANCELLED
    resumed = client.post(f"/api/jobs/{job}/resume").json()
    assert resumed["status"] in (JobStatus.QUEUED, JobStatus.RUNNING)
    assert resumed["progress"] >= cancelled["progress"]
    assert checked(client, project["id"])["recording"]["damage"] == []


def test_closing_during_the_last_step_does_not_invent_damage(
    client: TestClient, context, samples: Samples, monkeypatch
):
    """Закрытие прервало FFprobe, пока он искал конец записи. Это не значит, что конца нет."""
    searching = threading.Event()

    def interrupted(*_: object) -> bool:
        searching.set()
        while context.jobs._open:
            time.sleep(0.01)
        return False

    monkeypatch.setattr("mexedit.jobs.check.reaches", interrupted)
    path = samples.video("без звука.mp4", *H264, "-g", "600", tracks=0, seconds=60)
    project_id = add(client, path)["project"]["id"]
    assert searching.wait(LIMIT_S)
    context.jobs.stop()
    project = client.get(f"/api/projects/{project_id}").json()
    assert (project["check"]["status"], project["recording"]["damage"]) == ("queued", [])
