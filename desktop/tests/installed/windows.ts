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
  /** HKCU — установлено для одного пользователя, HKLM — для всех. */
  Hive: 'HKCU' | 'HKLM'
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
    $key = 'Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*'
    Get-ItemProperty "HKCU:\\$key", "HKLM:\\$key" |
      Where-Object { $_.PSObject.Properties['DisplayName'] -and $_.DisplayName -eq 'MEXEDIT' } |
      Select-Object @{ Name = 'Hive'; Expression = { $_.PSDrive.Name } }, DisplayName, DisplayVersion, Publisher,
        UninstallString, QuietUninstallString, EstimatedSize`)

/** Куда ведут ярлыки на рабочем столе и в меню «Пуск». Пустая строка — ярлыка нет. */
export const shortcutTargets = (forEveryone = false) =>
  powershell<string>(`
    $shell = New-Object -ComObject Shell.Application
    foreach ($place in ${forEveryone ? "'CommonDesktopDirectory', 'CommonPrograms'" : "'Desktop', 'Programs'"}) {
      $item = $shell.NameSpace([Environment]::GetFolderPath($place)).ParseName('MEXEDIT.lnk')
      if ($item) { $item.GetLink.Path } else { '' }
    }`)

export function knownFolder(name: 'LocalApplicationData' | 'MyVideos'): string {
  const [path = ''] = powershell<string>(`[Environment]::GetFolderPath(${quoted(name)})`)
  return path
}

/** Переносит папку «Видео» в другое место, как вкладка «Расположение» в её свойствах. */
export const moveVideosFolder = (path: string) =>
  powershell(`
    $key = 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\User Shell Folders'
    Set-ItemProperty $key 'My Video' ${quoted(path)} -Type ExpandString`)

/** Действия с окнами. Своих команд для этого у PowerShell нет. */
const USER32 = `
  Add-Type -Namespace Native -Name User32 -MemberDefinition '
    [DllImport("user32.dll", EntryPoint = "SendMessageW", CharSet = CharSet.Unicode)]
    public static extern IntPtr SendText(IntPtr window, uint message, IntPtr first, string text);
    [DllImport("user32.dll", EntryPoint = "SendMessageW")]
    public static extern IntPtr Send(IntPtr window, uint message, IntPtr first, IntPtr second);
    [DllImport("user32.dll", EntryPoint = "PostMessageW")]
    public static extern bool Post(IntPtr window, uint message, IntPtr first, IntPtr second);
    [DllImport("user32.dll")]
    public static extern IntPtr GetParent(IntPtr window);'
  $WM_SETTEXT = 0x000C; $WM_KEYDOWN = 0x0100; $WM_COMMAND = 0x0111
  $TVM_GETNEXTITEM = 0x110A; $TVM_SELECTITEM = 0x110B; $TVGN_ROOT = 0; $TVGN_NEXT = 1; $TVGN_CARET = 9
  $VK_SPACE = 0x20`

/** Управляет мастером установки: читает окно, как экранный диктор, и нажимает кнопки сообщениями Windows. */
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
    this.#withControl(
      id,
      `[void][Native.User32]::Post([Native.User32]::GetParent($control), $WM_COMMAND, ${id}, $control)`,
    )
  }

  type(id: number, value: string): void {
    this.#withControl(id, `[void][Native.User32]::SendText($control, $WM_SETTEXT, 0, ${quoted(value)})`)
  }

  /** Переключает флажок у второй строки списка. */
  toggleSecond(id: number): void {
    this.#withControl(
      id,
      `
      $first = [Native.User32]::Send($control, $TVM_GETNEXTITEM, $TVGN_ROOT, 0)
      $second = [Native.User32]::Send($control, $TVM_GETNEXTITEM, $TVGN_NEXT, $first)
      [void][Native.User32]::Send($control, $TVM_SELECTITEM, $TVGN_CARET, $second)
      [void][Native.User32]::Post($control, $WM_KEYDOWN, $VK_SPACE, 0)`,
    )
  }

  #withControl(id: number, script: string): void {
    this.#inWindow(`
      ${USER32}
      $byId = New-Object Windows.Automation.PropertyCondition(
        [Windows.Automation.AutomationElement]::AutomationIdProperty, '${id}')
      $found = $window.FindAll('Descendants', $byId) |
        Where-Object { $_.Current.IsEnabled -and $_.Current.NativeWindowHandle } | Select-Object -First 1
      if (-not $found) { throw 'В окне нет доступного элемента ${id}' }
      $control = [IntPtr]$found.Current.NativeWindowHandle
      ${script}`)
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
