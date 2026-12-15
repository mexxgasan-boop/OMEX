"""Графика по сценам: титр, главы, подписи, карточки характеристик, списки, финал."""
import numpy as np
from common import clamp01, ease_out_cubic, ease_out_expo, ease_in_out, ease_in_cubic, W, H
from graphics import (draw_text, hline, vline, glass, scrim, side_scrim, text_width, env, ru_num,
                      WHITE, SILVER, GREY)

L = 80          # левое поле (safe area)
MAXW = W - 2 * L


def wrap(text, fname, size, maxw, tracking=0.0):
    words, lines, cur = text.split(" "), [], ""
    for w_ in words:
        test = (cur + " " + w_).strip()
        if text_width(test, fname, size, tracking) <= maxw or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w_
    if cur:
        lines.append(cur)
    return lines


# ------------------------------------------------------------------ титр
def title(fr, t, t0=5.0, t1=7.45, y=250):
    if t < t0 or t > t1:
        return
    out = ease_in_out(clamp01((t - (t1 - 0.42)) / 0.42))
    sc = 1.0 + 0.06 * out
    a_out = 1 - out
    cx = W / 2
    u = clamp01((t - t0) / 1.15)
    tr = 0.95 - 0.40 * ease_out_expo(u)
    a = ease_out_cubic(clamp01((t - t0 - 0.05) / 0.7)) * a_out
    draw_text(fr, "INFINITI", cx, y, "disp_light", 46, WHITE, a, tracking=tr, anchor="c", scale=sc)
    u2 = clamp01((t - t0 - 0.3) / 0.7)
    a2 = ease_out_cubic(u2) * a_out
    dy = 26 * (1 - ease_out_cubic(u2))
    draw_text(fr, "QX65", cx, y + 62 + dy, "disp_xlight", 196, WHITE, a2, tracking=0.02, anchor="c",
              scale=sc * (1.03 - 0.03 * ease_out_cubic(u2)))
    u3 = clamp01((t - t0 - 0.55) / 0.75)
    half = 150 * ease_out_expo(u3) * sc
    hline(fr, cx - half, cx + half, y + 300, 1.6, WHITE, 0.85 * a_out)
    u4 = clamp01((t - t0 - 0.95) / 0.7)
    draw_text(fr, "2026", cx, y + 326, "disp_reg", 40, WHITE, 0.92 * ease_out_cubic(u4) * a_out,
              tracking=0.9 - 0.3 * ease_out_expo(u4), anchor="c", scale=sc)


# ------------------------------------------------------------------ глава
def chapter(fr, t, t0, t1, num, name, y=300):
    a, ui, uo = env(t, t0, t1, 0.55, 0.4)
    if a <= 0:
        return
    dx = -18 * (1 - ease_out_cubic(ui))
    draw_text(fr, num, L + dx, y, "disp_light", 40, SILVER, a)
    lw = 86 * ease_out_expo(clamp01((t - t0 - 0.12) / 0.6))
    hline(fr, L + 64, L + 64 + lw, y + 25, 1.5, WHITE, 0.8 * a)
    a2 = a * ease_out_cubic(clamp01((t - t0 - 0.22) / 0.5))
    draw_text(fr, name, L + 172 + dx * 0.5, y + 10, "med", 28, WHITE, a2, tracking=0.32)


# ------------------------------------------------------------------ нижняя подпись
def lower(fr, t, t0, t1, cat, main, y=1300, size=40):
    a, ui, uo = env(t, t0, t1, 0.5, 0.38)
    if a <= 0:
        return
    lines = wrap(main, "disp_reg", size, MAXW - 30)
    h = 44 + len(lines) * (size * 1.22)
    bar = h * ease_out_expo(clamp01((t - t0) / 0.55))
    vline(fr, L + 1, y, y + bar, 2.0, WHITE, 0.9 * a)
    dx = -16 * (1 - ease_out_cubic(ui)) - 8 * (1 - uo)
    a1 = a * ease_out_cubic(clamp01((t - t0 - 0.08) / 0.45))
    draw_text(fr, cat, L + 26 + dx, y + 2, "med", 23, SILVER, a1, tracking=0.28)
    for k, ln in enumerate(lines):
        ak = a * ease_out_cubic(clamp01((t - t0 - 0.18 - 0.08 * k) / 0.5))
        draw_text(fr, ln, L + 26 + dx, y + 40 + k * size * 1.22, "disp_reg", size, WHITE, ak)


