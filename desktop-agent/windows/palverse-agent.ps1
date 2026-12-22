<#
Palverse Agent for Windows, command-line version (no window, no tray icon; the app is Palverse-Agent-win-*.exe).
Installs for the current Windows user only and needs no administrator. It can run beside the app on a different Palverse server. Windows PowerShell 5.1 or later.

  powershell -ExecutionPolicy Bypass -File palverse-agent.ps1        install, ask for the pairing code, and start
  powershell -ExecutionPolicy Bypass -File palverse-agent.ps1 install -Code ABCD2345
  powershell -ExecutionPolicy Bypass -File palverse-agent.ps1 install -Code ABCD2345 -Background

install       Python (from python.org, SHA-256 checked) and the agent go to %LOCALAPPDATA%\Palverse Agent CLI, and the
              palverse-agent command is added to your PATH. -Code pairs this computer, -Name names it in Palverse.
              A palverse_agent.py in the same folder as this script is used instead of downloading it.
-Background   Also: allowed agents act WITHOUT asking, and the agent runs hidden, now and whenever you sign in.

Afterwards, in a new terminal:
  palverse-agent                      run here and ask in this window before each action (Ctrl+C stops it)
  palverse-agent start | stop         run hidden (needs "mode auto") | stop it
  palverse-agent autostart on | off   start hidden when you sign in to Windows
  palverse-agent logs | update | uninstall
  palverse-agent pair CODE | status | doctor | mode ask|auto | folders | proxy URL | unpair

Keep this file plain ASCII: Windows PowerShell 5.1 misreads UTF-8 without a byte order mark.
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('', 'install', 'start', 'stop', 'restart', 'autostart', 'logs', 'update', 'uninstall', 'help')]
    [string] $Command = '',
    [Parameter(Position = 1)]
    [ValidateSet('', 'on', 'off')]
    [string] $Setting = '',
    [string] $Code,
    [string] $Name,
    [string] $Server,
    [switch] $Background
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # the progress bar makes Windows PowerShell downloads many times slower
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$Root = Join-Path $env:LOCALAPPDATA 'Palverse Agent CLI'
$Guided = $false
if (-not $Command) {  # run without arguments: the installed copy shows its help, any other copy installs
    $Guided = $PSScriptRoot -ne $Root
    $Command = if ($Guided) { 'install' } else { 'help' }
}
$PythonDir = Join-Path $Root 'python'
$Python = Join-Path $PythonDir 'python.exe'
$PythonW = Join-Path $PythonDir 'pythonw.exe'
$Agent = Join-Path $Root 'palverse_agent.py'
$Shim = Join-Path $Root 'palverse-agent.cmd'
$Log = Join-Path $Root 'agent.log'
$ConfigDir = Join-Path $Root 'config'  # its own pairing and settings (palverse_agent.py uses this folder when it exists), separate from the app's
$Config = Join-Path $ConfigDir 'config.json'
$RunKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$RunName = 'Palverse Agent CLI'

# The same Python as the Windows app (build_app.ps1): python.org release files and their published SHA-256.
$PythonVersion = '3.14.11'
$PythonPackages = @{
    'amd64' = '52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964'
    'arm64' = 'e3468b4af2bec7dd6390a271f347213b1a18658b0bf33a9d2b73554a2fba536e'
}

function Read-Config {
    if (Test-Path -LiteralPath $Config) {
        try { return Get-Content -LiteralPath $Config -Raw | ConvertFrom-Json } catch { }
    }
    return [pscustomobject]@{}
}

function Get-BaseUrl {
    $url = $Server
    if (-not $url) { $url = (Read-Config).server }
    if (-not $url) { $url = 'https://palverse.io' }
    return $url.TrimEnd('/')
}

function Assert-Installed {
    if (-not (Test-Path -LiteralPath $Agent) -or -not (Test-Path -LiteralPath $Python)) {
        throw 'Palverse Agent (command line) is not installed. Run: palverse-agent.ps1 install -Code CODE'
    }
}

