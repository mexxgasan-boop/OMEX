// Рисует значок приложения и картинку установщика по файлам SVG из build-resources.
// Нужен только после изменения рисунков: npm run images
import { readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { app, BrowserWindow } from 'electron'

const folder = resolve(import.meta.dirname, '../build-resources')
const ICON_SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]

// Ждать готовности на верхнем уровне модуля нельзя: Electron сообщает о ней, когда модуль уже выполнен.
app
  .whenReady()
  .then(generate)
  .finally(() => app.quit())

async function generate() {
  const window = new BrowserWindow({ show: false })
  await window.loadURL('about:blank')

  const icon = readFileSync(resolve(folder, 'icon.svg'), 'utf8')
  const images = []
  for (const size of ICON_SIZES) images.push({ size, ...(await draw(window, icon, size, size)) })
  writeFileSync(resolve(folder, 'icon.ico'), encodeIcon(images))

  // Размер задан мастером установки Windows.
  const sidebar = readFileSync(resolve(folder, 'installer-sidebar.svg'), 'utf8')
  const { pixels } = await draw(window, sidebar, 164, 314)
  writeFileSync(resolve(folder, 'installerSidebar.bmp'), encodeBitmap(pixels, 164, 314))
}

async function draw(window, svg, width, height) {
  const drawing = { source: `data:image/svg+xml,${encodeURIComponent(svg)}`, width, height }
  const result = await window.webContents.executeJavaScript(`(${rasterize})(${JSON.stringify(drawing)})`)
  return { pixels: Buffer.from(result.pixels), png: Buffer.from(result.png, 'base64') }
}

/** Выполняется в окне: в основном процессе Electron рисовать SVG нечем. */
async function rasterize({ source, width, height }) {
  /* global Image, document */
  const image = new Image(width, height)
  image.src = source
  await image.decode()
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const context = canvas.getContext('2d')
  context.drawImage(image, 0, 0, width, height)
  return {
    pixels: [...context.getImageData(0, 0, width, height).data],
    png: canvas.toDataURL('image/png').split(',')[1],
  }
}

function encodeIcon(images) {
  // Крупный рисунок хранится как PNG, остальные без сжатия: так их понимают все программы Windows.
  const bodies = images.map(({ size, pixels, png }) => (size === 256 ? png : iconBitmap(pixels, size)))
  const header = Buffer.alloc(6 + 16 * images.length)
  header.writeUInt16LE(1, 2)
  header.writeUInt16LE(images.length, 4)
  let offset = header.length
  images.forEach(({ size }, index) => {
    const entry = 6 + 16 * index
    header.writeUInt8(size % 256, entry)
    header.writeUInt8(size % 256, entry + 1)
    header.writeUInt16LE(1, entry + 4)
    header.writeUInt16LE(32, entry + 6)
    header.writeUInt32LE(bodies[index].length, entry + 8)
    header.writeUInt32LE(offset, entry + 12)
    offset += bodies[index].length
  })
  return Buffer.concat([header, ...bodies])
}

function iconBitmap(pixels, size) {
  const colors = rows(pixels, size, size, 4)
  // Маска прозрачности из старых версий Windows. Прозрачность уже есть в самих цветах.
  const mask = Buffer.alloc(Math.ceil(size / 32) * 4 * size)
  return Buffer.concat([bitmapHeader(size, size * 2, 32), colors, mask])
}

function encodeBitmap(pixels, width, height) {
  const colors = rows(pixels, width, height, 3)
  const file = Buffer.alloc(14)
  file.write('BM')
  file.writeUInt32LE(14 + 40 + colors.length, 2)
  file.writeUInt32LE(14 + 40, 10)
  return Buffer.concat([file, bitmapHeader(width, height, 24), colors])
}

function bitmapHeader(width, height, bits) {
  const header = Buffer.alloc(40)
  header.writeUInt32LE(40, 0)
  header.writeInt32LE(width, 4)
  header.writeInt32LE(height, 8)
  header.writeUInt16LE(1, 12)
  header.writeUInt16LE(bits, 14)
  return header
}

/** Строки снизу вверх, цвета в порядке BGR(A), длина строки кратна четырём байтам. */
function rows(pixels, width, height, channels) {
  const stride = Math.ceil((width * channels) / 4) * 4
  const result = Buffer.alloc(stride * height)
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const from = ((height - 1 - y) * width + x) * 4
      const to = y * stride + x * channels
      result[to] = pixels[from + 2]
      result[to + 1] = pixels[from + 1]
      result[to + 2] = pixels[from]
      if (channels === 4) result[to + 3] = pixels[from + 3]
    }
  }
  return result
}