def block(fr, t, t0, t1, label, main, sub, y=1180):
    """Крупный информационный блок (сцена 2)."""
    a, ui, uo = env(t, t0, t1, 0.6, 0.4)
    if a <= 0:
        return
    dy = 18 * (1 - ease_out_cubic(ui))
    a1 = a * ease_out_cubic(clamp01((t - t0) / 0.5))
    draw_text(fr, label, L, y + dy, "med", 23, SILVER, a1, tracking=0.3)
    lw = 70 * ease_out_expo(clamp01((t - t0 - 0.1) / 0.6))
    hline(fr, L, L + lw, y + 44 + dy, 1.5, WHITE, 0.8 * a)
    lines = wrap(main, "disp_light", 66, MAXW)
    yy = y + 66
    for k, ln in enumerate(lines):
        ak = a * ease_out_cubic(clamp01((t - t0 - 0.15 - 0.1 * k) / 0.6))
        draw_text(fr, ln, L, yy + dy * (1.3 + 0.3 * k), "disp_light", 66, WHITE, ak)
        yy += 78
    for k, ln in enumerate(wrap(sub, "reg", 31, MAXW)):
        ak = a * ease_out_cubic(clamp01((t - t0 - 0.45 - 0.08 * k) / 0.55))
        draw_text(fr, ln, L, yy + 18 + k * 42 + dy * 1.6, "reg", 31, SILVER, ak)


# ------------------------------------------------------------------ карточки характеристик
def card_frame(fr, t, t0, t1, box):
    a, ui, uo = env(t, t0, t1, 0.5, 0.38)
    if a <= 0:
        return 0, 0
    x0, y0, x1, y1 = box
    dy = 22 * (1 - ease_out_cubic(ui))
    glass(fr, x0, y0 + dy, x1, y1 + dy, a)
    return a, dy


def card_label(fr, t, t0, x, y, text, a):
    a1 = a * ease_out_cubic(clamp01((t - t0 - 0.1) / 0.45))
    draw_text(fr, text, x, y, "med", 22, SILVER, a1, tracking=0.3, shadow=0)
    hline(fr, x, x + 56 * ease_out_expo(clamp01((t - t0 - 0.15) / 0.6)), y + 40, 1.4, WHITE, 0.7 * a)


def count(t, t0, target, dur=1.25, decimals=0):
    v = target * ease_out_expo(clamp01((t - t0) / dur))
    return ru_num(v, decimals)


def spec_engine(fr, t, t0=45.35, t1=47.35):
    box = (60, 800, 1020, 1128)
    a, dy = card_frame(fr, t, t0, t1, box)
    if a <= 0:
        return
    x, y = 112, 838 + dy
    card_label(fr, t, t0, x, y, "ДВИГАТЕЛЬ", a)
    ak = a * ease_out_cubic(clamp01((t - t0 - 0.2) / 0.6))
    draw_text(fr, "2.0 VC-Turbo", x, y + 66, "disp_light", 92, WHITE, ak, shadow=0)
    ak2 = a * ease_out_cubic(clamp01((t - t0 - 0.45) / 0.6))
    draw_text(fr, "Рядный 4-цилиндровый, турбонаддув", x, y + 186, "reg", 30, SILVER, ak2, shadow=0)
    draw_text(fr, "Переменная степень сжатия 8,0–14,0 : 1", x, y + 228, "reg", 30, SILVER, ak2, shadow=0)


def spec_power(fr, t, t0=47.6, t1=49.9):
    box = (60, 660, 1020, 1305)
    a, dy = card_frame(fr, t, t0, t1, box)
    if a <= 0:
        return
    x, y = 112, 700 + dy
    card_label(fr, t, t0, x, y, "МОЩНОСТЬ", a)
    ak = a * ease_out_cubic(clamp01((t - t0 - 0.15) / 0.5))
    wv = draw_text(fr, count(t, t0 + 0.15, 268), x, y + 52, "disp_xlight", 150, WHITE, ak, shadow=0)
    draw_text(fr, "hp", x + max(wv, text_width("268", "disp_xlight", 150)) + 18, y + 142, "disp_light", 46, WHITE,
              ak, shadow=0)
    ak2 = a * ease_out_cubic(clamp01((t - t0 - 0.6) / 0.5))
    draw_text(fr, "≈ 272 л. с.  ·  200 кВт  (SAE, США)", x, y + 228, "reg", 29, SILVER, ak2, shadow=0)
    hline(fr, x, 968, y + 290, 1.0, WHITE, 0.22 * a)
    y2 = y + 318
    card_label(fr, t, t0 + 0.35, x, y2, "КРУТЯЩИЙ МОМЕНТ", a)
    ak3 = a * ease_out_cubic(clamp01((t - t0 - 0.5) / 0.5))
    wv = draw_text(fr, count(t, t0 + 0.5, 388), x, y2 + 52, "disp_xlight", 150, WHITE, ak3, shadow=0)
    draw_text(fr, "Н·м", x + max(wv, text_width("388", "disp_xlight", 150)) + 18, y2 + 142, "disp_light", 46,
              WHITE, ak3, shadow=0)
    ak4 = a * ease_out_cubic(clamp01((t - t0 - 0.95) / 0.5))
    draw_text(fr, "286 lb-ft", x, y2 + 228, "reg", 29, SILVER, ak4, shadow=0)


