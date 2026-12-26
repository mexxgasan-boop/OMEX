"""Чтение записи с нужного места: точно, быстро и в любом контейнере."""

from __future__ import annotations

import array
import re
import subprocess
from pathlib import Path

import pytest

from mexedit.media import flv, matroska, seek
from mexedit.media.probe import probe
from mexedit.media.seek import Opening, open_at
from samples import AAC, H264, IN_PARTS, Samples

FLASH_MS = 30_000
"""В этот миг чёрный экран становится белым, а тишина — звуком."""


@pytest.fixture(scope="module")
def flash(samples: Samples) -> Path:
    path = samples.folder / "вспышка.mkv"
    white = "color=white:size=320x180:rate=10:duration=30"
    samples.run(
        *("-f", "lavfi", "-i", "color=black:size=320x180:rate=10:duration=30", "-f", "lavfi", "-i", white),
        *(
            "-f",
            "lavfi",
            "-i",
            "aevalsrc=if(gte(t\\,30)\\,0.5*sin(2765*t)\\,0):duration=60:sample_rate=44100",
        ),
        *("-filter_complex", "[0][1]concat[v]", "-map", "[v]", "-map", "2", *H264, "-g", "50", *AAC, path),
    )
    return path


def starts(samples: Samples, opening: Opening, start_ms: int) -> tuple[float, float]:
    """Через сколько миллисекунд после начала показа появляются картинка и звук."""
    skipped = f"{(start_ms - opening.start_ms) / 1000:.3f}"
    command = [str(samples.tools.ffmpeg), "-v", "fatal", "-nostdin", *opening.options, "-ss", skipped]
    raw = ("-f", "rawvideo", "-pix_fmt", "gray", "-vf", "scale=1:1", "-r", "10", "-fps_mode", "cfr", "pipe:1")
    picture = subprocess.run([*command, "-map", "0:V:0", *raw], capture_output=True, check=True).stdout
    raw = ("-f", "s16le", "-ac", "1", "-ar", "1000", "-af", "aresample=async=1", "pipe:1")
    sound = subprocess.run([*command, "-map", "0:a:0", *raw], capture_output=True, check=True).stdout
    loud = next(index for index, level in enumerate(array.array("h", sound)) if abs(level) > 3000)
    return next(index for index, level in enumerate(picture) if level > 128) * 100, loud


@pytest.mark.parametrize(
    ("container", "interrupted"),
    [
        *(("mp4", False), ("fmp4", False), ("mkv", False), ("flv", False), ("ts", False), ("avi", False)),
        *(("fmp4", True), ("mkv", True), ("flv", True), ("avi", True)),
    ],
)
def test_opens_exactly_at_the_moment(
    samples: Samples, flash: Path, monkeypatch, container: str, interrupted: bool
):
    # Короткая запись помещается в один шаг поиска, поэтому он уменьшен.
    monkeypatch.setattr(seek, "_NEAR", 2_000)
    suffix = "mp4" if container == "fmp4" else container
    path = whole = samples.folder / f"дописан 'стрим' 100%.{suffix}"
    # Программы, которые пишут AVI, H.264 туда обычно не кладут.
    codecs = {
        "avi": ("-c:v", "mpeg4", "-g", "50", "-c:a", "libmp3lame"),
        # Кадры со ссылками вперёд сдвигают время в указателе частей.
        "fmp4": (*H264, "-g", "50", "-bf", "2", *AAC, *IN_PARTS),
    }
    samples.run("-i", flash, *codecs.get(container, ("-c", "copy")), whole)
    if interrupted:
        path = samples.interrupted(f"оборван 'стрим' 100%.{suffix}", whole)
    info = probe(samples.tools, path)
    assert (info.container, info.interrupted) == (container, interrupted)
    for moment_ms in (3_000, 25_000, 29_500):
        opening = open_at(path, container, moment_ms, interrupted=interrupted)
        picture, sound = starts(samples, opening, moment_ms)
        assert picture == pytest.approx(FLASH_MS - moment_ms, abs=150)
        assert sound == pytest.approx(FLASH_MS - moment_ms, abs=150)


@pytest.mark.parametrize(("suffix", "interrupted"), [("mkv", True), ("flv", False), ("flv", True)])
def test_recording_without_index_is_not_read_from_the_beginning(
    samples: Samples, monkeypatch, suffix: str, interrupted: bool
):
    monkeypatch.setattr(seek, "_NEAR", 10_000)
    path = samples.video(f"минута.{suffix}", seconds=60)
    if interrupted:
        path = samples.interrupted(f"оборвана.{suffix}", path)
    opening = open_at(path, suffix, 40_000, interrupted=interrupted)
    assert any(option.startswith("concat:") for option in opening.options)
    assert 20_000 < opening.start_ms <= 30_000


