// ВРЕМЕННО: поиск редкого сбоя, при котором одна из шести записей не дошла до «Повреждений нет».
import { mkdir } from 'node:fs/promises'
import { join } from 'node:path'
import { setTimeout as sleep } from 'node:timers/promises'
import type { MexeditBridge } from '../../src/shared/bridge'
import { CODECS, makeRecording } from '../support/recordings'
import { expect, test } from './app'

test.skip(!process.env.STRESS, 'только для поиска сбоя')

test('add six recordings', async ({ launch, workspace }) => {
  test.setTimeout(180_000)
  const folder = join(workspace.root, 'Записи 100% #1')
  await mkdir(folder)
  const files = {
    'Стрим 25 декабря.mp4': CODECS.h264,
    'стрим & чат, 100% #2.mkv': CODECS.hevc,
    "D'Artagnan.mov": CODECS.h264Pcm,
    'старая запись.avi': CODECS.mpeg4,
    'частями из OBS.mp4': CODECS.inParts,
    'без звука.mkv': CODECS.silent,
  }
  const paths = Object.keys(files).map((name) => join(folder, name))
  await Promise.all(Object.values(files).map((codecs, index) => makeRecording(paths[index] ?? '', codecs)))

  const app = await (await launch()).ready()
  await app.answerDialog(...paths)
  await app.main.getByRole('button', { name: /^Загрузить запись/ }).click()
  const items = app.main.getByRole('region', { name: 'Очередь' }).getByRole('listitem')
  try {
    await expect(items).toContainText(paths.map(() => 'Повреждений нет'))
  } catch (error) {
    for (let second = 20; second <= 110; second += 15) {
      const seen = (await items.allInnerTexts()).map((text) => text.replaceAll('\n', ' | '))
      const answer = await app.page.evaluate(async () => {
        const state = await (window as unknown as { mexedit: MexeditBridge }).mexedit.backend.getState()
        if (state.phase !== 'ready') return JSON.stringify(state)
        const projects = (await (await fetch(`http://127.0.0.1:${state.port}/api/projects`)).json()) as {
          name: string
          check: unknown
          recording: { damage: unknown }
        }[]
        return projects
          .map(({ name, check, recording }) => JSON.stringify([name, check, recording.damage]))
          .join('\n  ')
      })
      console.log(`!!! ${second} с\n окно:\n  ${seen.join('\n  ')}\n backend:\n  ${answer}`)
      await sleep(15_000)
    }
    throw error
  }
})