def spec_drive(fr, t, t0=50.1, t1=52.4):
    box = (60, 720, 1020, 1200)
    a, dy = card_frame(fr, t, t0, t1, box)
    if a <= 0:
        return
    x, y = 112, 760 + dy
    card_label(fr, t, t0, x, y, "ТРАНСМИССИЯ", a)
    ak = a * ease_out_cubic(clamp01((t - t0 - 0.15) / 0.5))
    draw_text(fr, "9-ступенчатый автомат", x, y + 64, "disp_light", 58, WHITE, ak, shadow=0)
    hline(fr, x, 968, y + 170, 1.0, WHITE, 0.22 * a)
    card_label(fr, t, t0 + 0.4, x, y + 200, "ПРИВОД", a)
    ak2 = a * ease_out_cubic(clamp01((t - t0 - 0.55) / 0.5))
    draw_text(fr, "Полный — во всех версиях", x, y + 264, "disp_light", 58, WHITE, ak2, shadow=0)
    ak3 = a * ease_out_cubic(clamp01((t - t0 - 0.8) / 0.5))
    draw_text(fr, "Буксировка — до 2 722 кг", x, y + 350, "reg", 30, SILVER, ak3, shadow=0)


def spec_fuel(fr, t, t0=52.6, t1=54.9):
    box = (60, 700, 1020, 1220)
    a, dy = card_frame(fr, t, t0, t1, box)
    if a <= 0:
        return
    x, y = 112, 740 + dy
    card_label(fr, t, t0, x, y, "РАСХОД · EPA, СМЕШАННЫЙ ЦИКЛ", a)
    ak = a * ease_out_cubic(clamp01((t - t0 - 0.15) / 0.5))
    wv = draw_text(fr, count(t, t0 + 0.15, 10.7, 1.2, 1), x, y + 52, "disp_xlight", 150, WHITE, ak, shadow=0)
    draw_text(fr, "л / 100 км", x + max(wv, text_width("10,7", "disp_xlight", 150)) + 20, y + 142, "disp_light",
              44, WHITE, ak, shadow=0)
    ak2 = a * ease_out_cubic(clamp01((t - t0 - 0.6) / 0.5))
    hline(fr, x, 968, y + 262, 1.0, WHITE, 0.22 * a)
    draw_text(fr, "Город 11,8  ·  Трасса 9,0 л / 100 км", x, y + 292, "reg", 31, WHITE, ak2, shadow=0)
    draw_text(fr, "Бензин премиум-класса", x, y + 340, "reg", 31, WHITE, ak2, shadow=0)
    ak3 = a * ease_out_cubic(clamp01((t - t0 - 0.9) / 0.5))
    draw_text(fr, "Пересчёт из 20 / 26 / 22 mpg (EPA, США)", x, y + 400, "reg", 25, GREY, ak3, shadow=0)


