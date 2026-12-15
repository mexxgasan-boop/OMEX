"""Рендер видеоряда: тайм-ремап (slow-mo / speed-ramp), камера, цвет, переходы, графика.

Использование:
  python3 render.py stills 5.6 16 48.5          # контрольные кадры в PNG
  python3 render.py video out.mp4 [--workers 4]  # полный рендер (без звука)
"""
import os
import sys
import subprocess
import numpy as np
import cv2
from scipy.interpolate import PchipInterpolator

import common as C
from common import FPS, W, H, clamp01, ease_in_out, ease_in_cubic, ease_out_cubic, ease_in_out_sine
import timeline as TL
import scenes

# ------------------------------------------------------------------ цвет
_shot_corr = {}


def shot_correction(shot):
    """Автонейтрализация: тени и света к нейтрально-серому (снимаем teal/orange фильтр)."""
    if shot in _shot_corr:
        return _shot_corr[shot]
    f = np.ascontiguousarray(C.frames()[TL.SHOTS[shot]["ref"]]).astype(np.float32)
    Y = f @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    dark = f[(Y > 6) & (Y < 45)]
    hi = f[(Y > 140) & (Y < 240)]
    sh = np.zeros(3, np.float32)
    hl = np.zeros(3, np.float32)
    if len(dark) > 500:
        m = dark.mean(0)
        sh = (m.mean() - m) / 255.0 / 0.75
    if len(hi) > 500:
        m = hi.mean(0)
        tgt = m.mean() + np.array([-1.0, 0.0, 1.5])   # чуть холоднее нейтрали
        hl = (tgt - m) / 255.0 / 0.55
    sh = np.clip(sh, -0.06, 0.06)
    hl = np.clip(hl, -0.06, 0.06)
    _shot_corr[shot] = (sh, hl, TL.SHOTS[shot]["gamma"])
    return _shot_corr[shot]


def _curve_lut():
    x = np.linspace(0, 1, 4096, dtype=np.float32)
    k, p = 2.3, 0.44
    s = (np.tanh(k * (x - p)) - np.tanh(-k * p)) / (np.tanh(k * (1 - p)) - np.tanh(-k * p))
    y = 0.58 * s + 0.42 * x
    # мягкое плечо в светах
    y = np.where(y > 0.85, 0.85 + (y - 0.85) * 0.75, y)
    y = 0.010 + y * (0.965 - 0.010)
    return y.astype(np.float32)


CURVE = _curve_lut()
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)


def grade(img, shot):
    sh, hl, gamma = shot_correction(shot)
    x = img * (1.0 / 255.0)
    np.clip(x, 0, 1, out=x)
    inv = 1.0 - x
    x += sh * inv * inv + hl * x * x
    np.clip(x, 0, 1, out=x)
    if gamma != 1.0:
        x = np.power(x, gamma, out=x)
    # плёночная S-кривая
    idx = (x * 4095).astype(np.int32)
    x = CURVE[idx]
    # насыщенность: окружение приглушаем, красные фонари сохраняем
    y = x @ LUMA
    red = np.clip((x[..., 0] - np.maximum(x[..., 1], x[..., 2])) * 5.0, 0, 1)
    sat = (0.84 + 0.22 * red)[..., None]
    x = y[..., None] + (x - y[..., None]) * sat
    return x * 255.0


def _vignette():
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xs / W - 0.5) * 2
    ny = (ys / H - 0.5) * 2
    r = np.sqrt(nx * nx * 0.9 + ny * ny * 0.75)
    t = np.clip((r - 0.45) / 0.75, 0, 1)
    return (1 - 0.22 * t * t * (3 - 2 * t))[..., None].astype(np.float32)


VIGNETTE = None
GRAIN = None


