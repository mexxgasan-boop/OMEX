# Общие функции скриптов этой папки. Сам по себе ничего не запускает и не меняет.
# Работает в Windows PowerShell 5.1, который есть в каждой Windows 10 и 11.

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

# Иначе русский текст портится, когда вывод читает другая программа.
try { [Console]::OutputEncoding = New-Object Text.UTF8Encoding($false) } catch { }

$PluginRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$SavedRoot = Join-Path $PluginRoot 'Saved'
$ExpectedStop = $false

function Write-Step([string]$Text) { Write-Host ''; Write-Host "== $Text" -ForegroundColor Cyan }
function Write-Good([string]$Text) { Write-Host "  [готово] $Text" -ForegroundColor Green }
function Write-Bad([string]$Text) { Write-Host "  [ошибка] $Text" -ForegroundColor Red }
function Write-Warn([string]$Text) { Write-Host "  [внимание] $Text" -ForegroundColor Yellow }
function Write-Note([string]$Text) { Write-Host "  $Text" }

# Остановка с понятным объяснением: что случилось и что сделать.
function Stop-Here([string]$Text)
{
    $script:ExpectedStop = $true
    throw $Text
}

function Show-Failure($Failure)
{
    Write-Bad $Failure.Exception.Message
    if (-not $script:ExpectedStop) { Write-Note $Failure.InvocationInfo.PositionMessage }
}

# Поле из JSON, которого может и не быть.
function Get-Field($Object, [string]$Name, $Default = $null)
{
    if ($null -ne $Object -and $Object.PSObject.Properties[$Name]) { return $Object.$Name }
    return $Default
}

function Read-Json([string]$Path)
{
    return [IO.File]::ReadAllText($Path) | ConvertFrom-Json
}

function Write-Text([string]$Path, [string]$Text)
{
    $folder = Split-Path $Path -Parent
    if (-not (Test-Path -LiteralPath $folder)) { New-Item -ItemType Directory -Path $folder -Force | Out-Null }
    [IO.File]::WriteAllText($Path, $Text, (New-Object Text.UTF8Encoding($false)))
}

function Write-Json([string]$Path, $Value)
{
    Write-Text $Path ($Value | ConvertTo-Json -Depth 8)
}

# Пустая папка под результаты одного запуска. Прежние результаты остаются рядом.
function New-RunFolder([string]$Kind)
{
    $path = Join-Path (Join-Path $SavedRoot $Kind) (Get-Date -Format 'yyyy-MM-dd_HH-mm-ss')
    New-Item -ItemType Directory -Path $path -Force | Out-Null
    return $path
}

# Движки, о которых знает Windows: реестр Epic и список установок Epic Games Launcher.
function Get-InstalledEngines
{
    $engines = @{}
    $key = 'HKLM:\SOFTWARE\EpicGames\Unreal Engine'
    if (Test-Path $key)
    {
        foreach ($item in Get-ChildItem $key)
        {
            $folder = Get-Field (Get-ItemProperty $item.PSPath) 'InstalledDirectory'
            if ($folder) { $engines[$item.PSChildName] = $folder }
        }
    }
    if ($env:ProgramData)
    {
        $list = Join-Path $env:ProgramData 'Epic/UnrealEngineLauncher/LauncherInstalled.dat'
        if (Test-Path -LiteralPath $list)
        {
            foreach ($entry in @(Get-Field (Read-Json $list) 'InstallationList' @()))
            {
                if ("$(Get-Field $entry 'AppName')" -match '^UE_(\d+\.\d+)$' -and -not $engines.ContainsKey($Matches[1]))
                {
                    $engines[$Matches[1]] = $entry.InstallLocation
                }
            }
        }
    }
    return $engines
}

# В .uproject записан номер версии движка (лаунчер) или GUID (движок, собранный из исходников).
function Find-Engine([string]$Association)
{
    $engines = Get-InstalledEngines
    if ($engines.ContainsKey($Association)) { return $engines[$Association] }
    $key = 'HKCU:\SOFTWARE\Epic Games\Unreal Engine\Builds'
    if ($Association -like '{*}' -and (Test-Path $key)) { return Get-Field (Get-ItemProperty $key) $Association }
    return $null
}

function Get-EngineVersion([string]$EngineRoot)
{
    $file = Join-Path $EngineRoot 'Engine/Build/Build.version'
    if (-not (Test-Path -LiteralPath $file)) { return $null }
    $v = Read-Json $file
    return New-Object Version($v.MajorVersion, $v.MinorVersion, $v.PatchVersion)
}

# Проект, в который вложен плагин, и движок, на котором он стоит.
function Get-Context
{
    $plugins = Split-Path $PluginRoot -Parent
    if ((Split-Path $plugins -Leaf) -ne 'Plugins')
    {
        Stop-Here "Папка плагина лежит не на месте: $PluginRoot. Она должна находиться в проекте: <папка проекта>\Plugins\Whiteout."
    }
    $projectRoot = Split-Path $plugins -Parent
    $projects = @(Get-ChildItem -LiteralPath $projectRoot -Filter '*.uproject' -File)
    if ($projects.Count -ne 1) { Stop-Here "В папке $projectRoot ожидался один файл .uproject, а найдено: $($projects.Count)." }

    $association = "$(Get-Field (Read-Json $projects[0].FullName) 'EngineAssociation')"
    $engineRoot = Find-Engine $association
    if (-not $engineRoot -or -not (Test-Path -LiteralPath $engineRoot))
    {
        Stop-Here "Проект просит движок «$association», но на этом компьютере он не найден. Проверьте раздел Unreal Engine в Epic Games Launcher."
    }

    $binaries = Join-Path $engineRoot 'Engine/Binaries/Win64'
    return New-Object PSObject -Property @{
        ProjectFile   = $projects[0].FullName
        ProjectName   = $projects[0].BaseName
        ProjectRoot   = $projectRoot
        IsCodeProject = @(Get-ChildItem -LiteralPath $projectRoot -Filter 'Source' -Directory | Get-ChildItem -Filter '*.Target.cs' -File).Count -gt 0
        EngineRoot    = $engineRoot
        EngineVersion = Get-EngineVersion $engineRoot
        Editor        = Join-Path $binaries 'UnrealEditor.exe'
        EditorCmd     = Join-Path $binaries 'UnrealEditor-Cmd.exe'
        BuildBat      = Join-Path $engineRoot 'Engine/Build/BatchFiles/Build.bat'
    }
}

