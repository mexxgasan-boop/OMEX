import { mkdir, readFile, rename, rm, stat, writeFile } from 'node:fs/promises'
import { basename, join, parse } from 'node:path'
import { CODECS, damage, damagePart, makeLongRecording, makeRecording, makeText } from '../support/recordings'
import { expect, test, type MexeditApp, type Workspace } from './app'

/** Папка с записями пользователя: MEXEDIT её не создавал и ничего в ней не меняет. */
async function recordingsFolder({ root }: Workspace, name = 'Записи 100% #1'): Promise<string> {
  const folder = join(root, name)
  await mkdir(folder)
  return folder
}

const queue = ({ main }: MexeditApp) => main.getByRole('region', { name: 'Очередь' })
const queued = (app: MexeditApp, name: string) => queue(app).getByRole('listitem').filter({ hasText: name })
const position = ({ page }: MexeditApp) => page.getByTestId('position')

/** Добавляет файлы кнопкой с главной страницы и ждёт, пока проверится каждый. */
async function add(app: MexeditApp, ...paths: string[]) {
  await app.answerDialog(...paths)
  await app.main.getByRole('button', { name: /^Загрузить запись/ }).click()
  // Если с какой-то записью что-то не так, в отчёте видно, с какой именно и что.
  await expect(queue(app).getByRole('listitem')).toContainText(paths.map(() => 'Повреждений нет'))
}

test('записи разных форматов добавляются, открываются и воспроизводятся', async ({ launch, workspace }) => {
  const folder = await recordingsFolder(workspace)
  const files = {
    'Стрим 25 декабря.mp4': { codecs: CODECS.h264, format: 'MP4' },
    'стрим & чат, 100% #2.mkv': { codecs: CODECS.hevc, format: 'MKV' },
    "D'Artagnan.mov": { codecs: CODECS.h264Pcm, format: 'MOV' },
    'старая запись.avi': { codecs: CODECS.mpeg4, format: 'AVI' },
    'частями из OBS.mp4': { codecs: CODECS.inParts, format: 'Фрагментированный MP4' },
    'без звука.mkv': { codecs: CODECS.silent, format: 'MKV' },
  }
  const paths = Object.keys(files).map((name) => join(folder, name))
  const sizes = () => Promise.all(paths.map(async (path) => (await stat(path)).size))
  await Promise.all(
    Object.values(files).map(({ codecs }, index) => makeRecording(paths[index] ?? '', codecs)),
  )
  const before = await sizes()

  const app = await (await launch()).ready()
  await add(app, ...paths)
  await expect(queue(app).getByRole('listitem')).toHaveCount(paths.length)
  await expect(queued(app, 'Стрим 25 декабря')).toContainText('320×180 · 10 FPS · H.264 · AAC')
  await expect(queued(app, 'без звука')).toContainText('В записи нет звука')
  // У каждой записи есть кадр-обложка.
  const covers = queue(app).locator('img')
  await expect(covers).toHaveCount(paths.length)
  const widths = () =>
    covers.evaluateAll((images) => images.map((image) => (image as HTMLImageElement).naturalWidth))
  await expect.poll(async () => Math.min(...(await widths()))).toBeGreaterThan(0)

  for (const [name, { format }] of Object.entries(files)) {
    await test.step(name, async () => {
      await app.openProject(parse(name).name)
      const facts = app.main.getByRole('region', { name: 'Запись' })
      await expect(facts.getByText(format, { exact: true })).toBeVisible()
      await app.showsFrame('красный')
      await app.seek(0.5)
      await expect(position(app)).toHaveText(/^0:1[45] \/ 0:30$/)
      await app.showsFrame('зелёный')
      await app.page.keyboard.press('Space')
      await expect(position(app)).toHaveText(/^0:1[7-9]/)
      await app.page.keyboard.press('Space')
      await expect(app.main.getByRole('button', { name: 'Воспроизвести' })).toBeVisible()
      // У самого конца тоже есть что показать.
      await app.seek(0.999)
      await app.showsFrame('синий')
    })
  }
  expect(await sizes(), 'исходные записи').toEqual(before)
})

