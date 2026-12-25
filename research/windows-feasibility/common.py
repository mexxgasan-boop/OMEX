"""Общие помощники проверок: загрузка с контролем целостности и вывод результатов."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import traceback
import urllib.request
from collections.abc import Callable
from pathlib import Path

CACHE = Path(os.environ.get("PROBE_CACHE", Path(__file__).parent / ".cache"))
RESULTS: dict[str, object] = {}


def fetch(url: str, name: str, sha256: str | None = None) -> Path:
    """Скачивает файл в кэш. Если хеш указан, несовпадение считается ошибкой."""
    CACHE.mkdir(parents=True, exist_ok=True)
    target = CACHE / name
    if not target.exists():
        partial = target.with_suffix(target.suffix + ".part")
        with urllib.request.urlopen(url, timeout=120) as src, partial.open("wb") as dst:
            while chunk := src.read(1 << 20):
                dst.write(chunk)
        partial.replace(target)
    if sha256:
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != sha256:
            target.unlink()
            raise RuntimeError(f"{name}: SHA-256 не совпал ({actual})")
    return target


def section(name: str, fn: Callable[[], object]) -> None:
    """Запускает проверку изолированно: сбой одной не прячет результаты остальных."""
    started = time.perf_counter()
    try:
        value: object = fn()
        status = "ok"
    except Exception as exc:  # noqa: BLE001 - исследовательский скрипт обязан дойти до конца
        value = {"error": f"{type(exc).__name__}: {exc}"}
        status = "failed"
        traceback.print_exc()
    RESULTS[name] = {"status": status, "seconds": round(time.perf_counter() - started, 1), "result": value}
    text = json.dumps(RESULTS[name], ensure_ascii=False)
    print(f"\n=== {name}\n{json.dumps(RESULTS[name], ensure_ascii=False, indent=2)}", flush=True)
    if os.environ.get("GITHUB_ACTIONS"):
        # Аннотация дублирует результат там, где журнал задания недоступен.
        escaped = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        print(f"::notice title={name}::{escaped[:60000]}", flush=True)


def finish(output: str) -> None:
    Path(output).write_text(json.dumps(RESULTS, ensure_ascii=False, indent=2), encoding="utf-8")
    failed = [name for name, item in RESULTS.items() if item["status"] != "ok"]  # type: ignore[index]
    print(f"\nПроверок: {len(RESULTS)}, со сбоем: {len(failed)} {failed}", flush=True)
    sys.exit(0)
