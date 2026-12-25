import { expect, it } from 'vitest'
import { parseMessage } from '../../src/main/backend/messages'

it('понимает готовность и отказ', () => {
  expect(parseMessage('{"event":"ready","port":51234,"version":"0.1.0","pid":7}')).toEqual({
    event: 'ready',
    port: 51234,
    version: '0.1.0',
  })
  expect(parseMessage('{"event":"fatal","code":"bad_launch","message":"m"}')).toEqual({
    event: 'fatal',
    failure: { code: 'bad_launch', message: 'm', details: {} },
  })
})

it.each(['', 'null', '[]', '{"event":"ready","port":"80"}', '{"event":"ready","port":70000,"version":"1"}'])(
  'не принимает %s',
  (line) => expect(parseMessage(line)).toBeNull(),
)