def spec_misc(fr, t, t0=55.1, t1=57.4):
    box = (60, 640, 1020, 1270)
    a, dy = card_frame(fr, t, t0, t1, box)
    if a <= 0:
        return
    x, y = 112, 680 + dy
    card_label(fr, t, t0, x, y, "РАЗГОН 0–100 КМ/Ч", a)
    ak = a * ease_out_cubic(clamp01((t - t0 - 0.15) / 0.5))
    draw_text(fr, "Официально", x, y + 62, "disp_light", 60, WHITE, ak, shadow=0)
    draw_text(fr, "не заявлен", x, y + 134, "disp_light", 60, WHITE, ak, shadow=0)
    hline(fr, x, 968, y + 238, 1.0, WHITE, 0.22 * a)
    card_label(fr, t, t0 + 0.35, x, y + 266, "СНАРЯЖЁННАЯ МАССА", a)
    ak2 = a * ease_out_cubic(clamp01((t - t0 - 0.5) / 0.5))
    draw_text(fr, "2 115 – 2 139 кг", x, y + 326, "disp_light", 56, WHITE, ak2, shadow=0)
    hline(fr, x, 968, y + 420, 1.0, WHITE, 0.22 * a)
    card_label(fr, t, t0 + 0.6, x, y + 448, "БУКСИРОВКА", a)
    ak3 = a * ease_out_cubic(clamp01((t - t0 - 0.75) / 0.5))
    draw_text(fr, "до 2 722 кг", x, y + 508, "disp_light", 56, WHITE, ak3, shadow=0)


def spec_dims(fr, t, t0=57.6, t1=59.8):
    box = (60, 620, 1020, 1290)
    a, dy = card_frame(fr, t, t0, t1, box)
    if a <= 0:
        return
    x, y = 112, 660 + dy
    card_label(fr, t, t0, x, y, "РАЗМЕРЫ И БАГАЖНИК", a)
    rows = [("Длина", "≈ 5 042 мм"), ("Колёсная база", "2 900 мм"), ("Высота", "1 770 мм"),
            ("Багажник", "1 014 л"), ("Со сложенным 2-м рядом", "до 1 917 л")]
    for k, (lab, val) in enumerate(rows):
        ak = a * ease_out_cubic(clamp01((t - t0 - 0.15 - 0.12 * k) / 0.5))
        yy = y + 78 + k * 104
        draw_text(fr, lab, x, yy + 14, "reg", 31, SILVER, ak, shadow=0)
        draw_text(fr, val, 968, yy, "disp_light", 50, WHITE, ak, anchor="r", shadow=0)
        if k < len(rows) - 1:
            hline(fr, x, 968, yy + 84, 1.0, WHITE, 0.16 * ak)


def spec_footer(fr, t, t0=45.3, t1=59.85):
    a, _, _ = env(t, t0, t1, 0.6, 0.4)
    if a <= 0:
        return
    # под заголовком раздела, в зоне верхнего затемнения (внизу кадра — номерной знак и UI соцсетей)
    draw_text(fr, "Данные INFINITI USA для 2027 QX65 (рынок США).", L, 384, "reg", 24, SILVER, a * 0.9)
    draw_text(fr, "На других рынках характеристики могут отличаться.", L, 418, "reg", 24, SILVER, a * 0.9)


# ------------------------------------------------------------------ комфорт AUTOGRAPH
def autograph(fr, t, t0=42.75, t1=44.85):
    box = (60, 760, 1020, 1200)
    a, dy = card_frame(fr, t, t0, t1, box)
    if a <= 0:
        return
    x, y = 112, 800 + dy
    card_label(fr, t, t0, x, y, "ВЕРСИЯ AUTOGRAPH", a)
    items = ["Кожа semi-aniline со стёжкой", "Массаж передних кресел", "Проекционный дисплей 10,8″",
             "Klipsch Reference Premiere, 20 динамиков"]
    for k, it in enumerate(items):
        ak = a * ease_out_cubic(clamp01((t - t0 - 0.2 - 0.15 * k) / 0.5))
        draw_text(fr, it, x, y + 72 + k * 76, "disp_light", 44, WHITE, ak, shadow=0)


# ------------------------------------------------------------------ списки
PROS = [
    ("Дизайн", "Фастбэк, решётка «бамбуковый лес», Digital Piano Key"),
    ("Двигатель", "VC-Turbo с переменной степенью сжатия, 388 Н·м"),
    ("Полный привод", "В базе, буксировка до 2 722 кг"),
    ("Технологии", "Экраны 2 × 12,3″, ProPILOT Assist в базе"),
    ("Практичность", "Багажник 1 014 – 1 917 л"),
    ("Комфорт", "Массаж и кожа semi-aniline (AUTOGRAPH)"),
]

CONS = [
    ("ФАКТ", "Расход ≈ 10,7 л/100 км и бензин премиум-класса"),
    ("ФАКТ", "Только 5 мест: третьего ряда, как у QX60, нет"),
    ("ФАКТ", "Лучшие опции — только в AUTOGRAPH: ProPILOT Assist 2.1, массаж, Klipsch 20"),
    ("ФАКТ", "Разгон 0–100 км/ч не заявлен; масса ≈ 2,1 т"),
    ("МНЕНИЕ", "По тест-драйвам: неспешный старт, гул мотора под нагрузкой"),
]


