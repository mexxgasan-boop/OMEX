"""Что из FFmpeg реально доступно на Windows: кодировщики, источники захвата, кольцевой буфер.

Проверка нужна для решений по экспорту (раздел 18 ТЗ) и LIVE-захвату (раздел 14 ТЗ).
"""

from __future__ import annotations

import json
import platform
import re
import shutil
import subprocess
import time
import zipfile
from pathlib import Path

from common import CACHE, fetch, finish, section

# Сборка по ссылке с ffmpeg.org/download.html. BtbN хранит сборки конца месяца два года.
FFMPEG_TAG = "autobuild-2026-11-30-12-45"
FFMPEG_NAME = "ffmpeg-n8.1.3-1018-g945159fc5b-win64-gpl-shared-8.1"
FFMPEG_SHA256 = "c857d67074b27ebbe31f22aaffea840dbf471d199c141b7fa89f1f18c28c4022"
WORK = CACHE / "media"


def tool(name: str) -> str:
    if platform.system() != "Windows":
        found = shutil.which(name)
        if not found:
            raise RuntimeError(f"{name} не найден")
        return found
    home = CACHE / FFMPEG_NAME / "bin"
    if not home.exists():
        url = f"https://github.com/BtbN/FFmpeg-Builds/releases/download/{FFMPEG_TAG}/{FFMPEG_NAME}.zip"
        with zipfile.ZipFile(fetch(url, f"{FFMPEG_NAME}.zip", FFMPEG_SHA256)) as pack:
            pack.extractall(CACHE)
    return str(home / f"{name}.exe")


def run(args: list[str], timeout: int = 180) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def tail(text: str, lines: int = 6) -> str:
    return "\n".join(text.strip().splitlines()[-lines:])


def probe_file(path: Path) -> dict[str, object]:
    out = run([
        tool("ffprobe"), "-v", "error", "-count_packets", "-show_entries",
        "stream=codec_name,width,height,avg_frame_rate,nb_read_packets:format=duration", "-of", "json", str(path),
    ])
    return json.loads(out.stdout)


def versions() -> dict[str, object]:
    ffmpeg = tool("ffmpeg")
    encoders = run([ffmpeg, "-hide_banner", "-encoders"]).stdout
    filters = run([ffmpeg, "-hide_banner", "-filters"]).stdout
    devices = run([ffmpeg, "-hide_banner", "-devices"]).stdout
    wanted_encoders = ("libx264", "h264_nvenc", "h264_mf", "h264_qsv", "h264_amf", "aac")
    wanted_filters = ("gfxcapture", "ddagrab", "ass", "drawtext", "loudnorm", "silencedetect", "scdet", "zoompan", "xfade")
    return {
        "version": run([ffmpeg, "-version"]).stdout.splitlines()[0],
        "encoders": {n: bool(re.search(rf"\b{n}\b", encoders)) for n in wanted_encoders},
        "filters": {n: bool(re.search(rf"\b{n}\b", filters)) for n in wanted_filters},
        "devices": {n: bool(re.search(rf"\b{n}\b", devices)) for n in ("dshow", "gdigrab")},
        "gfxcapture_options": run([ffmpeg, "-hide_banner", "-h", "filter=gfxcapture"]).stdout[:6000],
    }


def encoder(name: str, extra: list[str]) -> dict[str, object]:
    """Полноценное вертикальное видео 1080x1920@60, а не проверка наличия имени в списке."""
    WORK.mkdir(parents=True, exist_ok=True)
    target = WORK / f"enc_{name}.mp4"
    seconds = 10
    started = time.perf_counter()
    done = run([
        tool("ffmpeg"), "-hide_banner", "-y", "-f", "lavfi", "-i", f"testsrc2=size=1080x1920:rate=60:duration={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
        "-c:v", name, *extra, "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(target),
    ], timeout=600)
    spent = time.perf_counter() - started
    if done.returncode != 0:
        return {"works": False, "reason": tail(done.stderr)}
    return {"works": True, "speed_x_realtime": round(seconds / spent, 2), "file": probe_file(target)}


