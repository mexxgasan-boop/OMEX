"""Работает ли локальный AI-стек MEXEDIT на чистой Windows без GPU и с каким качеством.

Измеряет:
  * поиск смеха — Precision/Recall/F1 нескольких моделей на размеченном наборе ESC-50;
  * Whisper — скорость и ошибку распознавания русской речи на наборе FLEURS;
  * MediaPipe Face Landmarker — скорость и признаки улыбки/открытого рта.

Наборы данных используются только для измерений и с приложением не распространяются.

Запуск: python probe_ai.py [base] [laughter] [speech]   (без аргументов — всё)
"""

from __future__ import annotations

import csv
import io
import os
import platform
import re
import struct
import sys
import tarfile
import time
import urllib.request
import zipfile
from collections.abc import Callable

os.environ.setdefault("GLOG_minloglevel", "2")

import numpy as np

from common import CACHE, fetch, finish, section

GOOGLE = "https://storage.googleapis.com/mediapipe-models"
YAMNET = (
    f"{GOOGLE}/audio_classifier/yamnet/float32/latest/yamnet.tflite",
    "yamnet.tflite",
    "4d8b4a53282dc83ef04e3e7dbc4fbc98082e34e44ed798e16c3a0cdd4c584faf",
)
FACE = (
    f"{GOOGLE}/face_landmarker/face_landmarker/float16/latest/face_landmarker.task",
    "face_landmarker.task",
    "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
)
PORTRAIT = (
    "https://storage.googleapis.com/mediapipe-assets/portrait.jpg",
    "portrait.jpg",
    "a6f11efaa834706db23f275b6115058fa87fc7f14362681e6abe14e82749de3e",
)
# «Baby laughter» намеренно не учитывается: на стримах её нет, а путается она с детским плачем.
LAUGH_CLASSES = {"Laughter", "Giggle", "Snicker", "Belly laugh", "Chuckle, chortle"}
CED_RELEASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/audio-tagging-models"
CED_MODELS = ("tiny", "mini", "small")
FLEURS = "https://huggingface.co/datasets/google/fleurs/resolve/main/data/ru_ru"
WHISPER_MODELS = ("base", "small", "medium", "large-v3-turbo")
UTTERANCES = 20


def system_info() -> dict[str, object]:
    import psutil

    return {
        "os": platform.platform(),
        "python": platform.python_version(),
        "cpu": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
    }


def imports() -> dict[str, object]:
    """Каждый пакет импортируется отдельно: так видно, какой именно не встал из колеса."""
    import importlib

    out: dict[str, object] = {}
    for name in ("ctranslate2", "onnxruntime", "av", "faster_whisper", "mediapipe", "cv2"):
        started = time.perf_counter()
        module = importlib.import_module(name)
        out[name] = {
            "version": getattr(module, "__version__", "?"),
            "import_s": round(time.perf_counter() - started, 2),
        }
    import ctranslate2

    out["cuda_devices"] = ctranslate2.get_cuda_device_count()
    out["cpu_compute_types"] = sorted(ctranslate2.get_supported_compute_types("cpu"))
    return out


def face() -> dict[str, object]:
    import mediapipe as mp
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision

    options = vision.FaceLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_buffer=fetch(*FACE).read_bytes()),
        output_face_blendshapes=True,
        num_faces=3,
    )
    image = mp.Image.create_from_file(str(fetch(*PORTRAIT)))
    with vision.FaceLandmarker.create_from_options(options) as landmarker:
        landmarker.detect(image)
        started = time.perf_counter()
        for _ in range(50):
            result = landmarker.detect(image)
        per_frame = (time.perf_counter() - started) / 50 * 1000
    scores = {c.category_name: round(c.score, 2) for c in result.face_blendshapes[0]}
    keys = ("mouthSmileLeft", "mouthSmileRight", "jawOpen", "browInnerUp", "eyeWideLeft")
    return {
        "ms_per_frame": round(per_frame, 1),
        "faces": len(result.face_landmarks),
        "blendshapes": {k: scores[k] for k in keys},
    }


def read_wav(data: bytes) -> tuple[np.ndarray, int]:
    """Читает WAV с целыми и с плавающими отсчётами. Модуль wave понимает только целые."""
    assert data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    position, code, channels, rate, bits = 12, 0, 0, 0, 0
    while position + 8 <= len(data):
        name, size = data[position : position + 4], int.from_bytes(data[position + 4 : position + 8], "little")
        body = data[position + 8 : position + 8 + size]
        if name == b"fmt ":
            code, channels, rate, _, _, bits = struct.unpack("<HHIIHH", body[:16])
        elif name == b"data":
            if (code, bits) == (1, 16):
                samples = np.frombuffer(body, dtype="<i2").astype(np.float32) / 32768
            elif (code, bits) == (3, 32):
                samples = np.frombuffer(body, dtype="<f4").astype(np.float32)
            else:
                raise ValueError(f"неподдерживаемый WAV: формат {code}, {bits} бит")
            return samples.reshape(-1, channels).mean(axis=1), rate
        position += 8 + size + size % 2
    raise ValueError("в WAV нет данных")


