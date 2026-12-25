import { mkdir, readdir } from 'node:fs/promises'
import { join } from 'node:path'
import { expect, test, type MexeditApp } from './app'

/** Вместо системного диалога, которым из теста управлять нельзя. */
const answerDialog = (app: MexeditApp, path: string | null) =>
  app.electron.evaluate(({ dialog }, chosen) => {
    dialog.showOpenDialog = () =>
      Promise.resolve({ canceled: chosen === null, filePaths: chosen === null ? [] : [chosen] })
  }, path)

test('настройки каждого вида переживают перезапуск', async ({ launch }) => {
  const app = await (await launch()).ready()
  const { page } = app
  const saved = page.getByText('Сохранено')

  await app.open('Настройки', 'Видео')
  await page.getByRole('radio', { name: '720 × 1280' }).click()
  await page.getByRole('radiogroup', { name: 'Битрейт' }).getByRole('radio', { name: 'Вручную' }).click()
  await page.getByRole('textbox', { name: 'Битрейт' }).fill('24')
  await page.keyboard.press('Enter')
  await expect(saved).toBeVisible()

  await app.open('Настройки', 'AI-анализ')
  await page.getByRole('combobox', { name: 'Модель' }).click()
  await page.getByRole('option', { name: 'medium' }).click()
  await page.getByRole('slider', { name: 'Минимальный Clip Score' }).press('End')
  const weights = page.getByRole('region', { name: 'Веса сигналов' })
  await weights.getByRole('slider', { name: 'Смех' }).press('Home')
  await expect(weights).toContainText(/Смех\s*0 %/)

  await app.open('Настройки', 'Производительность')
  await page.getByRole('switch', { name: 'Использовать видеокарту' }).click()

  await app.open('Настройки', 'Интерфейс')
  await page.getByRole('radio', { name: 'English' }).click()
  await expect(page.getByRole('link', { name: 'Upload stream' })).toBeVisible()
  await app.close()

  const again = await (await launch()).ready()
  await expect(again.page.getByRole('heading', { name: 'Home' })).toBeVisible()
  await again.open('Settings', 'Video')
  await expect(again.page.getByRole('radio', { name: '720 × 1280' })).toBeChecked()
  await expect(again.page.getByRole('textbox', { name: 'Bitrate' })).toHaveValue('24')
  await again.open('Settings', 'AI analysis')
  await expect(again.page.getByRole('combobox', { name: 'Model' })).toHaveText('medium')
  await expect(again.page.getByRole('slider', { name: 'Minimum Clip Score' })).toHaveAttribute(
    'aria-valuenow',
    '100',
  )
  await expect(again.page.getByRole('slider', { name: 'Laughter', exact: true })).toHaveAttribute(
    'aria-valuenow',
    '0',
  )
  await again.open('Settings', 'Performance')
  await expect(again.page.getByRole('switch', { name: 'Use the graphics card' })).not.toBeChecked()
})

test('папка выбирается диалогом, проверяется и запоминается', async ({ launch, workspace }) => {
  const chosen = join(workspace.root, 'Мои клипы №1')
  await mkdir(chosen)
  const app = await (await launch()).ready()
  const { page } = app
  await app.open('Настройки', 'Сохранение')
  const change = page.getByRole('button', { name: 'Изменить: Готовые клипы' })

  await answerDialog(app, null)
  await change.click()
  await expect(page.getByText(join(workspace.videos, 'MEXEDIT', 'Clips'))).toBeVisible()

  await answerDialog(app, process.platform === 'win32' ? 'C:\\Windows' : '/etc')
  await change.click()
  await expect(page.getByRole('alert')).toContainText('Системную папку использовать нельзя')

  await answerDialog(app, chosen)
  await change.click()
  await expect(page.getByText(chosen)).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
  // От пробной записи ничего не осталось.
  expect(await readdir(chosen)).toEqual([])
  await app.close()

  const again = await (await launch()).ready()
  await again.open('Настройки', 'Сохранение')
  await expect(again.page.getByText(chosen)).toBeVisible()
})

test('недопустимое сочетание отклоняет backend, а раздел сбрасывается целиком', async ({ launch }) => {
  const app = await (await launch()).ready()
  const { page } = app
  await app.open('Настройки', 'LIVE')
  const buffer = page.getByRole('textbox', { name: 'Буфер записи' })
  await buffer.fill('60')
  await buffer.press('Enter')
  await expect(page.getByRole('alert')).toHaveText(
    'Буфер должен вмещать весь клип с запасом: не меньше 70 с.',
  )
  await expect(buffer).toHaveValue('120')

  await page.getByRole('textbox', { name: 'До события' }).fill('30')
  await page.keyboard.press('Enter')
  await expect(page.getByText('Длина клипа: 75 с')).toBeVisible()
  await page.getByRole('button', { name: 'Сбросить раздел' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: 'Сбросить' }).click()
  await expect(page.getByText('Длина клипа: 60 с')).toBeVisible()
})
