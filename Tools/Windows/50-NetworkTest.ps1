# Сетевой прототип: запускает на этом компьютере несколько копий игры, соединяет их и сверяет, что каждая видела.
# Копии сами управляют персонажами: одновременно нажимают на дверь, хватают одну канистру, заправляют и заводят
# генератор. Последний игрок посреди игры выходит и возвращается.
#
#   powershell -ExecutionPolicy RemoteSigned -File Tools\Windows\50-NetworkTest.ps1
#   ... -Players 6 -Headless               шесть копий без окон
#   ... -LagMs 60 -LossPercent 3           плохая сеть
#   ... -Analyze <папка>                   ещё раз сверить уже готовые записи

param(
    [ValidateRange(2, 6)][int]$Players = 2,
    [ValidateRange(0, 500)][int]$LagMs = 0,
    [ValidateRange(0, 50)][int]$LossPercent = 0,
    [switch]$Headless,
    [switch]$NoRejoin,
    [string]$Analyze = ''
)

. (Join-Path $PSScriptRoot 'Common.ps1')
trap { Show-Failure $_; exit 1 }

$checks = New-Object Collections.ArrayList

function Add-Check([string]$Name, [bool]$Passed, [string]$Details)
{
    $null = $checks.Add((New-Object PSObject -Property @{ name = $Name; passed = $Passed; details = $Details }))
    if ($Passed) { Write-Good "${Name}: $Details" } else { Write-Bad "${Name}: $Details" }
}

function Get-Spread($Values)
{
    $m = @($Values) | Measure-Object -Minimum -Maximum
    return $m.Maximum - $m.Minimum
}

# Все ответы сервера на один шаг сценария, по одному от каждого участника.
function Get-Answers($Reports, [string]$Step)
{
    return @($Reports | ForEach-Object { $_.answers } | Where-Object { $_.step -eq $Step } | ForEach-Object { $_.result })
}