Scorer = Callable[[np.ndarray, int], float]


def laughter_clips() -> list[tuple[np.ndarray, int, str]]:
    """Подвыборка ESC-50: все звуки человека целиком и по 10 записей остальных классов.

    Звуки человека (кашель, плач, дыхание, храп) — самые частые источники ложных срабатываний,
    поэтому их доля намеренно завышена. Абсолютная точность зависит от этой доли; сравнивать
    по таблице можно модели между собой, а не переносить цифру на реальные стримы.
    """
    archive = fetch("https://github.com/karolpiczak/ESC-50/archive/refs/heads/master.zip", "esc50.zip")
    human = {"laughing", "crying_baby", "sneezing", "clapping", "breathing", "coughing", "snoring", "drinking_sipping"}
    taken: dict[str, int] = {}
    clips = []
    with zipfile.ZipFile(archive) as pack:
        root = pack.namelist()[0].split("/")[0]
        for row in csv.DictReader(io.StringIO(pack.read(f"{root}/meta/esc50.csv").decode())):
            category = row["category"]
            taken[category] = taken.get(category, 0) + 1
            if category not in human and taken[category] > 10:
                continue
            samples, rate = read_wav(pack.read(f"{root}/audio/{row['filename']}"))
            clips.append((samples, rate, category))
    return clips


def yamnet_scorer() -> Scorer:
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import audio
    from mediapipe.tasks.python.components import containers

    options = audio.AudioClassifierOptions(
        base_options=mp_python.BaseOptions(model_asset_buffer=fetch(*YAMNET).read_bytes()), max_results=521
    )
    model = audio.AudioClassifier.create_from_options(options)

    def score(samples: np.ndarray, rate: int) -> float:
        windows = model.classify(containers.AudioData.create_from_array(samples, rate))
        return max(
            c.score for w in windows for c in w.classifications[0].categories if c.category_name in LAUGH_CLASSES
        )

    return score


def ced_scorer(size: str) -> Scorer:
    """CED (Xiaomi, Apache-2.0) в формате ONNX, int8. Запускается без PyTorch."""
    import sherpa_onnx

    name = f"sherpa-onnx-ced-{size}-audio-tagging-2024-04-19"
    home = CACHE / name
    if not home.exists():
        with tarfile.open(fetch(f"{CED_RELEASE}/{name}.tar.bz2", f"{name}.tar.bz2")) as pack:
            pack.extractall(CACHE, filter="data")
    tagger = sherpa_onnx.AudioTagging(
        sherpa_onnx.AudioTaggingConfig(
            model=sherpa_onnx.AudioTaggingModelConfig(ced=str(home / "model.int8.onnx"), num_threads=4),
            labels=str(home / "class_labels_indices.csv"),
            top_k=527,
        )
    )

    def score(samples: np.ndarray, rate: int) -> float:
        stream = tagger.create_stream()
        stream.accept_waveform(rate, samples)
        return max(event.prob for event in tagger.compute(stream) if event.name in LAUGH_CLASSES)

    return score


def laughter(make_scorer: Callable[[], Scorer], clips: list[tuple[np.ndarray, int, str]]) -> dict[str, object]:
    score = make_scorer()
    started = time.perf_counter()
    scores = [score(samples, rate) for samples, rate, _ in clips]
    spent = time.perf_counter() - started
    truth = [category == "laughing" for _, _, category in clips]
    seconds = sum(len(samples) / rate for samples, rate, _ in clips)

    def metrics(threshold: float) -> dict[str, float]:
        hit = [s >= threshold for s in scores]
        tp = sum(h and t for h, t in zip(hit, truth, strict=True))
        precision = tp / sum(hit) if any(hit) else 0.0
        recall = tp / sum(truth)
        f1 = 2 * precision * recall / (precision + recall) if tp else 0.0
        return {"threshold": threshold, "precision": round(precision, 3), "recall": round(recall, 3), "f1": round(f1, 3)}

    best = max((metrics(round(step / 100, 2)) for step in range(1, 100)), key=lambda m: m["f1"])
    ranked = [t for _, t in sorted(zip(scores, truth, strict=True), key=lambda pair: -pair[0])]
    average_precision = sum(sum(ranked[: i + 1]) / (i + 1) for i, t in enumerate(ranked) if t) / sum(ranked)
    confused: dict[str, int] = {}
    for value, (_, _, category) in zip(scores, clips, strict=True):
        if value >= best["threshold"] and category != "laughing":
            confused[category] = confused.get(category, 0) + 1
    return {
        "clips": len(clips),
        "laughing": sum(truth),
        "speed_x_realtime": round(seconds / spent),
        "average_precision": round(average_precision, 3),
        "best": best,
        "at_0.3": metrics(0.3),
        "at_0.5": metrics(0.5),
        "false_positives_at_best": dict(sorted(confused.items(), key=lambda kv: -kv[1])),
    }


