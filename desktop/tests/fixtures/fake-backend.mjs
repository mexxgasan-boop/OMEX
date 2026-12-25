// Ведёт себя как backend в части протокола запуска. Сценарий — первый аргумент.
import { appendFileSync, existsSync } from 'node:fs'
import { createInterface } from 'node:readline'

const [scenario, trace] = process.argv.slice(2)
const say = (message) => process.stdout.write(`${JSON.stringify(message)}\n`)
const ready = () =>
  say({ event: 'ready', port: 40000 + (process.pid % 10000), version: '1.2.3', pid: process.pid })
const note = (text) => trace && appendFileSync(trace, `${text}\n`)

const lines = createInterface({ input: process.stdin })
let config = null
lines.on('line', (line) => {
  if (!config) {
    config = JSON.parse(line)
    note(`config ${line}`)
    start()
  } else {
    note(`command ${line}`)
    if (JSON.parse(line).cmd === 'shutdown' && scenario !== 'stubborn') process.exit(0)
  }
})
lines.on('close', () => {
  if (scenario === 'stubborn') setInterval(() => {}, 1000)
  else process.exit(0)
})

function start() {
  switch (scenario) {
    case 'fatal':
      say({
        event: 'fatal',
        code: 'database_corrupted',
        message: 'повреждена',
        details: { path: 'C:\\x.db' },
      })
      process.exit(3)
      break
    case 'dies':
      process.stderr.write('ImportError: DLL load failed\n')
      process.exitCode = 1
      process.stdin.destroy()
      break
    case 'garbage':
      process.stdout.write('Привет\n')
      break
    case 'silent':
      break
    case 'crashes-once': {
      const first = !existsSync(`${trace}.crashed`)
      ready()
      if (first) {
        appendFileSync(`${trace}.crashed`, '')
        setTimeout(() => process.exit(9), 50)
      }
      break
    }
    case 'crashes-always':
      ready()
      setTimeout(() => process.exit(9), 20)
      break
    default:
      ready()
  }
}
