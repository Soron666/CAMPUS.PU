# Restart the live CAMPUS.PU service, detached, and wait for it.

$ErrorActionPreference = 'Stop'

$install = 'C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU'
$python = Join-Path $install '.venv\Scripts\python.exe'
$pidFile = Join-Path $install 'data\server.pid'

# The old one.
if (Test-Path $pidFile) {
    $old = Get-Content $pidFile -Raw
    $old = $old.Trim()
    if ($old -match '^\d+$') {
        try {
            Stop-Process -Id ([int]$old) -Force -ErrorAction Stop
            Write-Host "stopped the old service (pid $old)"
        } catch {
            Write-Host "the old service (pid $old) was not running"
        }
    }
}
Get-Process node -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue

# The new one, detached from this console so that closing the console
# does not take the service with it.
$env:CAMPUS_PU_STOP_WITH_CONSOLE = '0'
Start-Process $python `
    -ArgumentList '-m', 'campus_pu', 'web', '--host', '127.0.0.1', '--port', '8077' `
    -WorkingDirectory $install `
    -RedirectStandardOutput (Join-Path $install 'data\server.out.log') `
    -RedirectStandardError (Join-Path $install 'data\server.err.log') `
    -WindowStyle Hidden

Start-Sleep -Seconds 9

try {
    $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8077/health' -TimeoutSec 15
    Write-Host ("health: " + ($health | ConvertTo-Json -Compress -Depth 3))
} catch {
    Write-Host ("health failed: " + $_.Exception.Message)
    Get-Content (Join-Path $install 'data\server.err.log') -Tail 20
}
