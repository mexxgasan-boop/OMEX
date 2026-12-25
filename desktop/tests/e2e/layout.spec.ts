import { expect, test } from './app'

const SECTIONS = 9
const TABS = 7

test('на наименьшем окне ничего не вылезает и не накладывается, на обоих языках', async ({ launch }) => {
  const app = await (await launch()).ready()
  const { page } = app
  await app.electron.evaluate(({ BrowserWindow }) => {
    const window = BrowserWindow.getAllWindows()[0]
    window?.setSize(...(window.getMinimumSize() as [number, number]))
  })
  await expect.poll(() => page.evaluate(() => innerWidth)).toBeLessThan(1100)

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
  const tabs = page.getByRole('main').getByRole('navigation').getByRole('link')
  const problems: string[] = []
  for (const language of ['Русский', 'English']) {
    await menu.last().click()
    await expect(tabs).toHaveCount(TABS)
    await tabs.nth(5).click()
    await page.getByRole('radio', { name: language }).click()
    await expect(page.locator('html')).toHaveAttribute('lang', language === 'English' ? 'en' : 'ru')

    for (let index = 0; index < TABS; index++) {
      await tabs.nth(index).click()
      await page.waitForLoadState('networkidle')
      problems.push(...(await overflowing()))
    }
    await expect(menu).toHaveCount(SECTIONS)
    for (let index = 0; index < SECTIONS - 1; index++) {
      await menu.nth(index).click()
      if (index === 0) await expect(page.getByRole('main').getByRole('listitem')).not.toHaveCount(0)
      problems.push(...(await overflowing()))
    }
  }
  expect(problems).toEqual([])
})
