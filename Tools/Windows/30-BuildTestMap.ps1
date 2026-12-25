# Открывает редактор, который сам импортирует ассеты, собирает тестовую карту и закрывается.
# Всё создаётся внутри плагина: Content\Audio, Snow, Station, Weather, Maps.
#
#   powershell -ExecutionPolicy RemoteSigned -File Tools\Windows\30-BuildTestMap.ps1

. (Join-Path $PSScriptRoot 'Common.ps1')
trap { Show-Failure $_; exit 1 }

$context = Get-Context
Assert-EditorClosed
Assert-Built $context

$script = Join-Path $PluginRoot 'Content/Python/build_test_map.py'
$asset = Join-Path $PluginRoot 'SourceArt/Meshes/SM_Door.fbx'
if ((Get-Item -LiteralPath $asset).Length -lt 1KB)
{
    Stop-Here 'Вместо моделей и звука скачались короткие заглушки Git LFS. Выполните в папке плагина: git lfs install, затем git lfs pull.'
}

$run = New-RunFolder 'TestMap'
$result = Join-Path $run 'result.json'
$log = Join-Path $run 'editor.log'
Write-Step 'Собираю тестовую карту. Откроется редактор и сам закроется. Первый запуск долгий: движок готовит шейдеры.'

# Редактор закрывается с кодом 0, даже если скрипт упал, поэтому верим только файлу с результатом.
$env:WHITEOUT_RESULT = $result
try
{
    $process = Start-Unreal $context $context.Editor @("-ExecutePythonScript=`"$script`"", "-abslog=`"$log`"", '-unattended', '-nosplash')
    Wait-Unreal $process 3600
}
finally { $env:WHITEOUT_RESULT = $null }

if (-not (Test-Path -LiteralPath $result))
{
    Get-LogProblems $log | Select-Object -First 15 | ForEach-Object { Write-Bad $_ }
    Stop-Here "Скрипт карты не дошёл до конца. Журнал: $log"
}
$report = Read-Json $result
foreach ($problem in @($report.problems)) { Write-Bad $problem }
if (-not $report.ok) { Stop-Here "Карта собрана не полностью. Журнал: $log" }
Write-Good "Карта $($report.map) готова: объектов $($report.actors), ассетов $($report.assets)."