def capture(name: str, inputs: list[str], filters: str) -> dict[str, object]:
    WORK.mkdir(parents=True, exist_ok=True)
    target = WORK / f"cap_{name}.mp4"
    done = run([
        tool("ffmpeg"), "-hide_banner", "-y", *inputs, "-t", "4", "-vf", filters,
        "-c:v", "libx264", "-preset", "ultrafast", str(target),
    ])
    if done.returncode != 0:
        return {"works": False, "reason": tail(done.stderr, 10)}
    return {"works": True, "file": probe_file(target)}


def rolling_buffer() -> dict[str, object]:
    """Кольцевой буфер сегментами: пишем 30 с, храним последние 16 с, вырезаем точный интервал.

    Проверяется главное для LIVE: клип собирается из уже записанных сегментов без перекодирования
    буфера, а место на диске ограничено числом сегментов.
    """
    ring = WORK / "ring"
    shutil.rmtree(ring, ignore_errors=True)
    ring.mkdir(parents=True)
    listing = ring / "list.csv"
    done = run([
        tool("ffmpeg"), "-hide_banner", "-y",
        "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=60:duration=30",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=30",
        "-c:v", "libx264", "-preset", "ultrafast", "-g", "60", "-keyint_min", "60", "-sc_threshold", "0", "-c:a", "aac",
        "-f", "segment", "-segment_time", "2", "-segment_wrap", "8", "-segment_format", "mpegts",
        "-segment_list", str(listing), "-segment_list_type", "csv", "-segment_list_size", "8",
        str(ring / "seg_%03d.ts"),
    ])
    if done.returncode != 0:
        return {"works": False, "reason": tail(done.stderr)}
    segments = [line.split(",") for line in listing.read_text().splitlines() if line]
    first, last = float(segments[0][1]), float(segments[-1][2])
    want_from, want_to = last - 10.5, last - 3.25
    concat = ring / "concat.txt"
    chosen = [s for s in segments if float(s[2]) > want_from and float(s[1]) < want_to]
    concat.write_text("".join(f"file '{(ring / s[0]).as_posix()}'\n" for s in chosen), encoding="utf-8")
    offset = want_from - float(chosen[0][1])
    clip = ring / "clip.mp4"
    done = run([
        tool("ffmpeg"), "-hide_banner", "-y", "-f", "concat", "-safe", "0", "-i", str(concat),
        "-ss", f"{offset:.3f}", "-t", f"{want_to - want_from:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", str(clip),
    ])
    if done.returncode != 0:
        return {"works": False, "reason": tail(done.stderr)}
    info = probe_file(clip)
    return {
        "works": True,
        "files_on_disk": len(list(ring.glob("seg_*.ts"))),
        "buffer_seconds": round(last - first, 2),
        "requested_s": round(want_to - want_from, 3),
        "clip": info,
    }


if __name__ == "__main__":
    section("ffmpeg_versions", versions)
    for name, extra in (
        ("libx264", ["-preset", "medium", "-crf", "20"]),
        ("h264_mf", ["-b:v", "12M"]),
        ("h264_nvenc", ["-preset", "p5", "-cq", "20"]),
    ):
        section(f"encode_{name}_1080x1920_60", lambda name=name, extra=extra: encoder(name, extra))
    if platform.system() == "Windows":
        section("capture_gfxcapture_monitor", lambda: capture(
            "gfx", ["-f", "lavfi", "-i", "gfxcapture=monitor_idx=0:max_framerate=60"], "hwdownload,format=bgra,format=yuv420p"))
        section("capture_ddagrab_monitor", lambda: capture(
            "dda", ["-f", "lavfi", "-i", "ddagrab=output_idx=0:framerate=60"], "hwdownload,format=bgra,format=yuv420p"))
        section("capture_gdigrab_desktop", lambda: capture(
            "gdi", ["-f", "gdigrab", "-framerate", "30", "-i", "desktop"], "format=yuv420p"))
    section("rolling_buffer", rolling_buffer)
    finish("result_media.json")