def pros(fr, t, t0=60.1, t1=67.3, start=60.6, step=0.75):
    a, ui, uo = env(t, t0, t1, 0.5, 0.4)
    if a <= 0:
        return
    chapter(fr, t, t0, t1, "04", "ПРЕИМУЩЕСТВА", y=330)
    y = 470
    for k, (head, det) in enumerate(PROS):
        tk = start + k * step
        ak = a * ease_out_cubic(clamp01((t - tk) / 0.5))
        if ak <= 0:
            y += 150
            continue
        dx = -14 * (1 - ease_out_cubic(clamp01((t - tk) / 0.5)))
        draw_text(fr, f"0{k + 1}", L + dx, y + 8, "disp_light", 28, GREY, ak)
        draw_text(fr, head, L + 70 + dx, y, "disp_med", 44, WHITE, ak)
        lines = wrap(det, "reg", 28, MAXW - 70)
        for j, ln in enumerate(lines):
            draw_text(fr, ln, L + 70 + dx, y + 60 + j * 36, "reg", 28, SILVER, ak)
        hl = (MAXW - 70) * ease_out_expo(clamp01((t - tk - 0.1) / 0.7))
        hline(fr, L + 70, L + 70 + hl, y + 60 + len(lines) * 36 + 16, 1.0, WHITE, 0.18 * ak)
        y += 60 + len(lines) * 36 + 44


def cons(fr, t, t0=67.6, t1=77.3, start=68.1, step=1.1):
    a, ui, uo = env(t, t0, t1, 0.5, 0.4)
    if a <= 0:
        return
    chapter(fr, t, t0, t1, "05", "НЕДОСТАТКИ", y=330)
    y = 470
    for k, (tag, det) in enumerate(CONS):
        tk = start + k * step
        ak = a * ease_out_cubic(clamp01((t - tk) / 0.5))
        lines = wrap(det, "disp_reg", 38, MAXW - 10)
        hgt = 52 + len(lines) * 48 + 40
        if ak <= 0:
            y += hgt
            continue
        dx = -14 * (1 - ease_out_cubic(clamp01((t - tk) / 0.5)))
        # тег: контурная рамка, без цвета; «МНЕНИЕ» — тусклее
        tw = text_width(tag, "med", 20, 0.25)
        col = WHITE if tag == "ФАКТ" else GREY
        bx0, by0 = L + dx, y
        hline(fr, bx0, bx0 + tw + 28, by0, 1.2, col, 0.7 * ak)
        hline(fr, bx0, bx0 + tw + 28, by0 + 36, 1.2, col, 0.7 * ak)
        vline(fr, bx0, by0, by0 + 36, 1.2, col, 0.7 * ak)
        vline(fr, bx0 + tw + 28, by0, by0 + 36, 1.2, col, 0.7 * ak)
        draw_text(fr, tag, bx0 + 14, by0 + 7, "med", 20, col, ak, tracking=0.25)
        for j, ln in enumerate(lines):
            draw_text(fr, ln, L + dx, y + 52 + j * 48, "disp_reg", 38, WHITE if tag == "ФАКТ" else SILVER, ak)
        y += hgt
    al = a * ease_out_cubic(clamp01((t - (start + 5 * step)) / 0.6))
    draw_text(fr, "ФАКТ — по данным INFINITI и EPA", L, 1430, "reg", 24, SILVER, al)
    draw_text(fr, "МНЕНИЕ — субъективные оценки обозревателей", L, 1464, "reg", 24, SILVER, al)


# ------------------------------------------------------------------ финал
def verdict(fr, t, t0=80.3, t1=83.55):
    block(fr, t, t0, t1, "КОМУ ПОДОЙДЁТ",
          "Тем, кто выбирает стиль купе",
          "без отказа от комфорта, технологий и полного привода", y=1150)


