"""Звуковые эффекты (синтез): whoosh, impact, riser, swell, UI-тики. Тайминг — timeline.SFX."""
import os
import numpy as np
from scipy import signal
import soundfile as sf
from pedalboard import Pedalboard, Reverb, HighpassFilter, LowpassFilter

import timeline as TL
from music import SR, OUT, place
from common import ease_out_expo

N = int(TL.DURATION * SR) + SR
rng = np.random.default_rng(31)


def spectral_sweep(dur, f_start, f_peak, f_end, width_oct=0.9, peak_at=0.7):
    """Шум со «скользящей» полосой (STFT-маска) — основа whoosh/riser."""
    n = int(dur * SR)
    x = rng.normal(0, 1, n)
    f, t, Z = signal.stft(x, SR, nperseg=1024, noverlap=768)
    u = np.clip(t / dur, 0, 1)
    lf0, lfp, lf1 = np.log2(f_start), np.log2(f_peak), np.log2(f_end)
    center = np.where(u < peak_at, lf0 + (lfp - lf0) * (u / peak_at),
                      lfp + (lf1 - lfp) * ((u - peak_at) / (1 - peak_at + 1e-9)))
    lf = np.log2(np.maximum(f, 20))[:, None]
    mask = np.exp(-0.5 * ((lf - center[None, :]) / (width_oct / 2.355 * 2)) ** 2)
    _, y = signal.istft(Z * mask, SR, nperseg=1024, noverlap=768)
    y = y[:n]
    return y / (np.abs(y).max() + 1e-9)


def whoosh(dur=0.62):
    y = spectral_sweep(dur, 250, 2600, 600, 1.1, 0.62)
    n = len(y)
    tt = np.linspace(0, 1, n)
    env = np.where(tt < 0.62, (tt / 0.62) ** 2.2, np.exp(-(tt - 0.62) / 0.09))
    y = y * env
    pan = np.linspace(-0.7, 0.7, n)
    l = y * np.cos((pan + 1) * np.pi / 4)
    r = y * np.sin((pan + 1) * np.pi / 4)
    st = np.stack([l, r], 1).astype(np.float32)
    return Pedalboard([HighpassFilter(150), Reverb(room_size=0.5, wet_level=0.2, dry_level=0.9)])(st.T, SR).T, 0.62 * dur


def impact(big=True):
    dur = 3.2 if big else 1.8
    n = int(dur * SR)
    tt = np.arange(n) / SR
    f = 30 + 34 * np.exp(-tt / 0.25)
    boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt / (1.1 if big else 0.6))
    nz = rng.normal(0, 1, n)
    nz = signal.sosfilt(signal.butter(2, 1400 if big else 900, "lp", fs=SR, output="sos"), nz)
    nz = nz / np.abs(nz).max() * np.exp(-tt / 0.18) * (0.55 if big else 0.25)
    click = rng.normal(0, 1, n) * np.exp(-tt / 0.004) * 0.2
    y = np.tanh(1.4 * (boom + nz + click))
    st = np.stack([y, y], 1).astype(np.float32)
    st = Pedalboard([Reverb(room_size=0.95, damping=0.6, wet_level=0.38 if big else 0.22, dry_level=0.85,
                            width=1.0)])(st.T, SR).T
    return st * (1.0 if big else 0.55), 0.0


def riser(dur):
    y = spectral_sweep(dur, 300, 6500, 6500, 1.4, 0.999)
    n = len(y)
    tt = np.arange(n) / SR
    tone = np.sin(2 * np.pi * np.cumsum(220 * 2 ** (2 * tt / dur)) / SR) * 0.25
    env = (tt / dur) ** 2.6
    y = (y * 0.8 + tone) * env
    st = np.stack([y, y * 0.96], 1).astype(np.float32)
    return Pedalboard([HighpassFilter(200), Reverb(room_size=0.6, wet_level=0.2, dry_level=0.9)])(st.T, SR).T, 0.0


def swell(dur):
    n = int(dur * SR)
    tt = np.arange(n) / SR
    nz = rng.normal(0, 1, n)
    nz = signal.sosfilt(signal.butter(2, [600, 5000], "bp", fs=SR, output="sos"), nz)
    y = nz / np.abs(nz).max() * (tt / dur) ** 3
    st = np.stack([y, y], 1).astype(np.float32)
    return Pedalboard([Reverb(room_size=0.8, wet_level=0.3, dry_level=0.8)])(st.T, SR).T, 0.0


def tick(gain=1.0):
    n = int(0.12 * SR)
    tt = np.arange(n) / SR
    y = (np.sin(2 * np.pi * 2650 * tt) + 0.35 * np.sin(2 * np.pi * 5300 * tt)) * np.exp(-tt / 0.028)
    y *= np.minimum(1, tt / 0.0015)
    st = np.stack([y, y], 1).astype(np.float32) * gain
    return Pedalboard([Reverb(room_size=0.3, wet_level=0.15, dry_level=0.9)])(st.T, SR).T, 0.0


def pk(x):
    return x / (np.abs(x).max() + 1e-9)


def db(v):
    return 10 ** (v / 20)


def main():
    buf = np.zeros((N, 2), np.float32)
    W_, w_off = whoosh()
    W_ = pk(W_)
    I_big = pk(impact(True)[0])
    I_soft = pk(impact(False)[0])
    T_ = pk(tick()[0])
    for ev in TL.SFX:
        kind, t = ev[0], ev[1]
        if kind == "whoosh":
            place(buf, W_, t - w_off, db(-17))
        elif kind == "impact":
            place(buf, I_big, t, db(-9))
        elif kind == "impact_soft":
            place(buf, I_soft, t, db(-15))
        elif kind == "riser":
            y, _ = riser(ev[2] - t)
            place(buf, pk(y), t, db(-19))
        elif kind == "swell":
            y, _ = swell(ev[2] - t)
            place(buf, pk(y), t, db(-24))
        elif kind == "tick":
            place(buf, T_, t, db(-30))
        elif kind == "tick_seq":
            step, cnt = ev[2], ev[3]
            for k in range(cnt):
                place(buf, T_, t + k * step, db(-31))
        elif kind == "count":
            prev = -1
            for k in range(40):
                v = int(ease_out_expo(k / 40 * 1.25 / 1.25) * 12)
                if v != prev:
                    place(buf, T_, t + k * 1.25 / 40, db(-36))
                    prev = v
    end = int(TL.DURATION * SR)
    sf.write(os.path.join(OUT, "sfx.wav"), buf[:end], SR, subtype="PCM_24")
    print("sfx.wav written, peak", 20 * np.log10(np.abs(buf).max()))


if __name__ == "__main__":
    main()
