# Ставит недостающее, что нашёл осмотр. Только бесплатные программы и только из официального каталога winget.
# О каждой программе спрашивает отдельно. Лицензию и запрос прав администратора подтверждаете вы сами:
# ключи, которые принимают их молча, здесь намеренно не используются.
# Журнал: Saved\Install\install-log.md
#
#   powershell -ExecutionPolicy RemoteSigned -File Tools\Windows\10-Install.ps1
#   ... -Approved git,git-lfs     не спрашивать про то, на что согласие уже получено

param([string[]]$Approved = @())

. (Join-Path $PSScriptRoot 'Common.ps1')
trap { Show-Failure $_; exit 1 }

$auditFile = Join-Path $SavedRoot 'Audit/audit.json'
if (-not (Test-Path -LiteralPath $auditFile)) { Stop-Here 'Сначала запустите осмотр: 00-Audit.ps1.' }
$audit = Read-Json $auditFile
$logFile = Join-Path $SavedRoot 'Install/install-log.md'

$approvedNames = @($Approved | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })

function Confirm-Install([string]$Id, [string]$Text)
{
    Write-Host ''
    Write-Note $Text
    if ($approvedNames -contains $Id) { return $true }
    return (Read-Host '  Установить? Напишите «да» или нажмите Enter, чтобы пропустить').Trim() -eq 'да'
}

function Add-Log([string]$Name, [string]$Result)
{
    if (-not (Test-Path -LiteralPath $logFile))
    {
        Write-Text $logFile "# Журнал установки`n`n| Когда | Что | Результат |`n| --- | --- | --- |`n"
    }
    [IO.File]::AppendAllText($logFile, "| $(Get-Date -Format 'dd.MM.yyyy HH:mm') | $Name | $Result |`n")
}

function Install-FromWinget([string]$Name, [string]$PackageId, [string[]]$Extra = @())
{
    if (-not (Get-Command winget -ErrorAction SilentlyContinue))
    {
        Write-Bad "winget не найден, поэтому «$Name» придётся поставить с официального сайта вручную."
        Add-Log $Name 'не установлено: нет winget'
        return
    }
    # winget сам сверяет контрольную сумму установщика и показывает лицензию.
    $arguments = @('install', '--exact', '--id', $PackageId, '--source', 'winget', '--interactive') + $Extra
    & winget @arguments
    if ($LASTEXITCODE -eq 0) { Write-Good "$Name установлено."; Add-Log $Name "установлено, пакет $PackageId" }
    else { Write-Bad "$Name не установлено, код $LASTEXITCODE."; Add-Log $Name "не установлено, код $LASTEXITCODE" }
}

# Наборы для Unreal из документации Epic. Установщик откроется с уже отмеченными пунктами.
$studioParts = @(
    'Microsoft.VisualStudio.Workload.NativeDesktop'
    'Microsoft.VisualStudio.Workload.NativeGame'
    'Microsoft.VisualStudio.Workload.ManagedDesktop'
    'Component.Unreal.Ide'
)
# Visual Studio сама ставит самый новый компилятор, а движку может быть нужен более старый.
# Компилятор 14.44 есть в Visual Studio 2022, 14.50 — в Visual Studio 2026.
$compiler = '14.50'; $compilerPart = 'Microsoft.VisualStudio.Component.VC.14.50.18.0.x86.x64'
if ("$(Get-Field $audit 'studio')" -like '17.*') { $compiler = '14.44'; $compilerPart = 'Microsoft.VisualStudio.Component.VC.14.44.17.14.x86.x64' }
if (@(Get-Field $audit 'compilers' @()) -contains $compiler) { $studioParts += $compilerPart }
$studioArguments = (@($studioParts | ForEach-Object { "--add $_" }) + '--includeRecommended') -join ' '

$asked = 0
foreach ($id in @(Get-Field $audit 'missing' @()))
{
    $asked++
    switch ($id)
    {
        'git'
        {
            if (Confirm-Install $id 'Git — история версий проекта. Около 350 МБ, лицензия GPL, издатель The Git Development Community.')
            {
                Install-FromWinget 'Git' 'Git.Git'
            }
        }
        'git-lfs'
        {
            if (Confirm-Install $id 'Git LFS — хранит модели, звук и текстуры. Около 15 МБ, лицензия MIT, издатель GitHub.')
            {
                Install-FromWinget 'Git LFS' 'GitHub.GitLFS'
            }
        }
        'visual-studio'
        {
            if (Confirm-Install $id 'Visual Studio Community — собирает C++. Около 20–30 ГБ, издатель Microsoft. Бесплатна для одного разработчика, условия покажет установщик.')
            {
                Install-FromWinget 'Visual Studio Community' 'Microsoft.VisualStudio.Community' @('--override', "--wait $studioArguments")
            }
        }
        'visual-studio-components'
        {
            if (Confirm-Install $id 'Компоненты для Unreal в уже установленной Visual Studio. Откроется её установщик с отмеченными пунктами, останется нажать «Изменить».')
            {
                $installer = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer'
                $studio = & (Join-Path $installer 'vswhere.exe') -latest -products '*' -property installationPath -utf8
                if (-not $studio) { Stop-Here 'Установщик Visual Studio не сообщил, где она стоит. Откройте Visual Studio Installer и нажмите «Изменить» вручную.' }
                $process = Start-Process -FilePath (Join-Path $installer 'setup.exe') -ArgumentList "modify --installPath `"$studio`" $studioArguments" -PassThru -Wait
                Add-Log 'Компоненты Visual Studio' "установщик закрыт, код $($process.ExitCode)"
            }
        }
        'engine-source'
        {
            Write-Host ''
            Write-Note 'Исходники и шаблоны движка ставятся только в Epic Games Launcher: Библиотека, стрелка у версии движка, список компонентов, пункты Engine Source и Templates & Feature Packs.'
        }
        'blender'
        {
            if (Confirm-Install $id 'Blender — создание моделей. Около 1,5 ГБ, лицензия GPL. Для первого этапа не нужен, можно пропустить.')
            {
                Install-FromWinget 'Blender' 'BlenderFoundation.Blender'
            }
        }
    }
}

Write-Host ''
if ($asked -eq 0) { Write-Good 'Осмотр ничего недостающего не нашёл.' }
else { Write-Note 'Откройте новое окно PowerShell и снова запустите 00-Audit.ps1: он проверит, что всё встало.' }
