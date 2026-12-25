# Осмотр компьютера. Только читает: ничего не ставит и не меняет.
# Отчёт: Saved\Audit\audit.md и audit.json. Имён компьютера и пользователя в нём нет.
#
#   powershell -ExecutionPolicy RemoteSigned -File Tools\Windows\00-Audit.ps1

. (Join-Path $PSScriptRoot 'Common.ps1')
trap { Show-Failure $_; exit 1 }

$rows = New-Object Collections.ArrayList
$missing = New-Object Collections.ArrayList
$studio = $null

# Status: ok — подходит, warning — работать можно, missing — без этого дальше нельзя, info — для сведения.
function Add-Row([string]$Name, [string]$Status, [string]$Found, [string]$Advice = '')
{
    $null = $rows.Add((New-Object PSObject -Property @{ name = $Name; status = $Status; found = $Found; advice = $Advice }))
    $line = "${Name}: $Found"
    if ($Advice) { $line += " — $Advice" }
    switch ($Status)
    {
        'ok' { Write-Good $line }
        'warning' { Write-Warn $line }
        'missing' { Write-Bad $line }
        default { Write-Note $line }
    }
}

# Одна неудачная проверка не должна срывать остальные.
function Test-Part([string]$Name, [scriptblock]$Check)
{
    try { & $Check }
    catch { Add-Row $Name 'info' 'не удалось определить' $_.Exception.Message }
}

function Get-ProgramOutput([string]$Program, [string[]]$Arguments)
{
    $ErrorActionPreference = 'Continue'
    $command = Get-Command $Program -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $command) { return $null }
    $text = (& $command.Source @Arguments 2>&1 | ForEach-Object { "$_" }) -join "`n"
    if ($LASTEXITCODE -ne 0) { return $null }
    return $text.Trim()
}

$context = Get-Context

Write-Step 'Компьютер'
Test-Part 'Windows' {
    $os = Get-CimInstance Win32_OperatingSystem
    $build = [int]$os.BuildNumber
    $text = "$($os.Caption), сборка $build, $($os.OSArchitecture)"
    if ($build -ge 22000) { Add-Row 'Windows' 'ok' $text }
    elseif ($build -ge 19045) { Add-Row 'Windows' 'ok' $text 'это минимум для Unreal Engine 5.9, Epic советует Windows 11' }
    else { Add-Row 'Windows' 'missing' $text 'нужна Windows 10 22H2 или Windows 11' }
}
Test-Part 'Процессор' {
    $cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
    Add-Row 'Процессор' 'info' "$("$($cpu.Name)".Trim()), ядер $($cpu.NumberOfCores), потоков $($cpu.NumberOfLogicalProcessors)"
}
Test-Part 'Память' {
    $bytes = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory
    # 32 ГБ видны системе как 31,x.
    if ($bytes -ge 30GB) { Add-Row 'Память' 'ok' (Format-Size $bytes) }
    else { Add-Row 'Память' 'warning' (Format-Size $bytes) 'Epic советует 32 ГБ' }
}
Test-Part 'Видеокарта' {
    $nvidia = Get-ProgramOutput 'nvidia-smi' @('--query-gpu=name,memory.total,driver_version', '--format=csv,noheader,nounits')
    if ($nvidia)
    {
        $name, $memoryMb, $driver = ($nvidia -split "`n")[0] -split '\s*,\s*'
        $status = 'ok'; $advice = ''
        if ([int]$memoryMb -lt 8000) { $status = 'warning'; $advice = 'для Lumen и снега желательно 8 ГБ видеопамяти' }
        Add-Row 'Видеокарта' $status "$name, $([Math]::Round([int]$memoryMb / 1024)) ГБ, драйвер NVIDIA $driver" $advice
    }
    else
    {
        foreach ($card in Get-CimInstance Win32_VideoController)
        {
            Add-Row 'Видеокарта' 'warning' "$($card.Name), драйвер $($card.DriverVersion)" 'программа nvidia-smi не найдена: проверьте драйвер NVIDIA'
        }
    }
}

