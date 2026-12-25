import { cleanup } from '@testing-library/react'
import { afterEach, beforeAll, vi } from 'vitest'
import { startI18n } from '../../src/renderer/src/i18n'

// Этих возможностей браузера нет в jsdom, а элементы Radix на них рассчитывают.
vi.stubGlobal(
  'ResizeObserver',
  vi.fn(function (this: object) {
    return Object.assign(this, { observe: vi.fn(), unobserve: vi.fn(), disconnect: vi.fn() })
  }),
)
Element.prototype.scrollIntoView = () => undefined
Element.prototype.hasPointerCapture = () => false

beforeAll(startI18n)
afterEach(cleanup)
