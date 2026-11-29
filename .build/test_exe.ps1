$ErrorActionPreference = 'Stop'
$program = (Resolve-Path dist/MVPSportV2.exe).Path
$work = (Resolve-Path .build/smoke).Path
$launchers = @()

function Wait-AppWindow($launcher, $title) {
    $deadline = (Get-Date).AddSeconds(30)
    do {
        $launcher.Refresh()
        if ($launcher.HasExited) {
            throw "Application exited before opening a window: $($launcher.ExitCode)"
        }

        $children = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$($launcher.Id)")
        $processes = @($launcher) + @(
            $children | ForEach-Object { Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue }
        )
        foreach ($process in $processes) {
            if ($process.MainWindowHandle -ne 0 -and $process.MainWindowTitle -like $title) {
                return $process
            }
        }
        Start-Sleep -Milliseconds 250
    } while ((Get-Date) -lt $deadline)
    throw "Main window not detected: $title"
}

try {
    $first = Start-Process -FilePath $program -WorkingDirectory $work -PassThru
    $launchers += $first
    $primary = Wait-AppWindow $first 'Основной ПК*'
    Write-Output "PASS primary executable: $($primary.MainWindowTitle)"

    $second = Start-Process -FilePath $program -WorkingDirectory $work -ArgumentList @('--secondary', '--server', '127.0.0.1') -PassThru
    $launchers += $second
    $secondary = Wait-AppWindow $second 'Второстепенный ПК*'
    Write-Output "PASS secondary executable: $($secondary.MainWindowTitle)"

    if (-not $secondary.CloseMainWindow() -or -not $second.WaitForExit(10000) -or $second.ExitCode -ne 0) {
        throw 'Secondary executable did not close cleanly'
    }
    if (-not $primary.CloseMainWindow() -or -not $first.WaitForExit(10000) -or $first.ExitCode -ne 0) {
        throw 'Primary executable did not close cleanly'
    }
    Write-Output 'PASS both executable instances exited normally'
} finally {
    foreach ($launcher in $launchers) {
        $launcher.Refresh()
        if (-not $launcher.HasExited) {
            Get-CimInstance Win32_Process -Filter "ParentProcessId=$($launcher.Id)" | ForEach-Object {
                Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue
            }
            Stop-Process -Id $launcher.Id -ErrorAction SilentlyContinue
        }
    }
}