function Test-Reports($Reports, [int]$Expected, [int]$Lag)
{
    $reports = @($Reports)
    $stuck = @($reports | Where-Object { $_.problem } | ForEach-Object { $_.problem } | Select-Object -Unique)
    Add-Check 'Все копии дошли до конца' ($reports.Count -eq $Expected -and $stuck.Count -eq 0) "записей $($reports.Count) из $Expected $($stuck -join '; ')".Trim()
    if ($reports.Count -lt 2) { return }

    $numbers = @($reports | ForEach-Object { [int]$_.participant } | Sort-Object)
    Add-Check 'У каждого своё место в группе' (($numbers -join ' ') -eq ((1..$Expected) -join ' ')) "номера участников: $($numbers -join ', ')"

    $door = Get-Answers $reports 'door'
    $opened = @($door | Where-Object { $_ -eq 'Done' }).Count
    $moves = @($reports | ForEach-Object { [int](Get-Field $_ 'doorMoves' -1) } | Select-Object -Unique)
    Add-Check 'Дверь нажали все сразу, открылась один раз' ($opened -eq 1 -and $moves.Count -eq 1 -and $moves[0] -eq 1) "ответы: $($door -join ', '); движений двери: $($moves -join ', ')"

    $can = Get-Answers $reports 'can'
    Add-Check 'Канистра досталась одному' (@($can | Where-Object { $_ -eq 'Done' }).Count -eq 1) "ответы: $($can -join ', ')"

    $refuel = Get-Answers $reports 'refuel'
    $left = @($reports | ForEach-Object { @($_.items).Count } | Select-Object -Unique)
    Add-Check 'Топливо не удвоилось' (($refuel -join ' ') -eq 'Done' -and $left.Count -eq 1 -and $left[0] -eq 0) "ответы: $($refuel -join ', '); канистр после заправки: $($left -join ', ')"

    $start = Get-Answers $reports 'start'
    $workers = @($start | Where-Object { $_ -eq 'HoldStarted' }).Count
    $running = @($reports | Where-Object { $_.generatorRunning }).Count
    $fuel = @($reports | ForEach-Object { $_.generatorFuel })
    # Заводить генератор могут трое: остальным у него нет места.
    Add-Check 'Генератор завели вместе, он работает у всех' ($workers -eq [Math]::Min($Expected, 3) -and $running -eq $reports.Count) "работали $workers, запущен у $running из $($reports.Count)"
    Add-Check 'Топлива в баке у всех одинаково' ((Get-Spread $fuel) -le 0.01 -and $fuel[0] -gt 0.2 -and $fuel[0] -lt 0.26) ('{0:P1}, расхождение {1:P2}' -f $fuel[0], (Get-Spread $fuel))

    $clock = Get-Spread @($reports | ForEach-Object { $_.clock })
    # Клиент узнаёт время сервера из сети, поэтому задержка сети входит в расхождение.
    Add-Check 'Часы миссии совпадают' ($clock -le 0.15 + 1.5 * $Lag / 1000) ('расхождение {0:N3} с' -f $clock)

    $weather = 0.0
    for ($moment = 0; $moment -lt @($reports[0].weather).Count; $moment++)
    {
        foreach ($field in 'windMs', 'visibilityM', 'airC')
        {
            $weather = [Math]::Max($weather, (Get-Spread @($reports | ForEach-Object { @($_.weather)[$moment].$field })))
        }
    }
    Add-Check 'Погода одна на всех' ($weather -le 0.001) ('наибольшее расхождение {0:N4}' -f $weather)

    $people = @($reports | ForEach-Object { @($_.people).Count } | Select-Object -Unique)
    $worst = 0.0
    foreach ($number in $numbers)
    {
        $seen = @($reports | ForEach-Object { $_.people } | Where-Object { $_.participant -eq $number })
        foreach ($axis in 'x', 'y', 'z') { $worst = [Math]::Max($worst, (Get-Spread @($seen | ForEach-Object { $_.$axis }))) }
    }
    Add-Check 'Все видят друг друга на своих местах' ($people.Count -eq 1 -and $people[0] -eq $Expected -and $worst -le 25) ('персонажей у каждого: {0}, расхождение до {1:N0} см' -f ($people -join ', '), $worst)

    $delays = @($reports | Where-Object { $_.role -eq 'client' } | ForEach-Object { $_.answers } | Where-Object { $_.delayMs -gt 0 } | ForEach-Object { $_.delayMs })
    if ($delays.Count -gt 0)
    {
        $average = ($delays | Measure-Object -Average).Average
        Add-Check 'Сервер отвечает быстро' ($average -le 150 + 2.5 * $Lag) ('в среднем {0:N0} мс' -f $average)
    }
    $server = $reports | Where-Object { $_.role -eq 'host' } | Select-Object -First 1
    if ($server -and (Get-Field $server 'missionSeconds' 0) -gt 0)
    {
        Write-Note ('Сервер отправлял каждому игроку в среднем {0:N1} КБ/с.' -f ($server.sentBytes / $server.missionSeconds / 1024 / ($Expected - 1)))
    }

    foreach ($report in @($reports | Where-Object { Get-Field $_ 'before' }))
    {
        $me = @($report.people | Where-Object { $_.participant -eq $report.participant })[0]
        $moved = [Math]::Sqrt([Math]::Pow($me.x - $report.before.x, 2) + [Math]::Pow($me.y - $report.before.y, 2))
        $same = $report.before.participant -eq $report.participant
        Add-Check 'Вышедший вернулся на своё место' ($same -and $moved -le 60 -and [Math]::Abs($me.coreC - $report.before.coreC) -le 0.5) (
            'участник {0} снова {1}, сдвиг {2:N0} см, температура тела {3:N1} и {4:N1}' -f $report.before.participant, $report.participant, $moved, $report.before.coreC, $me.coreC)
    }
}

