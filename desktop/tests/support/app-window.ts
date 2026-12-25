import { expect, type Page } from '@playwright/test'

/** Окно приложения, как его видит пользователь. Одинаково для запуска из исходников и для установленного. */
export class AppWindow {
  readonly page: Page

  constructor(page: Page) {
    this.page = page
  }

  get status() {
    return this.page.getByTestId('backend-status')
  }

  async ready(): Promise<this> {
    await expect(this.status).toHaveText(/работает|running/)
    return this
  }

  async open(section: string, tab?: string): Promise<void> {
    await this.page.getByRole('complementary').getByRole('link', { name: section }).click()
    if (tab) await this.page.getByRole('main').getByRole('link', { name: tab, exact: true }).click()
  }
}
