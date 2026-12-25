import { defineConfig } from '@playwright/test'

const ci = Boolean(process.env.CI)

export default defineConfig({
  timeout: 60_000,
  expect: { timeout: 20_000 },
  forbidOnly: ci,
  // Каждая проверка запускает своё приложение в отдельной папке, поэтому они не мешают друг другу.
  fullyParallel: true,
  workers: 3,
  reporter: ci ? [['list'], ['html', { open: 'never' }]] : 'list',
  projects: [
    { name: 'app', testDir: 'tests/e2e' },
    { name: 'installed', testDir: 'tests/installed', timeout: 180_000 },
  ],
})