Write-Step 'Диски'
$projectDrive = [IO.Path]::GetPathRoot($context.ProjectRoot)
Test-Part 'Место для проекта' {
    $drive = New-Object IO.DriveInfo($projectDrive)
    $free = $drive.AvailableFreeSpace
    $text = "на диске $projectDrive свободно $(Format-Size $free) из $(Format-Size $drive.TotalSize)"
    if ($free -ge 100GB) { Add-Row 'Место для проекта' 'ok' $text }
    elseif ($free -ge 25GB) { Add-Row 'Место для проекта' 'warning' $text 'на первый этап хватит, на всю игру нужно около 100 ГБ' }
    else { Add-Row 'Место для проекта' 'missing' $text 'для сборки и кэша нужно хотя бы 25 ГБ' }
}
Test-Part 'Тип диска' {
    $number = (Get-Partition -DriveLetter $projectDrive.Substring(0, 1)).DiskNumber
    $disk = Get-PhysicalDisk | Where-Object { "$($_.DeviceId)" -eq "$number" } | Select-Object -First 1
    if ("$($disk.MediaType)" -eq 'SSD') { Add-Row 'Тип диска' 'ok' "$projectDrive — SSD" }
    elseif ("$($disk.MediaType)" -eq 'HDD') { Add-Row 'Тип диска' 'warning' "$projectDrive — HDD" 'редактор и игра будут грузиться заметно дольше, проект лучше держать на SSD' }
    else { Add-Row 'Тип диска' 'info' "$projectDrive — Windows не сообщила тип" }
}
Test-Part 'Размер проекта' {
    $plugin = Get-FolderSize $PluginRoot
    $whole = Get-FolderSize $context.ProjectRoot
    Add-Row 'Размер проекта' 'info' "$(Format-Size ($whole - $plugin)), плагин Whiteout $(Format-Size $plugin)"
}

Write-Step 'Unreal Engine'
Test-Part 'Проект' {
    $kind = 'только Blueprint'
    if ($context.IsCodeProject) { $kind = 'с кодом C++' }
    Add-Row 'Проект' 'ok' "$($context.ProjectName), $kind"
}
Test-Part 'Unreal Engine' {
    $engines = Get-InstalledEngines
    $others = @($engines.Keys | Where-Object { $engines[$_] -ne $context.EngineRoot } | Sort-Object)
    $text = "версия $($context.EngineVersion), $($context.EngineRoot)"
    if ($others.Count -gt 0) { $text += "; есть и другие: $($others -join ', ')" }
    if ($context.EngineVersion -ge [Version]'5.4') { Add-Row 'Unreal Engine' 'ok' $text }
    else { Add-Row 'Unreal Engine' 'warning' $text 'код рассчитан на 5.9, на старых версиях он может не собраться' }
}
Test-Part 'Состав движка' {
    # Лаунчер старых версий ставит движок без исходников и шаблонов, и C++ не собирается.
    $needed = 'Engine/Source/Runtime/Engine/Classes/GameFramework/Character.h', 'Engine/Build/BatchFiles/Build.bat', 'Engine/Binaries/DotNET/UnrealBuildTool'
    $absent = @($needed | Where-Object { -not (Test-Path -LiteralPath (Join-Path $context.EngineRoot $_)) })
    if ($absent.Count -eq 0) { Add-Row 'Состав движка' 'ok' 'исходники и средства сборки на месте' }
    else
    {
        Add-Row 'Состав движка' 'missing' "нет: $($absent -join ', ')" 'в Epic Games Launcher откройте управление компонентами движка и включите Engine Source и Templates & Feature Packs'
        $null = $missing.Add('engine-source')
    }
}

