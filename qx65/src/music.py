"""Оригинальный саундтрек (premium automotive / dark minimal cinematic).

96 BPM, ре минор, 36 тактов = 90 с; структура совпадает со сценами монтажа.
Тональные партии (струнные, пэд, фортепиано) — MIDI → FluidSynth с soundfont
MuseScore General (лицензия MIT). Бас, арпеджио, ударные — синтез numpy.
Всё создано с нуля → без ограничений на публикацию.
"""
import os
import subprocess
import numpy as np
import mido
from scipy import signal
import soundfile as sf
from pedalboard import (Pedalboard, Reverb, Compressor, Limiter, HighpassFilter, LowpassFilter, Delay, Gain, Chorus,
                        PeakFilter, HighShelfFilter, LowShelfFilter)

from common import WORK
import timeline as TL

SR = 48000
BEAT = TL.BEAT
BAR = TL.BAR
NBARS = 36
TOTAL = NBARS * BAR
N = int(TOTAL * SR)
SF = "/usr/share/sounds/sf3/MuseScore_General.sf3"
OUT = os.path.join(WORK, "audio")
os.makedirs(OUT, exist_ok=True)

# ------------------------------------------------------------------ гармония
CH = {
    "Dm": dict(root=38, pad=[50, 57, 62, 65, 69], arp=[62, 69, 74, 77]),
    "Dm9": dict(root=38, pad=[50, 57, 64, 65, 69, 76], arp=[62, 69, 76, 77]),
    "Bb": dict(root=34, pad=[46, 53, 58, 62, 65, 72], arp=[58, 65, 70, 74]),
    "F": dict(root=41, pad=[53, 60, 65, 69, 72], arp=[60, 65, 69, 72]),
    "C": dict(root=36, pad=[48, 55, 60, 64, 67], arp=[60, 64, 67, 72]),
    "Gm": dict(root=43, pad=[43, 50, 55, 58, 62], arp=[58, 62, 67, 70]),
    "A": dict(root=45, pad=[45, 52, 57, 61, 64], arp=[57, 61, 64, 69]),
    "Asus": dict(root=45, pad=[45, 52, 57, 62, 64], arp=[57, 62, 64, 69]),
}
#        0     1     2     | 3    4     5    | 6     7    8    9    10    11   12
PROG = ["Dm", "Dm", "Dm", "Dm", "Bb", "F", "Dm", "Bb", "F", "C", "Dm", "Bb", "C",
        # 13  14   15    16    17       | 18   19    20   21   22    23
        "Bb", "F", "Gm", "Dm", "Asus", "Dm", "Bb", "F", "C", "Gm", "A",
        # 24  25   26   | 27   28    29    30  | 31   32    33     34     35
        "Bb", "F", "C", "Dm", "Gm", "Bb", "A", "Dm", "Bb", "Dm9", "Dm9", "Dm9"]

# секции по тактам
SEC = {}
for b in range(NBARS):
    SEC[b] = ("intro" if b < 3 else "s2" if b < 6 else "ext" if b < 13 else "int" if b < 18 else
              "spec" if b < 24 else "pros" if b < 27 else "cons" if b < 31 else
              "fin" if b < 32 else "verdict" if b < 33.5 else "end")


def bt(bar, beat=0.0):
    return bar * BAR + beat * BEAT


def midi_note(n):
    return 440.0 * 2 ** ((n - 69) / 12)


