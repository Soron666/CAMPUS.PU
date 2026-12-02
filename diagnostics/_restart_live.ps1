# Restart the live CAMPUS.PU service, detached, and wait for it.
#
# Two faults in the version this replaces:
#
# * It trusted the **pid file** to say which process was the service.
#   The pid file is a hint written by whoever started the service last,
#   and it is stale the moment that service dies by another road.  So
#   the service that was actually running was never stopped, the new
#   one could not bind the port, and it died -- while the health check
#   below was answered by the **old** service and said "ok".  A restart
#   that does not restart is worse than no restart, because it says it
#   worked.
#
# * It killed **every** node process on the machine to clear the
#   WhatsApp bridge.  Node does other things here.  Only the bridge is
#   stopped now -- and it is stopped by what it is, not by its name.

$ErrorActionPreference = 'Stop'

$install = 'C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU'
$python = Join-Path $install '.venv\Scripts\python.exe'
$pidFile = Join-Path $install 'data\server.pid'
$port = 8077

# -- who is on the port ------------------------------------------------------
# The port is the truth.  Everything that is listening on it is the old
# service, whatever the pid file says.
$owners = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique)
if ($owners.Count) {
    foreach ($owner in $owners) {
        try {
            Stop-Process -Id $owner -Force -ErrorAction Stop
            Write-Host "stopped the service on the port (pid $owner)"
        } catch {
            Write-Host "the service on the port (pid $owner) would not stop"
        }
    }
} else {
    Write-Host "no service was on the port"
}

# -- the bridge --------------------------------------------------------------
# The bridge is a child of the service, and a child that outlives its
# service keeps the port the bridge wants -- so the next bridge cannot
# start, and the student is told the bridge "could not be started".
Get-CimInstance Win32_Process -Filter "Name='node.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like '*bridge.js*' } |
    ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        Write-Host "stopped the WhatsApp bridge (pid $($_.ProcessId))"
    }

Start-Sleep -Seconds 2

# -- the new one -------------------------------------------------------------
$env:CAMPUS_PU_STOP_WITH_CONSOLE = '0'
Start-Process $python `
    -ArgumentList '-m', 'campus_pu', 'web', '--host', '127.0.0.1', '--port', "$port" `
    -WorkingDirectory $install `
    -RedirectStandardOutput (Join-Path $install 'data\server.out.log') `
    -RedirectStandardError (Join-Path $install 'data\server.err.log') `
    -WindowStyle Hidden

Start-Sleep -Seconds 10

# -- and is it the new one? --------------------------------------------------
# The process that owns the port is named, and when it started is said
# out loud, so that a restart which did not restart cannot pass for
# one that did.
$now = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique)
if (-not $now.Count) {
    Write-Host "the service is not listening on $port"
    Get-Content (Join-Path $install 'data\server.err.log') -Tail 20
    exit 1
}
foreach ($owner in $now) {
    $running = Get-Process -Id $owner -ErrorAction SilentlyContinue
    if ($running) {
        Write-Host ("the service on the port is pid {0}, started {1}" -f $owner, $running.StartTime)
    } else {
        Write-Host ("the service on the port is pid {0}" -f $owner)
    }
}

try {
    $health = Invoke-RestMethod -Uri "http://127.0.0.1:$port/health" -TimeoutSec 15
    Write-Host ("health: " + ($health | ConvertTo-Json -Compress -Depth 3))
} catch {
    Write-Host ("health failed: " + $_.Exception.Message)
    Get-Content (Join-Path $install 'data\server.err.log') -Tail 20
    exit 1
}