test('негодные файлы отклоняются с объяснением, повреждённая запись открывается', async ({
  launch,
  workspace,
}) => {
  const folder = await recordingsFolder(workspace)
  const refused = {
    'список дел.mp4': /^Файл не дописан/,
    'список дел.mkv': 'Файл не читается как видео: он повреждён или это не видео.',
    'пустой.mkv': 'Файл пуст.',
    'музыка.mkv': 'В файле нет видео.',
    'музыка.mp3': /^Этот формат не поддерживается/,
  }
  await makeText(join(folder, 'список дел.mp4'))
  await makeText(join(folder, 'список дел.mkv'))
  await writeFile(join(folder, 'пустой.mkv'), '')
  await makeRecording(join(folder, 'музыка.mkv'), CODECS.onlySound)
  await makeRecording(join(folder, 'музыка.mp3'), CODECS.onlySound)
  const broken = join(folder, 'сбой диска.mkv')
  await makeRecording(broken)
  await damage(broken)

  const app = await (await launch()).ready()
  // Файлы можно бросить на любой странице.
  await app.open('Настройки')
  const drop = await app.drag([...Object.keys(refused).map((name) => join(folder, name)), broken])
  await expect(app.page.getByText('Отпустите, чтобы добавить записи')).toBeVisible()
  await drop()
  for (const [name, text] of Object.entries(refused)) {
    await expect(queued(app, name).getByRole('alert')).toHaveText(text)
  }
  await expect(queued(app, 'сбой диска')).toContainText('Найдено 1 повреждённое место')
  await expect(app.main.getByRole('listitem')).toHaveCount(Object.keys(refused).length + 1)

  await app.openProject('сбой диска')
  await app.showsFrame('красный')
  const places = app.main.getByRole('region', { name: 'Повреждённые места' })
  await places.getByRole('button').click()
  await expect(position(app)).toHaveText(/^0:1\d/)
  // Повреждение не мешает смотреть то, что после него.
  await app.seek(0.9)
  await app.showsFrame('синий')
})

test('просмотр записи из OBS не останавливается на испорченной части', async ({ launch, workspace }) => {
  const broken = join(await recordingsFolder(workspace), 'сбой диска.mp4')
  await makeRecording(broken, CODECS.inParts)
  // В каждой части две секунды. Эта — последняя красная, после неё запись зелёная.
  await damagePart(broken, 4)

  const app = await (await launch()).ready()
  await app.answerDialog(broken)
  await app.main.getByRole('button', { name: /^Загрузить запись/ }).click()
  await expect(queued(app, 'сбой диска')).toContainText('Найдено 1 повреждённое место')
  await app.openProject('сбой диска')
  await expect(app.main.getByRole('button', { name: '0:08 – 0:10' })).toBeVisible()
  await app.seek(0.25)
  await app.showsFrame('красный')
  await app.page.keyboard.press('Space')
  await app.showsFrame('зелёный')
  await expect(position(app)).toHaveText(/^0:1[1-3]/)
})

test('после перезапуска всё на месте, перенесённые файлы находятся заново', async ({ launch, workspace }) => {
  const folder = await recordingsFolder(workspace)
  const [direct, copied] = [join(folder, 'Стрим 25 декабря.mp4'), join(folder, 'Стрим 26 декабря.avi')]
  await makeRecording(direct)
  await makeRecording(copied, CODECS.mpeg4, { seconds: 24 })

  const first = await (await launch()).ready()
  await add(first, direct, copied)
  for (const path of [direct, copied]) {
    await first.openProject(parse(path).name)
    await first.seek(0.5)
    await first.showsFrame('зелёный')
  }
  await first.close()

  const archive = await recordingsFolder(workspace, 'Архив')
  const moved = (path: string) => join(archive, basename(path))
  for (const path of [direct, copied]) await rename(path, moved(path))

  const app = await (await launch()).ready()
  const recent = app.main.getByRole('region', { name: 'Последние проекты' })
  await expect(recent.getByRole('link')).toHaveText(['Стрим 26 декабря', 'Стрим 25 декабря'])
  await app.open('История проектов')
  const relocate = app.main.getByRole('button', { name: 'Указать новое место' })
  await expect(relocate).toHaveCount(2)

  const row = app.main.getByRole('listitem').filter({ hasText: 'Стрим 25 декабря' })
  await app.answerDialog(moved(copied))
  await row.getByRole('button', { name: 'Указать новое место' }).click()
  await expect(app.toast(/^Это другая запись/)).toBeVisible()
  await app.answerDialog(moved(direct))
  await row.getByRole('button', { name: 'Указать новое место' }).click()
  await expect(app.toast('Рядом нашлась ещё 1 пропавшая запись')).toBeVisible()
  await expect(relocate).toHaveCount(0)

  // Просмотр продолжается с того же места.
  await app.openProject('Стрим 25 декабря')
  await expect(position(app)).toHaveText(/^0:1[45] \/ 0:30$/)
  await app.showsFrame('зелёный')
  await app.openProject('Стрим 26 декабря')
  await expect(position(app)).toHaveText(/^0:1[12] \/ 0:24$/)
  await app.showsFrame('зелёный')

  await app.main.getByRole('button', { name: 'Удалить проект' }).click()
  await app.page.getByRole('alertdialog').getByRole('button', { name: 'Удалить проект' }).click()
  await expect(app.main.getByRole('listitem')).toHaveCount(1)
  expect((await stat(moved(copied))).size, 'файл записи').toBeGreaterThan(0)
})

