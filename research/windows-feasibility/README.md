# Проверки реализуемости на Windows

Скрипты отвечают на вопросы, от которых зависит архитектура MEXEDIT. Они запускаются на чистой
Windows в GitHub Actions (`Research (Windows)`) и на любом ПК вручную:

```powershell
cd research\windows-feasibility
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install --only-binary :all: -r requirements.txt
.venv\Scripts\python probe_ai.py       # AI: смех, русская речь, лицо
.venv\Scripts\python probe_media.py    # FFmpeg: кодировщики, захват экрана, кольцевой буфер
```

Скрипты скачивают модели и тестовые наборы (около 5 ГБ) в папку `.cache`, её можно удалить.
Наборы ESC-50 (CC BY-NC) и FLEURS (CC BY) служат только для измерений и с приложением не
распространяются.

Результаты и выводы: [`docs/research/2026-12-technical-survey.md`](../../docs/research/2026-12-technical-survey.md).