# ------------------------------------------------------------------ MIDI → FluidSynth
def write_midi(path, program, notes, cc=None):
    """notes: (start_s, dur_s, pitch, vel); cc: (time_s, ctrl, value)."""
    mid = mido.MidiFile(ticks_per_beat=960)
    tr = mido.MidiTrack()
    mid.tracks.append(tr)
    tempo = mido.bpm2tempo(TL.BPM)
    tr.append(mido.MetaMessage("set_tempo", tempo=tempo, time=0))
    tr.append(mido.Message("program_change", program=program, channel=0, time=0))
    tr.append(mido.Message("control_change", control=91, value=0, channel=0, time=0))
    tr.append(mido.Message("control_change", control=93, value=0, channel=0, time=0))
    ev = []
    for s, d, p, v in notes:
        ev.append((s, 1, mido.Message("note_on", note=int(p), velocity=int(v), channel=0)))
        ev.append((s + d, 0, mido.Message("note_off", note=int(p), velocity=0, channel=0)))
    for s, c, v in (cc or []):
        ev.append((s, 0.5, mido.Message("control_change", control=c, value=int(np.clip(v, 0, 127)), channel=0)))
    ev.sort(key=lambda e: (e[0], e[1]))
    last = 0
    for s, _, m in ev:
        ticks = int(round(mido.second2tick(s - last, 960, tempo)))
        last = last + mido.tick2second(ticks, 960, tempo)
        m.time = max(0, ticks)
        tr.append(m)
    mid.save(path)


def fluid(midpath, wavpath):
    subprocess.run(["fluidsynth", "-ni", "-q", "-g", "0.6", "-r", str(SR), "-R", "0", "-C", "0",
                    "-F", wavpath, SF, midpath], check=True, capture_output=True)
    a, sr = sf.read(wavpath, dtype="float32", always_2d=True)
    assert sr == SR
    out = np.zeros((N, 2), np.float32)
    n = min(N, len(a))
    out[:n] = a[:n]
    return out


def expr_ramp(t0, t1, v0, v1, step=0.05):
    return [(t, 11, v0 + (v1 - v0) * (t - t0) / (t1 - t0)) for t in np.arange(t0, t1 + 1e-9, step)]


def strings_part():
    notes, cc = [], []
    for b, ch in enumerate(PROG):
        sec = SEC[b]
        if b == 0:
            s, d = 0.35, 3 * BAR - 0.35 - 0.05
            for p in [50, 57, 62]:
                notes.append((s, d, p, 70))
            continue
        if b in (1, 2):
            continue
        if b == 33:  # финальный аккорд с 83,75 до конца
            for p in CH["Dm9"]["pad"]:
                notes.append((83.75, TOTAL - 83.75 - 0.3, p, 78))
            continue
        if sec == "end":
            continue
        vel = {"s2": 62, "ext": 70, "int": 64, "spec": 70, "pros": 74, "cons": 60, "fin": 80, "verdict": 66}[sec]
        start = bt(b) if b != 32 else 80.0
        dur = BAR if b != 32 else 83.75 - 80.0
        for p in CH[ch]["pad"]:
            notes.append((start, dur - 0.03, p, vel))
    # экспрессия: нарастание интро, дыхание на тактах
    cc += expr_ramp(0.35, 5.0, 20, 100)
    cc += [(5.0, 11, 112)]
    for b in range(3, NBARS):
        s = bt(b)
        cc += expr_ramp(s, s + 0.6, 82, 108, 0.05)
    cc += expr_ramp(83.75, 84.5, 70, 118)
    cc += expr_ramp(86.0, 89.6, 118, 0)
    write_midi(os.path.join(OUT, "strings.mid"), 49, notes, cc)
    return fluid(os.path.join(OUT, "strings.mid"), os.path.join(OUT, "strings_raw.wav"))


def pad_part():
    notes = []
    for b, ch in enumerate(PROG):
        sec = SEC[b]
        if sec in ("intro", "end") or b == 33:
            continue
        start = bt(b) if b != 32 else 80.0
        dur = BAR if b != 32 else 3.75
        for p in CH[ch]["pad"][1:4]:
            notes.append((start, dur - 0.02, p + 12, 55))
    for p in [62, 69, 76]:
        notes.append((83.75, 5.4, p, 60))
    cc = [(0, 11, 100)] + expr_ramp(86.0, 89.6, 100, 0)
    write_midi(os.path.join(OUT, "pad.mid"), 89, notes, cc)
    return fluid(os.path.join(OUT, "pad.mid"), os.path.join(OUT, "pad_raw.wav"))


