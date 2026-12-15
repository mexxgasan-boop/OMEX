"""Контроль качества: листы кадров вокруг склеек, поиск рывков/вспышек, проверка звука.

  python3 qc.py VIDEO.mp4 OUTDIR
"""
import os
import sys
import json
import subprocess
import numpy as np
import cv2

import timeline as TL

FPS = 30


def frames_gray(path, w=135, h=240):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={w}:{h}", "-f", "rawvideo",
                        "-pix_fmt", "gray", "-"], capture_output=True, check=True)
    return np.frombuffer(p.stdout, np.uint8).reshape(-1, h, w).astype(np.float32)


def grab(path, t, w=270, h=480):
    p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-vf",
                        f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True)
    if len(p.stdout) != w * h * 3:
        return np.zeros((h, w, 3), np.uint8)
    return np.frombuffer(p.stdout, np.uint8).reshape(h, w, 3).copy()


def main():
    path, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    g = frames_gray(path)
    d = np.abs(np.diff(g, axis=0)).mean(axis=(1, 2))
    Y = g.mean(axis=(1, 2))
    cuts = sorted({round(c["t0"] * FPS) for c in TL.CLIPS})
    # неожиданные скачки: большой diff не на склейке (±2 кадра)
    odd = [i + 1 for i in range(len(d)) if d[i] > 18 and all(abs(i + 1 - c) > 2 for c in cuts)]
    # вспышки яркости: кадр сильно отличается от обоих соседей
    flick = [i for i in range(1, len(Y) - 1) if abs(Y[i] - Y[i - 1]) > 10 and abs(Y[i] - Y[i + 1]) > 10]
    rep = dict(frames=len(g), duration=len(g) / FPS, unexpected_jumps=[round(i / FPS, 2) for i in odd],
               flicker=[round(i / FPS, 2) for i in flick])
    # листы склеек: -2, -1, 0, +1 кадр
    rows = []
    for c in cuts[1:]:
        ts = [(c + k) / FPS for k in (-3, -1, 0, 2)]
        row = np.hstack([grab(path, t) for t in ts])
        cv2.putText(row, f"{c / FPS:.3f}s", (6, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        rows.append(row)
    for k in range(0, len(rows), 6):
        cv2.imwrite(os.path.join(out, f"cuts_{k // 6}.jpg"), np.vstack(rows[k:k + 6]), [cv2.IMWRITE_JPEG_QUALITY, 80])
    # звук
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    tail = p.stderr[p.stderr.rfind("Summary"):]
    rep["audio_summary"] = " ".join(tail.split())
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
