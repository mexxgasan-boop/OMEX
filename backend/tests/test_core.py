"""Журнал, события, разбор показаний оборудования."""

from __future__ import annotations

import asyncio
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest

from mexedit.core.events import EventBus
from mexedit.core.logs import redact, register_secret, setup_logging
from mexedit.settings.schema import default_settings
from mexedit.system.checks import WINDOWS_10_22H2, SystemChecks
from mexedit.system.ffmpeg import FfmpegTools, find_ffmpeg
from mexedit.system.gpu import GpuInfo, Nvml
from mexedit.system.hardware import CpuLoad, Hardware, SystemInfo, windows_name
from mexedit.system.pdh import busiest_engine
from samples import Samples
from support import FFMPEG_DIR

# --- Журнал -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Authorization: Bearer abcdefghijklmnop0123456789",
        "PASS oauth:abcdefghijklmnop0123456789",
        "GET /token?access_token=abcdefghijklmnop0123456789&x=1",
        '{"refresh_token": "abcdefghijklmnop0123456789", "expires_in": 100}',
        "{'client_secret': 'abcdefghijklmnop0123456789'}",
        "device_code = abcdefghijklmnop0123456789",
        "https://id.twitch.tv/#access_token=abcdefghijklmnop0123456789&scope=user%3Aread%3Achat",
    ],
)
def test_tokens_never_reach_the_log(text: str):
    assert "abcdefghijklmnop0123456789" not in redact(text)
    assert "***" in redact(text)


@pytest.mark.parametrize(
    "text",
    [
        "Клип сохранён: D:\\Клипы\\token of love.mp4",
        "Проверка nvenc: warning (unavailable)",
        "expires_in: 14400",
        "Whisper: 512 tokens, 3 passwords",
    ],
)
def test_ordinary_messages_are_not_distorted(text: str):
    assert redact(text) == text


def test_log_files_hide_secrets_even_in_tracebacks(tmp_path: Path, clean_logging):
    register_secret("session-secret-value")
    setup_logging(tmp_path, "info")
    log = logging.getLogger("mexedit.twitch")
    log.info("запрос %s", "session-secret-value")
    log.debug("подробность не нужна на уровне info")
    try:
        raise ValueError("Bearer abcdefghijklmnop0123456789")
    except ValueError:
        log.exception("Ошибка Twitch")
    everything = (tmp_path / "backend.log").read_text(encoding="utf-8")
    errors = (tmp_path / "errors.log").read_text(encoding="utf-8")
    assert "mexedit.twitch" in everything
    assert "Traceback" in everything
    assert "Traceback" in errors
    assert "запрос" not in errors
    assert "подробность" not in everything
    for text in (everything, errors):
        assert "session-secret-value" not in text
        assert "abcdefghijklmnop0123456789" not in text


def test_crash_in_a_background_thread_is_logged(tmp_path: Path, clean_logging):
    setup_logging(tmp_path, "info")
    thread = threading.Thread(target=lambda: 1 / 0, name="анализ")
    thread.start()
    thread.join()
    errors = (tmp_path / "errors.log").read_text(encoding="utf-8")
    assert "в потоке анализ" in errors
    assert "ZeroDivisionError" in errors


# --- События ------------------------------------------------------------------------------------


def test_events_arrive_from_other_threads_and_slow_clients_lose_only_old_ones():
    async def scenario() -> list[int]:
        bus = EventBus()
        bus.publish("до запуска", {})
        bus.bind(asyncio.get_running_loop())
        with bus.subscribe() as queue:
            assert bus.has_subscribers
            sender = threading.Thread(target=lambda: [bus.publish("tick", {"n": n}) for n in range(300)])
            sender.start()
            await asyncio.to_thread(sender.join)
            await asyncio.sleep(0.05)
            received = [queue.get_nowait().data["n"] for _ in range(queue.qsize())]
        assert not bus.has_subscribers
        bus.publish("после отписки", {})
        return received

    received = asyncio.run(scenario())
    assert received == list(range(300 - 256, 300))


# --- Оборудование -------------------------------------------------------------------------------


def test_gpu_load_is_the_busiest_engine_summed_over_processes():
    samples = [
        ("pid_1_luid_0x00000000_0x0000D3F5_phys_0_eng_0_engtype_3D", 30.0),
        ("pid_2_luid_0x00000000_0x0000D3F5_phys_0_eng_0_engtype_3D", 25.0),
        ("pid_1_luid_0x00000000_0x0000D3F5_phys_0_eng_5_engtype_VideoEncode", 40.0),
        ("pid_1_luid_0x00000000_0x0000AAAA_phys_0_eng_0_engtype_3D", 10.0),
    ]
    assert busiest_engine(samples) == 55.0
    assert busiest_engine([(name, value * 3) for name, value in samples]) == 100.0
    assert busiest_engine([]) is None
    assert busiest_engine([("_Total", 50.0)]) is None


def test_hardware_never_fails_on_this_computer():
    hardware = Hardware()
    info, metrics = hardware.info(), hardware.metrics()
    hardware.close()
    hardware.close()
    assert info.cpu_threads >= 1
    assert 0 <= metrics.cpu_percent <= 100
    assert metrics.gpu_percent is None or 0 <= metrics.gpu_percent <= 100
    assert info.gpus or metrics.gpu_percent is None, "без видеокарты нет и её загрузки"
    assert not any("Basic Render" in gpu.name for gpu in info.gpus), "это не видеокарта"


