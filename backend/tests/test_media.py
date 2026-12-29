"""Чтение видеофайлов: сведения, отказы, повреждения."""

from __future__ import annotations

import subprocess
import time
from fractions import Fraction
from itertools import chain, product
from pathlib import Path

import pytest

from mexedit.core.errors import AppError
from mexedit.media import avi, flv, fmp4, matroska
from mexedit.media.preview import take_cover, window_can_play
from mexedit.media.probe import _fps, _Stream, has_sound, probe
from mexedit.media.scan import WARM_UP_MS, Damage, Scan, reaches, scan_args
from mexedit.media.seek import open_at
from mexedit.media.source import open_source
from samples import AAC, AVI, H264, IN_PARTS, Samples

# --- Сведения о записи --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "codecs", "container", "video", "audio", "playable"),
    [
        ("обычная.mp4", (*H264, *AAC), "mp4", "h264", "aac", True),
        ("обычная.mkv", (*H264, *AAC), "mkv", "h264", "aac", True),
        ("обычная.mov", (*H264, "-c:a", "pcm_s16le"), "mov", "h264", "pcm_s16le", True),
        ("частями.mp4", (*H264, *AAC, *IN_PARTS), "fmp4", "h264", "aac", False),
        ("частями.mov", (*H264, *AAC, *IN_PARTS), "fmov", "h264", "aac", False),
        ("старая.avi", ("-c:v", "mpeg4", "-c:a", "libmp3lame"), "avi", "mpeg4", "mp3", False),
        ("трансляция.flv", (*H264, *AAC), "flv", "h264", "aac", False),
        ("трансляция.ts", (*H264, *AAC), "ts", "h264", "aac", False),
        ("windows.wmv", ("-c:v", "wmv2", "-c:a", "wmav2"), "wmv", "wmv2", "wmav2", False),
        ("объёмный звук.mkv", (*H264, "-c:a", "ac3"), "mkv", "h264", "ac3", False),
        (
            "новый кодек.mp4",
            ("-c:v", "libx265", "-preset", "ultrafast", "-x265-params", "log-level=error", *AAC),
            "mp4", "hevc", "aac", True,
        ),
    ],
)  # fmt: skip
def test_reads_every_format(samples: Samples, caplog, name, codecs, container, video, audio, playable):
    path = samples.video(name, *codecs)
    info = probe(samples.tools, path)
    assert (info.container, info.video_codec, info.audio_codec) == (container, video, audio)
    assert (info.width, info.height, info.fps, info.audio_track_count) == (320, 180, 10, 1)
    assert info.duration_ms == pytest.approx(4000, abs=150)
    assert not info.interrupted
    assert window_can_play(container, video, audio, interrupted=False) is playable
    with caplog.at_level("INFO"):
        cover = take_cover(samples.tools, path, info)
    assert cover is not None
    assert cover.startswith(b"\xff\xd8")
    assert not caplog.messages, "кадр получается с первого раза"


def test_recording_without_sound(samples: Samples):
    info = probe(samples.tools, samples.video("без звука.mp4", *H264, tracks=0))
    assert (info.audio_codec, info.audio_track_count) == (None, 0)


def test_all_sound_tracks_are_counted(samples: Samples):
    info = probe(samples.tools, samples.video("микрофон отдельно.mkv", tracks=3))
    assert info.audio_track_count == 3


def test_turned_phone_video_has_the_size_the_viewer_sees(samples: Samples, tmp_path: Path):
    turned = tmp_path / "телефон.mp4"
    samples.run("-display_rotation", "90", "-i", samples.video("обычная.mp4"), "-c", "copy", turned)
    info = probe(samples.tools, turned)
    assert (info.width, info.height) == (180, 320)


def test_cover_art_is_not_mistaken_for_the_video(samples: Samples, tmp_path: Path):
    picture, album = tmp_path / "обложка.jpg", tmp_path / "альбом.mp4"
    samples.run("-f", "lavfi", "-i", "testsrc2=size=64x64:duration=1", "-frames:v", "1", picture)
    video = samples.video("обычная.mp4")
    samples.run("-i", picture, "-i", video, "-map", "0", "-map", "1", "-c", "copy",
                "-disposition:v:0", "attached_pic", album)  # fmt: skip
    assert probe(samples.tools, album).width == 320


