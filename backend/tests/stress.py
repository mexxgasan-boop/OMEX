"""ВРЕМЕННО: ищет, почему в Windows FFprobe изредка не доходит до конца исправной записи."""

from __future__ import annotations

import collections
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from mexedit.media import fmp4
from mexedit.media.probe import probe
from mexedit.media.scan import reaches
from mexedit.media.source import input_options
from mexedit.system.ffmpeg import find_ffmpeg
from mexedit.system.process import run_tool
from samples import Samples
from support import FFMPEG_DIR
from test_media import scan


def work(number: int, seconds: float) -> None:
    tools = find_ffmpeg(FFMPEG_DIR)
    assert tools
    samples = Samples(tools, Path(tempfile.mkdtemp(prefix=f"Нагрузка {number} ")))
    counts: collections.Counter[str] = collections.Counter()
    usual: dict[str, tuple[object, ...]] = {}

    def ask(what: str, executable: Path, args: list[str]) -> bytes:
        started = time.perf_counter()
        done = run_tool(executable, args, timeout=60)
        spent = time.perf_counter() - started
        counts[what] += 1
        lines = done.stdout.split()
        answer = (done.returncode, len(done.stdout), len(lines), done.stderr[:300])
        if usual.setdefault(what, answer) != answer:
            counts[f"{what}: НЕ ТАК"] += 1
            print(
                f"!!! {number} {time.strftime('%X')} {what}: код {done.returncode & 0xFFFFFFFF:#x},",
                f"{len(done.stdout)} байт, строк {len(lines)}, {spent:.2f} с, обычно {usual[what]},",
                f"начало {lines[:2]}, конец {lines[-2:]}, ошибки {done.stderr[:600]!r}",
                flush=True,
            )
        return done.stdout

    end = time.time() + seconds
    minute = samples.video("минута.mkv", seconds=60)
    places: collections.Counter[str] = collections.Counter()
    damaged = [
        samples.damaged(f"испорчена.{suffix}", samples.video(f"минута.{suffix}", seconds=60))
        for suffix in ("mkv", "mp4", "ts", "flv")
    ]
    in_parts = samples.minute_in_parts("частями.mp4")
    found_parts = fmp4.read(in_parts)
    assert found_parts
    data, start = bytearray(in_parts.read_bytes()), found_parts.places[10]
    tables_end = data.index(b"mdat", start) - 4
    data[start + 150 : tables_end] = b"\x55" * (tables_end - start - 150)
    in_parts.write_bytes(data)
    damaged.append(in_parts)
    turn = 0
    while time.time() < end:
        turn += 1
        path = samples.folder / f"картинка короче звука {turn % 3}.mkv"
        drop = ("-bsf:v", r"noise=drop=gt(pts*tb\,30)")
        samples.run("-i", minute, "-map", "0", "-c", "copy", *drop, path)
        size, info = path.stat().st_size, probe(tools, path)
        if usual.setdefault("файл", (size, info.duration_ms)) != (size, info.duration_ms):
            counts["файл: НЕ ТАК"] += 1
            print(
                f"!!! {number} файл: {size} байт, {info.duration_ms} мс, обычно {usual['файл']}", flush=True
            )
        for moment in ("55.000%1000000000", "65.000%1000000000") * 3:
            args = ["-v", "error", "-read_intervals", moment, *input_options(path)]
            args += ["-show_entries", "packet=pts_time,dts_time", "-of", "csv=p=0"]
            ask(f"конец с {moment}", tools.ffprobe, args)
        args[3] = "55.000%"
        counts[f"по-старому, байтов: {len(run_tool(tools.ffprobe, args, timeout=60).stdout)}"] += 1
        counts[f"ответ приложения: {reaches(tools, path, 55_000)}, {reaches(tools, path, 65_000)}"] += 1
        for sample in damaged:
            found = [(d.start_ms // 100 / 10, d.end_ms // 100 / 10) for d in scan(samples, sample).damage]
            places[f"{sample.name}: {found}"] += 1
        frames = ["-v", "error", "-nostdin", *input_options(path), "-map", "0:a:0", "-f", "framemd5", "-"]
        ask("звук целиком", tools.ffmpeg, frames)
    print(f"{number}: {dict(counts)}", flush=True)
    for place, times in sorted(places.items()):
        print(f"{number} место {place} ×{times}", flush=True)


def repeat_tests(until: float) -> None:
    while time.time() < until:
        command = [sys.executable, "-m", "pytest", "-n", "4", "-q", "-p", "no:cacheprovider"]
        done = subprocess.run(command, capture_output=True, check=False)
        output = done.stdout.decode(errors="replace")
        print(output[-6000:] if done.returncode else output.splitlines()[-1], flush=True)


if __name__ == "__main__":
    if sys.argv[2].isdigit():
        work(int(sys.argv[2]), float(sys.argv[1]))
    else:
        parts = [
            subprocess.Popen([sys.executable, __file__, sys.argv[1], str(number)], stdin=subprocess.DEVNULL)
            for number in range(4)
        ]
        if sys.argv[2] == "busy":
            repeat_tests(time.time() + float(sys.argv[1]))
        sys.exit(max(part.wait() for part in parts))