def finish(fr, fidx):
    global VIGNETTE, GRAIN
    if VIGNETTE is None:
        VIGNETTE = _vignette()
        rng = np.random.default_rng(7)
        GRAIN = [rng.normal(0, 1, (H // 2, W // 2)).astype(np.float32) for _ in range(6)]
    fr *= VIGNETTE
    g = GRAIN[fidx % 6]
    g = cv2.resize(np.roll(g, (fidx * 37) % 200, axis=1), (W, H), interpolation=cv2.INTER_LINEAR)
    Y = fr @ LUMA / 255.0
    amp = 1.8 * (1.0 - np.abs(Y - 0.4) * 1.2).clip(0.25, 1.0)
    fr += (g * amp)[..., None]
    return fr


# ------------------------------------------------------------------ камера
def camera(img, s, cx, cy):
    if abs(s - 1) < 1e-4 and abs(cx - 0.5) < 1e-4 and abs(cy - 0.5) < 1e-4:
        return img
    cw, ch = W / s, H / s
    x0 = np.clip(cx * W - cw / 2, 0, W - cw)
    y0 = np.clip(cy * H - ch / 2, 0, H - ch)
    M = np.float32([[s, 0, -s * x0], [0, s, -s * y0]])
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)


def sharpen(img, amount=0.32, sigma=1.3):
    bl = cv2.GaussianBlur(img, (0, 0), sigma)
    return cv2.addWeighted(img, 1 + amount, bl, -amount, 0)


# ------------------------------------------------------------------ вшитый титр плана A
_title_mask = None


def inpaint_title(img):
    global _title_mask
    x0, y0, x1, y1 = 262, 858, 815, 1032
    reg = np.clip(img[y0:y1, x0:x1], 0, 255).astype(np.uint8)
    Y = reg.mean(axis=2)
    m = (Y > 120).astype(np.uint8) * 255
    m = cv2.dilate(m, np.ones((7, 7), np.uint8))
    fixed = cv2.inpaint(reg, m, 5, cv2.INPAINT_TELEA)
    img[y0:y1, x0:x1] = fixed.astype(np.float32)
    return img


# ------------------------------------------------------------------ клип
_interp_cache = {}


def _interp(clip):
    key = id(clip)
    if key not in _interp_cache:
        u, p = zip(*clip["keys"])
        _interp_cache[key] = PchipInterpolator(np.array(u, float), np.array(p, float), extrapolate=False)
    return _interp_cache[key]


def render_clip(clip, t, extra_scale=1.0, extra_blur=0.0):
    t0, t1 = clip["t0"], clip["t1"]
    dur = t1 - t0
    u = (t - t0) / dur
    uc = clamp01(u)
    f = _interp(clip)
    pos = float(f(uc))
    du = 1.0 / (dur * FPS)
    pos2 = float(f(min(1.0, uc + du))) if uc + du <= 1 else pos + (pos - float(f(uc - du)))
    speed = abs(pos2 - pos)
    if u > 1:   # хвост для перехода — продолжаем с той же скоростью
        pos = min(C.NSRC - 1, pos + speed * (t - t1) * FPS)
    if u < 0:
        pos = max(0, pos - speed * (t0 - t) * FPS)
    img = C.frame_blur(pos, speed) if speed > 1.35 else C.frame_at(pos)
    if clip.get("inpaint_title"):
        img = inpaint_title(img)
    s0, s1, cx0, cy0, cx1, cy1 = clip["cam"]
    e = ease_in_out_sine(clamp01(u))
    s = (s0 + (s1 - s0) * e) * extra_scale
    cx = cx0 + (cx1 - cx0) * e
    cy = cy0 + (cy1 - cy0) * e
    img = camera(img, max(1.0, s), cx, cy)
    img = sharpen(img)
    img = grade(img, clip["shot"])
    b = 0.0
    if "blur" in clip:
        b0, b1 = clip["blur"]
        b = b0 + (b1 - b0) * ease_in_out(clamp01(u / 0.4))
    b = max(b, extra_blur)
    if b > 0.3:
        img = cv2.GaussianBlur(img, (0, 0), b)
    if clip.get("dim"):
        img *= 1 - clip["dim"] * ease_in_out(clamp01((t - t0) / 0.35))
    if clip.get("side"):
        scenes.side_scrim(img, clip["side"])
    if clip.get("title_scrim"):
        a = ease_in_out(clamp01((t - t0) / 0.6))
        scenes.scrim(img, 60, 900, 0.62 * a, top_dark=True)
    if "reveal" in clip:
        r0, r1 = clip["reveal"]
        k = ease_in_cubic(clamp01((t - r0) / (r1 - r0)))
        img *= k
    if "outro" in clip:
        o0, o1 = clip["outro"]
        img *= 1 - ease_in_out(clamp01((t - o0) / (o1 - o0)))
    return img


def compose(t):
    """Кадр таймлайна в момент t (с учётом переходов)."""
    clips = TL.CLIPS
    fr = None
    for i, c in enumerate(clips):
        t0, t1 = c["t0"], c["t1"]
        nxt = clips[i + 1] if i + 1 < len(clips) else None
        prv = clips[i - 1] if i > 0 else None
        tin = c["tin"] if prv and abs(prv["t1"] - t0) < 1e-6 else "cut"
        tout = nxt["tin"] if nxt and abs(nxt["t0"] - t1) < 1e-6 else "cut"
        if c["tout"] != "cut" and tout == "cut":
            tout = c["tout"]
        din = TL.TRANS.get(tin, 0.0)
        dout = TL.TRANS.get(tout, 0.0)
        lo = t0 - (din / 2 if tin == "dissolve" else 0)
        hi = t1 + (dout / 2 if tout == "dissolve" else 0)
        if not (lo <= t < hi):
            continue
        es, eb, w = 1.0, 0.0, 1.0
        if tin == "zoom" and t < t0 + din / 2:
            k = 1 - ease_out_cubic(clamp01((t - t0) / (din / 2)))
            es, eb = 1 + 0.22 * k, 10 * k
        if tout == "zoom" and t > t1 - TL.TRANS["zoom"] / 2:
            k = ease_in_cubic(clamp01((t - (t1 - TL.TRANS["zoom"] / 2)) / (TL.TRANS["zoom"] / 2)))
            es, eb = 1 + 0.22 * k, 10 * k
        img = render_clip(c, t, es, eb)
        if tin == "black" and t < t0 + din / 2:
            img *= ease_in_out(clamp01((t - t0) / (din / 2)))
        if tout == "black" and t > t1 - dout / 2:
            img *= 1 - ease_in_out(clamp01((t - (t1 - dout / 2)) / (dout / 2)))
        if tin == "dissolve" and t < t0 + din / 2:
            w = ease_in_out(clamp01((t - lo) / din))
        if fr is None or w >= 0.999:
            fr = img if fr is None else img
        else:
            fr = fr * (1 - w) + img * w
    if fr is None:
        fr = np.zeros((H, W, 3), np.float32)
    return fr


def frame(t, fidx):
    fr = compose(t)
    scenes.scrims(fr, t)
    scenes.overlay(fr, t)
    fr = finish(fr, fidx)
    return np.clip(fr, 0, 255).astype(np.uint8)


# ------------------------------------------------------------------ вывод
ENC = ["-c:v", "libx264", "-preset", "slow", "-crf", "16", "-profile:v", "high", "-level", "4.2",
       "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
       "-color_range", "tv", "-g", "60", "-bf", "3"]


def render_range(args):
    a, b, path = args
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", *ENC, "-vf", "scale=out_color_matrix=bt709:out_range=tv",
                          path], stdin=subprocess.PIPE)
    for n in range(a, b):
        p.stdin.write(frame(n / FPS, n).tobytes())
        if (n - a) % 150 == 0:
            print(f"[{os.getpid()}] {n}/{b}", flush=True)
    p.stdin.close()
    p.wait()
    return path