@pytest.mark.parametrize(
    ("nominal", "average", "expected"),
    [
        ("60/1", "60/1", Fraction(60)),
        ("60000/1001", "60000/1001", Fraction(60000, 1001)),
        # OBS пропустил немного кадров: запись всё равно рассчитана на 60.
        ("60/1", "272793600/4546613", Fraction(60)),
        # Переменная частота: вместо расчётной в файле шаг времени.
        ("90000/1", "2997/100", Fraction(2997, 100)),
        ("240/1", "30/1", Fraction(30)),
        ("30/1", "0/0", Fraction(30)),
        ("0/0", "0/0", Fraction(0)),
        ("мусор", "", Fraction(0)),
    ],
)
def test_frame_rate(nominal: str, average: str, expected: Fraction):
    assert _fps(_Stream(r_frame_rate=nominal, avg_frame_rate=average)) == expected


# --- Отказы -------------------------------------------------------------------------------------


def refuse(samples: Samples, path: Path | str) -> str:
    with pytest.raises(AppError) as caught:
        probe(samples.tools, open_source(path).path)
    return caught.value.code


def test_every_refusal_names_its_reason(samples: Samples, tmp_path: Path):
    video = samples.video("обычная.mp4")
    files = {
        name: tmp_path / name for name in ("пустой.mp4", "текст.mkv", "звук.mp4", "звук.mp3", "кадр.png")
    }
    files["пустой.mp4"].write_bytes(b"")
    files["текст.mkv"].write_text("это не видео " * 1000, encoding="utf-8")
    samples.run("-i", video, "-vn", "-c", "copy", files["звук.mp4"])
    samples.run("-i", video, "-vn", files["звук.mp3"])
    samples.run("-i", video, "-frames:v", "1", files["кадр.png"])
    (cut := tmp_path / "оборван.mp4").write_bytes(video.read_bytes()[:-3000])

    assert refuse(samples, files["пустой.mp4"]) == "file_empty"
    assert refuse(samples, files["текст.mkv"]) == "video_unreadable"
    assert refuse(samples, files["звук.mp4"]) == "video_no_picture"
    assert refuse(samples, files["звук.mp3"]) == "video_format_unsupported"
    assert refuse(samples, files["кадр.png"]) == "video_format_unsupported"
    assert refuse(samples, cut) == "video_unfinished"
    assert refuse(samples, tmp_path) == "file_is_folder"
    assert refuse(samples, tmp_path / "нет такого.mp4") == "file_not_found"
    for path in ("", "видео.mp4", "\0", "\\\\.\\PhysicalDrive0", "\\\\?\\C:\\видео.mp4"):
        assert refuse(samples, path) == "file_invalid", path


@pytest.mark.parametrize("suffix", [".mp4", ".mkv", ".m3u8", ".ffconcat"])
def test_playlist_cannot_make_ffmpeg_open_other_files(samples: Samples, tmp_path: Path, suffix: str):
    """Такой файл прислал бы злоумышленник: он ссылается на чужие файлы и адреса в сети."""
    target = samples.video("обычная.mp4").as_posix()
    playlists = (
        f"#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\nfile:{target}\n#EXT-X-ENDLIST\n",
        f"ffconcat version 1.0\nfile 'file:{target}'\n",
        "#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\nhttp://127.0.0.1:9/x.ts\n#EXT-X-ENDLIST\n",
    )
    for number, text in enumerate(playlists):
        path = tmp_path / f"{number}{suffix}"
        path.write_text(text, encoding="utf-8")
        assert refuse(samples, path) in ("video_format_unsupported", "video_unreadable", "video_unfinished")


# --- Оборванные записи --------------------------------------------------------------------------


@pytest.mark.parametrize("suffix", ["mkv", "flv", "avi", "mp4"])
def test_interrupted_recording_gets_its_real_duration(samples: Samples, suffix: str):
    whole = samples.video(f"двадцать секунд.{suffix}", seconds=20)
    assert not probe(samples.tools, whole).interrupted
    cut = samples.interrupted(f"obs закрылся.{suffix}", whole)
    info = probe(samples.tools, cut)
    assert info.interrupted
    assert 10_000 < info.duration_ms < 17_000
    assert take_cover(samples.tools, cut, info)
    result = scan(samples, cut)
    assert result.damage == [], result.last_error


