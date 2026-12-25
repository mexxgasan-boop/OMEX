import type { Logger } from '../../src/main/logger'

const nothing = () => undefined

export const silentLogger: Logger = {
  debug: nothing,
  info: nothing,
  warn: nothing,
  error: nothing,
  scope: () => silentLogger,
}
