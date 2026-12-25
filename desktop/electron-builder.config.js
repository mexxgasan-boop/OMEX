import { readdirSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'

const build = resolve(import.meta.dirname, '../build')

/** @type {import('electron-builder').Configuration} */
export default {
  // Тот же идентификатор задан в src/main/index.ts: по нему Windows связывает окно с ярлыком.
  appId: 'app.mexedit.desktop',
  productName: 'MEXEDIT',
  copyright: '© 2026 MEXEDIT',
  directories: { output: '../build/installer', buildResources: 'build-resources' },
  files: ['out', '!out/renderer/licenses.md'],
  extraResources: [
    { from: '../build/runtime', to: '.' },
    { from: 'out/renderer/licenses.md', to: 'licenses/npm.md' },
  ],
  electronLanguages: ['en-US', 'ru'],
  npmRebuild: false,
  publish: null,
  electronFuses: {
    runAsNode: false,
    enableNodeOptionsEnvironmentVariable: false,
    enableNodeCliInspectArguments: false,
    enableEmbeddedAsarIntegrityValidation: true,
    onlyLoadAppFromAsar: true,
    grantFileProtocolExtraPrivileges: false,
  },
  // В Windows этот NSIS запускается через makensis.cmd, а cross-spawn 7.1 портит кавычки в аргументах
  // для .cmd. Поэтому в package.json для builder-util закреплена версия 7.0.6 (раздел overrides).
  toolsets: { nsis: '1.2.1' },
  win: { target: { target: 'nsis', arch: 'x64' }, icon: 'build-resources/icon.ico' },
  nsis: {
    artifactName: 'MEXEDIT-Setup-${version}.${ext}',
    uninstallDisplayName: '${productName}',
    oneClick: false,
    perMachine: false,
    allowToChangeInstallationDirectory: true,
    removeDefaultUninstallWelcomePage: true,
    installerLanguages: ['ru_RU', 'en_US'],
    include: 'build-resources/installer.nsh',
    // Обе возможности нужны только автообновлению, его пока нет.
    differentialPackage: false,
    packElevateHelper: false,
  },
  afterPack: ({ appOutDir }) => writeInstalledFiles(appOutDir),
}

/** Перечисляет всё, что кладёт установщик: только это можно удалять (см. installer.nsh). */
function writeInstalledFiles(folder) {
  const names = [...readdirSync(folder), '${UNINSTALL_FILENAME}']
  const lines = names.map((name) => `  !insertmacro \${ACTION} "${name}"`)
  const macro = ['!macro forEachInstalledFile ACTION', ...lines, '!macroend', '']
  writeFileSync(resolve(build, 'installed-files.nsh'), macro.join('\n'))
}