def piano_part():
    """Сдержанный мотив: редкие ноты, много воздуха."""
    notes = []
    # интро: низкие одиночные ноты и аккорд на титре
    notes += [(0.45, 2.0, 38, 58), (2.5, 1.2, 45, 50), (3.75, 1.2, 50, 52)]
    notes += [(5.0, 2.4, p, 82) for p in (38, 50, 57, 62, 65)]
    motif = {  # (доля, смещение от верхнего тона аккорда)
        "a": [(0, 0), (1.5, -1), (2, 1), (3, 0)],
        "b": [(0, 0), (2, -2), (2.5, -1)],
    }
    for b, ch in enumerate(PROG):
        sec = SEC[b]
        tones = CH[ch]["arp"]
        if sec in ("s2", "int", "verdict", "pros") or (sec == "ext" and b % 2 == 0):
            pat = motif["a"] if b % 2 == 0 else motif["b"]
            start = bt(b) if b != 32 else 80.0
            for beat, off in pat:
                if b == 32 and beat > 3:
                    continue
                idx = int(np.clip(3 + off, 0, 3))
                p = tones[idx] + 12
                v = 56 if sec != "int" else 62
                notes.append((start + beat * BEAT, 1.6, p, v))
    # финал
    notes += [(83.75, 5.5, p, 80) for p in (26, 38, 50, 57, 64, 69)]
    notes += [(85.0, 4.0, 81, 48), (85.94, 3.4, 76, 44), (86.88, 2.6, 74, 40)]
    write_midi(os.path.join(OUT, "piano.mid"), 0, notes, [(0, 11, 110)])
    return fluid(os.path.join(OUT, "piano.mid"), os.path.join(OUT, "piano_raw.wav"))


# ------------------------------------------------------------------ синтез
rng = np.random.default_rng(12)


def place(buf, x, t, gain=1.0, pan=0.0):
    i = int(t * SR)
    if i >= N:
        return
    n = min(len(x), N - i)
    l = np.cos((pan + 1) * np.pi / 4)
    r = np.sin((pan + 1) * np.pi / 4)
    if x.ndim == 1:
        buf[i:i + n, 0] += x[:n] * gain * l * 1.414
        buf[i:i + n, 1] += x[:n] * gain * r * 1.414
    else:
        buf[i:i + n] += x[:n] * gain


def kick():
    t = np.arange(int(0.6 * SR)) / SR
    f = 44 + 72 * np.exp(-t / 0.032)
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) * np.exp(-t / 0.33)
    click = rng.normal(0, 1, len(t)) * np.exp(-t / 0.0025) * 0.25
    click = signal.sosfilt(signal.butter(2, 2500, "hp", fs=SR, output="sos"), click)
    x = np.tanh(1.7 * (x + click)) / np.tanh(1.7)
    return x.astype(np.float32)


def snap():
    t = np.arange(int(0.5 * SR)) / SR
    nz = rng.normal(0, 1, len(t))
    nz = signal.sosfilt(signal.butter(2, [1400, 6000], "bp", fs=SR, output="sos"), nz)
    body = np.sin(2 * np.pi * 185 * t) * np.exp(-t / 0.04) * 0.5
    x = nz * np.exp(-t / 0.055) * 0.9 + body
    return (x / np.abs(x).max()).astype(np.float32)


def hat(open_=False):
    t = np.arange(int((0.35 if open_ else 0.08) * SR)) / SR
    nz = rng.normal(0, 1, len(t))
    nz = signal.sosfilt(signal.butter(4, 7500, "hp", fs=SR, output="sos"), nz)
    x = nz * np.exp(-t / (0.11 if open_ else 0.016))
    return (x / np.abs(x).max()).astype(np.float32)


def tom(f0=96):
    t = np.arange(int(0.7 * SR)) / SR
    f = f0 * (0.78 + 0.22 * np.exp(-t / 0.08))
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.28)
    nz = signal.sosfilt(signal.butter(2, 900, "lp", fs=SR, output="sos"), rng.normal(0, 1, len(t)))
    x += nz * np.exp(-t / 0.03) * 0.3
    return np.tanh(1.3 * x).astype(np.float32)