function Invoke-Agent {
    & $Python -X utf8 $Agent @args
    if ($LASTEXITCODE -ne 0) { throw "palverse_agent.py $($args[0]) failed (exit code $LASTEXITCODE)." }
}

# Only processes started from this installation's own Python folder.
function Get-AgentProcess {
    Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
        Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith("$PythonDir\", [StringComparison]::OrdinalIgnoreCase) }
}

# Returns the names of what it stopped: pythonw.exe is the background copy, python.exe one in a terminal.
function Stop-Agent {
    $running = @(Get-AgentProcess)
    foreach ($p in $running) {
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
        Wait-Process -Id $p.ProcessId -Timeout 10 -ErrorAction SilentlyContinue
    }
    return $running | ForEach-Object { $_.Name }
}

# --log without a path writes $Log. Kept short: Windows ignores Run entries longer than 260 characters.
function Get-BackgroundArguments { return "-X utf8 `"$Agent`" run --headless --log" }

function Start-Agent {
    Assert-Installed
    $c = Read-Config
    if (-not $c.token) { throw 'This computer is not paired. Run: palverse-agent pair CODE' }
    if ($c.mode -ne 'auto') {
        throw 'In the background nobody can be asked, so agents must be allowed to act without asking. To accept that, run: palverse-agent mode auto'
    }
    if (@(Get-AgentProcess).Count) { Write-Host 'Palverse Agent is already running.'; return }
    $p = Start-Process -FilePath $PythonW -ArgumentList (Get-BackgroundArguments) -WorkingDirectory $Root -PassThru
    Start-Sleep -Seconds 3
    if ($p.HasExited) {
        if (Test-Path -LiteralPath $Log) { Get-Content -LiteralPath $Log -Tail 15 -Encoding UTF8 | Write-Host }
        throw "Palverse Agent stopped right after starting. Log: $Log"
    }
    Write-Host 'Palverse Agent is running in the background. Stop it with: palverse-agent stop'
}

function Set-Autostart([bool] $On) {
    if ($On) {
        Assert-Installed
        if (-not (Test-Path $RunKey)) { New-Item -Path $RunKey -Force | Out-Null }
        Set-ItemProperty -Path $RunKey -Name $RunName -Value "`"$PythonW`" $(Get-BackgroundArguments)"
    } else {
        Remove-ItemProperty -Path $RunKey -Name $RunName -ErrorAction SilentlyContinue
    }
}