test('если файл записи заменили, окно показывает новый, а не прежний', async ({ launch, workspace }) => {
  // OBS перекладывает MKV в MP4 и предлагает удалить исходный. Цвета здесь другие, чтобы файлы различались.
  const folder = await recordingsFolder(workspace)
  const [before, after] = [join(folder, 'стрим.mkv'), join(folder, 'стрим.mp4')]
  await makeRecording(before)
  await makeRecording(after, CODECS.h264, { colors: ['blue', 'lime', 'red'] })

  const app = await (await launch()).ready()
  await add(app, before)
  await app.openProject('стрим')
  await app.showsFrame('красный')

  await app.open('История проектов')
  await rm(before)
  await app.openProject('стрим')
  await app.answerDialog(after)
  await app.main.getByRole('button', { name: 'Указать новое место' }).click()
  await app.showsFrame('синий')
})

test('после двух перемоток подряд на экране последнее место, а не предпоследнее', async ({
  launch,
  workspace,
}) => {
  const path = join(await recordingsFolder(workspace), 'стрим.mp4')
  await makeRecording(path)
  const app = await (await launch()).ready()
  await add(app, path)
  await app.openProject('стрим')
  await app.showsFrame('красный')
  // Chromium теряет второй кадр не каждый раз, поэтому одной попытки мало.
  for (let attempt = 0; attempt < 8; attempt++) {
    await app.page.getByTestId('video').evaluate(async (video: HTMLVideoElement) => {
      for (const seconds of [5, 25]) {
        video.currentTime = seconds
        await new Promise((done) => video.addEventListener('seeked', done, { once: true }))
      }
    })
    await app.showsFrame('синий')
  }
})

test('запись на 6 часов: просмотр сразу, проверка переживает остановку и перезапуск', async ({
  launch,
  workspace,
}) => {
  const folder = await recordingsFolder(workspace)
  const path = join(folder, 'Марафон.mkv')
  await makeLongRecording(path, join(folder, 'минута.mkv'), 6)

  const first = await (await launch()).ready()
  await first.answerDialog(path)
  await first.main.getByRole('button', { name: /^Загрузить запись/ }).click()
  const row = queued(first, 'Марафон')
  await row.getByRole('button', { name: 'Отмена' }).click()
  await expect(row).toContainText('Проверка на повреждения остановлена')

  // Смотреть можно, не дожидаясь проверки, и любое место открывается быстро.
  await first.openProject('Марафон')
  const opened = await first.showsFrame('красный')
  await first.seek(0.75)
  await expect(position(first)).toHaveText(/^4:(29|30):\d\d \/ 6:00:00$/)
  const second = Number(/:(\d\d) \//.exec((await position(first).textContent()) ?? '')?.[1])
  const color = (['красный', 'зелёный', 'синий'] as const)[Math.floor(second / 20)] ?? 'другой'
  const moved = await first.showsFrame(color)
  console.log(`Запись на 6 часов: первый кадр ${opened.toFixed(1)} с, перемотка ${moved.toFixed(1)} с`)

  await first.main.getByRole('button', { name: 'Продолжить' }).click()
  await expect(first.main.getByRole('progressbar')).toBeVisible()
  await first.close()

  const app = await (await launch()).ready()
  await app.open('Загрузить стрим')
  await expect(queued(app, 'Марафон')).toContainText('Повреждений нет', { timeout: 40_000 })
  const log = await readFile(join(workspace.data, 'logs', 'backend.log'), 'utf8')
  expect(log).toContain('Продолжаются прерванные задачи')
})

test('файл показывается в папке, а запустить что-то вместо него нельзя', async ({ launch, workspace }) => {
  const folder = await recordingsFolder(workspace)
  const path = join(folder, 'стрим.mp4')
  await makeRecording(path)
  const app = await (await launch()).ready()
  await add(app, path)
  await app.electron.evaluate(({ shell }) => {
    shell.showItemInFolder = (shown) => {
      Object.assign(globalThis, { shown })
    }
  })
  await app.open('История проектов')
  await app.main.getByRole('button', { name: 'Показать файл в папке' }).click()
  await expect
    .poll(() => app.electron.evaluate(() => (globalThis as { shown?: string }).shown))
    .toMatch(/стрим\.mp4$/)
})