def pluck(freq, dur=0.9, bright=0.5):
    """Karplus–Strong: мягкий «стеклянный» щипок."""
    n = int(dur * SR)
    L = int(SR / freq)
    buf = rng.uniform(-1, 1, L)
    buf = signal.lfilter([0.5, 0.5], [1], buf)
    out = np.zeros(n)
    decay = 0.996
    idx = 0
    b = buf.copy()
    for i in range(n):
        v = b[idx]
        nxt = b[(idx + 1) % L]
        b[idx] = decay * (bright * v + (1 - bright) * 0.5 * (v + nxt))
        out[i] = v
        idx = (idx + 1) % L
    env = np.minimum(1, np.arange(n) / (0.003 * SR))
    return (out * env).astype(np.float32)


_pluck_cache = {}


def pluck_c(p):
    if p not in _pluck_cache:
        _pluck_cache[p] = pluck(midi_note(p))
    return _pluck_cache[p]


def arp_part():
    buf = np.zeros((N, 2), np.float32)
    pat = [0, 1, 2, 3, 2, 1, 2, 3, 0, 1, 2, 3, 2, 3, 2, 1]
    level = {"s2": 0.30, "ext": 0.42, "int": 0.20, "spec": 0.46, "pros": 0.44, "cons": 0.24, "fin": 0.48}
    cut = {"s2": 1600, "ext": 3200, "int": 1300, "spec": 2600, "pros": 4200, "cons": 1500, "fin": 4500}
    for b, ch in enumerate(PROG):
        sec = SEC[b]
        if sec not in level:
            continue
        tones = CH[ch]["arp"]
        for k in range(16):
            t = bt(b, k * 0.25)
            p = tones[pat[k]]
            x = pluck_c(p)
            c = cut[sec]
            if sec == "spec":
                c = 1800 + 2600 * (b - 18) / 6
            if sec == "s2":
                c = 900 + 1200 * ((b - 3) * 16 + k) / 48
            sos = signal.butter(2, c, "lp", fs=SR, output="sos")
            y = signal.sosfilt(sos, x).astype(np.float32)
            acc = 1.0 if k % 4 == 0 else 0.72
            place(buf, y, t, level[sec] * acc, pan=-0.35 if k % 2 else 0.35)
    board = Pedalboard([HighpassFilter(220), Delay(delay_seconds=BEAT * 0.75, feedback=0.32, mix=0.28),
                        Reverb(room_size=0.7, damping=0.6, wet_level=0.22, dry_level=0.8, width=1.0)])
    return board(buf.T, SR).T


def bass_part():
    out = np.zeros(N, np.float32)
    for b, ch in enumerate(PROG):
        sec = SEC[b]
        if sec in ("intro",):
            continue
        root = CH[ch]["root"]
        f = midi_note(root)
        if sec in ("int", "verdict", "end", "cons"):
            hits = [(0, 4)]
        elif sec in ("ext", "spec", "pros", "fin"):
            hits = [(i * 0.5, 0.45) for i in range(8)]
        else:
            hits = [(0, 2), (2, 2)]
        if b >= 33:
            if b == 33:
                hits = []
            else:
                continue
        for beat, d in hits:
            t0 = bt(b, beat)
            n = int(d * BEAT * SR)
            tt = np.arange(n) / SR
            x = np.sin(2 * np.pi * f * tt) + 0.18 * np.sin(4 * np.pi * f * tt)
            env = np.minimum(1, tt / 0.008) * np.minimum(1, (d * BEAT - tt) / 0.06).clip(0, 1)
            i = int(t0 * SR)
            m = min(n, N - i)
            out[i:i + m] += (x * env)[:m] * (0.9 if d > 1 else 0.75)
    # финальный низ и интро-гул
    tt = np.arange(int(6.0 * SR)) / SR
    drone = np.sin(2 * np.pi * midi_note(26) * tt) * np.minimum(1, tt / 0.05) * np.exp(-tt / 2.8)
    i = int(83.75 * SR)
    out[i:i + len(drone)] += drone[:N - i] * 1.1
    tt = np.arange(int(4.6 * SR)) / SR
    swell = np.sin(2 * np.pi * midi_note(26) * tt) * (tt / 4.6) ** 2
    out[int(0.4 * SR):int(0.4 * SR) + len(tt)] += swell * 0.8
    out = np.tanh(out * 1.2) * 0.7
    return np.stack([out, out], 1)