Write-Step 'Сборка C++'
# Какой компилятор ему нужен, движок записал сам.
$ranges = @()
$sdkFile = Join-Path $context.EngineRoot 'Engine/Config/Windows/Windows_SDK.json'
if (Test-Path -LiteralPath $sdkFile)
{
    $list = [regex]::Match([IO.File]::ReadAllText($sdkFile), '"PreferredVisualCppVersions"\s*:\s*\[(.*?)\]', 'Singleline').Groups[1].Value
    $ranges = @([regex]::Matches($list, '"([\d.]+)\s*-\s*([\d.]+)"') | ForEach-Object { , @([Version]$_.Groups[1].Value, [Version]$_.Groups[2].Value) })
}
$wantedCompilers = @($ranges | ForEach-Object { "$($_[0].Major).$($_[0].Minor)" } | Select-Object -Unique)
Test-Part 'Visual Studio' {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
    $all = @()
    if (Test-Path -LiteralPath $vswhere)
    {
        # Скобки вокруг ConvertFrom-Json нужны PowerShell 5.1: он отдаёт массив одним куском.
        $all = @((& $vswhere -products '*' -format json -utf8 | Out-String | ConvertFrom-Json) | ForEach-Object { $_ })
        $withGame = @(& $vswhere -products '*' -requires Microsoft.VisualStudio.Workload.NativeGame -property installationPath -utf8)
    }
    if ($all.Count -eq 0)
    {
        Add-Row 'Visual Studio' 'missing' 'не найдена' 'нужна Visual Studio Community (бесплатная для одного разработчика)'
        $null = $missing.Add('visual-studio')
        return
    }
    $script:studio = $all | Sort-Object { [Version]$_.installationVersion } | Select-Object -Last 1
    $text = "$($studio.displayName) $($studio.installationVersion)"
    if ($withGame -contains $studio.installationPath) { Add-Row 'Visual Studio' 'ok' $text }
    else
    {
        Add-Row 'Visual Studio' 'warning' $text 'не включён набор «Разработка игр на C++»'
        $null = $missing.Add('visual-studio-components')
    }
}
Test-Part 'Компилятор' {
    if (-not $studio) { return }
    $toolsets = @(Get-ChildItem -LiteralPath (Join-Path $studio.installationPath 'VC/Tools/MSVC') -Directory -ErrorAction SilentlyContinue |
            ForEach-Object { [Version]$_.Name } | Sort-Object)
    $fitting = @($toolsets | Where-Object { $v = $_; @($ranges | Where-Object { $v -ge $_[0] -and $v -le $_[1] }).Count -gt 0 })
    if ($toolsets.Count -eq 0)
    {
        Add-Row 'Компилятор' 'missing' 'MSVC не установлен'
        $null = $missing.Add('visual-studio-components')
    }
    elseif ($ranges.Count -eq 0) { Add-Row 'Компилятор' 'info' "MSVC $($toolsets -join ', ')" 'движок не сообщил, какая версия ему нужна' }
    elseif ($fitting.Count -gt 0) { Add-Row 'Компилятор' 'ok' "MSVC $($fitting[-1])" }
    else
    {
        Add-Row 'Компилятор' 'warning' "MSVC $($toolsets -join ', ')" "движок просит $($wantedCompilers -join ' или '), с другой версией сборка может не пройти"
        $null = $missing.Add('visual-studio-components')
    }
}
Test-Part 'Windows SDK' {
    $key = 'HKLM:\SOFTWARE\Microsoft\Windows Kits\Installed Roots'
    $kits = $null
    if (Test-Path $key) { $kits = Get-Field (Get-ItemProperty $key) 'KitsRoot10' }
    if (-not $kits) { $kits = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits/10' }
    $versions = @(Get-ChildItem -LiteralPath (Join-Path $kits 'Include') -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match '^10\.' } | ForEach-Object { [Version]$_.Name } | Sort-Object)
    if ($versions.Count -gt 0 -and $versions[-1] -ge [Version]'10.0.22621.0') { Add-Row 'Windows SDK' 'ok' ($versions -join ', ') }
    else
    {
        Add-Row 'Windows SDK' 'missing' "$(if ($versions.Count) { $versions -join ', ' } else { 'не найден' })" 'нужен 10.0.22621 или новее, ставится вместе с Visual Studio'
        $null = $missing.Add('visual-studio-components')
    }
}

