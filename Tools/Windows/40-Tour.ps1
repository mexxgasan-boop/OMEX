# Запускает тестовую карту как игру, снимает её в разную погоду и измеряет скорость кадров.
# Снимки: Saved\Tour\<дата>
#
#   powershell -ExecutionPolicy RemoteSigned -File Tools\Windows\40-Tour.ps1

param([int]$Width = 1920, [int]$Height = 1080)

. (Join-Path $PSScriptRoot 'Common.ps1')
trap { Show-Failure $_; exit 1 }

$context = Get-Context
Assert-EditorClosed
Assert-Built $context
if (-not (Test-Path -LiteralPath (Join-Path $PluginRoot 'Content/Maps/L_Station_Test.umap')))
{
    Stop-Here 'Тестовой карты ещё нет. Сначала запустите 30-BuildTestMap.ps1.'
}

$run = New-RunFolder 'Tour'
$log = Join-Path $run 'game.log'
Write-Step 'Снимаю сцену. Откроется окно игры, трогать его не нужно. Первый запуск долгий: движок готовит шейдеры.'
$process = Start-Unreal $context $context.Editor @(
    '/Whiteout/Maps/L_Station_Test', '-game', '-windowed', "-ResX=$Width", "-ResY=$Height", '-ForceRes',
    "-WhiteoutTour=`"$run`"", "-abslog=`"$log`"", '-unattended', '-nosplash')
Wait-Unreal $process 2400

$problems = @(Get-LogProblems $log)
$problems | Select-Object -First 15 | ForEach-Object { Write-Bad $_ }
$reportFile = Join-Path $run 'tour.json'
if (-not (Test-Path -LiteralPath $reportFile)) { Stop-Here "Обход не завершился. Журнал: $log" }

$weather = 'спокойный мороз', 'лёгкий снегопад', 'умеренный ветер', 'сильный ветер', 'буря', 'экстремальная метель', 'затишье'
$report = Read-Json $reportFile
$screenshots = Join-Path $context.ProjectRoot 'Saved/Screenshots'
$lost = 0
$lines = @('# Фотообход тестовой сцены', '', "Unreal Engine $($context.EngineVersion), окно ${Width}×${Height}, память игры $([Math]::Round($report.memoryMb)) МБ", '',
    '| Снимок | Погода | Кадров в секунду | Самый долгий кадр, мс |', '| --- | --- | --- | --- |')
foreach ($shot in @($report.shots))
{
    $picture = Join-Path $run $shot.file
    if (-not (Test-Path -LiteralPath $picture))
    {
        # Некоторые версии движка кладут снимок в папку проекта, что бы им ни сказали.
        $stray = Get-ChildItem -LiteralPath $screenshots -Recurse -Filter $shot.file -File -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime | Select-Object -Last 1
        if ($stray -and $stray.LastWriteTime -ge $process.StartTime) { Copy-Item -LiteralPath $stray.FullName -Destination $picture }
        else { $lost++; Write-Bad "Нет снимка $($shot.file)" }
    }
    $fps = 0
    if ($shot.averageMs -gt 0) { $fps = [Math]::Round(1000 / $shot.averageMs) }
    Write-Note ('{0}: {1} кадров/с, самый долгий кадр {2:N0} мс' -f $shot.file, $fps, $shot.worstMs)
    $lines += "| $($shot.file) | $($weather[$shot.weather]) | $fps | $([Math]::Round($shot.worstMs)) |"
}
Write-Text (Join-Path $run 'tour.md') (($lines -join "`n") + "`n")
if ($lost -gt 0 -or $problems.Count -gt 0) { Stop-Here "Обход прошёл с ошибками. Журнал: $log" }
Write-Good "Снимков: $(@($report.shots).Count). Папка: $run"