def drums_part():
    buf = np.zeros((N, 2), np.float32)
    K, S, Hh, Ho, T = kick(), snap(), hat(), hat(True), tom()
    kick_times = []
    # интро: «пульс сердца» к титру
    for k, t in enumerate([2.5, 3.125, 3.75, 4.375]):
        place(buf, K, t, 0.45 + 0.12 * k)
        kick_times.append(t)
    place(buf, K, 5.0, 1.0)
    kick_times.append(5.0)
    for b in range(3, NBARS):
        sec = SEC[b]
        if sec in ("int", "end", "verdict"):
            if sec == "int" and b >= 15:
                for k in range(16):
                    place(buf, Hh, bt(b, k * 0.25), 0.05 + (0.04 if k % 2 else 0), pan=0.3)
            continue
        if b == 32 or b >= 33:
            continue
        if sec == "s2":
            ks = [0, 2]
        elif sec in ("ext", "pros", "fin"):
            ks = [0, 2, 2.75]
        elif sec == "spec":
            ks = [0, 1, 2, 3]
        elif sec == "cons":
            ks = [0]
        else:
            ks = []
        for k in ks:
            g = 0.82 if sec != "s2" else 0.6
            place(buf, K, bt(b, k), g)
            kick_times.append(bt(b, k))
        if sec in ("ext", "pros", "fin", "spec"):
            for k in (1, 3):
                place(buf, S, bt(b, k), 0.22, pan=0.05)
        hats_lvl = {"s2": 0.07, "ext": 0.10, "spec": 0.12, "pros": 0.11, "cons": 0.06, "fin": 0.12}.get(sec, 0)
        step = 0.25 if sec in ("spec", "fin") else 0.5
        for k in np.arange(0, 4, step):
            acc = 1.3 if (k % 1) == 0.5 else 0.8
            place(buf, Hh, bt(b, k), hats_lvl * acc, pan=0.25)
        if sec == "spec":
            for k in (0.5, 1.5, 2.5, 3.5):
                place(buf, Ho, bt(b, k), 0.05, pan=-0.2)
        # сбивки на концах секций
        if b in (12, 23, 26, 30):
            for j, k in enumerate((3.0, 3.25, 3.5, 3.75)):
                place(buf, T, bt(b, k), 0.35 + 0.1 * j, pan=-0.3 + 0.2 * j)
    place(buf, K, 77.5, 1.0)
    kick_times.append(77.5)
    place(buf, K, 83.75, 1.0)
    kick_times.append(83.75)
    room = Pedalboard([Reverb(room_size=0.55, damping=0.5, wet_level=0.14, dry_level=0.9, width=0.9)])
    return room(buf.T, SR).T, sorted(kick_times)


def sidechain(kick_times, depth=0.32, rel=0.22):
    g = np.ones(N, np.float32)
    n = int(0.5 * SR)
    tt = np.arange(n) / SR
    shape = 1 - depth * np.exp(-tt / rel) * np.minimum(1, tt / 0.004 + 0.3)
    for t in kick_times:
        i = int(t * SR)
        m = min(n, N - i)
        g[i:i + m] = np.minimum(g[i:i + m], shape[:m])
    return g[:, None]


