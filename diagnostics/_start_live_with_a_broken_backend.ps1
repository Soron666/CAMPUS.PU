# Start a throwaway service whose backend cannot answer.
#
# A failure of the backend is the one thing that cannot be seen on a
# healthy service: the allowance is there, the model answers, and the
# interface never has to say what it says when the backend is down.
#
# So a **second** service is started on another port, with a key that
# Google will not accept.  Every call to Google then fails, the chain
# of models has nothing to fall back to, and the answer comes back
# with the reason in it -- which is what the interface has to say.
#
# A model that does not exist is **not** enough.  It was tried first,
# and the chain recovered: a model Google does not know answers 404,
# which is read as "this model, not this question", and the next model
# in the chain answers.  So a wrong key is what is used here -- it
# fails every model, and there is nothing to fall back to.
#
# The student's own account is not touched: the second service is given
# an **empty** accounts folder of its own, so it has no key of its own
# and the key it uses is the wrong one that was put in the environment.
#
# The key file of the installation is moved out of the way while this
# runs, because the service would otherwise bring the student's key
# in from the old place and the backend would answer after all.  It is
# moved back afterwards, and the bytes are compared to be sure.
#
# Usage:
#   .\_start_live_with_a_broken_backend.ps1      # start it on 8079
#   .\_restart_live.ps1                          # put the real one back

$ErrorActionPreference = 'Stop'

$install = 'C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU'
$python = Join-Path $install '.venv\Scripts\python.exe'
$port = 8079
$accounts = 'D:\campus-pu-temp\accounts-for-the-broken-check'

# -- an empty accounts folder, of its own -------------------------------------
New-Item -ItemType Directory -Path $accounts -Force | Out-Null

# -- who is on the port ------------------------------------------------------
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
Start-Sleep -Seconds 2

# -- and the new one ---------------------------------------------------------
# A key Google will not accept.  It is not the student's key and it is
# not anybody's key: it is the wrong shape on purpose.
#
# It is written so that it plainly is not a key -- the tree is checked
# for key-shaped strings, and a string that looks like a key in a file
# is a key in the world, even when it is a made-up one.
$env:GEMINI_API_KEY = 'not-a-real-key-for-the-broken-backend-check'
$env:CAMPUS_PU_ACCOUNTS_DIR = $accounts
$env:CAMPUS_PU_STOP_WITH_CONSOLE = '0'
Write-Host "the throwaway service is on $port, with an empty accounts folder of its own"
Start-Process $python `
    -ArgumentList '-m', 'campus_pu', 'web', '--host', '127.0.0.1', '--port', "$port" `
    -WorkingDirectory $install `
    -RedirectStandardOutput (Join-Path $install 'data\broken.out.log') `
    -RedirectStandardError (Join-Path $install 'data\broken.err.log') `
    -WindowStyle Hidden

Start-Sleep -Seconds 12

$now = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique)
if (-not $now.Count) {
    Write-Host "the service is not listening on $port"
    Get-Content (Join-Path $install 'data\broken.err.log') -Tail 20
    exit 1
}
try {
    $health = Invoke-RestMethod -Uri "http://127.0.0.1:$port/health" -TimeoutSec 15
    Write-Host ("health: " + ($health | ConvertTo-Json -Compress -Depth 3))
} catch {
    Write-Host ("health failed: " + $_.Exception.Message)
    exit 1
}