def test_cpu_load_continues_across_threads(monkeypatch):
    readings = iter([(10, 5, 100), (12, 6, 101), (12, 6, 105), (12, 6, 105)])
    fields = ("user", "system", "idle")
    monkeypatch.setattr(
        psutil, "cpu_times", lambda: SimpleNamespace(**dict(zip(fields, next(readings), strict=True)))
    )
    load = CpuLoad()
    results = []
    for _ in range(3):
        with ThreadPoolExecutor(1) as thread:
            results.append(thread.submit(load.percent).result())
    assert results == [75.0, 0.0, 0.0]


@pytest.mark.parametrize(
    ("product", "build", "name"),
    [
        ("Windows 10 Pro", 26100, "Windows 11 Pro"),
        ("Windows 10 Home", 19045, "Windows 10 Home"),
        ("Windows Server 2025 Datacenter", 26100, "Windows Server 2025 Datacenter"),
    ],
)
def test_windows_is_called_by_its_usual_name(product, build, name):
    assert windows_name(product, build) == name


def test_missing_nvidia_driver_is_not_an_error(monkeypatch):
    import pynvml

    def absent() -> None:
        raise pynvml.NVMLError(pynvml.NVML_ERROR_LIBRARY_NOT_FOUND)

    monkeypatch.setattr(pynvml, "nvmlInit", absent)
    nvml = Nvml()
    assert nvml.gpus() == []
    assert nvml.load_percent() is None
    nvml.close()


# --- FFmpeg и проверка готовности ---------------------------------------------------------------


def test_real_ffmpeg_can_encode(samples: Samples, caplog):
    tools = samples.tools
    if FFMPEG_DIR:
        assert tools.ffmpeg.parent == FFMPEG_DIR
    assert tools.version()
    assert tools.can_encode("libx264")
    with caplog.at_level(logging.INFO):
        assert not tools.can_encode("no_such_encoder")
    assert "Unknown encoder" in caplog.text


def test_bundled_ffmpeg_is_preferred_but_its_absence_is_survivable(tmp_path: Path):
    import sys

    suffix = ".exe" if sys.platform == "win32" else ""
    for name in ("ffmpeg", "ffprobe"):
        (tmp_path / f"{name}{suffix}").write_bytes(b"")
    found = find_ffmpeg(tmp_path)
    assert found is not None
    assert found.ffmpeg.parent == tmp_path
    fallback = find_ffmpeg(tmp_path / "пусто")
    assert fallback is None or fallback.ffmpeg.parent != tmp_path


def test_broken_ffmpeg_is_reported_not_raised(tmp_path: Path):
    broken = tmp_path / "ffmpeg"
    broken.write_bytes(b"not a program")
    broken.chmod(0o755)
    tools = FfmpegTools(broken, broken)
    assert tools.version() is None
    assert not tools.can_encode("libx264")


def computer(**changes) -> SystemInfo:
    base = SystemInfo(
        os_name="Windows 11 Pro", os_build=26100, cpu_name="CPU", cpu_cores=8, cpu_threads=16,
        memory_bytes=32 * 1024**3, gpus=[GpuInfo(name="RTX 4070", vendor="nvidia", driver_version="580.1")],
    )  # fmt: skip
    return base.model_copy(update=changes)


@pytest.mark.parametrize(
    ("changes", "check", "status", "code"),
    [
        ({}, "os", "ok", "ok"),
        ({"os_build": WINDOWS_10_22H2 - 1}, "os", "warning", "outdated"),
        ({"os_build": None}, "os", "warning", "unsupported"),
        ({}, "memory", "ok", "ok"),
        ({"memory_bytes": int(7.8 * 1024**3)}, "memory", "ok", "ok"),
        ({"memory_bytes": 4 * 1024**3}, "memory", "warning", "low"),
        ({}, "gpu", "ok", "nvidia"),
        ({"gpus": [GpuInfo(name="Radeon", vendor="amd")]}, "gpu", "warning", "not_nvidia"),
        ({"gpus": []}, "gpu", "warning", "none"),
        ({}, "ffmpeg", "error", "missing"),
    ],
)
def test_readiness_verdicts(tmp_path: Path, changes, check, status, code):
    storage = default_settings(tmp_path / "v", tmp_path / "d").storage
    results = {c.id: c for c in SystemChecks(computer(**changes), None).run(storage)}
    assert (results[check].status, results[check].code) == (status, code)
    assert (results["storage"].status, results["storage"].code) == ("error", "missing")


def test_low_disk_space_is_a_warning(tmp_path: Path, monkeypatch):
    storage = default_settings(tmp_path / "v", tmp_path / "d").storage
    for _, folder in storage:
        folder.mkdir(parents=True)
    checks = SystemChecks(computer(), None)

    def disk(free: int):
        import shutil

        monkeypatch.setattr(shutil, "disk_usage", lambda _: shutil._ntuple_diskusage(10**12, 0, free))
        return next(c for c in checks.run(storage) if c.id == "storage")

    assert disk(500 * 1024**3).code == "ok"
    low = disk(3 * 1024**3)
    assert (low.status, low.code, low.details["free_bytes"]) == ("warning", "low_space", 3 * 1024**3)


def test_folders_synchronized_with_a_cloud_are_a_warning(tmp_path: Path, monkeypatch):
    storage = default_settings(tmp_path / "v", tmp_path / "d").storage
    for _, folder in storage:
        folder.mkdir(parents=True)
    monkeypatch.setattr(
        "mexedit.settings.folders.cloud_provider",
        lambda folder: "OneDrive" if folder == storage.originals_dir else None,
    )
    check = next(c for c in SystemChecks(computer(), None).run(storage) if c.id == "storage")
    assert (check.status, check.code) == ("warning", "cloud")
    assert check.details == {"path": str(storage.originals_dir), "cloud": "OneDrive"}
