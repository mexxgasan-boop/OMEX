import { mkdir, rm } from 'node:fs/promises'
import { join } from 'node:path'
import { CODECS, damage, makeRecording, makeText } from '../support/recordings'
import { expect, test } from './app'

const SECTIONS = 9
const TABS = 7
/** Почти предел Linux: имя файла там не длиннее 255 байт, а русская буква занимает два. */
const LONG_NAME =
  'Стрим 26 декабря, финал турнира, разбор всех спорных моментов и ответы на вопросы зрителей до самого утра'

test('на наименьшем окне ничего не вылезает и не накладывается, на обоих языках', async ({
  launch,
  workspace,
}) => {
  const folder = join(workspace.root, 'Записи')
  await mkdir(folder)
  const [damaged, lost, refused] = [`${LONG_NAME}.mkv`, 'пропала.avi', `${LONG_NAME}.txt`].map((name) =>
    join(folder, name),
  ) as [string, string, string]
  await makeRecording(damaged)
  await damage(damaged)
  await makeRecording(lost, CODECS.silent)
  await makeText(refused)

  const app = await (await launch()).ready()
  const { page, main } = app
  await app.electron.evaluate(({ BrowserWindow }) => {
    const window = BrowserWindow.getAllWindows()[0]
    window?.setSize(...(window.getMinimumSize() as [number, number]))
  })
  await expect.poll(() => page.evaluate(() => innerWidth)).toBeLessThan(1100)
  await (
    await app.drag([damaged, lost, refused])
  )()
  await expect(main.getByText('Найдено 1 повреждённое место')).toBeVisible()
  await expect(main.getByText('Повреждений нет')).toBeVisible()
  await rm(lost)
  await page.evaluate(() => window.dispatchEvent(new Event('focus')))
  await expect(main.getByRole('button', { name: 'Указать новое место' })).toBeVisible()

  /** Элементы, содержимое которых не помещается: оно накрыло бы соседей или вызвало горизонтальную прокрутку. */
  const overflowing = () =>
    page.evaluate(() =>
      [...document.querySelectorAll<HTMLElement>('main *, aside *')]
        .filter(
          (element) =>
            element.clientWidth > 0 &&
            element.scrollWidth > element.clientWidth + 1 &&
            getComputedStyle(element).textOverflow !== 'ellipsis',
        )
        .map((element) => `${location.hash} <${element.tagName}> ${element.innerText.slice(0, 60)}`),
    )

  const menu = page.getByRole('complementary').getByRole('link')
  const tabs = main.getByRole('navigation').getByRole('link')
  const problems: string[] = []
  for (const language of ['Русский', 'English']) {
    await menu.last().click()
    await expect(tabs).toHaveCount(TABS)
    await tabs.nth(5).click()
    await page.getByRole('radio', { name: language }).click()
    await expect(page.locator('html')).toHaveAttribute('lang', language === 'English' ? 'en' : 'ru')

    for (let index = 0; index < TABS; index++) {
      await tabs.nth(index).click()
      await expect(tabs.nth(index)).toHaveAttribute('aria-current', 'page')
      await page.waitForLoadState('networkidle')
      problems.push(...(await overflowing()))
    }
    await expect(menu).toHaveCount(SECTIONS)
    for (let index = 0; index < SECTIONS - 1; index++) {
      await menu.nth(index).click()
      await expect(menu.nth(index)).toHaveAttribute('aria-current', 'page')
      if (index === 0) await expect(main.getByRole('listitem')).not.toHaveCount(0)
      problems.push(...(await overflowing()))
    }
    // Последней открыта история: из неё — в сами проекты.
    for (const name of [LONG_NAME, 'пропала']) {
      await main.getByRole('link', { name, exact: true }).click()
      await expect(main.getByRole('heading', { level: 1 })).toHaveText(name)
      problems.push(...(await overflowing()))
      await main.getByRole('link', { name: /^(История проектов|Project history)$/ }).click()
    }
  }
  expect(problems).toEqual([])
})
