# The offline voice.
#
# Windows ships a speech synthesiser.  It is free, it needs no key, no
# package and no network, and it is the same engine the JARVIS
# assistant reaches for when nothing else is available.  This script is
# kept in a file rather than passed with -Command because a long script
# on the command line picks up a BOM and an encoding problem that
# mangles the text it is supposed to speak.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File sapi_speak.ps1 <out.wav> <text> [voice]

param(
    [Parameter(Mandatory = $true)][string]$OutputPath,
    [Parameter(Mandatory = $true)][string]$Text,
    [string]$Voice = ""
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech

$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer

if ($Voice -ne "") {
    try { $synth.SelectVoice($Voice) } catch { }
}

$synth.SetOutputToWaveFile($OutputPath)
$synth.Speak($Text)
$synth.Dispose()
