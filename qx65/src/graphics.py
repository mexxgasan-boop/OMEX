"""Моушн-графика: минималистичная типографика, линии, стеклянные карточки, счётчики.

Палитра строго ч/б: белый, серебро, графит. Все элементы рисуются как RGBA-спрайты
(Pillow) и композитятся в float32-кадр с субпиксельной точностью.
"""
import os
from functools import lru_cache
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from common import FONTS, W, H, clamp01, ease_out_cubic, ease_out_expo, ease_in_out

WHITE = (255, 255, 255)
SILVER = (196, 200, 205)
GREY = (150, 154, 160)
GRAPHITE = (16, 17, 19)

F = {
    "disp_thin": "InterDisplay-Thin.otf",
    "disp_xlight": "InterDisplay-ExtraLight.otf",
    "disp_light": "InterDisplay-Light.otf",
    "disp_reg": "InterDisplay-Regular.otf",
    "disp_med": "InterDisplay-Medium.otf",
    "disp_semi": "InterDisplay-SemiBold.otf",
    "light": "Inter-Light.otf",
    "reg": "Inter-Regular.otf",
    "med": "Inter-Medium.otf",
    "semi": "Inter-SemiBold.otf",
}


@lru_cache(maxsize=None)
def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, F[name]), size)


# ------------------------------------------------------------------ sprites
@lru_cache(maxsize=4096)
def text_sprite(text, fname, size, color=WHITE, tracking=0.0, shadow=0.42):
    """RGBA-спрайт строки (premultiplied float32) + метрики.
    tracking — межбуквенный интервал в долях кегля."""
    fnt = font(fname, size)
    asc, desc = fnt.getmetrics()
    track_px = tracking * size
    widths = [fnt.getlength(ch) for ch in text]
    total = sum(widths) + track_px * max(0, len(text) - 1)
    pad = int(size * 0.35) + 8
    w = int(np.ceil(total)) + 2 * pad
    h = asc + desc + 2 * pad
    img = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(img)
    x = pad
    if tracking == 0:
        d.text((x, pad), text, font=fnt, fill=255)
    else:
        for ch, cw in zip(text, widths):
            d.text((x, pad), ch, font=fnt, fill=255)
            x += cw + track_px
    a = np.asarray(img, np.float32) / 255.0
    rgb = np.empty((h, w, 3), np.float32)
    rgb[:] = np.array(color, np.float32)
    out = np.zeros((h, w, 4), np.float32)
    if shadow > 0:
        sh = np.asarray(img.filter(ImageFilter.GaussianBlur(max(3, size * 0.12))), np.float32) / 255.0
        sh = np.roll(sh, int(max(1, size * 0.04)), axis=0) * shadow
        out[..., 3] = sh  # чёрная тень: rgb=0
    # text over shadow
    out[..., :3] = rgb * a[..., None]
    out[..., 3] = a + out[..., 3] * (1 - a)
    return out, pad, total, asc


def text_width(text, fname, size, tracking=0.0):
    fnt = font(fname, size)
    return sum(fnt.getlength(c) for c in text) + tracking * size * max(0, len(text) - 1)