# Read and written unexpanded, so entries such as %USERPROFILE%\bin stay as they are.
function Set-UserPath([bool] $Include) {
    $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Environment')
    try {
        $old = [string] $key.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        $entries = @($old.Split(';') | Where-Object { $_ -and $_.TrimEnd('\') -ne $Root })
        if ($Include) { $entries += $Root }
        $new = $entries -join ';'
        if ($new -eq $old) { return }
        $key.SetValue('Path', $new, [Microsoft.Win32.RegistryValueKind]::ExpandString)
    } finally { $key.Close() }
    # Writing any variable this way tells Windows to reload the environment for new terminals.
    [Environment]::SetEnvironmentVariable('PALVERSE_PATH_REFRESH', $null, 'User')
}

function Install-Python([string] $Staging) {
    $marker = Join-Path $PythonDir 'palverse-version.txt'
    $arch = $env:PROCESSOR_ARCHITEW6432
    if (-not $arch) { $arch = $env:PROCESSOR_ARCHITECTURE }
    $arch = $arch.ToLowerInvariant()
    if (-not $PythonPackages.ContainsKey($arch)) { throw "Palverse Agent needs 64-bit Windows (x64 or ARM64); this is $arch." }
    $want = "$PythonVersion-$arch"
    if ((Test-Path -LiteralPath $Python) -and (Test-Path -LiteralPath $marker) -and
        (Get-Content -LiteralPath $marker -Raw).Trim() -eq $want) { return $PythonDir }
    Write-Host "Downloading Python $PythonVersion ($arch) from python.org..."
    $zip = Join-Path $Staging 'python.zip'
    Invoke-WebRequest -Uri "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-$arch.zip" -OutFile $zip -UseBasicParsing
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash -ne $PythonPackages[$arch]) { throw 'The downloaded Python failed its SHA-256 check.' }
    $dir = Join-Path $Staging 'python'
    Expand-Archive -LiteralPath $zip -DestinationPath $dir
    [IO.File]::WriteAllText((Join-Path $dir 'palverse-version.txt'), $want)
    return $dir
}

# Everything is downloaded and tried before the installed copy is stopped and replaced.
function Install-Files {
    $base = Get-BaseUrl
    New-Item -ItemType Directory -Path $ConfigDir -Force | Out-Null
    $staging = Join-Path $Root ('staging-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $staging | Out-Null
    try {
        $newPython = Install-Python $staging
        # An agent from before 0.9.3 does not know the separate settings folder: it is not used.
        $local = if ($PSScriptRoot -and $PSScriptRoot -ne $Root) { Join-Path $PSScriptRoot 'palverse_agent.py' }
        if ($local -and (Test-Path -LiteralPath $local) -and (Select-String -LiteralPath $local -SimpleMatch "with_name('config')" -Quiet)) {
            Write-Host "Using $local"
            Copy-Item -LiteralPath $local -Destination (Join-Path $staging 'palverse_agent.py')
            Copy-Item -LiteralPath $PSCommandPath -Destination (Join-Path $staging 'palverse-agent.ps1')
        } else {
            Write-Host "Downloading Palverse Agent from $base..."
            foreach ($file in 'palverse_agent.py', 'palverse-agent.ps1') {
                Invoke-WebRequest -Uri "$base/download/$file" -OutFile (Join-Path $staging $file) -UseBasicParsing
            }
        }
        $version = & (Join-Path $newPython 'python.exe') -X utf8 (Join-Path $staging 'palverse_agent.py') version
        if ($LASTEXITCODE -ne 0 -or "$version" -notmatch '^\d+(\.\d+)+$') { throw 'The downloaded agent does not run on this computer.' }
        $parseErrors = $null
        [void] [Management.Automation.Language.Parser]::ParseFile((Join-Path $staging 'palverse-agent.ps1'), [ref] $null, [ref] $parseErrors)
        if ($parseErrors) { throw 'The downloaded palverse-agent.ps1 is damaged.' }

        $wasRunning = @(Stop-Agent) -contains 'pythonw.exe'  # a copy in a terminal is not restarted
        if ($newPython -ne $PythonDir) {
            if (Test-Path -LiteralPath $PythonDir) { Remove-Item -LiteralPath $PythonDir -Recurse -Force }
            Move-Item -LiteralPath $newPython -Destination $PythonDir
        }
        foreach ($file in 'palverse_agent.py', 'palverse-agent.ps1') {
            Move-Item -LiteralPath (Join-Path $staging $file) -Destination (Join-Path $Root $file) -Force
        }
        # "& exit /b" is on the same line because update and uninstall replace or delete this file while it runs.
        $cmd = @(
            '@echo off'
            'setlocal'
            'set "PALVERSE_COMMAND=palverse-agent"'
            'for %%c in (install start stop restart autostart logs update uninstall help) do if /i "%~1"=="%%c" goto manage'
            '"%~dp0python\python.exe" -X utf8 "%~dp0palverse_agent.py" %* & exit /b'
            ':manage'
            'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0palverse-agent.ps1" %* & exit /b'
        )
        [IO.File]::WriteAllText($Shim, ($cmd -join "`r`n") + "`r`n", [Text.Encoding]::ASCII)
        Write-Host "Palverse Agent $version is installed in $Root"
        return $wasRunning
    } finally {
        Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue
    }
}

# Python reads a fixed Windows proxy but not a proxy script (PAC), so save the address the script gives for Palverse.
function Save-ScriptProxy {
    $inet = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction SilentlyContinue
    if (-not $inet.AutoConfigURL -or (Read-Config).proxy) { return }
    $uri = [Uri] (Get-BaseUrl)
    $proxy = [Net.WebRequest]::GetSystemWebProxy().GetProxy($uri)
    if (-not $proxy -or $proxy.Authority -eq $uri.Authority) { return }
    & $Python -X utf8 $Agent proxy $proxy.AbsoluteUri.TrimEnd('/')
    Write-Host 'This proxy came from your network settings. On another network, clear it with: palverse-agent proxy off'
}

function Install-Agent {
    $wasRunning = Install-Files
    Set-UserPath $true
    $env:PALVERSE_COMMAND = 'palverse-agent'
    Save-ScriptProxy
    if ($Guided -and -not $Code -and -not (Read-Config).token) {
        Write-Host ''
        Write-Host 'In Palverse: Agent Settings > Capabilities > Computers > Add a computer.'
        $Code = (Read-Host 'Pairing code').Trim()
        if (-not $Code) { throw 'Installed, but not paired. Run this script again with a pairing code.' }
    }
    if ($Code) {
        $pair = @('pair', $Code)
        if (-not $Name) { $Name = "$env:COMPUTERNAME (PowerShell)" }  # the app on the same PC uses the plain computer name
        $pair += @('--name', $Name)
        if ($Server) { $pair += @('--server', $Server) }
        Invoke-Agent @pair
    }
    if ($Background) {
        if (-not (Read-Config).token) { throw 'Installed, but not paired: run install again with -Code CODE -Background.' }
        Invoke-Agent mode auto
        Set-Autostart $true
        Start-Agent
    } elseif ($wasRunning) {
        Start-Agent
    } elseif ($Guided) {
        Write-Host ''
        Write-Host 'Starting. Agents ask in this window before each action; Ctrl+C or closing it stops the agent.'
        Write-Host 'Next time, in a new terminal: palverse-agent'
        & $Python -X utf8 $Agent
    } else {
        Write-Host ''
        Write-Host 'Start it in this window (it asks here before each action):'
        Write-Host "  & `"$Shim`""
        Write-Host 'In a new terminal the command is just: palverse-agent'
    }
}

function Uninstall-Agent {
    [void] (Stop-Agent)
    Set-Autostart $false
    Set-UserPath $false
    if (Test-Path -LiteralPath $Root) { Remove-Item -LiteralPath $Root -Recurse -Force }
    Write-Host 'Palverse Agent (command line) and its pairing are removed. Your files in the Palverse folder stay.'
    Write-Host 'Delete this computer in Palverse too. The Palverse Agent app, if installed, is not affected.'
}

try {
    switch ($Command) {
        'install' { Install-Agent }
        'start' { Start-Agent }
        'stop' { if (@(Stop-Agent).Count) { Write-Host 'Stopped. Agents see this computer as offline.' } else { Write-Host 'Palverse Agent was not running.' } }
        'restart' { [void] (Stop-Agent); Start-Agent }
        'autostart' {
            if (-not $Setting) { throw 'Use: palverse-agent autostart on | off' }
            Set-Autostart ($Setting -eq 'on')
            Write-Host "Start when you sign in: $Setting"
            if ($Setting -eq 'on' -and (Read-Config).mode -ne 'auto') { Write-Host 'Agents are refused in the background until you run: palverse-agent mode auto' }
        }
        'logs' { if (Test-Path -LiteralPath $Log) { Get-Content -LiteralPath $Log -Tail 50 -Wait -Encoding UTF8 } else { Write-Host 'No log yet: it is written when the agent runs in the background.' } }
        'update' { Assert-Installed; if (Install-Files) { Start-Agent } }
        'uninstall' { Uninstall-Agent }
        'help' { (Get-Content -LiteralPath $PSCommandPath -Raw) -replace '(?s)^<#\s*(.*?)\s*Keep this file plain ASCII.*$', '$1' | Write-Host }
    }
} catch {
    Write-Host "Palverse Agent: $($_.Exception.Message)" -ForegroundColor Red
    if ($Guided) { [void] (Read-Host 'Press Enter to close') }  # opened with "Run with PowerShell", the window would vanish
    exit 1
}