@pytest.mark.parametrize("suffix", ["mkv", "flv"])
def test_finished_recording_cut_while_copying_is_interrupted_too(
    samples: Samples, tmp_path: Path, suffix: str
):
    whole = samples.video(f"двадцать секунд.{suffix}", seconds=20).read_bytes()
    cut = tmp_path / f"не докопирован.{suffix}"
    cut.write_bytes(whole[: len(whole) // 2])
    info = probe(samples.tools, cut)
    assert info.interrupted
    assert info.duration_ms < 14_000, "в заголовке осталось 20 секунд, но их в файле уже нет"


@pytest.mark.parametrize(
    "content", [b"", b"\x1a\x45\xdf\xa3", b"\x1a\x45\xdf\xa3" + b"\x00" * 100, b"\xff" * 100]
)
def test_garbage_does_not_break_the_search_for_the_end(tmp_path: Path, content: bytes):
    path = tmp_path / "мусор"
    path.write_bytes(content)
    assert matroska.interrupted_at(path) is None
    assert flv.measure(path) is None
    assert fmp4.read(path) is None


# --- MP4, записанный частями --------------------------------------------------------------------


@pytest.fixture(scope="module")
def parts(samples: Samples) -> Path:
    """Минута двухсекундными частями, с двумя дорожками звука и B-кадрами, как у OBS."""
    return samples.video("частями.mp4", *H264, "-bf", "2", *AAC, *IN_PARTS, seconds=60, tracks=2)


def test_file_in_parts_is_understood_without_reading_it_whole(samples: Samples, parts: Path):
    found = fmp4.read(parts)
    assert found is not None
    assert (found.duration_ms, found.interrupted, found.cut_at) == (
        pytest.approx(60_000, abs=100),
        False,
        None,
    )
    assert found.begins == [pytest.approx(2_000 * number, abs=1) for number in range(30)]
    assert (found.broken(0, 60_000), found.after_hole(0)) == ([], None)
    # Обычный MP4 сюда не относится, даже если его оглавление стоит в начале.
    assert fmp4.read(samples.video("минута.mp4", seconds=60)) is None


@pytest.mark.parametrize(
    ("place", "seconds", "interrupted"),
    [
        ("начало части", 22, False),
        ("заголовок части", 22, True),
        # На оборванном оглавлении FFmpeg отказывается от всей записи.
        ("середина оглавления", 22, True),
        ("конец оглавления", 22, True),
        ("заголовок данных", 22, True),
        ("начало данных", 22, True),
        ("середина данных", 23, True),
        ("конец данных", 24, True),
    ],
)
@pytest.mark.parametrize("tail", [b"", bytes(50_000)], ids=["обрыв", "нули"])
def test_recording_in_parts_survives_a_cut_anywhere(
    samples: Samples, parts: Path, tmp_path: Path, place: str, seconds: int, interrupted: bool, tail: bytes
):
    """Нули остаются в конце файла, когда отключилось питание: место занято, а данные не дошли до диска."""
    found = fmp4.read(parts)
    assert found is not None
    start, following = found.places[11:13]
    data = parts.read_bytes()
    body = data.index(b"mdat", start) + 4
    places = {
        "начало части": start,
        "заголовок части": start + 5,
        "середина оглавления": (start + body) // 2,
        "конец оглавления": body - 8,
        "заголовок данных": body - 3,
        "начало данных": body,
        "середина данных": (body + following) // 2,
        "конец данных": following - 1,
    }
    cut = tmp_path / "obs закрылся.mp4"
    cut.write_bytes(data[: places[place]] + tail)
    info = probe(samples.tools, cut)
    assert (info.container, info.interrupted) == ("fmp4", interrupted or bool(tail))
    # С нулями последняя часть выглядит целой, хотя данных в ней нет.
    assert info.duration_ms == pytest.approx(seconds * 1000, abs=2_100 if tail else 900)
    assert take_cover(samples.tools, cut, info)
    result = scan(samples, cut)
    assert 21_000 < result.position_ms < 24_500
    assert result.damage == [], result.last_error


def test_hybrid_recording_is_readable_after_a_crash(samples: Samples, tmp_path: Path):
    """«Гибридный MP4» из OBS становится обычным файлом в самом конце, а до тех пор пишется частями."""
    flags = f"{IN_PARTS[1]}+default_base_moof+skip_trailer"
    data = samples.video(
        "гибридный.mp4", *H264, "-bf", "2", *AAC, "-movflags", flags, seconds=20
    ).read_bytes()
    tracks = data.index(b"moov") - 4
    # Место под заголовок, который потом закрыл бы всё написанное одним блоком.
    reserved = (16).to_bytes(4) + b"free" + bytes(8)
    path = tmp_path / "obs закрылся.mp4"
    path.write_bytes(data[:tracks] + reserved + data[tracks : len(data) * 3 // 4])
    info = probe(samples.tools, path)
    assert (info.container, info.interrupted) == ("fmp4", True)
    assert info.duration_ms == pytest.approx(15_000, abs=1_500)
    assert take_cover(samples.tools, path, info)
    assert scan(samples, path).damage == []


def test_hole_is_found_even_if_the_sound_before_it_runs_late(samples: Samples):
    """Последний звуковой кадр целой части часто кончается уже после начала следующей."""
    found = fmp4.read(samples.minute_in_parts("сбой в середине.mp4", 10, 11, 20, 28, 29))
    assert found is not None
    for moment_ms in (0, 19_500, 20_000, 20_015, 22_000):
        assert found.after_hole(moment_ms) == 24_000
    assert found.after_hole(24_000) == 42_000
    for moment_ms in (42_000, 55_900, 56_000, 58_000, 60_000):
        assert found.after_hole(moment_ms) is None, "после них целых частей нет"


def test_index_with_gaps_is_not_trusted(samples: Samples, parts: Path, tmp_path: Path):
    """FFmpeg молча пропустил бы части, которых нет в указателе."""
    found = fmp4.read(parts)
    assert found is not None
    places = found.places
    data = parts.read_bytes()
    body = data[: data.rindex(b"mfra") - 4]
    path = tmp_path / "неполный указатель.mp4"
    for listed in (places[::2], places[1:], places[:-1], places[:1]):
        rows = b"".join(bytes(4) + place.to_bytes(4) + b"\1\1\1" for place in listed)
        table = (24 + len(rows)).to_bytes(4) + b"tfra" + bytes(4) + (1).to_bytes(4) + bytes(4)
        table += len(listed).to_bytes(4) + rows
        size = 8 + len(table) + 16
        index = size.to_bytes(4) + b"mfra" + table + (16).to_bytes(4) + b"mfro" + bytes(4) + size.to_bytes(4)
        path.write_bytes(body + index)
        again = fmp4.read(path)
        assert again is not None
        assert (again.places, again.duration_ms, again.interrupted) == ([], found.duration_ms, False)


def test_no_number_in_the_tables_breaks_the_reading_of_parts(samples: Samples, tmp_path: Path):
    """Испорченное оглавление обещает миллиарды кадров, блоки длиной в терабайт и записи на тысячи лет."""
    whole = samples.video("четыре секунды частями.mp4", *H264, *AAC, *IN_PARTS)
    data = whole.read_bytes()
    found = fmp4.read(whole)
    assert found is not None
    path = tmp_path / "испорчен.mp4"
    path.write_bytes(data)
    tables = [range(start, data.index(b"mdat", start)) for start in found.places]
    places = [*range(found.places[0]), *chain(*tables), *range(data.rindex(b"mfra") - 4, len(data) - 4)]
    started = time.monotonic()
    with path.open("r+b", buffering=0) as file:
        for place, value in product(places, (b"\xff" * 4, bytes(4))):
            file.seek(place)
            file.write(value)
            broken = fmp4.read(path)
            assert broken is None or 0 < broken.duration_ms < 30 * 24 * 3600_000, place
            assert broken is None or broken.places or broken.after_hole(0) is None, place
            file.seek(place)
            file.write(data[place : place + 4])
    assert (time.monotonic() - started) / len(places) < 0.05, "разбор не должен зависеть от обещаний файла"


# --- Повреждения --------------------------------------------------------------------------------


def scan(samples: Samples, path: Path, start_ms: int = 0) -> Scan:
    """Проверка целиком, с тем же итогом, что и в приложении."""
    info = probe(samples.tools, path)
    opening = open_at(path, info.container, max(0, start_ms - WARM_UP_MS), interrupted=info.interrupted)
    parts = fmp4.read(path)
    contents = parts or avi.read(path)
    result = Scan(info.duration_ms, start_ms, contents=contents, origin_ms=opening.start_ms)
    command = [str(samples.tools.ffmpeg), *scan_args(opening, sound=has_sound(info.audio_codec))]
    done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
    list(result.read(done.stdout.decode("utf-8", "replace").splitlines()))
    last_ms = result.missing_from()
    end_lost = last_ms is not None and not reaches(samples.tools, path, last_ms, parts)
    duration_ms = result.finish(interrupted=info.interrupted, end_lost=end_lost)
    assert duration_ms == pytest.approx(info.duration_ms, abs=600 if info.interrupted else 0)
    return result


@pytest.mark.parametrize("suffix", ["mp4", "mkv", "mov", "avi", "flv", "ts"])
def test_damage_is_noticed_in_every_container(samples: Samples, suffix: str):
    whole = samples.video(f"минута.{suffix}", *(AVI if suffix == "avi" else ()), seconds=60)
    healthy = scan(samples, whole)
    assert healthy.damage == [], healthy.last_error
    assert healthy.position_ms == pytest.approx(60_000, abs=1_000)

    places = scan(samples, samples.damaged(f"испорчена.{suffix}", whole)).damage
    assert places, "сбой в середине файла не замечен"
    assert 20_000 < places[0].start_ms < 40_000
    assert places[-1].end_ms < 50_000


@pytest.mark.parametrize("large", [False, True], ids=["обычный", "большой"])
def test_lost_frames_of_avi_are_found_by_its_index(samples: Samples, large: bool):
    """FFmpeg обходит испорченный кусок молча, а время после него считает неверно."""
    whole = samples.video("минута.avi", *AVI, seconds=60)
    if large:
        whole = samples.large_avi("большой.avi", whole)
        assert avi.read(whole) is not None
    assert scan(samples, whole).damage == []

    broken = samples.damaged(f"две дыры {large}.avi", whole, 0.2, 0.7)
    result = scan(samples, broken)
    first, second = result.damage
    assert (first.start_ms, first.end_ms) == pytest.approx((10_000, 13_200), abs=1_000)
    assert (second.start_ms, second.end_ms) == pytest.approx((42_300, 45_600), abs=1_000)
    assert result.position_ms == pytest.approx(60_000, abs=1_000)
    # Продолжение прерванной проверки приводит туда же.
    (continued,) = scan(samples, broken, start_ms=30_000).damage
    assert continued.start_ms == pytest.approx(second.start_ms, abs=500)
    assert continued.end_ms == pytest.approx(second.end_ms, abs=500)


def test_frames_skipped_while_recording_are_not_damage(samples: Samples):
    path = samples.folder / "с пропусками.avi"
    dropping = ("-bsf:v", r"noise=drop=eq(mod(n\,7)\,3)")
    samples.run("-i", samples.video("минута.avi", *AVI, seconds=60), "-c", "copy", *dropping, path)
    frames = avi.read(path)
    assert frames is not None
    assert 50 < frames.places.count(0) < 100
    assert scan(samples, path).damage == []


def test_wrong_index_of_avi_is_not_trusted(samples: Samples, tmp_path: Path):
    """Иначе целая запись показалась бы повреждённой вся."""
    data = bytearray(samples.video("четыре секунды.avi", *AVI).read_bytes())
    rows = data.rindex(b"idx1") + 8
    data[rows + 12 : rows + 16] = bytes(4)
    path = tmp_path / "первый кадр пуст.avi"
    path.write_bytes(data)
    frames = avi.read(path)
    assert frames is not None
    assert frames.broken(0, 4_000) == []

    for row in range(rows, len(data) - 15, 16):
        place = int.from_bytes(data[row + 8 : row + 12], "little")
        data[row + 8 : row + 12] = (place + 2).to_bytes(4, "little")
    path.write_bytes(data)
    assert avi.read(path) is None


def test_no_number_in_the_tables_breaks_the_reading_of_avi(samples: Samples, tmp_path: Path):
    whole = samples.video("четыре секунды.avi", *AVI)
    for path in (whole, samples.large_avi("четыре секунды, большой.avi", whole)):
        data = path.read_bytes()
        index = data.rindex(b"idx1") if path == whole else data.rindex(b"ix00")
        copy = tmp_path / path.name
        copy.write_bytes(data)
        with copy.open("r+b", buffering=0) as file:
            for place, value in product([*range(400), *range(index, index + 60)], (b"\xff" * 4, bytes(4))):
                file.seek(place)
                file.write(value)
                if frames := avi.read(copy):
                    assert all(0 <= start < end for start, end in frames.broken(0, 4_000)), place
                file.seek(place)
                file.write(data[place : place + 4])


@pytest.mark.parametrize("suffix", ["mp4", "flv", "ts"])
def test_scan_can_start_from_the_middle(samples: Samples, suffix: str):
    result = scan(samples, samples.video(f"минута.{suffix}", seconds=60), start_ms=30_000)
    assert result.position_ms == pytest.approx(60_000, abs=1_000)
    assert result.damage == [], result.last_error


@pytest.mark.parametrize(
    ("name", "drop"),
    [
        ("звук пропал до начала записи.mkv", ("-bsf:a", "noise=drop=1")),
        ("звук короче картинки.mkv", ("-bsf:a", r"noise=drop=gt(pts*tb\,30)")),
        ("картинка короче звука.mkv", ("-bsf:v", r"noise=drop=gt(pts*tb\,30)")),
    ],
)
def test_tracks_of_different_length_are_not_damage(samples: Samples, name: str, drop: tuple[str, str]):
    path = samples.folder / name
    samples.run("-i", samples.video("минута.mkv", seconds=60), "-map", "0", "-c", "copy", *drop, path)
    result = scan(samples, path)
    assert result.damage == [], result.last_error
    assert reaches(samples.tools, path, 55_000)
    assert not reaches(samples.tools, path, 65_000)


def test_end_of_recording_is_found_every_time(samples: Samples):
    """FFprobe в Windows отвечал по-разному: примерно в 8 случаях из 100 данных в конце «не было»."""
    path = samples.video("минута.mkv", seconds=60)
    assert [reaches(samples.tools, path, 55_000) for _ in range(25)] == [True] * 25


def test_failure_of_ffprobe_is_not_a_lost_end(samples: Samples, tmp_path: Path):
    path = tmp_path / "не открывается.mp4"
    path.write_bytes(b"x" * 10_000)
    assert reaches(samples.tools, path, 1_000)


def test_picture_without_sound_and_with_rare_key_frames_is_not_damage(samples: Samples):
    path = samples.video("без звука.mp4", *H264, "-g", "600", tracks=0, seconds=60)
    result = scan(samples, path)
    assert result.position_ms < 10_000, "ключевой кадр в этой записи один, и он в самом начале"
    assert result.damage == [], result.last_error


def test_file_without_its_end_is_damaged(samples: Samples):
    whole = samples.folder / "оглавление в начале.mp4"
    minute = samples.video("минута.mp4", seconds=60)
    samples.run("-i", minute, "-c", "copy", "-movflags", "+faststart", whole)
    data = whole.read_bytes()
    cut = samples.folder / "не докопирован.mp4"
    cut.write_bytes(data[: len(data) // 2])
    (damage,) = scan(samples, cut).damage
    assert 20_000 < damage.start_ms < 40_000
    assert damage.end_ms == pytest.approx(60_000, abs=500)


def test_unknown_sound_does_not_stop_the_scan(samples: Samples):
    data = samples.video("минута.mkv", seconds=60).read_bytes()
    path = samples.folder / "неизвестный звук.mkv"
    assert data.count(b"A_AAC") == 1
    path.write_bytes(data.replace(b"A_AAC", b"A_NEW"))
    info = probe(samples.tools, path)
    assert info.audio_track_count == 1
    assert not has_sound(info.audio_codec)
    assert scan(samples, path).damage == []


def output(*steps: float | str) -> list[str]:
    """Вывод FFmpeg: числа — время проверенных кадров в секундах."""
    return [step if isinstance(step, str) else f"checked={step:g}" for step in steps]


ERROR = "[aac @ 0x55] [error] channel element 0.0 is not allocated"


def test_errors_are_placed_between_the_nearest_marks():
    result = Scan(100_000)
    assert list(result.read(output(10, 20, ERROR, ERROR, 30, 99))) == [10_000, 20_000, 30_000, 99_000]
    assert result.damage == [Damage(start_ms=20_000, end_ms=30_000)]
    assert result.finish(interrupted=False) == 100_000
    assert len(result.damage) == 1


def test_hole_in_the_data_belongs_to_the_damage():
    """Ошибка чтения приходит раньше, чем раскодируются последние кадры перед ней."""
    result = Scan(100_000)
    list(result.read(output(10, "[matroska @ 0x1] [error] 0x00 at pos 7 invalid", 10.5, 16, 16.5)))
    assert result.damage == [Damage(start_ms=10_000, end_ms=16_000)]


def test_close_failures_are_one_place_and_distant_are_not():
    result = Scan(120_000)
    list(result.read(output(10, ERROR, 20, 30, ERROR, 40, 100, ERROR, 110)))
    assert [(d.start_ms, d.end_ms) for d in result.damage] == [(10_000, 40_000), (100_000, 110_000)]


@pytest.mark.parametrize(
    ("steps", "place"),
    [
        ((10, 19.5, 22, 22.5, 50), (20_000, 22_000)),
        # Ошибки рядом с испорченной частью расширяют место, но не сужают его.
        ((10, 19.5, ERROR, 22, 22.5, 50), (19_500, 22_000)),
        ((10, 20.5, ERROR, 21.6, 50), (20_000, 22_000)),
        ((10, 19.5, 22, ERROR, 23.5, 50), (20_000, 23_500)),
    ],
)
def test_broken_part_and_errors_around_it_are_one_place(samples: Samples, steps, place: tuple[int, int]):
    parts = fmp4.read(samples.minute_in_parts("сбой в части.mp4", 10))
    assert parts is not None
    result = Scan(60_000, contents=parts)
    list(result.read(output(*steps)))
    result.finish(interrupted=False)
    assert [(damage.start_ms, damage.end_ms) for damage in result.damage] == [place]


def test_marks_and_errors_may_share_a_line():
    """Их печатают разные потоки FFmpeg, и строка иногда рвётся посередине."""
    result = Scan(100_000)
    list(
        result.read(["checked=10", "[h264 @ 0x55] checked=11", "[error] no frame!checked=12.5", "checked=13"])
    )
    assert result.damage == [Damage(start_ms=11_000, end_ms=12_500)]


def test_torn_remark_about_the_output_is_not_damage():
    """Замечание, которое не относится к записи, узнаётся по началу, а отметка бывает сразу за ним."""
    result = Scan(100_000)
    list(
        result.read(["checked=10", "[null @ 0x55] checked=11", "[error] invalid dts: 250 >= 0", "checked=13"])
    )
    assert result.damage == []
    list(result.read(["checked=20", "[aac @ 0x55] [warning] checked=21", "corrupt frame", "checked=23"]))
    assert result.damage == [Damage(start_ms=21_000, end_ms=23_000)]


def test_lost_end_is_damage():
    result = Scan(52_000)
    list(result.read(output(10, 50)))
    assert result.missing_from() is None, "дорожки расходятся на пару секунд, это обычно"
    result = Scan(100_000)
    list(result.read(output(10, 50)))
    assert result.missing_from() == 95_000
    result.finish(interrupted=False, end_lost=True)
    assert result.damage == [Damage(start_ms=50_000, end_ms=100_000)]


def test_impossible_time_is_ignored():
    result = Scan(100_000)
    marks = output(10, "checked=inf", "checked=-0.02", "checked=1e+09", "checked=", 20)
    assert list(result.read(marks)) == [10_000, 20_000]


def test_torn_end_of_interrupted_recording_is_not_damage():
    result = Scan(93_000)
    torn = "[matroska @ 0x1] [error] File ended prematurely"
    list(result.read(output(10, ERROR, 20, 90, torn, 96, 97)))
    assert result.finish(interrupted=True) == 97_000
    assert result.damage == [Damage(start_ms=10_000, end_ms=20_000)]


def test_continued_check_does_not_count_its_own_first_errors():
    result = Scan(100_000, start_ms=60_000, origin_ms=58_000)
    lines = output(ERROR, 0.5, ERROR, 1.5, 2, "[null @ 0x1] [error] Application provided invalid dts", 20)
    assert list(result.read(lines)) == [78_000], "первые две секунды повторяют уже проверенное"
    assert result.damage == []


def test_continued_check_notices_that_nothing_is_read_any_more():
    result = Scan(100_000, start_ms=60_000, origin_ms=58_000)
    assert list(result.read(output(ERROR, ERROR))) == []
    result.finish(interrupted=False)
    assert result.damage == [Damage(start_ms=60_000, end_ms=100_000)]
