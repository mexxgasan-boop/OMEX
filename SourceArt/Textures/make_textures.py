"""Синтез всех текстур первого этапа. Ни одного чужого изображения: только шум, трещины и геометрия.

    python make_textures.py            нужны numpy, scipy и pillow
    python make_textures.py rock wood  только выбранные

Все плитки стыкуются без шва: шум собирается в частотной области, ячейки считаются на торе.
Нормали в соглашении DirectX, как ждёт Unreal. ORM: красный — затенение, зелёный — шероховатость,
синий — металл.
"""
import concurrent.futures
import pathlib
import sys
import zlib

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage, signal
from scipy.spatial import cKDTree

OUT = pathlib.Path(__file__).parent


def rng_for(name):
    return np.random.default_rng(zlib.crc32(name.encode()))


def smooth(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def mix(a, b, t):
    return a + (b - a) * t


def spectral(n, rng, low, high, beta=2.0, stretch=1.0):
    """Бесшовный шум: волны от low до high на плитку. stretch > 1 вытягивает рисунок вдоль X."""
    fx = np.fft.rfftfreq(n, 1.0 / n)[None, :] * stretch
    fy = np.fft.fftfreq(n, 1.0 / n)[:, None]
    f = np.maximum(np.hypot(fx, fy), 1e-6)
    keep = 1.0 / np.sqrt((1.0 + (low / f) ** 8) * (1.0 + (f / high) ** 8))
    spectrum = (rng.normal(size=f.shape) + 1j * rng.normal(size=f.shape)) * keep * f ** (-beta / 2.0)
    spectrum[0, 0] = 0.0
    x = np.fft.irfft2(spectrum, s=(n, n))
    return x / x.std()


def cells(n, rng, count, warp=None):
    """Расстояния до двух ближайших точек на торе, в долях среднего шага между точками."""
    tree = cKDTree(rng.random((count, 2)), boxsize=1.0)
    y, x = np.meshgrid(np.arange(n) / n, np.arange(n) / n, indexing="ij")
    if warp is not None:
        x, y = (x + warp[0]) % 1.0, (y + warp[1]) % 1.0
    distance, _ = tree.query(np.stack([x.ravel(), y.ravel()], 1), k=2)
    near, second = (distance * np.sqrt(count)).T.reshape(2, n, n)
    return near, second


def facets(n, rng, count, warp):
    """Сколы: каждая ячейка — плоская грань со своим наклоном. Высота в долях среднего шага."""
    points = rng.random((count, 2))
    y, x = np.meshgrid(np.arange(n) / n, np.arange(n) / n, indexing="ij")
    x, y = (x + warp[0]) % 1.0, (y + warp[1]) % 1.0
    distance, index = cKDTree(points, boxsize=1.0).query(np.stack([x.ravel(), y.ravel()], 1), k=2)
    owner = index[:, 0].reshape(n, n)
    offset = np.stack([x, y], -1) - points[owner]
    offset -= np.round(offset)
    tilt, level = rng.normal(0, 0.55, (count, 2)), rng.normal(0, 0.45, count)
    height = level[owner] + (offset * tilt[owner]).sum(-1) * np.sqrt(count)
    gap = ((distance[:, 1] - distance[:, 0]) * np.sqrt(count)).reshape(n, n)
    return height, gap, level[owner]


def sample(image, dx, dy):
    """Читает плитку со сдвигом в пикселях, с переносом через край."""
    n = image.shape[0]
    y, x = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    return ndimage.map_coordinates(image, [y + dy, x + dx], order=1, mode="grid-wrap")


def normal_map(height, tile):
    """height и tile в одних единицах. Ось V направлена вниз — это соглашение DirectX."""
    step = tile / height.shape[0]
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / (2 * step)
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / (2 * step)
    n = np.stack([-dx, -dy, np.ones_like(height)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True) * 0.5 + 0.5


def cavity(height, radius):
    """Затенение впадин: насколько точка ниже своего окружения."""
    around = ndimage.gaussian_filter(height, radius, mode="wrap")
    delta = around - height
    return 1.0 - np.clip(delta / (3.0 * delta.std()), 0.0, 1.0)


def save(name, image, mode="RGB"):
    data = np.round(np.clip(image, 0.0, 1.0) * 255.0).astype(np.uint8)
    Image.fromarray(data, mode).save(OUT / f"{name}.png", compress_level=6)


def rgb(r, g, b):
    return np.array([r, g, b], float)


# --- Снег --------------------------------------------------------------------------------------------

def snow_fine(name="T_Snow_Fine"):
    """Плитка 2 м: зёрна, комочки и мелкие ямки поверхности, если смотреть под ноги."""
    n, rng = 2048, rng_for(name)
    grains = spectral(n, rng, 260, 760, beta=0.6)
    clumps, _ = cells(n, rng, 5200, [0.004 * spectral(n, rng, 20, 200), 0.004 * spectral(n, rng, 20, 200)])
    clumps = 1.0 - np.clip(clumps, 0.0, 1.0) ** 1.6
    pits = smooth(0.6, 2.2, spectral(n, rng, 18, 120))
    ripple = spectral(n, rng, 3, 16, beta=2.8, stretch=0.75)
    height_mm = 0.20 * grains + 1.9 * clumps * (0.5 + 0.5 * smooth(-1, 1, spectral(n, rng, 4, 16))) - 2.4 * pits + 3.4 * ripple
    save(f"{name}_N", normal_map(height_mm, 2000.0))


def snow_wind(name="T_Snow_Wind"):
    """Плитка 12 м: заструги — гребни, выточенные ветром. Ветер дует вдоль X."""
    n, rng = 2048, rng_for(name)
    warp = 26.0 * spectral(n, rng, 2, 9, beta=2.4)
    body = sample(spectral(n, rng, 5, 34, beta=2.7, stretch=3.4), 0.0, warp)
    ridges = 1.0 - np.abs(sample(spectral(n, rng, 7, 26, beta=2.3, stretch=3.0), 0.0, warp)) / 2.2
    height = 0.55 * body + 1.25 * np.clip(ridges, -0.5, 1.0) ** 3 * smooth(-0.8, 1.2, spectral(n, rng, 2, 6))
    # Наветренный склон пологий, подветренный подрезан: верхушки сдвигаются по ветру.
    for _ in range(3):
        height = sample(height, -5.0 * height, 0.0)
    hollow = smooth(0.4, -1.2, height)
    ripple = sample(spectral(n, rng, 46, 78, beta=1.0, stretch=0.35), 9.0 * spectral(n, rng, 3, 12), 0.0)
    height_cm = 4.2 * ndimage.gaussian_filter(height, 1.2, mode="wrap") + 0.45 * ripple * hollow
    save(f"{name}_N", normal_map(height_cm, 1200.0))

    crust = smooth(0.3, 1.6, height + 0.5 * spectral(n, rng, 8, 90))
    # Искры: редкие кристаллы, повёрнутые к свету. Каждый — отдельная точка.
    glints = np.zeros((n, n))
    at = rng.integers(0, n, (2, 26000))
    glints[at[0], at[1]] = rng.random(at.shape[1]) ** 2
    glints = np.maximum(glints, 0.6 * ndimage.maximum_filter(glints, 2, mode="wrap"))
    level = (height_cm - height_cm.min()) / (height_cm.max() - height_cm.min())
    save(f"{name}_M", np.stack([level, crust, glints], -1))


def footprint(name="T_Footprint"):
    """Подошва правого ботинка, 34 x 17 см, носок вправо. Белое — вдавлено до дна."""
    w, h, k = 512, 256, 4
    image = Image.new("L", (w * k, h * k), 0)
    draw = ImageDraw.Draw(image)
    # Контур в сантиметрах: x — вдоль стопы, y — поперёк, минус — внутренняя сторона (большой палец).
    along = np.array([2.2, 3.0, 5.0, 8.0, 11.0, 14.0, 18.0, 22.0, 26.0, 29.0, 31.0, 31.9])
    inner = np.array([-0.4, -2.6, -3.8, -3.7, -2.9, -2.3, -3.0, -4.6, -5.2, -4.4, -2.7, -0.9])
    outer = np.array([0.4, 2.6, 3.8, 4.0, 4.1, 4.3, 4.9, 5.3, 4.9, 3.6, 1.6, -0.4])
    fine = np.linspace(along[0], along[-1], 200)
    curve = lambda side: np.interp(fine, along, ndimage.gaussian_filter1d(side, 0.6, mode="nearest"))
    scale = w * k / 34.0
    points = [(x * scale, (8.5 + y) * scale) for x, y in zip(fine, curve(inner))]
    points += [(x * scale, (8.5 + y) * scale) for x, y in zip(fine[::-1], curve(outer)[::-1])]
    draw.polygon(points, fill=255)
    sole = np.asarray(image.resize((w, h), Image.LANCZOS), float) / 255.0

    # Протектор: поперечные рёбра, выемка под сводом и отдельный каблук.
    y, x = np.meshgrid((np.arange(h) + 0.5) * 34.0 / w - 8.5, (np.arange(w) + 0.5) * 34.0 / w, indexing="ij")
    ribs = 0.5 + 0.5 * np.cos(2 * np.pi * (x + 0.10 * y * y) / 2.05)
    tread = 0.80 + 0.20 * smooth(0.25, 0.6, ribs)
    tread *= 1.0 - 0.45 * smooth(9.8, 11.2, x) * smooth(17.4, 15.4, x)
    tread *= 1.0 - 0.35 * np.exp(-((x - 10.6) / 0.35) ** 2)
    rng = rng_for(name)
    crumbs = np.stack([spectral(256, rng, 6, 60)] * 2, 1).reshape(256, 512)
    edge = ndimage.gaussian_filter(sole, 5.0)
    press = smooth(0.30, 0.72, edge + 0.05 * crumbs) * ndimage.gaussian_filter(tread, 1.0)
    press *= mix(1.0, 1.10, np.exp(-((x - 6.0) / 4.0) ** 2)) * mix(1.0, 1.06, np.exp(-((x - 24.0) / 4.0) ** 2))
    save(name, press / press.max(), "L")


# --- Станция -----------------------------------------------------------------------------------------

def scratches(n, rng, count, longest):
    """Царапины: тонкие отрезки, которые переходят через край плитки."""
    image = Image.new("L", (n, n), 0)
    draw = ImageDraw.Draw(image)
    for _ in range(count):
        x, y = rng.random(2) * n
        angle, length = rng.normal(0.0, 0.5) + (np.pi / 2 if rng.random() < 0.3 else 0.0), rng.exponential(longest / 3) + 6
        dx, dy = np.cos(angle) * length, np.sin(angle) * length
        tone = int(rng.uniform(70, 255))
        for ox in (-n, 0, n):
            for oy in (-n, 0, n):
                draw.line([(x + ox, y + oy), (x + dx + ox, y + dy + oy)], fill=tone, width=1)
    return ndimage.gaussian_filter(np.asarray(image, float) / 255.0, 0.6, mode="wrap")


def painted_metal(name="T_Painted_Metal"):
    """Плитка 2 м: крашеный лист, который годами стоял на ветру. Альфа — где уцелела краска."""
    n, rng = 2048, rng_for(name)
    large, fine = spectral(n, rng, 2, 14), spectral(n, rng, 20, 260, beta=1.6)
    lines = scratches(n, rng, 420, 170)
    chips = smooth(2.05, 2.25, 0.75 * large + 0.75 * fine + 0.35 * spectral(n, rng, 90, 500, beta=1.0))
    halo = smooth(0.05, 0.6, ndimage.gaussian_filter(chips, 7, mode="wrap"))
    bare = np.maximum(chips, smooth(0.45, 0.8, lines))
    rust = np.clip(halo * smooth(-0.6, 0.9, spectral(n, rng, 12, 160)) + 0.7 * chips, 0.0, 1.0)
    # Подтёки: ржавчину с выбоин тянет вниз.
    fade = np.exp(-1.0 / 260.0)
    streak = signal.lfilter([1.0], [1.0, -fade], np.concatenate([chips, chips], 0), axis=0)[n:] / 26.0
    streak = ndimage.gaussian_filter(streak, (0, 3.0), mode="wrap") * smooth(-1.6, 1.8, spectral(n, rng, 30, 400, beta=1.4, stretch=14.0).T)
    grime = smooth(-0.4, 2.0, large) * 0.22 + 0.10 * smooth(0.0, 2.0, spectral(n, rng, 40, 300))

    paint = rgb(0.80, 0.80, 0.78) * (1.0 + 0.045 * large[..., None] + 0.02 * fine[..., None])
    color = paint * (1.0 - grime[..., None] * rgb(0.75, 0.85, 1.0))
    color = mix(color, rgb(0.44, 0.27, 0.16), 0.42 * (1.0 - np.exp(-1.3 * streak))[..., None])
    color = mix(color, rgb(0.52, 0.53, 0.55), bare[..., None])
    tone = mix(rgb(0.30, 0.16, 0.09)[None, None], rgb(0.50, 0.27, 0.13)[None, None], smooth(-1, 1, fine)[..., None])
    color = mix(color, tone, rust[..., None])
    save(f"{name}_BC", np.concatenate([color, 1.0 - np.maximum(bare, rust)[..., None]], -1), "RGBA")

    peel = spectral(n, rng, 180, 420, beta=1.0)
    height_mm = 0.018 * peel - 0.28 * ndimage.gaussian_filter(chips, 0.8, mode="wrap") - 0.10 * lines + 0.10 * rust * fine + 0.9 * spectral(n, rng, 1, 5)
    save(f"{name}_N", normal_map(height_mm, 2000.0))
    roughness = 0.46 + 0.05 * large + 0.03 * fine + 0.5 * grime
    roughness = mix(mix(roughness, 0.36, bare), 0.88, rust)
    save(f"{name}_ORM", np.stack([cavity(height_mm, 6) * 0.5 + 0.5, roughness, bare * (1.0 - rust)], -1))


def wood(name="T_Wood"):
    """Плитка 1,2 м: доски вдоль X, потёртые и посеревшие."""
    n, rng = 1024, rng_for(name)
    boards = 8
    y, x = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    index = y * boards // n
    across = (y * boards / n) % 1.0
    shift, tone = rng.random(boards), rng.normal(0, 1, boards)
    warp = spectral(n, rng, 2, 10, beta=2.6, stretch=5.0)
    rings = np.sin(2 * np.pi * ((across + 3.1 * shift[index]) * (3.0 + 4.0 * shift[index]) + 0.55 * warp))
    fibre = spectral(n, rng, 60, 420, beta=0.9, stretch=26.0)
    gap = smooth(0.030, 0.010, np.minimum(across, 1.0 - across))
    ends = ((x / n + shift[index]) % 1.0)
    gap = np.maximum(gap, smooth(0.0022, 0.0008, np.minimum(ends, 1.0 - ends)))
    worn = smooth(-1.5, 2.0, spectral(n, rng, 4, 160, beta=1.4, stretch=7.0))
    grain = 0.5 + 0.28 * rings + 0.16 * fibre
    color = mix(rgb(0.36, 0.25, 0.16), rgb(0.60, 0.46, 0.32), np.clip(grain, 0, 1)[..., None])
    color *= (1.0 + 0.09 * tone[index])[..., None]
    color = mix(color, rgb(0.50, 0.47, 0.42), 0.45 * worn[..., None])
    color = mix(color, rgb(0.05, 0.04, 0.035), gap[..., None])
    save(f"{name}_BC", color)
    height_mm = 0.10 * rings + 0.10 * fibre - 3.0 * ndimage.gaussian_filter(gap, 0.8, mode="wrap") + 0.4 * tone[index] * (1 - gap)
    save(f"{name}_N", normal_map(height_mm, 1200.0))
    save(f"{name}_ORM", np.stack([1.0 - 0.8 * gap, 0.62 + 0.10 * worn - 0.06 * fibre * 0.5, np.zeros((n, n))], -1))


def rock(name="T_Rock"):
    """Плитка 4 м: тёмный сланец — слои, сколы и трещины."""
    n, rng = 2048, rng_for(name)
    warp = [0.012 * spectral(n, rng, 2, 16, beta=2.8), 0.012 * spectral(n, rng, 2, 16, beta=2.8)]
    big, big_gap, big_level = facets(n, rng, 70, warp)
    small, small_gap, small_level = facets(n, rng, 900, warp)
    crack = smooth(0.05, 0.0, big_gap) * smooth(-0.9, 0.4, spectral(n, rng, 2, 9))
    layers = np.sin(2 * np.pi * (np.arange(n)[:, None] / n * 9 + 0.35 * spectral(n, rng, 1, 6)))
    rough = spectral(n, rng, 8, 700, beta=1.9)
    height_mm = 60.0 * big + 15.0 * small + 6.0 * layers + 6.0 * rough - 45.0 * crack
    height_mm = ndimage.gaussian_filter(height_mm, 1.1, mode="wrap")
    save(f"{name}_N", normal_map(height_mm, 4000.0))
    shade = 0.46 + 0.17 * rough + 0.22 * big_level + 0.16 * small_level + 0.07 * layers
    color = mix(rgb(0.24, 0.255, 0.285), rgb(0.53, 0.535, 0.55), np.clip(shade, 0, 1)[..., None])
    color = mix(color, rgb(0.50, 0.41, 0.31), 0.30 * smooth(0.6, 2.0, spectral(n, rng, 3, 30))[..., None])
    color *= (1.0 - 0.6 * np.maximum(crack, 0.5 * smooth(0.05, 0.0, small_gap)))[..., None]
    save(f"{name}_BC", color)
    roughness = 0.80 + 0.06 * rough - 0.10 * smooth(0.8, 2.2, spectral(n, rng, 4, 50))
    save(f"{name}_ORM", np.stack([cavity(height_mm, 14), roughness, np.zeros((n, n))], -1))


def frost(name="T_Frost"):
    """Морозный узор 1 x 1 м: красный — плотность инея, зелёный — высота кристаллов."""
    n, k, rng = 1024, 2, rng_for(name)
    image = Image.new("L", (n * k, n * k), 0)
    draw = ImageDraw.Draw(image)

    def branch(x, y, angle, length, depth):
        steps = max(2, int(length / 14))
        for step in range(steps):
            angle += rng.normal(0, 0.05)
            nx, ny = x + np.cos(angle) * length / steps, y + np.sin(angle) * length / steps
            for ox in (-n * k, 0, n * k):
                for oy in (-n * k, 0, n * k):
                    if -40 < nx + ox < n * k + 40 and -40 < ny + oy < n * k + 40:
                        draw.line([(x + ox, y + oy), (nx + ox, ny + oy)], fill=int(110 + 40 * depth), width=1 + depth)
            x, y = nx, ny
            if depth > 0:
                left = length * (1.0 - step / steps)
                for side in (-1, 1):
                    branch(x, y, angle + side * np.pi / 3.2, left * rng.uniform(0.22, 0.42), depth - 1)

    for _ in range(52):
        branch(*(rng.random(2) * n * k), rng.random() * 2 * np.pi, rng.uniform(260, 620), 2)
    ferns = np.asarray(image.resize((n, n), Image.LANCZOS), float) / 255.0
    haze = (0.35 + 0.65 * smooth(-1.4, 1.8, spectral(n, rng, 2, 60, beta=2.4))) * (0.72 + 0.10 * spectral(n, rng, 120, 480, beta=0.8))
    glow = ndimage.gaussian_filter(ferns, 5, mode="wrap")
    density = np.clip(0.55 * haze + 1.0 * ferns + 1.3 * glow, 0.0, 1.0)
    save(f"{name}_M", np.stack([density, np.clip(ferns + 0.6 * glow, 0, 1), haze.clip(0, 1)], -1))


if __name__ == "__main__":
    chosen = [make for make in (snow_wind, painted_metal, rock, snow_fine, wood, frost, footprint) if make.__name__ in sys.argv[1:] or not sys.argv[1:]]
    with concurrent.futures.ProcessPoolExecutor(4) as pool:
        work = {pool.submit(make): make.__name__ for make in chosen}
        for done in concurrent.futures.as_completed(work):
            done.result()
            print(work[done])
