"""Работает ли локальный AI-стек MEXEDIT на чистой Windows без GPU и с каким качеством.

Измеряет:
  * YAMNet  — Precision/Recall/F1 поиска смеха на размеченном наборе ESC-50;
  * Whisper — скорость и ошибку распознавания русской речи на наборе FLEURS;
  * MediaPipe Face Landmarker — скорость и признаки улыбки/открытого рта.

Наборы данных используются только для измерений и с приложением не распространяются.
"""

from __future__ import annotations

import csv
import io
import os
import platform
import re
import tarfile
import time
import urllib.request
import wave
import zipfile

os.environ.setdefault("GLOG_minloglevel", "2")

import numpy as np

from common import fetch, finish, section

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
LAUGH_CLASSES = {"Laughter", "Baby laughter", "Giggle", "Snicker", "Belly laugh", "Chuckle, chortle"}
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
    with wave.open(io.BytesIO(data)) as reader:
        rate = reader.getframerate()
        pcm = np.frombuffer(reader.readframes(reader.getnframes()), dtype=np.int16)
        if reader.getnchannels() > 1:
            pcm = pcm.reshape(-1, reader.getnchannels()).mean(axis=1)
    return pcm.astype(np.float32) / 32768, rate


def laughter() -> dict[str, object]:
    """ESC-50: 40 записей смеха против 1960 записей остальных 49 классов."""
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import audio
    from mediapipe.tasks.python.components import containers

    archive = fetch("https://github.com/karolpiczak/ESC-50/archive/refs/heads/master.zip", "esc50.zip")
    options = audio.AudioClassifierOptions(
        base_options=mp_python.BaseOptions(model_asset_buffer=fetch(*YAMNET).read_bytes()),
        max_results=521,
    )
    truth: list[bool] = []
    scores: list[float] = []
    categories: list[str] = []
    audio_seconds = 0.0
    spent = 0.0
    with zipfile.ZipFile(archive) as pack, audio.AudioClassifier.create_from_options(options) as model:
        root = pack.namelist()[0].split("/")[0]
        rows = list(csv.DictReader(io.StringIO(pack.read(f"{root}/meta/esc50.csv").decode())))
        for row in rows:
            samples, rate = read_wav(pack.read(f"{root}/audio/{row['filename']}"))
            audio_seconds += len(samples) / rate
            started = time.perf_counter()
            windows = model.classify(containers.AudioData.create_from_array(samples, rate))
            spent += time.perf_counter() - started
            scores.append(
                max(
                    c.score
                    for window in windows
                    for c in window.classifications[0].categories
                    if c.category_name in LAUGH_CLASSES
                )
            )
            truth.append(row["category"] == "laughing")
            categories.append(row["category"])
    table = []
    for threshold in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7):
        hit = [s >= threshold for s in scores]
        tp = sum(h and t for h, t in zip(hit, truth, strict=True))
        fp = sum(h and not t for h, t in zip(hit, truth, strict=True))
        fn = sum(t and not h for h, t in zip(hit, truth, strict=True))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        table.append(
            {"threshold": threshold, "precision": round(precision, 3), "recall": round(recall, 3), "f1": round(f1, 3)}
        )
    confused: dict[str, int] = {}
    for score, is_laugh, category in zip(scores, truth, categories, strict=True):
        if score >= 0.3 and not is_laugh:
            confused[category] = confused.get(category, 0) + 1
    return {
        "clips": len(truth),
        "laughing_clips": sum(truth),
        "speed_x_realtime": round(audio_seconds / spent),
        "metrics": table,
        "false_positives_at_0.3": dict(sorted(confused.items(), key=lambda kv: -kv[1])),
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
    """Берёт первые записи прямо из потока архива, не скачивая его целиком."""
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
    section("system", system_info)
    section("imports", imports)
    section("face_landmarker", face)
    section("laughter_yamnet_esc50", laughter)
    speech: list[tuple[np.ndarray, str]] = []
    section("fleurs_ru_download", lambda: speech.extend(russian_samples()) or {"utterances": len(speech)})
    if speech:
        for name in WHISPER_MODELS:
            section(f"whisper_{name}_int8_cpu", lambda name=name: whisper(name, speech))
    finish("result_ai.json")