def endcard(fr, t, t0=87.0, t1=89.5):
    if t < t0:
        return
    a = ease_out_cubic(clamp01((t - t0) / 0.8))
    a *= 1 - ease_in_out(clamp01((t - (t1 - 0.6)) / 0.6))
    cx, y = W / 2, 760
    draw_text(fr, "INFINITI", cx, y, "disp_light", 42, WHITE, a, tracking=0.55 - 0.05 * a, anchor="c", shadow=0)
    draw_text(fr, "QX65", cx, y + 58, "disp_xlight", 150, WHITE, a, tracking=0.02, anchor="c", shadow=0)
    hline(fr, cx - 110 * ease_out_expo(clamp01((t - t0 - 0.2) / 0.8)), cx + 110 * ease_out_expo(clamp01((t - t0 - 0.2) / 0.8)),
          y + 246, 1.4, WHITE, 0.8 * a)
    draw_text(fr, "2026", cx, y + 270, "disp_light", 34, SILVER, a, tracking=0.6, anchor="c", shadow=0)
    a2 = a * ease_out_cubic(clamp01((t - t0 - 0.5) / 0.6))
    draw_text(fr, "от $53 990  ·  MSRP США, без доставки", cx, y + 360, "reg", 26, GREY, a2, anchor="c", shadow=0)


# ------------------------------------------------------------------ план графики
def overlay(fr, t):
    """Вызывается для каждого кадра после цветокоррекции."""
    # сцена 1
    title(fr, t)
    # сцена 2
    block(fr, t, 7.85, 11.0, "НОВАЯ МОДЕЛЬ", "Фастбэк-кроссовер", "Два ряда · пять мест · полный привод", y=300)
    block(fr, t, 11.4, 14.8, "ПРОИСХОЖДЕНИЕ", "Родственник QX60",
          "Премьера — 2026 · модельный год (США) — 2027", y=300)
    # сцена 3
    chapter(fr, t, 15.15, 17.35, "01", "ЭКСТЕРЬЕР")
    lower(fr, t, 15.6, 17.35, "РЕШЁТКА", "Мотив японского бамбукового леса")
    lower(fr, t, 17.85, 20.45, "ОПТИКА", "Светодиодные ДХО Digital Piano Key")
    lower(fr, t, 20.95, 22.95, "КОЛЁСА", "20″ — LUXE и SPORT · 21″ — AUTOGRAPH")
    lower(fr, t, 23.45, 26.1, "СИЛУЭТ", "Фастбэк: крыша плавно стекает к корме")
    lower(fr, t, 26.55, 28.6, "ЗАДНИЕ ФОНАРИ", "Сквозная LED-полоса — мотив килей самолёта")
    lower(fr, t, 29.05, 32.1, "ДЕТАЛИ", "Буквы INFINITI во всю ширину кормы")
    # сцена 4
    chapter(fr, t, 32.65, 34.85, "02", "ИНТЕРЬЕР")
    lower(fr, t, 33.05, 34.85, "ПРИБОРЫ", "Цифровая панель 12,3″")
    lower(fr, t, 35.45, 37.35, "МУЛЬТИМЕДИА", "Экран 12,3″ и беспроводной Apple CarPlay")
    lower(fr, t, 37.95, 39.85, "УПРАВЛЕНИЕ", "Джойстик, режимы D-MODE, Auto Hold")
    lower(fr, t, 40.45, 42.35, "АУДИО", "Klipsch: 16 динамиков, в AUTOGRAPH — 20")
    autograph(fr, t)
    # сцена 5
    chapter(fr, t, 45.15, 59.85, "03", "ХАРАКТЕРИСТИКИ")
    spec_engine(fr, t)
    spec_power(fr, t)
    spec_drive(fr, t)
    spec_fuel(fr, t)
    spec_misc(fr, t)
    spec_dims(fr, t)
    spec_footer(fr, t)
    # сцены 6–7
    pros(fr, t)
    cons(fr, t)
    # сцена 8
    verdict(fr, t)
    endcard(fr, t)


def scrims(fr, t):
    """Затемнения под текстом — до графики, после цвета."""
    def ramp(t0, t1, fi=0.5, fo=0.4):
        return env(t, t0, t1, fi, fo)[0]
    s_bottom = max(ramp(15.4, 32.3), ramp(32.8, 42.5), ramp(80.1, 83.7))
    if s_bottom > 0:
        scrim(fr, 1000, 1700, 0.62 * s_bottom)
    s_s2 = ramp(7.6, 14.9)
    if s_s2 > 0:
        scrim(fr, 100, 760, 0.72 * s_s2, top_dark=True)
    s_top = max(ramp(15.0, 17.5), ramp(32.5, 35.0), ramp(45.0, 60.0), ramp(60.0, 67.5), ramp(67.5, 77.5))
    if s_top > 0:
        scrim(fr, 120, 560, 0.5 * s_top, top_dark=True)