def main():
    print("strings…")
    st = strings_part()
    print("pad…")
    pd = pad_part()
    print("piano…")
    pn = piano_part()
    print("arp…")
    ar = arp_part()
    print("bass…")
    bs = bass_part()
    print("drums…")
    dr, kicks = drums_part()
    sc = sidechain(kicks)

    hall = Pedalboard([Reverb(room_size=0.9, damping=0.45, wet_level=0.32, dry_level=0.75, width=1.0)])
    st = hall(Pedalboard([HighpassFilter(110), PeakFilter(380, -4.0, 0.9), HighShelfFilter(7000, 2.5, 0.7),
                          LowpassFilter(12000), Chorus(rate_hz=0.3, depth=0.15, mix=0.2)])(st.T, SR), SR).T
    pd = hall(Pedalboard([HighpassFilter(220), PeakFilter(450, -3.0, 1.0), LowpassFilter(6000)])(pd.T, SR), SR).T
    pn = Pedalboard([HighpassFilter(70), HighShelfFilter(6000, 2.0, 0.7),
                     Reverb(room_size=0.85, damping=0.5, wet_level=0.3, dry_level=0.8),
                     Delay(delay_seconds=BEAT * 1.5, feedback=0.25, mix=0.12)])(pn.T, SR).T
    # бас: гармоники для маленьких динамиков, без лишнего саба
    bsat = np.tanh(bs * 2.5) * 0.6
    bs = Pedalboard([HighpassFilter(32), LowpassFilter(900), PeakFilter(160, 3.0, 1.0)])((bs * 0.6 + bsat * 0.5).T, SR).T

    def rms_norm(x, db):
        m = x.mean(1)
        act = np.abs(m) > 1e-4
        r = np.sqrt((m[act] ** 2).mean()) if act.any() else 1.0
        return x * (10 ** (db / 20) / r)

    st = rms_norm(st, -21)
    pd = rms_norm(pd, -29)
    pn = rms_norm(pn, -25)
    ar = rms_norm(ar, -27)
    bs = rms_norm(bs, -24)
    dr = rms_norm(dr, -23)
    mix = (st + pd + ar) * sc + bs * sc + pn + dr
    # динамика по сценам (дБ)
    sec_db = {"intro": 0, "s2": -1.5, "ext": 0, "int": -3.5, "spec": 0.5, "pros": 0.5, "cons": -2.5, "fin": 1.0,
              "verdict": -2.0, "end": 0.5}
    g = np.ones(N, np.float32)
    for b in range(NBARS):
        g[int(b * BAR * SR):int((b + 1) * BAR * SR)] = 10 ** (sec_db[SEC[b]] / 20)
    g[int(80.0 * SR):int(83.75 * SR)] = 10 ** (sec_db["verdict"] / 20)
    g = signal.sosfiltfilt(signal.butter(1, 1.5, "lp", fs=SR, output="sos"), g).astype(np.float32)
    mix *= g[:, None]
    master = Pedalboard([HighpassFilter(30), LowShelfFilter(90, -1.5, 0.7),
                         Compressor(threshold_db=-22, ratio=1.5, attack_ms=40, release_ms=300),
                         Gain(-2.0), Limiter(threshold_db=-2.0, release_ms=200)])
    mix = master(mix.T.astype(np.float32), SR).T
    mix = np.clip(mix, -0.89, 0.89)
    # мягкое затухание к концу ролика
    end = int(TL.DURATION * SR)
    fade = np.ones(N, np.float32)
    fs = int(88.0 * SR)
    fade[fs:end] = np.linspace(1, 0, end - fs) ** 2
    fade[end:] = 0
    mix *= fade[:, None]
    sf.write(os.path.join(OUT, "music.wav"), mix[:end], SR, subtype="PCM_24")
    for name, x in [("stem_strings", st), ("stem_pad", pd), ("stem_piano", pn), ("stem_arp", ar),
                    ("stem_bass", bs), ("stem_drums", dr)]:
        sf.write(os.path.join(OUT, name + ".wav"), x[:end].astype(np.float32), SR, subtype="PCM_24")
    print("music.wav written")


if __name__ == "__main__":
    main()
