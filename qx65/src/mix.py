"""Финальное сведение звука и сборка ролика.

  python3 mix.py VIDEO.mp4 OUT.mp4 [--vo DIR] [--music FILE]

--vo DIR    папка с озвучкой: s1.wav … s8.wav (любая частота, моно/стерео).
            Каждая реплика ставится на свой таймкод из VO_CUES; музыка под голосом
            автоматически приглушается (~ −9 дБ) с мягкими атакой/восстановлением.
--music     заменить сгенерированную музыку своей лицензионной (WAV/MP3/…).
Итог: AAC 320 кбит/с, громкость −14 LUFS, true peak ≤ −1 dBTP.
"""
import os
import sys
import json
import subprocess
import numpy as np
import soundfile as sf
from scipy import signal

import timeline as TL
from music import SR, OUT

# Окна дикторских реплик: (файл, старт, конец окна)
VO_CUES = [
    ("s1", 5.55, 7.35), ("s2", 7.75, 14.85), ("s3", 15.45, 32.2), ("s4", 32.95, 44.8),
    ("s5", 45.45, 59.8), ("s6", 60.35, 67.3), ("s7", 67.85, 77.3), ("s8", 80.25, 86.8),
]
DUR = TL.DURATION
NS = int(DUR * SR)


def load(path):
    """Любой аудиофайл → float32 стерео 48 кГц (через ffmpeg)."""
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                       capture_output=True, check=True)
    return np.frombuffer(p.stdout, np.float32).reshape(-1, 2).copy()


def fit(x):
    out = np.zeros((NS, 2), np.float32)
    n = min(NS, len(x))
    out[:n] = x[:n]
    return out


def main():
    video, out = sys.argv[1], sys.argv[2]
    args = sys.argv[3:]
    vo_dir = args[args.index("--vo") + 1] if "--vo" in args else None
    music_path = args[args.index("--music") + 1] if "--music" in args else os.path.join(OUT, "music.wav")

    music = fit(load(music_path))
    sfx = fit(load(os.path.join(OUT, "sfx.wav")))
    vo = np.zeros((NS, 2), np.float32)
    report = []
    if vo_dir:
        for name, t0, t1 in VO_CUES:
            fp = next((os.path.join(vo_dir, name + e) for e in (".wav", ".mp3", ".flac", ".m4a")
                       if os.path.exists(os.path.join(vo_dir, name + e))), None)
            if not fp:
                report.append(f"{name}: нет файла — пропущено")
                continue
            x = load(fp)
            # обрезаем тишину в начале/конце
            e = np.abs(x).mean(1)
            idx = np.nonzero(e > 0.003)[0]
            if len(idx):
                x = x[max(0, idx[0] - int(0.02 * SR)):idx[-1] + int(0.05 * SR)]
            d = len(x) / SR
            if d > t1 - t0:
                report.append(f"{name}: {d:.2f} с > окна {t1 - t0:.2f} с — сократите текст или ускорьте до "
                              f"{d / (t1 - t0):.2f}×")
            i = int(t0 * SR)
            n = min(len(x), NS - i)
            vo[i:i + n] += x[:n]
            report.append(f"{name}: {d:.2f} с из {t1 - t0:.2f} с")
        # обработка голоса: срез низа, лёгкая компрессия/presence
        from pedalboard import Pedalboard, HighpassFilter, Compressor, PeakFilter, HighShelfFilter
        vo = Pedalboard([HighpassFilter(80), PeakFilter(250, -2.0, 1.0), PeakFilter(3200, 2.0, 1.0),
                         HighShelfFilter(9000, 1.5, 0.7),
                         Compressor(threshold_db=-20, ratio=3.0, attack_ms=8, release_ms=120)])(vo.T, SR).T
        # ducking музыки под голосом
        env = np.abs(vo).mean(1)
        env = signal.sosfiltfilt(signal.butter(2, 8, "lp", fs=SR, output="sos"), env)
        act = (env > 0.004).astype(np.float32)
        # атака 60 мс (с упреждением), восстановление 450 мс
        pre = int(0.12 * SR)
        act = np.maximum(act, np.concatenate([act[pre:], np.zeros(pre, np.float32)]))
        g = np.empty_like(act)
        cur = 0.0
        a_c, r_c = np.exp(-1 / (0.06 * SR)), np.exp(-1 / (0.45 * SR))
        for k in range(len(act)):  # простая огибающая
            tgt = act[k]
            c = a_c if tgt > cur else r_c
            cur = tgt + (cur - tgt) * c
            g[k] = cur
        duck = 1 - g * (1 - 10 ** (-9 / 20))
        music *= duck[:, None]
        sfx *= (1 - g * 0.5)[:, None]
        vo *= 10 ** (-1 / 20) / max(1e-6, np.abs(vo).max())

    mix = music + sfx + vo
    tmp = os.path.join(OUT, "mix_premaster.wav")
    sf.write(tmp, mix, SR, subtype="FLOAT")
    # двухпроходная нормализация громкости (EBU R128)
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", tmp, "-af",
                        "loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    js = json.loads(p.stderr[p.stderr.rindex("{"):p.stderr.rindex("}") + 1])
    ln = (f"loudnorm=I=-14:TP=-1.0:LRA=11:measured_I={js['input_i']}:measured_TP={js['input_tp']}:"
          f"measured_LRA={js['input_lra']}:measured_thresh={js['input_thresh']}:offset={js['target_offset']}:"
          f"linear=true")
    final_wav = os.path.join(OUT, "final_mix.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-af", ln, "-ar", str(SR), "-c:a", "pcm_s24le",
                    final_wav], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-i", final_wav, "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-ar", str(SR), "-movflags", "+faststart",
                    "-shortest", out], check=True)
    for r in report:
        print(r)
    print("written", out)


if __name__ == "__main__":
    main()
