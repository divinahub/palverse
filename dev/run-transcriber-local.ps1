$ErrorActionPreference = 'Stop'
$Repo = Split-Path $PSScriptRoot -Parent
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
Set-Location $Repo
& "$Repo\.venv\Scripts\python.exe" dev\run-transcriber-local.py --env-file 'D:\secrets\elevenlabs.env'
exit $LASTEXITCODE
