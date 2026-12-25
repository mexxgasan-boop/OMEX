// Получает из backend типы TypeScript и допустимые пределы настроек.
// С ключом --check ничего не меняет, а только сообщает, если файлы устарели.
import { execFileSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import openapiTS, { astToString } from 'openapi-typescript'

const root = resolve(import.meta.dirname, '..')
const target = resolve(root, 'src/renderer/src/api')
const NOTICE = '// Создано командой npm run api:types. Не редактируйте вручную.\n\n'

const schema = JSON.parse(
  execFileSync('uv', ['run', '--quiet', 'python', 'scripts/export_openapi.py'], {
    cwd: resolve(root, '../backend'),
    encoding: 'utf8',
    maxBuffer: 16 * 1024 * 1024,
  }),
)

const files = {
  'schema.d.ts': NOTICE + astToString(await openapiTS(schema)),
  'limits.ts': NOTICE + describeLimits(schema.components.schemas),
}

let stale = false
for (const [name, content] of Object.entries(files)) {
  const path = resolve(target, name)
  if (process.argv.includes('--check')) {
    if (readFileSync(path, 'utf8').replaceAll('\r\n', '\n') !== content) {
      console.error(`${name} не соответствует backend. Выполните npm run api:types`)
      stale = true
    }
  } else {
    writeFileSync(path, content)
  }
}
process.exitCode = stale ? 1 : 0

/** Пределы чисел в настройках: типы TypeScript их не содержат. */
function describeLimits(schemas) {
  const limits = {}
  for (const [section, reference] of Object.entries(schemas.Settings.properties)) {
    const { properties } = schemas[(reference.$ref ?? reference.allOf[0].$ref).split('/').at(-1)]
    for (const [name, property] of Object.entries(properties)) {
      const number = [property, ...(property.anyOf ?? [])].find((option) => option.minimum !== undefined)
      if (number) (limits[section] ??= {})[name] = { min: number.minimum, max: number.maximum }
    }
  }
  const body = Object.entries(limits)
    .map(([section, names]) => {
      const lines = Object.entries(names).map(
        ([name, { min, max }]) => `    ${name}: { min: ${min}, max: ${max} },\n`,
      )
      return `  ${section}: {\n${lines.join('')}  },\n`
    })
    .join('')
  return `export const LIMITS = {\n${body}} as const\n`
}
