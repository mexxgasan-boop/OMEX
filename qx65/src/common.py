"""Общие утилиты: пути, загрузка кадров, интерполяция (slow-motion), easing."""
import os
import subprocess
import numpy as np
import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.environ.get("QX_WORK", "/tmp/claude-0/s/663009313566/scratchpad/work")
SRC = os.environ.get("QX_SRC", os.path.join(WORK, "src.mp4"))
FRAMES_NPY = os.path.join(WORK, "frames_rgb.npy")
FONTS = "/usr/share/fonts/opentype/inter"

FPS = 30
W, H = 1080, 1920
NSRC = 462


def decode_source():
    """Декодирует исходник в memmap (N, H, W, 3) uint8 RGB, один раз."""
    if os.path.exists(FRAMES_NPY):
        return np.load(FRAMES_NPY, mmap_mode="r")
    p = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", SRC, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True)
    a = np.frombuffer(p.stdout, np.uint8).reshape(-1, H, W, 3)
    np.save(FRAMES_NPY, a)
    return np.load(FRAMES_NPY, mmap_mode="r")


_frames = None


def frames():
    global _frames
    if _frames is None:
        _frames = decode_source()
    return _frames


# ---------------------------------------------------------------- optical flow
_dis = None
_flow_cache = {}


def _flow(i, j):
    """Оптический поток i -> j (полное разрешение, float32 HxWx2)."""
    global _dis
    key = (i, j)
    if key in _flow_cache:
        return _flow_cache[key]
    if _dis is None:
        _dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        _dis.setFinestScale(1)
    f = frames()
    g0 = cv2.cvtColor(np.ascontiguousarray(f[i]), cv2.COLOR_RGB2GRAY)
    g1 = cv2.cvtColor(np.ascontiguousarray(f[j]), cv2.COLOR_RGB2GRAY)
    s = 0.5
    g0s = cv2.resize(g0, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    g1s = cv2.resize(g1, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    fl = _dis.calc(g0s, g1s, None)
    fl = cv2.resize(fl, (W, H), interpolation=cv2.INTER_LINEAR) / s
    if len(_flow_cache) > 24:
        _flow_cache.pop(next(iter(_flow_cache)))
    _flow_cache[key] = fl
    return fl


_grid = None


def _base_grid():
    global _grid
    if _grid is None:
        xs, ys = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
        _grid = (xs, ys)
    return _grid


_motion = None


def motion():
    """Средняя межкадровая разница (0–255) для пар i→i+1: где поток ненадёжен."""
    global _motion
    if _motion is None:
        f = frames()
        sm = np.stack([cv2.resize(cv2.cvtColor(np.ascontiguousarray(f[i]), cv2.COLOR_RGB2GRAY), (135, 240),
                                  interpolation=cv2.INTER_AREA) for i in range(NSRC)]).astype(np.float32)
        _motion = np.abs(np.diff(sm, axis=0)).mean(axis=(1, 2))
    return _motion


_cuts = None
# выше этого порога межкадровой разницы поток не используется (смешивание кадров)
MOTION_BLEND = float(os.environ.get("QX_MBLEND", "20"))


def source_cuts():
    """Индексы i, где между кадрами i и i+1 в исходнике жёсткая склейка/вспышка."""
    global _cuts
    if _cuts is None:
        _cuts = np.where(motion() > 25.0)[0]
    return _cuts


def segment(pos):
    """Границы (lo, hi) непрерывного плана исходника, которому принадлежит floor(pos)."""
    i = int(np.clip(np.floor(pos), 0, NSRC - 1))
    c = source_cuts()
    before = c[c < i]
    after = c[c >= i]
    lo = int(before[-1]) + 1 if len(before) else 0
    hi = int(after[0]) if len(after) else NSRC - 1
    return lo, hi


def frame_at(pos):
    """Кадр исходника в дробной позиции pos (интерполяция оптическим потоком).
    Позиция не выходит за границы своего плана: соседний план исходника не просвечивает."""
    f = frames()
    pos = float(np.clip(pos, 0, NSRC - 1))
    lo, hi = segment(pos)
    pos = float(np.clip(pos, lo, hi))
    i = int(np.floor(pos))
    t = pos - i
    if t < 0.02 or i >= NSRC - 1:
        return np.ascontiguousarray(f[i]).astype(np.float32)
    if t > 0.98:
        return np.ascontiguousarray(f[i + 1]).astype(np.float32)
    if motion()[i] > MOTION_BLEND:
        # быстрое движение / смаз: поток срывается → мягкое смешивание (естественный motion blur)
        return (np.ascontiguousarray(f[i]).astype(np.float32) * (1 - t) +
                np.ascontiguousarray(f[i + 1]).astype(np.float32) * t)
    f01 = _flow(i, i + 1)
    f10 = _flow(i + 1, i)
    xs, ys = _base_grid()
    a = np.ascontiguousarray(f[i])
    b = np.ascontiguousarray(f[i + 1])
    w0 = cv2.remap(a, xs - t * f01[..., 0], ys - t * f01[..., 1], cv2.INTER_LINEAR,
                   borderMode=cv2.BORDER_REFLECT)
    w1 = cv2.remap(b, xs - (1 - t) * f10[..., 0], ys - (1 - t) * f10[..., 1], cv2.INTER_LINEAR,
                   borderMode=cv2.BORDER_REFLECT)
    w0 = w0.astype(np.float32)
    w1 = w1.astype(np.float32)
    # occlusion-aware blend: где тёплые варпы расходятся — больше вес ближайшего кадра
    diff = np.abs(w0 - w1).mean(axis=2, keepdims=True)
    conf = np.clip(1.0 - (diff - 12.0) / 40.0, 0.0, 1.0)
    wt = (1 - conf) * (0.0 if t < 0.5 else 1.0) + conf * t
    return w0 * (1 - wt) + w1 * wt


def frame_blur(pos, speed):
    """Для быстрых участков (speed>1.2): смаз движения усреднением соседних кадров."""
    n = int(min(5, max(1, round(speed))))
    if n <= 1:
        return frame_at(pos)
    lo, hi = segment(pos)
    acc = np.zeros((H, W, 3), np.float32)
    for k in range(n):
        acc += np.ascontiguousarray(frames()[int(np.clip(round(pos - speed / 2 + speed * k / n), lo, hi))]).astype(np.float32)
    return acc / n


# ---------------------------------------------------------------- easing
def clamp01(x):
    return max(0.0, min(1.0, x))


def ease_in_out(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def ease_out_cubic(x):
    x = clamp01(x)
    return 1 - (1 - x) ** 3


def ease_in_cubic(x):
    x = clamp01(x)
    return x ** 3


def ease_out_expo(x):
    x = clamp01(x)
    return 1.0 if x >= 1 else 1 - 2 ** (-10 * x)


def ease_in_out_sine(x):
    x = clamp01(x)
    return -(np.cos(np.pi * x) - 1) / 2