def normalize(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", " ", text.lower().replace("ё", "е")).split()


def word_errors(reference: list[str], hypothesis: list[str]) -> int:
    previous = list(range(len(hypothesis) + 1))
    for i, left in enumerate(reference, 1):
        current = [i]
        for j, right in enumerate(hypothesis, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (left != right)))
        previous = current
    return previous[-1]


def russian_samples() -> list[tuple[np.ndarray, str]]:
    """Берёт первые записи прямо из потока архива, не скачивая его целиком.

    Декодер самого faster-whisper не используется: версия 1.2.1 вызывает av.open(metadata_errors=...),
    а в PyAV 19 этого параметра уже нет. Готовый массив модель принимает без PyAV.
    """
    with urllib.request.urlopen(f"{FLEURS}/dev.tsv", timeout=120) as response:
        lines = response.read().decode("utf-8").splitlines()
    transcripts = {parts[1]: parts[3] for parts in (line.split("\t") for line in lines) if len(parts) > 3}
    samples: list[tuple[np.ndarray, str]] = []
    with (
        urllib.request.urlopen(f"{FLEURS}/audio/dev.tar.gz", timeout=300) as response,
        tarfile.open(fileobj=response, mode="r|gz") as archive,
    ):
        for member in archive:
            name = member.name.rsplit("/", 1)[-1]
            source = archive.extractfile(member) if member.isfile() else None
            if source is None or name not in transcripts:
                continue
            pcm, rate = read_wav(source.read())
            assert rate == 16000
            samples.append((pcm, transcripts[name]))
            if len(samples) == UTTERANCES:
                break
    return samples


def whisper(model_name: str, samples: list[tuple[np.ndarray, str]]) -> dict[str, object]:
    from faster_whisper import WhisperModel

    started = time.perf_counter()
    model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)
    load_s = time.perf_counter() - started
    errors = words = 0
    example = ""
    word_timestamps = 0
    started = time.perf_counter()
    for pcm, reference in samples:
        segments, _ = model.transcribe(pcm, language="ru", beam_size=1, word_timestamps=True)
        parts = list(segments)
        text = " ".join(s.text.strip() for s in parts)
        word_timestamps += sum(len(s.words or []) for s in parts)
        example = example or text
        errors += word_errors(normalize(reference), normalize(text))
        words += len(normalize(reference))
    spent = time.perf_counter() - started
    audio_seconds = sum(len(pcm) for pcm, _ in samples) / 16000
    return {
        "download_and_load_s": round(load_s, 1),
        "audio_s": round(audio_seconds),
        "speed_x_realtime": round(audio_seconds / spent, 2),
        "minutes_per_hour_of_stream": round(60 * spent / audio_seconds, 1),
        "wer": round(errors / words, 3),
        "word_timestamps": word_timestamps,
        "example": example,
    }


if __name__ == "__main__":
    wanted = set(sys.argv[1:]) or {"base", "laughter", "speech"}
    section("system", system_info)
    if "base" in wanted:
        section("imports", imports)
        section("face_landmarker", face)
    if "laughter" in wanted:
        clips: list[tuple[np.ndarray, int, str]] = []
        section("esc50_download", lambda: clips.extend(laughter_clips()) or {"clips": len(clips)})
        if clips:
            section("laughter_yamnet", lambda: laughter(yamnet_scorer, clips))
            for size in CED_MODELS:
                section(f"laughter_ced_{size}", lambda size=size: laughter(lambda: ced_scorer(size), clips))
    if "speech" in wanted:
        speech: list[tuple[np.ndarray, str]] = []
        section("fleurs_ru_download", lambda: speech.extend(russian_samples()) or {"utterances": len(speech)})
        if speech:
            for name in WHISPER_MODELS:
                section(f"whisper_{name}_int8_cpu", lambda name=name: whisper(name, speech))
    finish("result_ai.json")
