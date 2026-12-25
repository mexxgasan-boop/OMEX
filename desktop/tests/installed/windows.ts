import { execFileSync, spawn } from 'node:child_process'
import { once } from 'node:events'

/** Выполняет PowerShell и возвращает всё, что он вывел, в виде объектов. */
export function powershell<T = unknown>(script: string): T[] {
  const wrapped = `
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    [Console]::OutputEncoding = [Text.Encoding]::UTF8
    $result = @(& { ${script} })
    ConvertTo-Json -Compress -Depth 4 -InputObject $result`
  const encoded = Buffer.from(wrapped, 'utf16le').toString('base64')
  const output = execFileSync(
    'powershell.exe',
    ['-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
    {
      encoding: 'utf8',
      maxBuffer: 16 * 1024 * 1024,
      timeout: 60_000,
    },
  )
  return JSON.parse(output) as T[]
}

/** Строка PowerShell в одинарных кавычках. */
export const quoted = (value: string) => `'${value.replaceAll("'", "''")}'`

/** Запускает программу NSIS. Он сам разбирает командную строку, и лишние кавычки вокруг /D= ему мешают. */
export async function run(file: string, args: string): Promise<number | null> {
  const child = spawn(file, [args], {
    argv0: `"${file}"`,
    windowsVerbatimArguments: true,
    stdio: 'ignore',
  })
  const [code] = (await once(child, 'exit')) as [number | null]
  return code
}

export interface WindowsProcess {
  ProcessId: number
  Name: string
  ExecutablePath: string
}

export const processesIn = (folder: string) =>
  powershell<WindowsProcess>(`
    Get-CimInstance Win32_Process |
      Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith(${quoted(folder + '\\')}) } |
      Select-Object ProcessId, Name, ExecutablePath`)

/** Полные пути библиотек, загруженных в процесс. */
export const modulesOf = (processId: number) =>
  powershell<string>(`(Get-Process -Id ${processId}).Modules | ForEach-Object { $_.FileName }`)

export interface UninstallEntry {
  DisplayName: string
  DisplayVersion: string
  Publisher: string
  UninstallString: string
  QuietUninstallString: string
  EstimatedSize: number
}

/** Запись в списке установленных программ Windows. */
export const uninstallEntries = () =>
  powershell<UninstallEntry>(`
    Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*' |
      Where-Object { $_.PSObject.Properties['DisplayName'] -and $_.DisplayName -eq 'MEXEDIT' } |
      Select-Object DisplayName, DisplayVersion, Publisher, UninstallString, QuietUninstallString, EstimatedSize`)

/** Куда ведут ярлыки на рабочем столе и в меню «Пуск». Пустая строка — ярлыка нет. */
export const shortcutTargets = () =>
  powershell<string>(`
    $shell = New-Object -ComObject Shell.Application
    foreach ($place in 'Desktop', 'Programs') {
      $item = $shell.NameSpace([Environment]::GetFolderPath($place)).ParseName('MEXEDIT.lnk')
      if ($item) { $item.GetLink.Path } else { '' }
    }`)

export function knownFolder(name: 'LocalApplicationData' | 'MyVideos'): string {
  const [path = ''] = powershell<string>(`[Environment]::GetFolderPath(${quoted(name)})`)
  return path
}

/** Управляет мастером установки так же, как экранный диктор: через специальные возможности Windows. */
export class Wizard {
  readonly #title: string

  constructor(title: string) {
    this.#title = title
  }

  /** Весь текст, который сейчас видно в окне. Пусто, если окна нет. */
  text(): string {
    return this.#inWindow<string>(
      `
      $all = $window.FindAll('Descendants', [Windows.Automation.Condition]::TrueCondition)
      $all | Where-Object { -not $_.Current.IsOffscreen } | ForEach-Object { $_.Current.Name }`,
    ).join('\n')
  }

  /** Нажимает кнопку с этим номером: 1 — «Далее», «Установить», «Готово» и ОК, 2 — «Отмена». */
  press(id: number): void {
    this.#inWindow(`
      ${this.#find(id)}
      $element = $found | Where-Object { $_.Current.IsEnabled } | Select-Object -First 1
      $element.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()`)
  }

  type(id: number, value: string): void {
    this.#inWindow(`
      ${this.#find(id)}
      $found[0].GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).SetValue(${quoted(value)})`)
  }

  sendKeys(id: number, keys: string): void {
    this.#inWindow(`
      Add-Type -AssemblyName System.Windows.Forms
      ${this.#find(id)}
      $found[0].SetFocus()
      [Windows.Forms.SendKeys]::SendWait(${quoted(keys)})`)
  }

  #find(id: number): string {
    return `
      $byId = New-Object Windows.Automation.PropertyCondition(
        [Windows.Automation.AutomationElement]::AutomationIdProperty, '${id}')
      $found = @($window.FindAll('Descendants', $byId))`
  }

  #inWindow<T>(script: string): T[] {
    // NSIS дописывает к заголовку пробел, поэтому точный поиск по имени окно не находит.
    return powershell<T>(`
      Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
      $desktop = [Windows.Automation.AutomationElement]::RootElement
      $window = $desktop.FindAll('Children', [Windows.Automation.Condition]::TrueCondition) |
        Where-Object { "$($_.Current.Name)".Trim() -eq ${quoted(this.#title)} } | Select-Object -First 1
      if ($window) { ${script} }`)
  }
}