Write-Step 'Остальные программы'
Test-Part 'Git' {
    $git = Get-ProgramOutput 'git' @('--version')
    if ($git) { Add-Row 'Git' 'ok' ($git -replace '^git version ', '') }
    else { Add-Row 'Git' 'missing' 'не найден'; $null = $missing.Add('git') }
    $lfs = $null
    if ($git) { $lfs = Get-ProgramOutput 'git' @('lfs', 'version') }
    if ($lfs) { Add-Row 'Git LFS' 'ok' ($lfs -replace '^git-lfs/(\S+).*$', '$1') }
    else { Add-Row 'Git LFS' 'missing' 'не найден' 'без него не скачаются модели, звук и текстуры'; $null = $missing.Add('git-lfs') }
}
Test-Part 'Epic Games Launcher' {
    $exe = Join-Path ${env:ProgramFiles(x86)} 'Epic Games/Launcher/Portal/Binaries/Win64/EpicGamesLauncher.exe'
    if (Test-Path -LiteralPath $exe) { Add-Row 'Epic Games Launcher' 'ok' "$((Get-Item -LiteralPath $exe).VersionInfo.ProductVersion)" }
    else { Add-Row 'Epic Games Launcher' 'info' 'не найден в обычном месте' }
}
Test-Part 'Blender' {
    $blender = Get-ChildItem -Path (Join-Path $env:ProgramFiles 'Blender Foundation/*/blender.exe') -ErrorAction SilentlyContinue | Sort-Object FullName | Select-Object -Last 1
    if ($blender) { Add-Row 'Blender' 'ok' "$($blender.VersionInfo.ProductVersion)" }
    else { Add-Row 'Blender' 'info' 'не найден' 'для первого этапа не нужен: модели тестовой сцены уже готовы'; $null = $missing.Add('blender') }
}
Test-Part 'Python' {
    $python = Get-ProgramOutput 'python' @('--version')
    if (-not $python) { $python = 'отдельно не установлен' }
    Add-Row 'Python' 'info' $python 'отдельный не требуется: в Unreal Editor есть свой'
}
Test-Part 'winget' {
    $winget = Get-ProgramOutput 'winget' @('--version')
    if ($winget) { Add-Row 'winget' 'ok' $winget }
    else { Add-Row 'winget' 'info' 'не найден' 'недостающее придётся ставить с официальных сайтов вручную' }
}
Test-Part 'Интернет' {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    try
    {
        $null = Invoke-WebRequest -Uri 'https://github.com' -Method Head -UseBasicParsing -TimeoutSec 15
        Add-Row 'Интернет' 'ok' 'GitHub отвечает'
    }
    catch { Add-Row 'Интернет' 'warning' 'GitHub не ответил' $_.Exception.Message }
}

# Когда Visual Studio нет совсем, компоненты ставятся вместе с ней.
if ($missing -contains 'visual-studio') { while ($missing -contains 'visual-studio-components') { $missing.Remove('visual-studio-components') } }

$blockers = @($rows | Where-Object { $_.status -eq 'missing' } | ForEach-Object { $_.name })
$folder = Join-Path $SavedRoot 'Audit'
Write-Json (Join-Path $folder 'audit.json') (New-Object PSObject -Property @{
        date      = Get-Date -Format 'yyyy-MM-dd HH:mm'
        canBuild  = ($blockers.Count -eq 0)
        missing   = @($missing | Select-Object -Unique)
        compilers = @($wantedCompilers)
        studio    = "$(if ($studio) { $studio.installationVersion })"
        rows      = @($rows)
    })
$words = @{ ok = 'подходит'; warning = 'внимание'; missing = 'не хватает'; info = 'для сведения' }
$table = @('# Осмотр компьютера', '', "Дата: $(Get-Date -Format 'dd.MM.yyyy HH:mm')", '', '| Что | Состояние | Найдено | Что сделать |', '| --- | --- | --- | --- |')
$table += @($rows | ForEach-Object { "| $($_.name) | $($words[$_.status]) | $($_.found) | $($_.advice) |" })
Write-Text (Join-Path $folder 'audit.md') (($table -join "`n") + "`n")

Write-Step 'Итог'
if ($blockers.Count -eq 0) { Write-Good 'Всё нужное для сборки есть. Дальше: 20-Build.ps1.' }
else { Write-Bad "Не хватает: $($blockers -join ', '). Поможет 10-Install.ps1." }
Write-Note "Отчёт: $(Join-Path $folder 'audit.md')"
exit [int]($blockers.Count -gt 0)