@pytest.mark.parametrize(
    ("moment_ms", "first_ms"),
    [
        # До испорченных частей, внутри них, в первых кадрах следующей и дальше.
        *((19_000, 19_000), (20_000, 24_000), (23_000, 24_000), (24_000, 24_000), (24_020, 24_100)),
        *((24_600, 24_600), (40_000, 40_000), (0, 0)),
        # Целых частей впереди нет.
        (57_000, None),
    ],
)
def test_broken_part_does_not_send_ffmpeg_to_the_beginning(
    samples: Samples, moment_ms: int, first_ms: int | None
):
    path = samples.minute_in_parts("сбой диска.mp4", 10, 11, 28, 29)
    opening = open_at(path, "fmp4", moment_ms, interrupted=False)
    command = [str(samples.tools.ffmpeg), "-v", "verbose", "-nostdin", "-threads", "1", *opening.options]
    command += ["-map", "0:V:0", "-frames:v", "1", "-f", "null"]
    command += ["-stats_enc_pre", "pipe:1", "-stats_enc_pre_fmt", "{t}", "-"]
    done = subprocess.run(command, capture_output=True, check=False, text=True, encoding="utf-8")
    shown = [opening.start_ms + round(float(time) * 1000) for time in done.stdout.split()]
    assert shown == ([] if first_ms is None else [pytest.approx(first_ms, abs=50)])
    # Раскодировать нужно одну часть, а не всё от начала записи.
    assert int(re.findall(r"(\d+) frames decoded", done.stderr)[0]) <= 40


def test_damaged_place_does_not_stop_the_search(samples: Samples, monkeypatch):
    monkeypatch.setattr(seek, "_NEAR", 10_000)
    path = samples.damaged("испорчена.flv", samples.video("минута.flv", seconds=60))
    assert open_at(path, "flv", 55_000, interrupted=False).start_ms <= 45_000
    path.write_bytes(path.read_bytes()[:2000] + bytes(100_000))
    assert "-ss" in open_at(path, "flv", 55_000, interrupted=False).options, "искать нечего: ищет FFmpeg"


@pytest.mark.parametrize(
    "content", [b"", b"FLV\x01\x05\0\0\0\x09\0\0\0\0", b"\x1a\x45\xdf\xa3", b"\0" * 5000]
)
def test_garbage_is_left_to_ffmpeg(tmp_path: Path, content: bytes):
    path = tmp_path / "мусор"
    path.write_bytes(content)
    for container in ("flv", "mkv", "avi"):
        assert open_at(path, container, 60_000, interrupted=True).start_ms == 60_000


def test_stream_joined_in_the_middle_starts_from_zero(samples: Samples, tmp_path: Path, monkeypatch):
    """Программа, которая записывает чужую трансляцию, сохраняет её собственное время."""
    monkeypatch.setattr(seek, "_NEAR", 10_000)
    late = tmp_path / "с середины.flv"
    samples.run(
        "-i", samples.video("минута.flv", seconds=60), "-c", "copy", "-output_ts_offset", "7200", late
    )
    info = probe(samples.tools, late)
    assert info.duration_ms == pytest.approx(60_000, abs=500)
    assert 20_000 < open_at(late, "flv", 40_000, interrupted=False).start_ms <= 30_000


def tag(kind: int, body: bytes, time_ms: int = 0) -> bytes:
    data = bytes([kind]) + len(body).to_bytes(3) + time_ms.to_bytes(4)[1:] + time_ms.to_bytes(4)[:1]
    data += bytes(3) + body
    return data + len(data).to_bytes(4)


def test_description_of_tracks_is_told_from_the_data():
    start = b"FLV\x01\x05\0\0\0\x09\0\0\0\0" + tag(18, b"onMetaData")
    aac, avc = tag(8, b"\xaf\0\x12\x10"), tag(9, b"\x17\0\0\0\0")
    sound, picture = tag(8, b"\xaf\1!!", 20_000_000), tag(9, b"\x17\1\0\0\0", 20_000_040)
    assert flv.first_tag(start + avc + aac + sound + picture) == (len(start + avc + aac), 20_000_000)
    # Описание звука только после картинки: запись, открытая с середины, замолчала бы.
    assert flv.first_tag(start + avc + picture + aac + sound) is None
    # Повторное описание посреди записи ничему не мешает.
    assert flv.first_tag(start + avc + picture + avc + picture) == (len(start + avc), 20_000_040)
    # H.265 в новом виде, как его пишет OBS, и MP3, которому описание не нужно.
    hevc, frame, mp3 = tag(9, b"\x90hvc1\1"), tag(9, b"\x91hvc1\0", 7), tag(8, b"\x2f\xff\xfb", 5)
    assert flv.first_tag(start + hevc + mp3 + frame) == (len(start + hevc), 5)


def test_time_unit_of_the_file_is_respected(samples: Samples, tmp_path: Path, monkeypatch):
    monkeypatch.setattr(seek, "_NEAR", 10_000)
    data = samples.interrupted("единицы.mkv", samples.video("минута.mkv", seconds=60)).read_bytes()
    unit = data.index(b"\x2a\xd7\xb1")
    assert matroska.unit_ns(data[:4096]) == 1_000_000
    path = tmp_path / "вдвое медленнее.mkv"
    path.write_bytes(data[: unit + 4] + (2_000_000).to_bytes(3) + data[unit + 7 :])
    assert 60_000 < open_at(path, "mkv", 80_000, interrupted=True).start_ms <= 70_000