# Открытый редактор держит файлы плагина. Закрыть его может только человек: там может быть несохранённая работа.
function Assert-EditorClosed
{
    $running = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -like 'UnrealEditor*' })
    if ($running.Count -gt 0)
    {
        Stop-Here 'Открыт Unreal Editor. Сохраните в нём работу, закройте его и запустите скрипт снова.'
    }
}

# Модули плагина собраны именно под этот движок. После обновления движка их нужно собрать заново.
function Assert-Built($Context)
{
    foreach ($module in 'Whiteout', 'WhiteoutCore')
    {
        if (-not (Test-Path -LiteralPath (Join-Path $PluginRoot "Binaries/Win64/UnrealEditor-$module.dll")))
        {
            Stop-Here 'Плагин ещё не собран. Сначала запустите 20-Build.ps1.'
        }
    }
}

# Запускает консольную программу, показывает её вывод и пишет его в журнал. Возвращает код завершения.
function Invoke-Logged([string]$File, [string[]]$Arguments, [string]$Log)
{
    # Программы пишут в поток ошибок и обычные сообщения: это не повод останавливать скрипт.
    $ErrorActionPreference = 'Continue'
    & $File @Arguments 2>&1 | ForEach-Object { "$_" } | Tee-Object -FilePath $Log | Out-Host
    return $LASTEXITCODE
}

# Запускает редактор или игру и сразу возвращается.
function Start-Unreal($Context, [string]$Program, [string[]]$Arguments)
{
    $line = @("`"$($Context.ProjectFile)`"") + $Arguments
    $process = Start-Process -FilePath $Program -ArgumentList ($line -join ' ') -PassThru
    # Без этого обращения PowerShell 5.1 не запоминает код завершения.
    $null = $process.Handle
    return $process
}

# Ждёт завершения всех процессов. Не дождавшись, закрывает только те, что запустил этот скрипт.
function Wait-Unreal($Processes, [int]$TimeoutSeconds)
{
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    foreach ($process in @($Processes))
    {
        $left = [int][Math]::Max(1000, ($deadline - (Get-Date)).TotalMilliseconds)
        if (-not $process.WaitForExit($left))
        {
            Write-Warn "Программа не закрылась за $TimeoutSeconds с, останавливаю её (номер процесса $($process.Id))."
            $process.Kill()
            $null = $process.WaitForExit(10000)
        }
    }
}

# Строки журнала движка, которые говорят о настоящей поломке.
function Get-LogProblems([string]$Log)
{
    if (-not (Test-Path -LiteralPath $Log)) { return @("Журнал не создан: $Log") }
    return @([IO.File]::ReadAllLines($Log) | Where-Object {
            $_ -match 'Fatal error|Assertion failed|Ensure condition failed|LogWhiteout: Error|LogPython: Error|Unhandled Exception'
        } | Select-Object -Unique)
}

# Отпечаток файлов владельца: по нему видно, что скрипты и движок ничего в проекте не изменили.
function Get-ProjectFingerprint($Context)
{
    $files = @(Get-Item -LiteralPath $Context.ProjectFile)
    foreach ($name in 'Config', 'Content', 'Source', 'Plugins')
    {
        $folder = Join-Path $Context.ProjectRoot $name
        if (Test-Path -LiteralPath $folder) { $files += @(Get-ChildItem -LiteralPath $folder -Recurse -File) }
    }
    $own = $PluginRoot + [IO.Path]::DirectorySeparatorChar
    $marks = @{}
    foreach ($file in $files)
    {
        # Свою папку пропускаем. Папки Binaries и Intermediate движок пересоздаёт сам.
        if ($file.FullName.StartsWith($own) -or $file.FullName -match '[\\/](Binaries|Intermediate)[\\/]') { continue }
        $mark = "$($file.Length) $($file.LastWriteTimeUtc.Ticks)"
        if ($file.Length -lt 5MB) { $mark = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash }
        $marks[$file.FullName.Substring($Context.ProjectRoot.Length + 1)] = $mark
    }
    return $marks
}

# Что изменилось между двумя отпечатками.
function Compare-Fingerprint($Before, $After)
{
    $changes = @()
    foreach ($name in $Before.Keys)
    {
        if (-not $After.ContainsKey($name)) { $changes += "исчез $name" }
        elseif ($After[$name] -ne $Before[$name]) { $changes += "изменён $name" }
    }
    foreach ($name in $After.Keys)
    {
        if (-not $Before.ContainsKey($name)) { $changes += "появился $name" }
    }
    return @($changes | Sort-Object)
}

function Format-Size([double]$Bytes)
{
    if ($Bytes -ge 1GB) { return '{0:N1} ГБ' -f ($Bytes / 1GB) }
    return '{0:N0} МБ' -f ($Bytes / 1MB)
}

function Get-FolderSize([string]$Path)
{
    if (-not (Test-Path -LiteralPath $Path)) { return 0 }
    $sum = Get-ChildItem -LiteralPath $Path -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum
    if ($null -eq $sum -or $null -eq $sum.Sum) { return 0 }
    return $sum.Sum
}
