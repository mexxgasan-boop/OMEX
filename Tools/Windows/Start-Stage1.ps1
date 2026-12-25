# Первый этап целиком: осмотр, установка недостающего, сборка, тестовая карта, снимки, сеть на двоих.
# Останавливается на первой неудаче: каждый следующий шаг опирается на предыдущий.
# Отчёт: Saved\Stage1\<дата>\report.md
#
#   powershell -ExecutionPolicy RemoteSigned -File Tools\Windows\Start-Stage1.ps1

param([switch]$SkipInstall)

. (Join-Path $PSScriptRoot 'Common.ps1')
trap { Show-Failure $_; exit 1 }

$context = Get-Context
Assert-EditorClosed
$run = New-RunFolder 'Stage1'
$before = Get-ProjectFingerprint $context

# Копия того, что задаёт сам проект. Content не копируем: он большой, и скрипты его не трогают.
$backup = Join-Path $run 'project-backup'
New-Item -ItemType Directory -Path $backup -Force | Out-Null
Copy-Item -LiteralPath $context.ProjectFile -Destination $backup
foreach ($name in 'Config', 'Source')
{
    $folder = Join-Path $context.ProjectRoot $name
    if (Test-Path -LiteralPath $folder) { Copy-Item -LiteralPath $folder -Destination $backup -Recurse }
}
Write-Good "Копия .uproject, Config и Source: $backup"

$steps = New-Object Collections.ArrayList
$stopped = $false
function Invoke-Part([string]$Name, [string]$Script, $Parameters = @{})
{
    if ($script:stopped) { $null = $steps.Add(@($Name, 'не выполнялось')); return }
    Write-Host ''
    Write-Host "######## $Name" -ForegroundColor White
    $global:LASTEXITCODE = 0
    & (Join-Path $PSScriptRoot $Script) @Parameters
    if ($LASTEXITCODE -eq 0) { $null = $steps.Add(@($Name, 'работает')) }
    else { $null = $steps.Add(@($Name, 'ОШИБКА')); $script:stopped = $true }
}

& (Join-Path $PSScriptRoot '00-Audit.ps1')
$ready = $LASTEXITCODE -eq 0
if (-not $ready -and -not $SkipInstall)
{
    & (Join-Path $PSScriptRoot '10-Install.ps1')
    # Новые программы не видны этому окну, пока его не откроют заново.
    Stop-Here 'Без недостающих программ дальше идти нельзя. Когда они встанут, откройте новое окно PowerShell и запустите Start-Stage1.ps1 ещё раз.'
}
$null = $steps.Add(@('Осмотр компьютера', $(if ($ready) { 'всё нужное есть' } else { 'не хватает программ' })))

Invoke-Part 'Сборка C++' '20-Build.ps1'
Invoke-Part 'Тестовая карта' '30-BuildTestMap.ps1'
Invoke-Part 'Запуск сцены и снимки' '40-Tour.ps1'
Invoke-Part 'Сеть: два игрока' '50-NetworkTest.ps1'

$changes = @(Compare-Fingerprint $before (Get-ProjectFingerprint $context))
$lines = @('# Отчёт о первом этапе', '', "Дата: $(Get-Date -Format 'dd.MM.yyyy HH:mm'). Unreal Engine $($context.EngineVersion).", '', '| Шаг | Итог |', '| --- | --- |')
$lines += @($steps | ForEach-Object { "| $($_[0]) | $($_[1]) |" })
$lines += @('', '## Файлы проекта владельца', '')
if ($changes.Count -eq 0) { $lines += 'Ни один файл вне папки плагина не изменился.' } else { $lines += @($changes | ForEach-Object { "- $_" }) }
$lines += @('', '## Место на диске', '', "- плагин Whiteout: $(Format-Size (Get-FolderSize $PluginRoot))", "- весь проект: $(Format-Size (Get-FolderSize $context.ProjectRoot))")
Write-Text (Join-Path $run 'report.md') (($lines -join "`n") + "`n")

Write-Step 'Итог первого этапа'
foreach ($step in $steps) { Write-Note "$($step[0]): $($step[1])" }
if ($changes.Count -eq 0) { Write-Good 'Файлы проекта вне папки плагина не изменились.' }
else { Write-Warn "Изменились файлы проекта: $($changes -join '; ')" }
Write-Note "Отчёт: $(Join-Path $run 'report.md')"
exit [int]$stopped
