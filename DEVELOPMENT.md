# Разработка

## Подготовка

Понадобятся Windows 10 или 11, [Git](https://git-scm.com/), [Node.js](https://nodejs.org/) 22.12 или новее
и [uv](https://docs.astral.sh/uv/). Python отдельно ставить не нужно: uv скачает подходящий сам.

```powershell
git clone https://github.com/mexxgasan-boop/OMEX.git
cd OMEX\backend
uv sync
cd ..\desktop
npm ci
npm run runtime   # скачает Python и FFmpeg для Windows, около 110 МБ
npm run dev
```

`npm run dev` запускает приложение с мгновенным обновлением интерфейса. F12 открывает инструменты
разработчика. После изменений в Python нажмите «Настройки → Диагностика → Перезапустить».

Чтобы не трогать настоящие данные, перед запуском задайте другие папки:

```powershell
$env:MEXEDIT_DATA_DIR = "C:\temp\mexedit\data"
$env:MEXEDIT_VIDEOS_DIR = "C:\temp\mexedit\videos"
```

В Linux всё работает так же, кроме проверок самой Windows; FFmpeg берётся из `PATH`.

## Команды

В `desktop`:

| Команда | Что делает |
| --- | --- |
| `npm run dev` | Запуск для разработки |
| `npm test` | Модульные тесты |
| `npm run build`, затем `npm run e2e` | Проверка настоящего приложения целиком |
| `npm run lint`, `npm run typecheck` | Проверка кода |
| `npm run api:types` | Обновляет типы TypeScript после изменения API |
| `npm run runtime` | Готовит Python, FFmpeg и лицензии в `build/runtime` |
| `npm run dist` | Собирает установщик в `build/installer`. Перед этим нужен `npm run runtime` |
| `npm run images` | Пересоздаёт иконку и картинку установщика из SVG |

В `backend`:

| Команда | Что делает |
| --- | --- |
| `uv run pytest -n auto` | Тесты |
| `uv run ruff check . ../packaging`, `uv run ruff format . ../packaging` | Проверка и форматирование |
| `uv run mypy` | Проверка типов |

## Как устроен код

Общая схема и структура каталогов — в [`ARCHITECTURE.md`](ARCHITECTURE.md). Несколько правил, на которых
всё держится:

- **Недоделанное не выглядит работающим.** Готовность разделов задаётся в одном месте,
  [`features.ts`](desktop/src/renderer/src/features.ts): от неё зависят меню, пометки и страницы «в разработке».
- **Настройки описаны один раз**, в [`schema.py`](backend/src/mexedit/settings/schema.py). Типы и пределы для
  интерфейса создаются оттуда.
- **У ошибки есть код.** Backend возвращает код и подробности, текст на языке пользователя живёт в `i18n`.
- **Внешние программы запускает `subprocess`** в отдельном потоке, см. [`process.py`](backend/src/mexedit/system/process.py).
  `asyncio.create_subprocess_exec` в Windows не сработает: выбранный цикл событий его не поддерживает
  (причина выбора — в `server.py`).
- **Комментарии и документация — на русском**, имена в коде — на английском.

### Добавить настройку

1. Поле с пределами и стандартным значением — в `backend/src/mexedit/settings/schema.py`.
2. `npm run api:types`.
3. Поле в нужном разделе `desktop/src/renderer/src/pages/settings` и подписи в `ru.ts` и `en.ts`.

Миграция не нужна: в базе хранятся только значения, отличные от стандартных.

### Изменить базу

```powershell
cd backend
uv run alembic upgrade head      # база разработчика .dev-migrations.db
uv run alembic revision --autogenerate -m "что изменилось" --rev-id 0002
```

Созданный файл проверьте руками. Миграции, которые уже вышли в выпуске, не меняются: добавляйте новую.
Тест сверяет модели с миграциями, забытая миграция не пройдёт.

### Добавить текст

Строка добавляется в `ru.ts` и `en.ts`. Пропущенный перевод найдёт проверка типов.

## Обновить зависимости

- **npm и Python**: `npm update` или `uv lock --upgrade`, затем все тесты.
- **Python и FFmpeg в поставке**: версия, адрес и контрольная сумма — в `packaging/runtime.lock.json`.
  Сборка остановится, если сумма не совпала, не хватает библиотеки или у пакета нет лицензии.

Известные особенности:

- TypeScript остаётся на 5.9, пока версию 7 не поддержит `openapi-typescript`.
- `cross-spawn` для сборщика закреплён на 7.0.6: версия 7.1 портит кавычки в аргументах NSIS в Windows.
- `npm audit` сообщает о `tar`, `minimatch` и `semver` внутри electron-builder. Они нужны только при сборке
  и в приложение не попадают.

## Выпустить версию

1. Одинаковый номер — в `desktop/package.json` и `backend/pyproject.toml`: сборка проверяет, что они совпадают.
   После этого выполните `npm install` и `uv lock`.
2. Раздел в [`CHANGELOG.md`](CHANGELOG.md).
3. Установщик собирает workflow [Windows](.github/workflows/windows.yml), он же проверяет его установкой,
   обновлением и удалением.