def composite(frame, spr, x, y, alpha=1.0, scale=1.0):
    """Наложить premultiplied RGBA-спрайт; (x, y) — левый верх области текста (без паддинга)."""
    if alpha <= 0.003:
        return
    if scale != 1.0:
        spr = cv2.resize(spr, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
    sh, sw = spr.shape[:2]
    fx, fy = x - np.floor(x), y - np.floor(y)
    ix, iy = int(np.floor(x)), int(np.floor(y))
    if fx > 0.01 or fy > 0.01:
        M = np.float32([[1, 0, fx], [0, 1, fy]])
        spr = cv2.warpAffine(spr, M, (sw + 1, sh + 1), flags=cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        sh, sw = spr.shape[:2]
    x0, y0 = max(ix, 0), max(iy, 0)
    x1, y1 = min(ix + sw, W), min(iy + sh, H)
    if x1 <= x0 or y1 <= y0:
        return
    s = spr[y0 - iy:y1 - iy, x0 - ix:x1 - ix]
    a = s[..., 3:4] * alpha
    region = frame[y0:y1, x0:x1]
    region *= (1 - a)
    region += s[..., :3] * alpha


def draw_text(frame, text, x, y, fname, size, color=WHITE, alpha=1.0, tracking=0.0,
              anchor="l", shadow=0.42, scale=1.0):
    """anchor: l / c / r по горизонтали; y — верх строки (по ascent)."""
    spr, pad, tw, asc = text_sprite(text, fname, size, color, round(tracking, 3), shadow)
    if anchor == "c":
        x = x - tw * scale / 2
    elif anchor == "r":
        x = x - tw * scale
    composite(frame, spr, x - pad * scale, y - pad * scale, alpha, scale)
    return tw * scale


def hline(frame, x0, x1, y, thick=2.0, color=WHITE, alpha=1.0):
    """Антиалиасная горизонтальная линия с дробными концами."""
    if alpha <= 0.003 or x1 - x0 < 0.5:
        return
    xa, xb = max(0.0, x0), min(float(W), x1)
    ia, ib = int(np.floor(xa)), int(np.ceil(xb))
    cov = np.ones(ib - ia, np.float32)
    cov[0] *= 1 - (xa - ia)
    cov[-1] *= 1 - (ib - xb)
    ya, yb = y - thick / 2, y + thick / 2
    ja, jb = int(np.floor(ya)), int(np.ceil(yb))
    vcov = np.ones(jb - ja, np.float32)
    vcov[0] *= 1 - (ya - ja)
    vcov[-1] *= 1 - (jb - yb)
    a = (vcov[:, None] * cov[None, :] * alpha)[..., None]
    reg = frame[ja:jb, ia:ib]
    reg *= 1 - a
    reg += a * np.array(color, np.float32)


def vline(frame, x, y0, y1, thick=2.0, color=WHITE, alpha=1.0):
    if alpha <= 0.003 or y1 - y0 < 0.5:
        return
    ya, yb = max(0.0, y0), min(float(H), y1)
    ja, jb = int(np.floor(ya)), int(np.ceil(yb))
    cov = np.ones(jb - ja, np.float32)
    cov[0] *= 1 - (ya - ja)
    cov[-1] *= 1 - (jb - yb)
    xa, xb = x - thick / 2, x + thick / 2
    ia, ib = int(np.floor(xa)), int(np.ceil(xb))
    hc = np.ones(ib - ia, np.float32)
    hc[0] *= 1 - (xa - ia)
    hc[-1] *= 1 - (ib - xb)
    a = (cov[:, None] * hc[None, :] * alpha)[..., None]
    reg = frame[ja:jb, ia:ib]
    reg *= 1 - a
    reg += a * np.array(color, np.float32)


@lru_cache(maxsize=64)
def _rounded_mask(w, h, r):
    img = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(img).rounded_rectangle([0, 0, w * 2 - 1, h * 2 - 1], radius=r * 2, fill=255)
    img = img.resize((w, h), Image.LANCZOS)
    m = np.asarray(img, np.float32) / 255.0
    # тонкая светлая кромка
    edge = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(edge).rounded_rectangle([0, 0, w * 2 - 1, h * 2 - 1], radius=r * 2, outline=255, width=3)
    edge = np.asarray(edge.resize((w, h), Image.LANCZOS), np.float32) / 255.0
    return m, edge


def glass(frame, x0, y0, x1, y1, alpha=1.0, radius=22, darken=0.62, blur=26):
    """Матовое тёмное стекло: размытие фона + графитовая тонировка + тонкая кромка."""
    if alpha <= 0.003:
        return
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    x0c, y0c, x1c, y1c = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
    w, h = x1 - x0, y1 - y0
    reg = frame[y0c:y1c, x0c:x1c]
    small = cv2.resize(reg, ((x1c - x0c) // 4 + 1, (y1c - y0c) // 4 + 1), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), blur / 4)
    bl = cv2.resize(small, (x1c - x0c, y1c - y0c), interpolation=cv2.INTER_LINEAR)
    tinted = bl * (1 - darken) + np.array(GRAPHITE, np.float32) * darken
    m, edge = _rounded_mask(w, h, radius)
    m = m[y0c - y0:y1c - y0, x0c - x0:x1c - x0, None] * alpha
    e = edge[y0c - y0:y1c - y0, x0c - x0:x1c - x0, None] * alpha * 0.16
    reg[:] = reg * (1 - m) + tinted * m
    reg[:] = reg * (1 - e) + 255.0 * e


def scrim(frame, y0, y1, strength, top_dark=False):
    """Мягкое градиентное затемнение для читаемости текста (без плашек)."""
    if strength <= 0.003:
        return
    y0, y1 = int(max(0, y0)), int(min(H, y1))
    n = y1 - y0
    g = np.linspace(0, 1, n, dtype=np.float32)
    g = g * g * (3 - 2 * g)
    if top_dark:
        g = g[::-1]
    frame[y0:y1] *= (1 - strength * g)[:, None, None]
    if not top_dark and y1 < H:
        frame[y1:] *= (1 - strength)
    if top_dark and y0 > 0:
        frame[:y0] *= (1 - strength)


def side_scrim(frame, strength, x1=820):
    """Затемнение слева направо (под списки)."""
    if strength <= 0.003:
        return
    g = np.ones(W, np.float32)
    ramp = np.linspace(1, 0, x1, dtype=np.float32)
    ramp = ramp * ramp * (3 - 2 * ramp)
    g[:x1] = ramp
    g[x1:] = 0
    g = 0.35 + 0.65 * g
    frame *= (1 - strength * g)[None, :, None]


# ------------------------------------------------------------------ helpers
def ru_num(v, decimals=0):
    s = f"{v:,.{decimals}f}".replace(",", " ").replace(".", ",")
    return s.replace(" ", " ")


def env(t, t0, t1, fin=0.45, fout=0.35):
    """Огибающая появления/исчезновения: (alpha, u_in, u_out)."""
    if t < t0 or t > t1:
        return 0.0, 0.0, 1.0
    ui = clamp01((t - t0) / fin)
    uo = clamp01((t1 - t) / fout)
    return min(ease_out_cubic(ui), ease_in_out(uo)), ui, uo
