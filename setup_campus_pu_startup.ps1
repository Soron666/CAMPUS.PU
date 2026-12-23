<#
Install (or update) a per-user Windows sign-in shortcut for CAMPUS.PU.
Run without -Remove to enable; add -Remove to disable. No administrator
rights or system-wide task/service registration are used.
#>
[CmdletBinding()]
param(
    [switch]$Remove
)

$ErrorActionPreference = 'Stop'
$startupDir = [Environment]::GetFolderPath('Startup')
if ([string]::IsNullOrWhiteSpace($startupDir)) {
    throw 'Windows did not provide the current user Startup folder.'
}
$shortcutPath = Join-Path $startupDir 'CAMPUS.PU.lnk'

if ($Remove) {
    if (Test-Path -LiteralPath $shortcutPath) {
        Remove-Item -LiteralPath $shortcutPath -Force
        Write-Host 'CAMPUS.PU sign-in startup has been removed.'
    } else {
        Write-Host 'CAMPUS.PU sign-in startup is already disabled.'
    }
    exit 0
}

$launcher = Join-Path $PSScriptRoot 'run_campus_pu.bat'
if (-not (Test-Path -LiteralPath $launcher -PathType Leaf)) {
    throw "Launcher not found: $launcher"
}

New-Item -ItemType Directory -Path $startupDir -Force | Out-Null
$commandProcessor = $env:ComSpec
if ([string]::IsNullOrWhiteSpace($commandProcessor)) {
    $commandProcessor = Join-Path $env:SystemRoot 'System32\cmd.exe'
}
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $commandProcessor
$shortcut.Arguments = '/d /c ""{0}" serve"' -f $launcher
$shortcut.WorkingDirectory = $PSScriptRoot
$shortcut.WindowStyle = 7
$shortcut.Description = 'Start the CAMPUS.PU local service at sign-in.'
$shortcut.Save()

Write-Host 'CAMPUS.PU will start at the next sign-in (current user only).'
Write-Host 'The launcher repairs .venv dependencies before starting the local service.'
Write-Host 'Disable with: powershell -NoProfile -ExecutionPolicy Bypass -File setup_campus_pu_startup.ps1 -Remove'
