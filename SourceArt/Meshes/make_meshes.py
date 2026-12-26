"""Модели тестовой сцены: домик станции, оборудование, мачта, вехи, камни и рельеф. Всё построено кодом.

    python make_meshes.py                  нужны bpy (Blender) и numpy
    python make_meshes.py SM_Door SM_Lamp  только выбранные

Кроме FBX пишет layout.json: где что стоит на рельефе и какого размера должна оказаться каждая модель.
"""
import json
import math
import subprocess
import sys
import zlib

import numpy as np

import kit
from kit import Model, unit

WIND_DEG = -30.0  # куда дует преобладающий ветер: по нему вытянуты заносы и лежит иней

# Домик 6 x 5 м внутри. Объём и место двери те же, что у AWhiteoutShelter и AWhiteoutProtoArena.
FLOOR, CEILING = 10.0, 270.0
DOOR = (-50.0, 50.0, FLOOR, 220.0)
FRONT_WINDOW = (130.0, 212.0, 118.0, 184.0)
SIDE_WINDOW = (40.0, 140.0, 118.0, 184.0)


def rng_for(name):
    return np.random.default_rng(zlib.crc32(name.encode()))


def smooth(edge0, edge1, x):
    t = np.clip((np.asarray(x, float) - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


# --- Шум ---------------------------------------------------------------------------------------------

_SHUFFLE = np.random.default_rng(7).permutation(256)
_SHUFFLE = np.concatenate([_SHUFFLE, _SHUFFLE])
_DIRECTIONS = np.stack([np.cos(np.arange(256) * 2.399963), np.sin(np.arange(256) * 2.399963)], -1)


def noise2(x, y):
    """Шум Перлина, примерно от -1 до 1."""
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    cx, cy = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - cx, y - cy

    def corner(ox, oy):
        d = _DIRECTIONS[_SHUFFLE[_SHUFFLE[(cx + ox) & 255] + ((cy + oy) & 255)]]
        return d[..., 0] * (fx - ox) + d[..., 1] * (fy - oy)

    u, v = fx ** 3 * (fx * (6 * fx - 15) + 10), fy ** 3 * (fy * (6 * fy - 15) + 10)
    low = corner(0, 0) + u * (corner(1, 0) - corner(0, 0))
    high = corner(0, 1) + u * (corner(1, 1) - corner(0, 1))
    return 1.5 * (low + v * (high - low))


def layered(x, y, octaves=4, gain=0.5):
    return sum(gain ** k * noise2(x * 2 ** k + 17.3 * k, y * 2 ** k - 9.1 * k) for k in range(octaves))


def ridged(x, y, octaves=5):
    """Острые гребни: горы."""
    total, weight, gain = 0.0, 1.0, 1.0
    for k in range(octaves):
        layer = (1.0 - np.abs(noise2(x * 2 ** k + 31.7 * k, y * 2 ** k + 5.3 * k))) ** 2
        total = total + gain * weight * layer
        weight, gain = np.clip(layer * 1.6, 0.0, 1.0), gain * 0.5
    return total / 1.9


# --- Рельеф ------------------------------------------------------------------------------------------

def ground(x, y):
    """Высота снега в точке, см. По этой же функции расставляются предметы."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    far = np.hypot(x, y)
    height = smooth(2500, 14000, far) * (210 * layered(x / 9000, y / 9000, 3) + 60)
    height = height + smooth(700, 2600, far) * (16 * noise2(x / 1100, y / 1100) + 9 * noise2(x / 900 + 3.0, y / 210))
    height = height + smooth(16000, 42000, far) * 2600 * (0.6 + 0.4 * noise2(x / 21000, y / 21000))

    # Занос за домиком: ветер обтекает углы и складывает снег двумя сходящимися гребнями.
    angle = math.radians(WIND_DEG)
    along, across = x * math.cos(angle) + y * math.sin(angle), -x * math.sin(angle) + y * math.cos(angle)
    tail = np.exp(-np.maximum(along - 380.0, 0.0) / 620.0) * smooth(150, 460, along)
    crest = np.exp(-((np.abs(across) - 290.0 + 0.10 * np.maximum(along, 0)) / 135.0) ** 2)
    height = height + tail * (128 * crest + 62 * np.exp(-(across / 330.0) ** 4)) * (1.0 + 0.16 * noise2(x / 160, y / 160))
    # С наветренной стороны перед стеной всегда остаётся выдутый ров, а за ним невысокий вал.
    berm = np.exp(-((x + 640.0 + 40 * noise2(y / 260, 4.0)) / 130.0) ** 2) * smooth(170, 330, np.abs(y)) * smooth(900, 520, np.abs(y))
    height = height + 38 * berm
    side = smooth(150, 0, np.abs(y) - 262) * (np.abs(y) > 262) * smooth(-420, -120, x) * smooth(520, 260, x)
    height = height + 46 * side * (1.0 + 0.3 * noise2(x / 120, y / 120))
    # Возле генератора, канистры и на тропе снег утоптан.
    for cx, cy, r in ((-380, 420, 210), (-640, -520, 150), (-330, 0, 190)):
        flat = smooth(r * 1.7, r * 0.8, np.hypot(x - cx, y - cy))
        height = height * (1.0 - flat)
    path = smooth(150, 70, np.abs(y + 60 * np.sin(x / 620.0))) * smooth(-2700, -2300, x) * smooth(-250, -420, x)
    height = height * (1.0 - 0.8 * path) - 5.0 * path
    # Под полом снега нет.
    inside = (np.abs(x) < 316) & (np.abs(y) < 266)
    return np.where(inside, -30.0, height)


def terrain(name="SM_Terrain"):
    fine = np.arange(-2700.0, 1500.1, 20.0)
    steps = 20.0 * 1.075 ** np.arange(1, 200)
    out = np.cumsum(steps)
    x_axis = np.concatenate([fine[0] - out[out < 50000][::-1], fine, fine[-1] + out[out < 51000]])
    fine_y = np.arange(-1500.0, 1500.1, 20.0)
    y_axis = np.concatenate([fine_y[0] - out[out < 50000][::-1], fine_y, fine_y[-1] + out[out < 50000]])
    x, y = np.meshgrid(x_axis, y_axis)
    m = Model(name)
    m.surface(x, y, ground(x, y), "Snow_Ground")
    return m


def ridge(name="SM_Ridge"):
    """Далёкие хребты вокруг долины. За домиком самый высокий, со стороны подхода — просвет."""
    turn = np.radians(np.linspace(-180.0, 180.0, 901))
    reach = 41000 + 82000 * np.linspace(0, 1, 46) ** 1.25
    angle, r = np.meshgrid(turn, reach)
    x, y = -r * np.cos(angle), r * np.sin(angle)  # порядок обхода даёт лицо вверх
    rise = smooth(43000, 88000, r) * (1.0 - 0.55 * smooth(96000, 123000, r))
    where = np.degrees(np.arctan2(y, x))
    main = np.exp(-((where - 28.0) / 48.0) ** 2) + 0.75 * np.exp(-((where + 78.0) / 40.0) ** 2) + 0.55 * np.exp(-((np.abs(where) - 150.0) / 30.0) ** 2)
    height = rise * (4200 + 15500 * main) * (0.30 + 0.95 * ridged(x / 36000, y / 36000)) + ground(x * 0.9, y * 0.9) * 0.3 - 900 * smooth(47000, 41000, r)
    m = Model(name)
    m.surface(x, y, height, "Rock_Snow", metres=1.0)
    return m


# --- Домик -------------------------------------------------------------------------------------------

def rects(u0, u1, z0, z1, openings):
    """Прямоугольники стены вокруг проёмов."""
    marks = sorted({u0, u1, *[v for o in openings for v in o[:2]]})
    for a, b in zip(marks, marks[1:]):
        z = z0
        for o in sorted((o for o in openings if o[0] < (a + b) / 2 < o[1]), key=lambda o: o[2]):
            if o[2] > z:
                yield a, b, z, o[2]
            z = o[3]
        if z < z1:
            yield a, b, z, z1


def siding(m, a, b, z0, z1, place, outward):
    """Профлист: трапециевидные рёбра с шагом 20 см, непрерывные по всей стене."""
    period, shape = 20.0, ((0.0, 0.0), (8.0, 0.0), (10.0, 2.6), (18.0, 2.6), (20.0, 0.0))
    first = math.floor(a / period)
    knots = [(first + k) * period + u for k in range(int((b - a) / period) + 3) for u, _ in shape[:-1]]
    depth = lambda u: float(np.interp(u % period, [p[0] for p in shape], [p[1] for p in shape]))
    line = [a] + [u for u in knots if a < u < b] + [b]
    points = [place(u, depth(u), z) for u in line for z in (z0, z1)]
    faces, uvs = [], []
    for i in range(len(line) - 1):
        face = [2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1]
        uv = [(line[i] / 100, z0 / 100), (line[i + 1] / 100, z0 / 100), (line[i + 1] / 100, z1 / 100), (line[i] / 100, z1 / 100)]
        p = np.array([points[k] for k in face])
        if np.cross(p[1] - p[0], p[2] - p[0]).dot(outward) < 0:
            face, uv = face[::-1], uv[::-1]
        faces.append(face); uvs.append(uv)
    m.add(points, faces, "Siding", uvs)


def icicle(m, x, y, z, length, rng):
    lean = rng.normal(0, 0.03, 2)
    count = 6
    t = np.linspace(0, 1, count)
    path = [(x + lean[0] * length * k + rng.normal(0, 0.12), y + lean[1] * length * k + rng.normal(0, 0.12), z - length * k) for k in t]
    m.tube(path, [max(0.12, (0.6 + length * 0.05) * (1 - k) ** 0.8) for k in t], "Ice", sides=7)


def snow_cap(m, x0, x1, y0, y1, z, thick, rng, step=12.0, overhang=6.0):
    """Снежная шапка: мягкие скруглённые края чуть нависают над крышей."""
    xs, ys = np.linspace(x0 - overhang, x1 + overhang, int((x1 - x0) / step) + 3), np.linspace(y0 - overhang, y1 + overhang, int((y1 - y0) / step) + 3)
    x, y = np.meshgrid(xs, ys)
    edge = np.minimum(np.minimum(x - xs[0], xs[-1] - x), np.minimum(y - ys[0], ys[-1] - y))
    shift = rng.random() * 50
    lumps = 1.0 + 0.30 * noise2(x / 130 + shift, y / 130) + 0.12 * noise2(x / 45, y / 45 + shift)
    lean = 1.0 + 0.35 * (x - (x0 + x1) / 2) / (x1 - x0)
    height = z + thick * lumps * lean * np.sqrt(np.clip(1.0 - (1.0 - np.clip(edge / (thick * 1.5), 0, 1)) ** 2, 0, 1))
    m.surface(x, y, height, "Snow")
    # Нижняя сторона свеса, чтобы снизу не было дыры.
    m.surface(x, y[::-1], np.full_like(height, z - 0.5), "Snow")


def hut(name="SM_Hut"):
    m, rng = Model(name), rng_for(name)
    # Основание: пол на балках.
    m.box((0, 0, 4), (640, 540, 12), "Floor", 0.6)
    for y in (-200, 0, 200):
        m.box((0, y, -14), (690, 14, 24), "Trim", 0.8)

    # Стены: внутренняя панель, а снаружи профлист.
    walls = [
        ("x", -310.0, (-270.0, 270.0), [DOOR, FRONT_WINDOW], (-1, 0, 0)),
        ("x", 310.0, (-270.0, 270.0), [], (1, 0, 0)),
        ("y", -260.0, (-300.0, 300.0), [SIDE_WINDOW], (0, -1, 0)),
        ("y", 260.0, (-300.0, 300.0), [], (0, 1, 0)),
    ]
    for axis, at, (u0, u1), openings, outward in walls:
        sign = outward[0] + outward[1]
        for a, b, z0, z1 in rects(u0, u1, 0.0, CEILING, openings):
            mid, size = ((a + b) / 2, (z0 + z1) / 2), (b - a, z1 - z0)
            hidden = z1 <= FLOOR  # под дверью стену заменяет сам пол: две поверхности на одной высоте мерцали бы
            if axis == "x":
                if not hidden:
                    m.box((at, mid[0], mid[1]), (20, size[0], size[1]), "Inner")
                siding(m, a, b, z0 - 14 if z0 == 0 else z0, z1, lambda u, d, z: (at + sign * (10.5 + d), u, z), outward)
            else:
                m.box((mid[0], at, mid[1]), (size[0], 20, size[1]), "Inner")
                siding(m, a - 20 if a == u0 else a, b + 20 if b == u1 else b, z0 - 14 if z0 == 0 else z0, z1, lambda u, d, z: (u, at + sign * (10.5 + d), z), outward)
        # Обрамление проёмов закрывает торец стены.
        for o0, o1, z0, z1 in openings:
            is_door = z0 == FLOOR
            low, high = z0 - 6 if is_door else z0 + 2, z1 - 2  # стойки упираются в перекладины, а не проходят сквозь них
            for along, height, wide, tall in ((o0 - 2, (low + high) / 2, 8, high - low), (o1 + 2, (low + high) / 2, 8, high - low), ((o0 + o1) / 2, z1 + 2, o1 - o0 + 12, 8), ((o0 + o1) / 2, z0 - 2, o1 - o0 + 12, 8)):
                if is_door and height < z0:
                    continue  # порог — это сам пол
                center, size = ((at + sign * 1.5, along, height), (30, wide, tall)) if axis == "x" else ((along, at + sign * 1.5, height), (wide, 30, tall))
                m.box(center, size, "Trim", 0.8)
            if not is_door:
                middle, tall = (o0 + o1) / 2, (z0 + z1) / 2
                pane, bar, cross = (1.2, o1 - o0, z1 - z0), (5, 3.5, z1 - z0), (4.4, o1 - o0, 3.5)
                if axis == "y":
                    pane, bar, cross = [(s[1], s[0], s[2]) for s in (pane, bar, cross)]
                center = (at, middle, tall) if axis == "x" else (middle, at, tall)
                m.box(center, pane, "Window_Glass")
                m.box(center, bar, "Trim", 0.5)
                m.box(center, cross, "Trim", 0.5)
                # Наледь на отливе.
                for u in np.arange(o0 + 4, o1 - 3, 5.5):
                    if rng.random() < 0.7:
                        where = (at + sign * 15.5, u, z0 - 5) if axis == "x" else (u, at + sign * 15.5, z0 - 5)
                        icicle(m, *where, rng.uniform(3, 13), rng)

    # Углы, плинтус, рейка по стенам и тёплая труба под потолком.
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.box((sx * 317, sy * 267, 128), (16, 16, 284), "Trim", 1.5)
            m.box((sx * 297, sy * 247, 140), (5, 5, 260), "Trim", 0.6)
    for z, tall, deep in ((14, 8, 2.4), (112, 5, 2.0)):
        m.box((0, -248.8, z), (600, deep, tall), "Trim", 0.4)
        m.box((0, 248.8, z), (600, deep, tall), "Trim", 0.4)
        m.box((298.8, 0, z), (deep, 500, tall), "Trim", 0.4)
        for y0, y1 in ((-250, -56), (56, 250)):
            m.box((-298.8, (y0 + y1) / 2, z), (deep, y1 - y0, tall), "Trim", 0.4)
    m.tube([(0, 0, 268), (0, 0, 266), (-150, 0, 266), (-296, 0, 266), (-296, 74, 266), (-296, 74, 150)], 0.9, "Rubber", 8)
    m.box((-297, 74, 142), (5, 8, 16), "Trim", 1.0)
    m.box((-293.6, 74, 144), (2.4, 2.4, 5), "Rubber", 0.4)

    # Крыша: плита, фальцы, труба с колпаком и снег.
    m.box((0, 0, 281), (700, 600, 20), "Roof", 2.0)
    m.box((0, 0, 269.5), (600, 500, 3), "Inner")
    for sy in (-1, 1):
        m.box((0, sy * 299, 278), (704, 5, 26), "Trim", 0.8)
    for sx in (-1, 1):
        m.box((sx * 349, 0, 278), (5, 602, 26), "Trim", 0.8)
    snow_cap(m, -346, 346, -296, 296, 291, 27, rng)
    m.tube([(190, 140, 285), (190, 140, 372)], 8.0, "Trim", 20)
    m.lathe([(8.5, 0), (15, 1), (15, 3), (2, 13), (0, 13)], "Trim", (190, 140, 377), 20)
    for a in range(3):
        angle = a * 2.094
        m.tube([(190 + 7.6 * math.cos(angle), 140 + 7.6 * math.sin(angle), 368), (190 + 9 * math.cos(angle), 140 + 9 * math.sin(angle), 379)], 0.7, "Trim", 6)

    # Сосульки по свесу: гуще над дверью, где тёплый воздух выходит наружу.
    for y in np.arange(-292, 293, 7.0):
        if rng.random() < 0.55:
            near = math.exp(-(y / 95.0) ** 2)
            icicle(m, -350 + rng.normal(0, 0.6), y + rng.normal(0, 1.5), 266, rng.uniform(4, 16) + near * rng.uniform(2, 20), rng)
    for x in np.arange(-340, 341, 9.0):
        for sy in (-1, 1):
            if rng.random() < 0.35:
                icicle(m, x + rng.normal(0, 2), sy * 300.5, 266, rng.uniform(3, 18), rng)

    # Козырёк и ступенька у входа.
    m.box((-388, 0, 262), (84, 150, 4), "Roof", 0.8, turn=(0, 7, 0))
    for y in (-62, 62):
        m.tube([(-322, y, 214), (-412, y, 254)], 1.6, "Trim", 8)
    m.box((-372, 0, 4), (92, 130, 5), "Steel", 0.6)
    for x in np.arange(-412, -331, 8.0):
        m.box((x, 0, 7), (1.2, 126, 1.6), "Steel")
    return m


# --- Предметы ----------------------------------------------------------------------------------------

def door(name="SM_Door"):
    """Полотно 100 x 210 см. Начало координат — низ петель, полотно идёт вдоль +Y, улица со стороны -X."""
    m = Model(name)
    m.box((0, 50, 105), (6.0, 97.5, 207.5), "Paint", 1.2, 2)
    # Уплотнитель по краю, со стороны комнаты.
    for center, size in (((2.6, 3.0, 105), (2.4, 2.6, 206)), ((2.6, 97.0, 105), (2.4, 2.6, 206)), ((2.6, 50, 2.6), (2.4, 95, 2.6)), ((2.6, 50, 207.4), (2.4, 95, 2.6))):
        m.box(center, size, "Rubber", 0.8)
    for x in (-3.0, 3.0):
        # Выштамповка: рёбра жёсткости с обеих сторон.
        for z, tall in ((42, 58), (105, 52), (168, 58)):
            for y in (14, 86):
                m.box((x, y, z), (1.8, 2.4, tall), "Paint", 0.6)
            for dz in (-tall / 2, tall / 2):
                m.box((x, 50, z + dz), (1.8, 74.4, 2.4), "Paint", 0.6)
    m.box((-3.3, 50, 12), (0.6, 92, 18), "Steel", 0.2)
    for z in (32, 105, 178):
        m.tube([(0, -1.4, z - 7), (0, -1.4, z + 7)], 1.7, "Steel", 14)
        for x in (-3.3, 3.3):
            m.box((x, 9, z), (0.8, 20, 5), "Steel", 0.3)
            for y in (4, 10, 16):
                m.lathe([(0.9, 0), (0.9, 0.5), (0.5, 0.8), (0, 0.8)], "Steel", (x + math.copysign(0.4, x), y, z), 6, axis="x") if x > 0 else m.box((x - 0.6, y, z), (0.6, 1.5, 1.5), "Steel", 0.2)
    # Рычаг: стёрт до металла там, где за него берутся.
    for side in (-1, 1):
        x = side * 3.0
        m.box((x + side * 0.6, 88, 102), (1.2, 7, 20), "Steel", 0.4)
        m.tube([(x + side * 0.8, 88, 104), (x + side * 6.0, 88, 104)], 1.2, "Steel", 12)
        m.tube([(x + side * 6.0, 89.2, 104.3), (x + side * 6.2, 82, 103.6), (x + side * 6.4, 73, 103.2), (x + side * 6.0, 70, 103.0)], [1.35, 1.3, 1.25, 0.9], "Steel", 12)
    m.box((0, 98.9, 102), (2.0, 0.6, 16), "Steel", 0.2)
    return m


def generator(name="SM_Generator"):
    """Дизель-генератор 130 x 70 x 90 см. Лицо с пультом смотрит в сторону -X."""
    m = Model(name)
    # Рама из трубы.
    for y in (-32, 32):
        loop = [(-61, y, 4), (-62, y, 8), (-62, y, 78), (-58, y, 84), (58, y, 84), (62, y, 78), (62, y, 8), (61, y, 4)]
        m.tube(loop, 1.9, "Paint", 12, closed=True)
    for x, z in ((-60, 5), (60, 5), (-40, 84), (40, 84), (0, 5)):
        m.tube([(x, -32, z), (x, 32, z)], 1.7, "Paint", 12)
    for x in (-52, 52):
        for y in (-32, 32):
            m.lathe([(0, 0), (4.4, 0), (4.4, 2.4), (2.6, 3.4), (0, 3.4)], "Rubber", (x, y, 0), 14)
    m.box((4, 0, 11), (108, 52, 3), "Steel", 0.5)
    # Блок двигателя с рёбрами охлаждения и головкой.
    m.box((26, 0, 30), (44, 34, 32), "Engine", 2.2, 2)
    for k in range(9):
        m.box((26, 0, 48 + k * 2.3), (34, 30, 1.0), "Engine", 0.3)
    m.box((26, 0, 71), (30, 26, 6), "Engine", 1.6, 2)
    for x in (18, 34):
        m.box((x, 0, 75.4), (10, 18, 4), "Engine", 1.2, 2)
        for y in (-7, 7):
            m.lathe([(1.5, 0), (1.5, 1.0), (0, 1.0)], "Steel", (x, y, 77.2), 6)
    # Кожух вентилятора и стартер.
    m.lathe([(0, 0), (6, 0.4), (17, 2.6), (19, 6), (19, 14), (17, 15), (0, 15)], "Paint", (47, 0, 32), 36, axis="x")
    for r in (7, 10.5, 14):
        ring = [(62.6 - r * 0.16, r * math.cos(a), 32 + r * math.sin(a)) for a in np.arange(24) * 2 * np.pi / 24]
        m.tube(ring, 0.45, "Steel", 6, closed=True)
    m.lathe([(0, 0), (4.6, 0), (4.6, 18), (3.6, 20), (0, 20)], "Engine", (8, -21, 26), 18, axis="x")
    # Электрическая часть: ротор в ребристом корпусе.
    m.lathe([(0, 0), (12, 0), (16.5, 3), (16.5, 34), (13, 38), (0, 38)], "Engine", (-36, 0, 31), 32, axis="x")
    for a in np.arange(16) * 2 * np.pi / 16:
        m.box((-17.5, 17.0 * math.cos(a), 31 + 17.0 * math.sin(a)), (28, 1.1 if abs(math.cos(a)) < 0.7 else 2.6, 2.6 if abs(math.cos(a)) < 0.7 else 1.1), "Engine", 0.2)
    # Бак с горловиной, как раз под канистру.
    m.box((-6, 0, 70 - 0.01), (52, 48, 18), "Paint", 4.0, 3)
    m.lathe([(0, 0), (3.6, 0), (3.6, 2.2), (4.6, 2.4), (4.6, 5.0), (3.8, 5.8), (0, 5.8)], "Steel", (-20, 12, 78.6), 20)
    m.tube([(-16, -10, 80), (-16, -10, 84.5), (6, -10, 84.5), (6, -10, 80)], 0.9, "Steel", 8)
    # Пульт: приборы, тумблер, лампа.
    m.box((-52, 0, 60), (14, 44, 30), "Paint", 1.6, 2)
    for y, z in ((-12, 66), (4, 66)):
        m.lathe([(0, 0), (5.4, 0), (5.4, 1.4), (4.8, 1.8)], "Steel", (-60.8, y, z), 24, axis="x")
        m.box((-60.3, y, z), (0.6, 7.4, 7.4), "Gauge", 0.1)
    m.box((-59.8, 15, 67), (1.6, 6, 8), "Rubber", 0.5)
    m.lathe([(0, 0), (1.3, 0), (1.6, 1.0), (1.6, 2.2)], "Pilot_Lamp", (-61.6, 15, 57), 14, axis="x")
    for y in (-13, -4, 5):
        m.lathe([(0, 0), (2.7, 0), (2.7, 1.6)], "Rubber", (-60.2, y, 51), 16, axis="x")
    # Ручка запуска: за неё и берутся.
    m.tube([(-56, 26, 34), (-56, 34, 34), (-56, 35, 48)], 1.1, "Steel", 10)
    m.tube([(-56, 35, 47), (-56, 35, 58)], 1.9, "Rubber", 12)
    # Глушитель и выхлоп.
    m.lathe([(0, 0), (4, 0), (7.2, 2), (7.2, 28), (4, 30), (0, 30)], "Burnt_Steel", (10, 25, 62), 22, axis="x")
    m.tube([(28, 13, 66), (32, 20, 66), (36, 25, 63)], 2.2, "Burnt_Steel", 12)
    m.tube([(12, 25, 62), (4, 26, 64), (2, 27, 72), (2, 27, 96)], 2.0, "Burnt_Steel", 12)
    m.tube([(-45, -8, 45), (-34, -16, 41), (-22, -14, 46)], 0.9, "Rubber", 8)
    m.tube([(-45, -2, 45), (-20, -23, 30), (6, -22, 30)], 0.7, "Rubber", 8)
    return m


def lamp(name="SM_Lamp"):
    """Судовой светильник с решёткой. Начало координат — точка крепления к потолку, свет на 14 см ниже."""
    m = Model(name)
    m.lathe([(0, -5.2), (5.4, -5.2), (6.6, -4.4), (8.2, -2.6), (8.2, -0.6), (7.4, 0), (0, 0)], "Paint", (0, 0, 0), 28)
    glass = [(5.0 * math.cos(a), -9.5 - 10.0 * math.sin(a)) for a in np.linspace(math.pi / 2, 0, 9)]
    m.lathe([(0, glass[0][1])] + glass[1:] + [(5.0, -5.0)], "Lamp_Glass", (0, 0, 0), 24)
    for a in np.arange(4) * math.pi / 4:
        arc = [(6.6 * math.cos(t) * math.cos(a), 6.6 * math.cos(t) * math.sin(a), -9.5 - 11.6 * math.sin(t)) for t in np.linspace(0, math.pi, 17)]
        m.tube([(6.6 * math.cos(a), 6.6 * math.sin(a), -4.6)] + arc + [(-6.6 * math.cos(a), -6.6 * math.sin(a), -4.6)], 0.28, "Steel", 6)
    for z in (-9.0, -14.5):
        r = 6.6 * math.sqrt(max(0.0, 1.0 - ((z + 9.5) / 11.6) ** 2)) + 0.1
        m.tube([(r * math.cos(t), r * math.sin(t), z) for t in np.arange(28) * 2 * math.pi / 28], 0.28, "Steel", 6, closed=True)
    return m


def fuel_can(name="SM_Fuel_Can"):
    """Стальная канистра 34 x 17 x 45 см. Начало координат — середина дна."""
    m = Model(name)
    m.box((0, 0, 19.6), (34, 16, 39.2), "Paint", 3.4, 4)
    m.tube([(-17.0, 0, 3.6), (-17.0, 0, 36), (-14, 0, 39.3), (14, 0, 39.3), (17.0, 0, 36), (17.0, 0, 3.6), (14, 0, 0.6), (-14, 0, 0.6)], 0.55, "Paint", 8, closed=True)
    # Штампованный крест на боках.
    for side in (-1, 1):
        for lean in (-1, 1):
            m.tube([(-10.5, side * 7.75, 19.6 - lean * 12.5), (0, side * 7.95, 19.6), (10.5, side * 7.75, 19.6 + lean * 12.5)], 0.95, "Paint", 10)
        ring = [(12.6 * np.sign(math.cos(t)) * abs(math.cos(t)) ** 0.35, side * 7.7, 19.6 + 15.2 * np.sign(math.sin(t)) * abs(math.sin(t)) ** 0.35) for t in np.arange(40) * 2 * math.pi / 40]
        m.tube(ring, 0.6, "Paint", 8, closed=True)
    # Три ручки, чтобы нести вдвоём.
    for y in (-4.6, 0, 4.6):
        m.tube([(-9.5, y, 38.5), (-9.5, y, 41.6), (-7.5, y, 43.2), (4.0, y, 43.2), (6.0, y, 41.6), (6.0, y, 38.5)], 0.85, "Paint", 10)
    m.tube([(11.0, 0, 37.6), (12.4, 0, 41.4)], 2.7, "Steel", 18)
    m.tube([(12.2, 0, 41.0), (13.2, 0, 43.6)], 3.2, "Steel", 18)
    m.tube([(9.4, -3.0, 40.4), (9.8, -3.0, 44.4), (14.8, -2.0, 44.7), (14.8, 2.0, 44.7), (9.8, 3.0, 44.4), (9.4, 3.0, 40.4)], 0.42, "Steel", 6)
    return m


def barrel(name="SM_Barrel"):
    m = Model(name)
    r = 28.6
    m.lathe([(0, 1.6), (r - 1.2, 1.6), (r - 0.6, 0), (r + 0.5, 0), (r + 0.5, 2.0), (r, 2.6), (r, 28), (r + 1.5, 29.4), (r + 1.5, 30.6), (r, 32), (r, 57), (r + 1.5, 58.4), (r + 1.5, 59.6), (r, 61),
             (r, 85.6), (r + 0.5, 86.2), (r + 0.5, 88.2), (r - 0.6, 88.2), (r - 1.2, 86.4), (0, 86.4)], "Paint", (0, 0, 0), 48)
    for x, size in ((18, 3.4), (-19, 2.0)):
        m.lathe([(size + 0.8, 0), (size + 0.8, 0.8), (size, 1.0), (size, 1.8), (0, 1.8)], "Steel", (x, 0, 86.4), 18)
    return m


def crate(name="SM_Crate"):
    """Ящик 90 x 60 x 55 см с рейками и верёвочными ручками."""
    m = Model(name)
    m.box((0, 0, 28), (86, 56, 50), "Wood", 0.4)
    for y in (-29, 29):
        for z in (6.5, 27.5, 48.5):
            m.box((0, y, z), (89.2, 2.2, 11), "Wood", 0.5)
        for x in (-38, 38):
            m.box((x, y * 1.075, 27.5), (9, 2.2, 53), "Wood", 0.5)
    for x in (-44, 44):
        for z in (6.5, 48.5):
            m.box((x, 0, z), (2.2, 60, 11), "Wood", 0.5)
        s = math.copysign(1, x)
        m.tube([(x + s * 1.5, -11, 37), (x + s * 4, -9, 33), (x + s * 5, 0, 31), (x + s * 4, 9, 33), (x + s * 1.5, 11, 37)], 1.2, "Rope", 8)
    for y in np.linspace(-24, 24, 5):
        m.box((0, y, 54.6), (91, 11.4, 2.2), "Wood", 0.5)
    for x in (-34, 34):
        m.box((x, 0, 56.4), (8, 58, 1.8), "Wood", 0.5)
        for y in (-22, 22):
            m.lathe([(0.8, 0), (0.7, 0.3), (0, 0.4)], "Steel", (x, y, 57.3), 8)
    return m


def table(name="SM_Table"):
    m = Model(name)
    for y in np.linspace(-28, 28, 5):
        m.box((0, y, 73), (150, 13.4, 3.4), "Wood", 0.5)
    for x in (-68, 68):
        for y in (-28, 28):
            m.box((x, y, 35.6), (5, 5, 71.2), "Steel", 0.5)
        m.box((x, 0, 12), (4, 56, 4), "Steel", 0.4)
        m.box((x, 0, 68), (4, 56, 4), "Steel", 0.4)
    m.box((0, 28, 68), (136, 4, 4), "Steel", 0.4)
    return m


def shelf(name="SM_Shelf"):
    """Стеллаж 120 x 45 x 190 см из уголка, с ящиками и банками."""
    m, rng = Model(name), rng_for(name)
    for x in (-58, 58):
        for y in (-21, 21):
            m.box((x, y - math.copysign(1.6, y), 95), (3.6, 0.5, 190), "Steel")
            m.box((x - math.copysign(1.6, x), y, 95), (0.5, 3.6, 190), "Steel")
    levels = (22, 70, 118, 166)
    for z in levels:
        m.box((0, 0, z), (117, 43, 2.4), "Steel", 0.4)
        x = -52.0
        while x < 44:
            kind, wide = rng.integers(0, 3), rng.uniform(13, 27)
            if x + wide > 55:
                break
            if kind == 0:
                deep, tall = rng.uniform(22, 36), rng.uniform(14, 34)
                m.box((x + wide / 2, rng.normal(0, 2), z + 1.2 + tall / 2), (wide, deep, tall), "Cardboard", 0.5, turn=(rng.normal(0, 3), 0, 0))
            elif kind == 1:
                r, tall = wide / 2.4, rng.uniform(12, 24)
                m.lathe([(0, 0), (r, 0), (r, tall), (r - 0.6, tall + 0.5), (0, tall + 0.5)], "Tin", (x + wide / 2, rng.normal(-4, 4), z + 1.2), 24)
            x += wide + rng.uniform(2, 9)
    return m


def heater(name="SM_Heater"):
    """Масляный радиатор: первое, что оживает, когда заработает генератор."""
    m = Model(name)
    for k in range(9):
        m.box((0, -32 + k * 8, 34), (15, 3.4, 50), "Paint", 1.5, 3)
    for z in (13, 55):
        m.tube([(0, -34, z), (0, 34, z)], 2.4, "Paint", 12)
    m.box((0, 41, 34), (14, 9, 48), "Paint", 1.4, 2)
    m.lathe([(2.6, 0), (2.4, 2.0), (0, 2.0)], "Rubber", (0, 45.4, 42), 16, axis="y")
    m.box((0, 45.8, 30), (3, 1, 5), "Pilot_Lamp", 0.3)
    for y in (-26, 32):
        m.box((0, y, 6), (24, 3, 3), "Steel", 0.6)
        for x in (-10, 10):
            m.lathe([(0, 0), (2.4, 0), (2.4, 2), (0, 2)], "Rubber", (x, y - 1, 2.4), 14, axis="y")
    return m


def flag_pole(name="SM_Flag_Pole"):
    """Веха: по таким находят дорогу домой, когда не видно собственных рук. С наветренной стороны — изморозь."""
    m, rng = Model(name), rng_for(name)
    m.tube([(0, 0, -60), (0.5, 0, 80), (2.2, 0, 160), (4.6, 0, 232)], [1.5, 1.4, 1.25, 1.0], "Wood", 10)
    columns, rows = 19, 9
    u, v = np.meshgrid(np.linspace(0, 1, columns), np.linspace(0, 1, rows))
    x = 5.0 + 44 * u
    y = (2.2 + 7.0 * u) * np.sin(6.5 * u + 1.1 * v) * u ** 0.6
    z = 226 - 30 * (1 - v) - 9 * u ** 1.6 + 1.5 * np.sin(9 * u)
    for flip in (False, True):
        points = np.stack([x, y + (0.15 if flip else -0.15), z], -1).reshape(-1, 3)
        i, j = np.meshgrid(np.arange(rows - 1), np.arange(columns - 1), indexing="ij")
        a = (i * columns + j).ravel()
        faces = np.stack([a, a + 1, a + columns + 1, a + columns], -1)
        uv = np.stack([u * 0.44, v * 0.30], -1).reshape(-1, 2)
        faces = faces[:, ::-1] if flip else faces
        m.add(points, faces.tolist(), "Flag", uv[faces])
    for z in np.arange(26, 224, 5.5):
        size = rng.uniform(1.0, 2.6) * (0.5 + z / 220.0)
        m.box((-1.4 - size * 0.55 + z * 0.012, rng.normal(0, 0.4), z), (size * 1.7, 1.5, 4.6), "Snow", 0.6, 2, turn=(rng.normal(0, 14), rng.normal(18, 8), 0))
    return m


def mast(name="SM_Mast"):
    """Радиомачта 24 м: решётка, оттяжки и красный огонь — ориентир, который видно дальше всего."""
    m = Model(name)
    height, side = 2400.0, 26.0
    legs = [(side * math.cos(a), side * math.sin(a)) for a in (0, 2.0944, 4.18879)]
    for x, y in legs:
        m.tube([(x, y, -40), (x, y, height)], 2.4, "Mast_Paint", 10)
    levels = np.arange(20, height + 1, 60.0)
    for k, z in enumerate(levels):
        for i in range(3):
            a, b = legs[i], legs[(i + 1) % 3]
            m.tube([(*a, z), (*b, z)], 1.0, "Mast_Paint", 6)
            if k + 1 < len(levels):
                a, b = (a, b) if k % 2 else (b, a)
                m.tube([(*a, z), (*b, levels[k + 1])], 0.8, "Mast_Paint", 6)
    m.box((0, 0, -6), (120, 120, 20), "Concrete", 2.0)
    m.lathe([(0, 0), (9, 0), (9, 4), (5.5, 6), (5.5, 9)], "Steel", (0, 0, height + 4), 20)
    m.lathe([(5.5, 0), (6.2, 3), (6.2, 13), (4.5, 17), (0, 18.5)], "Beacon_Glass", (0, 0, height + 13), 20)
    for x, y, tall in ((side, 0, 260), (-13, 22, 180)):
        m.tube([(x, y, height), (x, y, height + tall)], 0.9, "Steel", 6)
    for z in (1250, 1700):
        m.tube([(26, 0, z), (95, 0, z)], 1.6, "Steel", 8)
        for k in range(6):
            m.tube([(38 + k * 10, -34 + k * 3, z), (38 + k * 10, 34 - k * 3, z)], 0.6, "Steel", 6)
    for a in (math.pi, math.pi + 2.0944, math.pi + 4.18879):
        anchor = (900 * math.cos(a), 900 * math.sin(a), 6)
        for z in (1100, 2250):
            t = np.linspace(0, 1, 13)
            cable = [(anchor[0] * (1 - k), anchor[1] * (1 - k), anchor[2] + (z - anchor[2]) * k - 26 * math.sin(math.pi * k)) for k in t]
            m.tube(cable, 0.7, "Steel", 6)
        m.box((anchor[0], anchor[1], -4), (60, 60, 24), "Concrete", 2.0, turn=(math.degrees(a), 0, 0))
    return m


def rock(name):
    """Скала: икосаэдр, стёсанный случайными плоскостями и покрытый мелкими сколами."""
    import bmesh
    m, rng = Model(name), rng_for(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=6, radius=1.0)
    p = np.array([v.co[:] for v in bm.verts])
    faces = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    size = np.array([rng.uniform(150, 230), rng.uniform(110, 170), rng.uniform(120, 210)])
    planes = rng.normal(size=(17, 3)) * (1, 1, 0.8)
    planes /= np.linalg.norm(planes, axis=1, keepdims=True)
    cuts = rng.uniform(0.62, 0.93, 17)
    reach = np.min(np.where(p @ planes.T > 1e-3, cuts / np.maximum(p @ planes.T, 1e-3), 9.0), axis=1)
    p = p * np.minimum(reach, 1.05)[:, None]
    step = 0.085 * noise2(p[:, 0] * 2.1 + p[:, 2] * 1.7, p[:, 1] * 2.1 + 11) + 0.045 * noise2(p[:, 0] * 6 + 3, (p[:, 1] + p[:, 2]) * 6) + 0.018 * noise2((p[:, 0] - p[:, 2]) * 17, p[:, 1] * 17)
    strata = 0.022 * np.sign(np.sin(p[:, 2] * 15 + 2.0 * noise2(p[:, 0] * 2, p[:, 1] * 2)))
    p = p * (1.0 + step + strata)[:, None] * size
    p[:, 2] += size[2] * 0.42
    m.add(p, faces, "Rock_Snow")
    return m


def snowfield(name="SM_Snowfield"):
    """Облако хлопьев: 7000 квадратиков. Настоящее место каждого считает материал M_Snowfield по UV1 и UV2."""
    rng = rng_for(name)
    count = 7000
    seed = rng.random((count, 4))
    center = (seed[:, :3] - 0.5) * (3200, 3200, 1400)
    corner = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], float)
    points = (center[:, None, :] + np.stack([np.zeros(4), corner[:, 0] - 0.5, corner[:, 1] - 0.5], -1)[None]).reshape(-1, 3)
    m = Model(name)
    m.add(points, np.arange(count * 4).reshape(-1, 4).tolist(), "Snowfield", np.repeat(corner[None], count, 0))
    m.extra_uvs = [np.repeat(seed[:, None, :2], 4, 1).reshape(-1, 2), np.repeat(seed[:, None, 2:], 4, 1).reshape(-1, 2)]
    return m


MODELS = {f.__defaults__[0]: f for f in (terrain, ridge, hut, door, generator, lamp, fuel_can, barrel, crate, table, shelf, heater, flag_pole, mast, snowfield)}
MODELS.update({f"SM_Rock_{k:02d}": (lambda name=f"SM_Rock_{k:02d}": rock(name)) for k in (1, 2, 3)})


# --- Расстановка -------------------------------------------------------------------------------------

def layout():
    """Где стоит декор. Высоту берём у рельефа, предметы слегка утопают в снегу."""
    rng = rng_for("layout")
    items = []

    def put(mesh, x, y, yaw=0.0, scale=1.0, sink=0.0, pitch=0.0, roll=0.0, z=None):
        items.append({"mesh": mesh, "location": [round(x, 1), round(y, 1), round(float(ground(x, y)) - sink if z is None else z, 1)],
                      "rotation": [round(pitch, 1), round(yaw, 1), round(roll, 1)], "scale": round(scale, 3)})

    put("SM_Terrain", 0, 0, z=0)
    put("SM_Ridge", 0, 0, z=0)
    put("SM_Hut", 0, 0, z=0)
    # Внутри: стол под окном, стеллаж у глухой стены, ящик, радиатор.
    put("SM_Table", 90, -212, z=FLOOR)
    put("SM_Shelf", 272, 60, yaw=90, z=FLOOR)
    put("SM_Heater", -120, 238, yaw=90, z=FLOOR)
    put("SM_Crate", 235, -195, yaw=8, z=FLOOR)
    put("SM_Crate", 232, -196, yaw=-5, scale=0.72, z=FLOOR + 57)
    # Снаружи: бочки у генератора, ящики с наветренной стороны.
    for x, y, yaw in ((-250, 395, 20), (-186, 418, 130), (-214, 478, 250)):
        put("SM_Barrel", x, y, yaw, sink=6)
    put("SM_Barrel", -118, 540, 35, sink=9, roll=90)
    put("SM_Crate", -690, -575, 24, sink=9)
    put("SM_Crate", -420, -345, -12, sink=7)
    put("SM_Mast", 640, -1350, 14)
    for k, x in enumerate(np.arange(-2650, -640, 400.0)):
        put("SM_Flag_Pole", x, -60 * math.sin(x / 620.0) - 150 + 12 * (-1) ** k, yaw=WIND_DEG + rng.normal(0, 6), sink=4)
    for x, y, scale in ((-1650, 900, 1.0), (-1480, 1080, 0.55), (1500, 1300, 1.7), (-2300, -1500, 1.35), (2600, -600, 2.2), (-700, 2600, 2.6), (-900, 2950, 1.5),
                        (400, -4200, 3.2), (5200, 2600, 4.0), (-5200, 2200, 3.0), (-6100, -3100, 3.6), (3800, 5600, 4.4)):
        put(f"SM_Rock_{rng.integers(1, 4):02d}", x, y, yaw=rng.uniform(0, 360), scale=scale, sink=45 * scale)
    return items


def make(name):
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    body = MODELS[name]().build(weighted=name not in ("SM_Terrain", "SM_Ridge", "SM_Snowfield"), angle=60.0 if "Rock" in name or name in ("SM_Terrain", "SM_Ridge") else 35.0)
    kit.export(body)
    low, high = kit.bounds(body)
    mesh = body.data
    mesh.calc_loop_triangles()
    return name, {"min": low, "max": high, "triangles": len(mesh.loop_triangles), "slots": [s.name for s in mesh.materials]}


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        for name in sys.argv[2:]:
            print("RESULT " + json.dumps(make(name)), flush=True)
        sys.exit()

    chosen = sys.argv[1:] or list(MODELS)
    file = kit.OUT / "layout.json"
    data = json.loads(file.read_text()) if file.exists() else {"meshes": {}}
    # Blender не переносит несколько потоков Python, поэтому модели делят между собой отдельные процессы.
    workers = [subprocess.Popen([sys.executable, __file__, "--worker", *chosen[k::4]], stdout=subprocess.PIPE, text=True) for k in range(min(4, len(chosen)))]
    for worker in workers:
        for line in worker.communicate()[0].splitlines():
            if line.startswith("RESULT "):
                name, facts = json.loads(line[7:])
                data["meshes"][name] = facts
                print(name, facts["triangles"], facts["min"], facts["max"], facts["slots"])
        if worker.returncode:
            sys.exit(f"Процесс Blender завершился с кодом {worker.returncode}")
    data["meshes"] = {name: data["meshes"][name] for name in sorted(data["meshes"])}
    data["layout"] = layout()
    file.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
