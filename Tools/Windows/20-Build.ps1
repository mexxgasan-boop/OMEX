# Собирает плагин вместе с проектом. Файлы проекта не меняет.
# Результат — папка Binaries внутри плагина (у проекта с C++ ещё и его собственная).
#
#   powershell -ExecutionPolicy RemoteSigned -File Tools\Windows\20-Build.ps1

. (Join-Path $PSScriptRoot 'Common.ps1')
trap { Show-Failure $_; exit 1 }

$context = Get-Context
Assert-EditorClosed
if (-not (Test-Path -LiteralPath $context.BuildBat))
{
    Stop-Here 'В движке нет средств сборки. Включите в Epic Games Launcher компонент Engine Source и повторите.'
}

$run = New-RunFolder 'Build'
$log = Join-Path $run 'build.log'
Write-Step "Собираю $($context.ProjectName) на Unreal Engine $($context.EngineVersion). Первый раз это занимает несколько минут."

# Та же команда, которой проект собирает сам редактор. Подходит и проекту на C++, и проекту на Blueprint.
$code = Invoke-Logged $context.BuildBat @('Development', 'Win64', "-Project=$($context.ProjectFile)", '-TargetType=Editor', '-WaitMutex', '-NoHotReloadFromIDE') $log

if ($code -ne 0)
{
    $errors = @([IO.File]::ReadAllLines($log) | Where-Object { $_ -match '\berror\b|: fatal ' } | Select-Object -Unique)
    Write-Step 'Сборка не прошла'
    $errors | Select-Object -First 15 | ForEach-Object { Write-Bad $_ }
    Stop-Here "Код $code, ошибок: $($errors.Count). Полный журнал: $log"
}
Assert-Built $context
Write-Good 'Сборка прошла, модули Whiteout и WhiteoutCore на месте.'
Write-Note "Журнал: $log"
