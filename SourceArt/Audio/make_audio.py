"""Синтез всех звуков первого этапа. Ни одного чужого файла: только шум, удары и резонансы.

    python make_audio.py            нужны numpy и scipy

Петли бесшовны по построению: шум собирается в частотной области и повторяется точно через свою
длину. Длины петель разные и взаимно просты, поэтому вместе они почти не повторяются.
"""
import concurrent.futures
import pathlib
import zlib

import numpy as np
from scipy.io import wavfile

RATE = 48000
OUT = pathlib.Path(__file__).parent


def rng_for(name):
    """Случайность зависит только от имени файла: правка одного звука не меняет остальные."""
    return np.random.default_rng(zlib.crc32(name.encode()))


def db(value):
    return 10.0 ** (value / 20.0)


def smooth(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def noise(n, rng, shape):
    """Периодический шум со спектром shape(f), среднеквадратичное значение 1."""
    f = np.fft.rfftfreq(n, 1.0 / RATE)
    spectrum = shape(np.maximum(f, 1e-3)) * (rng.normal(size=f.size) + 1j * rng.normal(size=f.size))
    spectrum[0] = 0.0
    x = np.fft.irfft(spectrum, n)
    return x / x.std()


def band(low, high, tilt=0.0, steep=4):
    """Полоса с мягкими краями; tilt — наклон в дБ на октаву."""
    def shape(f):
        edges = 1.0 / np.sqrt((1.0 + (low / f) ** (2 * steep)) * (1.0 + (f / high) ** (2 * steep)))
        return edges * (f / low) ** (tilt / 6.02)
    return shape


def drift(n, rng, slowest, fastest):
    """Медленное периодическое блуждание: порывы. Среднее 0, разброс 1, периоды в секундах."""
    seconds = n / RATE
    harmonics = np.arange(max(1, int(seconds / slowest)), int(seconds / fastest) + 1)
    spectrum = np.zeros(n // 2 + 1, complex)
    spectrum[harmonics] = rng.normal(size=harmonics.size) * np.exp(2j * np.pi * rng.random(harmonics.size)) / harmonics ** 0.6
    x = np.fft.irfft(spectrum, n)
    return x / x.std()


def stereo(n, rng, shape, width):
    """Общий для ушей шум плюс свой у каждого: width 0 — точно посередине, 1 — полностью разный."""
    middle = noise(n, rng, shape)
    return np.stack([middle * np.sqrt(1 - width) + noise(n, rng, shape) * np.sqrt(width) for _ in range(2)])


def tame(x, limit):
    """Мягко прижимает редкие выбросы, чтобы они не съедали общую громкость. limit — в разбросах сигнала."""
    top = limit * x.std()
    return top * np.tanh(x / top)


def modes(length, frequencies, decays, levels, rng):
    """Звон предмета: набор затухающих колебаний."""
    t = np.arange(int(length * RATE)) / RATE
    x = np.zeros(t.size)
    for f, tau, level in zip(frequencies, decays, levels):
        x += level * np.exp(-t / tau) * np.sin(2 * np.pi * f * t + rng.random() * 0.6)
    x[:24] *= np.linspace(0.0, 1.0, 24)
    return x


def put(x, at, piece, gain=1.0, loop=False):
    """Кладёт короткий звук в дорожку, в петле — с переносом через край."""
    start = int(at * RATE)
    if loop:
        np.add.at(x, (start + np.arange(piece.size)) % x.size, piece * gain)
    else:
        end = min(x.size, start + piece.size)
        x[start:end] += piece[:end - start] * gain


def burst(length, rng, shape, attack, decay):
    """Короткий всплеск шума."""
    n = int(length * RATE)
    t = np.arange(n) / RATE
    fade = np.minimum(1.0, (n - np.arange(n)) / (0.004 * RATE))
    return noise(n, rng, shape) * np.minimum(1.0, t / attack) * np.exp(-t / decay) * fade


def creak(length, rng, rate_from, rate_to, low, high, tau):
    """Скрип: металл прилипает и срывается много раз в секунду, и каждый срыв звенит."""
    x = np.zeros(int((length + 0.3) * RATE))
    count = 9
    f = np.sort(rng.uniform(low, high, count))
    ring = modes(0.25, f, tau * rng.uniform(0.5, 1.5, count), rng.uniform(0.3, 1.0, count) * (low / f) ** 0.7, rng)
    at = 0.0
    while at < length:
        phase = at / length
        rate = rate_from + (rate_to - rate_from) * np.sin(np.pi * phase) ** 1.5
        put(x, at, ring, np.sin(np.pi * phase) ** 0.8 * rng.uniform(0.6, 1.0))
        at += rng.uniform(0.85, 1.15) / rate
    return x / np.abs(x).max()


def save(folder, name, x, rms=None, peak=-3.0):
    """Громкость петель выравниваем по среднему уровню, коротких звуков — по пику."""
    x = np.atleast_2d(x)
    x = x - x.mean(axis=1, keepdims=True)
    gain = db(peak) / np.abs(x).max()
    if rms is not None:
        gain = min(gain, db(rms) / x.std())
    noise_floor = rng_for(name + "/dither")
    dither = noise_floor.random(x.shape) - noise_floor.random(x.shape)
    data = np.clip(np.round(x * gain * 32767.0 + dither), -32768, 32767).astype(np.int16)
    path = OUT / folder
    path.mkdir(exist_ok=True)
    wavfile.write(path / f"{name}.wav", RATE, data.T.squeeze())


# --- Ветер -------------------------------------------------------------------------------------------

def wind_low(name):
    """Низкий гул: давление ветра на большое пустое пространство."""
    n, rng = 43 * RATE, rng_for(name)
    gust = drift(n, rng, 20, 3)
    deep = stereo(n, rng, band(18, 70, tilt=-3), 0.35)
    upper = stereo(n, rng, band(60, 170, tilt=-6), 0.6)
    save("Wind", name, deep * np.exp(0.30 * gust) + upper * 0.5 * np.exp(0.55 * gust), rms=-22)


def wind_body(name):
    """Тело ветра. Порыв не только громче, но и ярче: верхние полосы откликаются сильнее нижних."""
    n, rng = 37 * RATE, rng_for(name)
    gust = 0.8 * drift(n, rng, 13, 2) + 0.35 * drift(n, rng, 2, 0.4)
    x = np.zeros((2, n))
    edges = [90, 180, 340, 620, 1100, 2000, 3800]
    for i, (low, high) in enumerate(zip(edges, edges[1:])):
        flutter = 0.12 * drift(n, rng, 1.5, 0.15)
        x += stereo(n, rng, band(low, high, steep=3), 0.75) * db(-3.0 * i) * np.exp((0.25 + 0.13 * i) * gust + flutter)
    save("Wind", name, x, rms=-22)


def wind_howl(name):
    """Вой в проводах, мачте и щелях: узкие полосы шума, тон которых растёт вместе с ветром."""
    n, rng = 41 * RATE, rng_for(name)
    gust = drift(n, rng, 14, 2.5)
    x = np.zeros((2, n))
    for base, width, level, pan in [(233, 7, 1.0, 0.35), (311, 9, 0.8, 0.7), (418, 12, 0.55, 0.2), (587, 16, 0.3, 0.85)]:
        own = 0.75 * gust + 0.65 * drift(n, rng, 9, 1.5)
        pitch = base * np.exp(0.11 * own)
        # За петлю должно пройти целое число колебаний, иначе на стыке будет щелчок.
        cycles = np.cumsum(pitch) / RATE
        phase = 2 * np.pi * cycles * (np.round(cycles[-1]) / cycles[-1])
        haze = band(1e-3, width, steep=2)
        voice = noise(n, rng, haze) * np.cos(phase) + noise(n, rng, haze) * np.sin(phase)
        voice *= level * smooth(-0.6, 1.8, own) ** 1.3
        x += np.stack([np.cos(pan * np.pi / 2) * voice, np.sin(pan * np.pi / 2) * voice])
    breath = stereo(n, rng, band(220, 900, tilt=-4), 0.8) * np.exp(0.5 * gust)
    save("Wind", name, x + breath * x.std() * 0.16, rms=-24)


def snow_hiss(name):
    """Шорох позёмки: тысячи крупинок бьют по одежде и насту, между ними — мелкая пыль."""
    n, rng = 29 * RATE, rng_for(name)
    gust = 0.8 * drift(n, rng, 10, 1.2) + 0.5 * drift(n, rng, 1.0, 0.12)
    x = np.zeros((2, n))
    for side in x:
        grains = np.zeros(n)
        at = rng.integers(0, n, 60000)
        np.add.at(grains, at, rng.exponential(1.0, at.size) * rng.choice([-1.0, 1.0], at.size) * np.exp(0.9 * gust[at]))
        spectrum = np.fft.rfft(grains) * band(2600, 8200, tilt=-2, steep=2)(np.maximum(np.fft.rfftfreq(n, 1 / RATE), 1e-3))
        side += np.fft.irfft(spectrum, n)
    x /= x.std()
    dust = stereo(n, rng, band(3500, 11000, tilt=-3, steep=2), 0.9) * np.exp(0.6 * gust)
    save("Wind", name, tame(x + 0.55 * dust, 3.0), rms=-27)


# --- Станция -----------------------------------------------------------------------------------------

def room_tone(name):
    """Тишина закрытого помещения: воздух, давление ветра на стены и редкие скрипы остывающего металла."""
    n, rng = 47 * RATE, rng_for(name)
    x = stereo(n, rng, band(30, 110, tilt=-4), 0.4) * np.exp(0.35 * drift(n, rng, 15, 3))
    x += stereo(n, rng, band(200, 1400, tilt=-7), 0.9) * 0.22
    for at in (5.3, 14.8, 22.1, 31.6, 40.2):
        length = rng.uniform(0.5, 1.3)
        piece = creak(length, rng, 14, rng.uniform(30, 55), 260, 1900, 0.05)
        pan = rng.uniform(0.15, 0.85)
        for side, gain in zip(x, (np.cos(pan * np.pi / 2), np.sin(pan * np.pi / 2))):
            put(side, at, piece, gain * rng.uniform(0.35, 0.7), loop=True)
    save("Station", name, x, rms=-30)


def generator_loop(name):
    """Двухцилиндровый дизель, 1500 оборотов: 25 вспышек в секунду, каждая чуть не такая, как прежняя."""
    n, rng = 11 * RATE, rng_for(name)
    x = np.zeros(n)
    fires = 11 * 25
    for k in range(fires):
        side = k % 2
        at = (k + rng.normal(0, 0.012)) / 25.0 % 11.0
        power = rng.uniform(0.82, 1.0) * (1.0, 0.86)[side]
        exhaust = modes(0.12, [52, 78, 131, 205, 330], [0.030, 0.026, 0.018, 0.011, 0.007], [1.0, 0.9, 0.55, 0.35, 0.2], rng)
        put(x, at, exhaust, power, loop=True)
        knock = modes(0.05, [870, 1340, 2150, 3100], [0.005, 0.004, 0.003, 0.002], [0.5, 0.5, 0.35, 0.2], rng)
        put(x, at + 0.0015, knock, 0.38 * power * rng.uniform(0.6, 1.2), loop=True)
        valve = modes(0.03, [2600, 3900, 5200], [0.003, 0.002, 0.002], [0.4, 0.3, 0.2], rng)
        put(x, at + 0.019, valve, 0.12 * rng.uniform(0.5, 1.0), loop=True)
    x /= x.std()
    t = np.arange(n) / RATE
    hum = sum(level * np.sin(2 * np.pi * f * t + p) for f, level, p in [(50, 0.10, 0.3), (100, 0.16, 1.1), (200, 0.05, 2.0), (300, 0.035, 0.2)])
    turn = 1.0 + 0.25 * np.sin(2 * np.pi * 25 * t)
    fan = noise(n, rng, band(280, 2600, tilt=-4, steep=2)) * turn
    save("Station", name, x + hum + 0.28 * fan, rms=-19)


def latch(rng):
    """Щелчок ручки и защёлки: два металлических удара подряд."""
    x = np.zeros(int(0.35 * RATE))
    f = [620, 1130, 1790, 2740, 3980, 5600]
    for at, gain in ((0.0, 0.7), (0.052, 1.0)):
        put(x, at, modes(0.25, np.array(f) * rng.uniform(0.97, 1.03), [0.035, 0.028, 0.02, 0.014, 0.009, 0.006], [0.5, 0.8, 0.9, 0.7, 0.5, 0.3], rng), gain)
        put(x, at, burst(0.02, rng, band(1500, 9000), 0.0004, 0.004), 0.35 * gain)
    return x / np.abs(x).max()


def door_open(name):
    """Защёлка, отрыв примёрзшего уплотнителя, скрип петель. Дверь распахивается за 0,8 с."""
    rng = rng_for(name)
    x = np.zeros(int(1.5 * RATE))
    put(x, 0.0, latch(rng), 0.75)
    put(x, 0.09, burst(0.22, rng, band(170, 1200, tilt=-4), 0.012, 0.05), 0.24)
    for at in rng.uniform(0.10, 0.22, 14):
        put(x, at, burst(0.02, rng, band(1800, 7000), 0.0005, 0.003), rng.uniform(0.04, 0.16))
    put(x, 0.17, creak(0.62, rng, 38, 96, 380, 2400, 0.045), 0.42)
    put(x, 0.12, burst(0.9, rng, band(120, 900, tilt=-6), 0.30, 0.30), 0.10)
    put(x, 0.80, modes(0.4, [58, 92, 171, 284], [0.09, 0.07, 0.04, 0.03], [1.0, 0.8, 0.4, 0.25], rng), 0.24)
    save("Station", name, x)


def door_close(name):
    """Скрип, удар полотна о раму на 0,8 с, защёлка и дребезг обшивки."""
    rng = rng_for(name)
    x = np.zeros(int(2.1 * RATE))
    put(x, 0.0, creak(0.7, rng, 90, 42, 360, 2100, 0.045), 0.26)
    put(x, 0.1, burst(0.75, rng, band(110, 800, tilt=-6), 0.45, 0.25), 0.12)
    put(x, 0.79, modes(0.9, [47, 73, 118, 176, 262, 391], [0.16, 0.14, 0.10, 0.07, 0.05, 0.035], [1.0, 1.0, 0.7, 0.45, 0.3, 0.2], rng), 0.62)
    put(x, 0.79, burst(0.12, rng, band(250, 3500, tilt=-5), 0.0008, 0.018), 0.30)
    put(x, 0.805, latch(rng), 0.42)
    at, gap, gain = 0.86, 0.034, 0.13
    while gain > 0.01:
        put(x, at, modes(0.12, rng.uniform(700, 2900, 5), [0.02] * 5, [0.5] * 5, rng), gain)
        at += gap
        gap *= rng.uniform(1.0, 1.12)
        gain *= 0.74
    save("Station", name, x)


# --- Шаги --------------------------------------------------------------------------------------------

def step_snow(name):
    """Сухой снег на морозе хрустит: под пяткой, а потом под носком ломаются сотни кристаллов."""
    rng = rng_for(name)
    x = np.zeros(int(0.62 * RATE))
    roll = rng.uniform(0.17, 0.22)
    for start, length, gain, count in ((0.0, 0.16, 1.0, 190), (roll, 0.24, 0.8, 230)):
        # Снег под подошвой уплотняется: трески сначала частые и громкие, потом реже и выше.
        moments = start + length * rng.beta(1.3, 2.6, count)
        for at in moments:
            late = (at - start) / length
            tone = rng.uniform(550, 1900) * (1.0 + late)
            grain = burst(rng.uniform(0.004, 0.013), rng, band(tone, tone * 2.0, steep=3), 0.0004, 0.0030)
            put(x, at, grain, gain * rng.exponential(0.16) * (1.0 - 0.6 * late))
        squeeze = burst(length, rng, band(300, 1700, tilt=-3, steep=2), 0.020, length * 0.33)
        put(x, start, squeeze, 0.13 * gain)
        # Скрип: пластинки снега трутся друг о друга рывками.
        put(x, start + 0.02, creak(length * 0.75, rng, 130, rng.uniform(210, 300), 700, 3300, 0.006), 0.15 * gain)
    put(x, 0.0, modes(0.2, [61, 88, 132], [0.030, 0.024, 0.016], [1.0, 0.7, 0.4], rng), 0.30)
    save("Steps", name, x * np.minimum(1.0, (x.size - np.arange(x.size)) / (0.05 * RATE)), peak=-4)


def step_metal(name):
    """Ботинок по настилу станции: удар пятки, гул листа и шорох рифлёной подошвы."""
    rng = rng_for(name)
    x = np.zeros(int(0.75 * RATE))
    plate = np.array([112, 187, 296, 431, 618, 905, 1390]) * rng.uniform(0.96, 1.04)
    for at, gain in ((0.0, 1.0), (rng.uniform(0.115, 0.15), 0.55)):
        put(x, at, modes(0.6, plate, [0.11, 0.10, 0.075, 0.06, 0.045, 0.03, 0.02], [0.9, 1.0, 0.8, 0.6, 0.45, 0.3, 0.2], rng), 0.34 * gain)
        put(x, at, burst(0.05, rng, band(350, 4200, tilt=-5, steep=2), 0.0006, 0.008), 0.45 * gain)
    put(x, 0.05, burst(0.16, rng, band(1200, 5200, tilt=-3, steep=2), 0.03, 0.05), 0.07)
    save("Steps", name, x * np.minimum(1.0, (x.size - np.arange(x.size)) / (0.08 * RATE)), peak=-4)


JOBS = {
    wind_low: ["SW_Wind_Low"], wind_body: ["SW_Wind_Body"], wind_howl: ["SW_Wind_Howl"], snow_hiss: ["SW_Snow_Hiss"],
    room_tone: ["SW_Room_Tone"], generator_loop: ["SW_Generator_Loop"], door_open: ["SW_Door_Open"], door_close: ["SW_Door_Close"],
    step_snow: [f"SW_Step_Snow_{i:02d}" for i in range(1, 7)], step_metal: [f"SW_Step_Metal_{i:02d}" for i in range(1, 5)],
}

if __name__ == "__main__":
    with concurrent.futures.ProcessPoolExecutor() as pool:
        work = {pool.submit(make, name): name for make, names in JOBS.items() for name in names}
        for done in concurrent.futures.as_completed(work):
            done.result()
            print(work[done])