def main():
    mode = sys.argv[1]
    if mode == "stills":
        out = os.path.join(C.WORK, "stills")
        os.makedirs(out, exist_ok=True)
        for s in sys.argv[2:]:
            t = float(s)
            img = frame(t, int(t * FPS))
            cv2.imwrite(os.path.join(out, f"t{t:06.2f}.png"), cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
            print("saved", t)
    elif mode == "video":
        path = sys.argv[2]
        workers = 4
        if "--workers" in sys.argv:
            workers = int(sys.argv[sys.argv.index("--workers") + 1])
        t_from = float(sys.argv[sys.argv.index("--from") + 1]) if "--from" in sys.argv else 0
        t_to = float(sys.argv[sys.argv.index("--to") + 1]) if "--to" in sys.argv else TL.DURATION
        n0, n1 = int(round(t_from * FPS)), int(round(t_to * FPS))
        C.frames()
        bounds = np.linspace(n0, n1, workers + 1).astype(int)
        parts = [(int(bounds[i]), int(bounds[i + 1]), f"{path}.part{i}.mp4") for i in range(workers)]
        from multiprocessing import Pool
        with Pool(workers) as pool:
            pool.map(render_range, parts)
        lst = path + ".txt"
        with open(lst, "w") as fh:
            for _, _, pp in parts:
                fh.write(f"file '{pp}'\n")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", path],
                       check=True)
        for _, _, pp in parts:
            os.remove(pp)
        os.remove(lst)
        print("done", path)


if __name__ == "__main__":
    main()