if ($Analyze)
{
    $run = $Analyze
    $settings = Read-Json (Join-Path $run 'settings.json')
    $Players = $settings.players; $LagMs = $settings.lagMs; $LossPercent = $settings.lossPercent; $NoRejoin = [bool]$settings.noRejoin
}
else
{
    $context = Get-Context
    Assert-EditorClosed
    Assert-Built $context
    $run = New-RunFolder 'Network'
    Write-Json (Join-Path $run 'settings.json') @{ players = $Players; lagMs = $LagMs; lossPercent = $LossPercent; noRejoin = [bool]$NoRejoin; headless = [bool]$Headless }

    Write-Step "Запускаю копий игры: $Players. Проверка идёт сама около двух минут, окна трогать не нужно."
    Write-Note 'Если Windows спросит про доступ к сети, можно отказать: все копии на этом компьютере.'

    $columns = [int][Math]::Ceiling([Math]::Sqrt($Players))
    $width = [int](1920 / $columns); $height = [int]($width * 9 / 16)
    function Start-Copy([int]$Number, [string]$Address, [string]$Extra)
    {
        $left = (($Number - 1) % $columns) * $width; $top = 30 + [Math]::Floor(($Number - 1) / $columns) * ($height + 30)
        $view = '-windowed', "-ResX=$width", "-ResY=$height", "-WinX=$left", "-WinY=$top"
        if ($Headless) { $view = @('-nullrhi') }
        return Start-Unreal $context $context.Editor (@($Address, '-game') + $view + @(
                "-WhiteoutProbe=`"$(Join-Path $run "player$Number.json")`"", "-WhiteoutToken=player$Number",
                "-abslog=`"$(Join-Path $run "player$Number.log")`"", '-unattended', '-nosplash', '-nosound', $Extra))
    }

    $network = "-WhiteoutLag=$LagMs -WhiteoutLoss=$LossPercent"
    $copies = @(Start-Copy 1 "/Engine/Maps/Entry?listen?game=/Script/Whiteout.WhiteoutProtoGameMode?Players=$Players`?Weather=3" '')

    # Порт берём из журнала хоста: если 7777 занят, движок выберет другой.
    $port = 0
    $hostLog = Join-Path $run 'player1.log'
    $deadline = (Get-Date).AddMinutes(10)
    while ($port -eq 0)
    {
        Start-Sleep -Milliseconds 500
        if (Test-Path -LiteralPath $hostLog)
        {
            # Журнал ещё пишется, поэтому читаем его, не мешая движку.
            $stream = New-Object IO.FileStream($hostLog, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
            $text = (New-Object IO.StreamReader($stream)).ReadToEnd()
            $stream.Dispose()
            if ($text -match 'listening on port (\d+)') { $port = [int]$Matches[1] }
        }
        if ($port -eq 0 -and ($copies[0].HasExited -or (Get-Date) -gt $deadline))
        {
            Get-LogProblems $hostLog | Select-Object -First 10 | ForEach-Object { Write-Bad $_ }
            Wait-Unreal $copies 1
            Stop-Here "Хост не начал принимать игроков. Журнал: $hostLog"
        }
    }
    Write-Good "Хост ждёт игроков, порт $port."
    for ($number = 2; $number -le $Players; $number++)
    {
        $extra = $network
        if ($number -eq $Players -and -not $NoRejoin) { $extra += " -WhiteoutProbeRejoin=127.0.0.1:$port" }
        $copies += Start-Copy $number "127.0.0.1:$port`?Token=player$number" $extra
    }
    Wait-Unreal $copies 480
}

Write-Step 'Сверяю записи'
$reports = @()
for ($number = 1; $number -le $Players; $number++)
{
    $file = Join-Path $run "player$number.json"
    if (Test-Path -LiteralPath $file) { $reports += Read-Json $file } else { Write-Bad "Копия $number не оставила записи." }
}
Test-Reports $reports $Players $LagMs
if (-not $NoRejoin -and @($reports | Where-Object { Get-Field $_ 'before' }).Count -eq 0) { Add-Check 'Вышедший вернулся на своё место' $false 'никто не вернулся' }

$problems = @()
for ($number = 1; $number -le $Players; $number++) { $problems += @(Get-LogProblems (Join-Path $run "player$number.log")) }
$problems = @($problems | Select-Object -Unique)
Add-Check 'В журналах нет поломок' ($problems.Count -eq 0) "найдено строк: $($problems.Count)"
$problems | Select-Object -First 10 | ForEach-Object { Write-Note $_ }

$failed = @($checks | Where-Object { -not $_.passed })
Write-Json (Join-Path $run 'result.json') @{ players = $Players; lagMs = $LagMs; lossPercent = $LossPercent; passed = ($failed.Count -eq 0); checks = @($checks) }
$lines = @("# Сетевая проверка: копий $Players, задержка $LagMs мс, потери $LossPercent %", '', '| Проверка | Итог | Подробности |', '| --- | --- | --- |')
$lines += @($checks | ForEach-Object { "| $($_.name) | $(if ($_.passed) { 'прошла' } else { 'НЕ ПРОШЛА' }) | $($_.details) |" })
Write-Text (Join-Path $run 'result.md') (($lines -join "`n") + "`n")

if ($failed.Count -gt 0) { Stop-Here "Не прошло проверок: $($failed.Count) из $($checks.Count). Папка: $run" }
Write-Good "Прошли все проверки: $($checks.Count). Папка: $run"
