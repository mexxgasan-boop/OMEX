import { expect, type Page } from '@playwright/test'
import { colorOf, type Color } from './recordings'

/** Окно приложения, как его видит пользователь. Одинаково для запуска из исходников и для установленного. */
export class AppWindow {
  readonly page: Page

  constructor(page: Page) {
    this.page = page
  }

  get status() {
    return this.page.getByTestId('backend-status')
  }

  get main() {
    return this.page.getByRole('main')
  }

  /** Уведомление. Искать по всей странице нельзя: там есть и копия текста для программ чтения с экрана. */
  toast(text: string | RegExp) {
    return this.page.getByRole('region', { name: /^(Уведомления|Notifications)/ }).getByText(text)
  }

  async ready(): Promise<this> {
    await expect(this.status).toHaveText(/работает|running/)
    // Страница отвечает и в окне, которое ничего не рисует.
    await this.page.evaluate(() => new Promise(requestAnimationFrame))
    return this
  }

  async open(section: string, tab?: string): Promise<void> {
    await this.page.getByRole('complementary').getByRole('link', { name: section }).click()
    if (tab) await this.main.getByRole('link', { name: tab, exact: true }).click()
  }

  async openProject(name: string, history = 'История проектов'): Promise<void> {
    await this.open(history)
    await this.main.getByRole('link', { name, exact: true }).click()
    await expect(this.main.getByRole('heading', { level: 1 })).toHaveText(name)
  }

  /** Проносит файлы над серединой окна, как из Проводника. Возвращает действие «отпустить». */
  async drag(paths: string[]): Promise<() => Promise<void>> {
    const session = await this.page.context().newCDPSession(this.page)
    const send = (type: 'dragEnter' | 'dragOver' | 'drop') =>
      session.send('Input.dispatchDragEvent', {
        type,
        x: 500,
        y: 300,
        data: { items: [], files: paths, dragOperationsMask: 1 },
      })
    await send('dragEnter')
    await send('dragOver')
    return async () => {
      // Пока мышь не отпустили, система сообщает о ней снова и снова.
      await send('dragOver')
      await send('drop')
      await session.detach()
    }
  }

  /** Перематывает щелчком по шкале. share — доля записи от 0 до 1. */
  async seek(share: number): Promise<void> {
    const timeline = this.page.getByRole('slider', { name: /Место в записи|Position/ }).locator('xpath=../..')
    const box = await timeline.boundingBox()
    if (!box) throw new Error('Шкалы времени не видно')
    await timeline.click({ position: { x: box.width * share, y: box.height / 2 } })
  }

  /** Ждёт, пока на экране окажется кадр этого цвета. Возвращает, сколько это заняло, в секундах. */
  async showsFrame(color: Color): Promise<number> {
    const started = performance.now()
    const video = this.page.getByTestId('video')
    await expect.poll(() => colorOf(video), { intervals: [50] }).toBe(color)
    return (performance.now() - started) / 1000
  }
}
