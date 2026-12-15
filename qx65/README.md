# INFINITI QX65 (2026) — премиальный видеообзор, 9:16

Вертикальный обзор 1080×1920, 30 fps, 89,5 с: кинематографичное вступление,
экстерьер, интерьер, проверенные характеристики с анимированной инфографикой,
преимущества, недостатки (с разделением «факт / мнение»), финал.

| Файл | Что это |
|---|---|
| `output/QX65_review_2026_9x16.mp4` | Готовый ролик для публикации (музыка + звуковые эффекты, без голоса) |
| `docs/01_analysis.md` | Этап 1 — анализ исходника: каталог планов, качество, ограничения |
| `docs/02_specs.md` | Этап 2 — проверенные характеристики со ссылками на источники |
| `docs/03_script_and_edit_plan.md` | Этапы 3–4 — сценарий, монтажный план, дикторский текст по таймкодам |
| `docs/04_voiceover_tts.md` | Текст для TTS/диктора + одна команда для вставки голоса |
| `src/` | Весь монтаж — код: перерендер одной командой |

## Пересборка

Нужны: Python 3.11+, ffmpeg, FluidSynth и soundfont MuseScore General.

```bash
apt-get install -y ffmpeg fluidsynth musescore-general-soundfont-small
pip install numpy opencv-python-headless scipy pillow soundfile pedalboard mido

export QX_WORK=/tmp/qx65 QX_SRC=/путь/к/исходнику.mp4
mkdir -p $QX_WORK && cd src
python3 music.py                      # оригинальная музыка → $QX_WORK/audio/music.wav
python3 sfx.py                        # звуковые эффекты  → $QX_WORK/audio/sfx.wav
python3 render.py video $QX_WORK/video.mp4 --workers 4   # видеоряд (~15 мин на 4 ядрах)
python3 mix.py $QX_WORK/video.mp4 $QX_WORK/master.mp4 [--vo ПАПКА_С_s1-s8] [--music ТРЕК]
python3 qc.py $QX_WORK/master.mp4 $QX_WORK/qc   # рывки/мерцание, листы склеек, громкость
python3 render.py stills 6.6 48.9     # контрольные кадры в PNG

# версия для публикации (H.264 High, 2 прохода, 7,5 Мбит/с — укладывается в 100 МБ)
X="-c:v libx264 -preset slow -b:v 7500k -maxrate 12M -bufsize 15M -profile:v high -level 4.2 -pix_fmt yuv420p"
ffmpeg -y -i $QX_WORK/master.mp4 $X -pass 1 -an -f mp4 /dev/null
ffmpeg -y -i $QX_WORK/master.mp4 $X -pass 2 -c:a copy -movflags +faststart ../output/QX65_review_2026_9x16.mp4
```

## Как устроено

- `timeline.py` — монтажный лист: планы, тайм-ремап (кривые скорости), движение
  камеры, переходы, звуковые события. Темп 96 BPM — склейки на долях.
- `common.py` — slow-motion: интерполяция кадров оптическим потоком (DIS) с
  учётом окклюзий; смаз движения на ускорениях.
- `render.py` — камера (субпиксельные наезды), цветокоррекция (нейтрализация
  каждого плана, S-кривая, защита красных фонарей), переходы, виньетка, зерно.
- `graphics.py`, `scenes.py` — моушн-графика: Inter / Inter Display, только
  белый / серебро / графит, матовое стекло, счётчики, линии.
- `music.py` — оригинальный саундтрек: MIDI → FluidSynth (MuseScore General, MIT)
  + синтез баса, арпеджио и ударных; сведение pedalboard.
- `sfx.py` — синтез whoosh / impact / riser / UI-тиков.
- `mix.py` — сведение, ducking под голос, EBU R128 (−14 LUFS, −1 dBTP), мультиплекс.

## Права

Видеоряд — материал заказчика. Музыка и все звуки созданы с нуля в этом проекте
(soundfont MuseScore General распространяется по лицензии MIT) — можно
публиковать. Музыка исходного ролика не используется. Шрифт Inter — SIL OFL.
