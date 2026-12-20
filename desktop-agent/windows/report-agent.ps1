<#
.SYNOPSIS
  Collects why Palverse Agent on this PC stays on "Starting…" and saves it to the Desktop as palverse-agent-report.txt.
  Run in a normal PowerShell window (no administrator needed) while Palverse Agent is open or closed:
    powershell -ExecutionPolicy Bypass -File .\report-agent.ps1
  Send the report file to Palverse support. It holds no token or password (config values are masked).
#>
$ErrorActionPreference = 'Continue'
$out = Join-Path ([Environment]::GetFolderPath('Desktop')) 'palverse-agent-report.txt'
$lines = New-Object System.Collections.Generic.List[string]
function Add($text) { $lines.Add([string]$text); Write-Host $text }
function Section($title) { Add ''; Add "=== $title" }

Section 'PC'
Add "$(Get-Date -Format s)  user $env:USERNAME  $((Get-CimInstance Win32_OperatingSystem).Caption) $([Environment]::OSVersion.Version)  $env:PROCESSOR_ARCHITECTURE"

Section 'Running copies'
Get-Process -Name 'Palverse Agent', python, pythonw -ErrorAction SilentlyContinue |
    ForEach-Object { Add ("{0,-16} pid {1,-6} started {2}  {3}" -f $_.ProcessName, $_.Id, $_.StartTime, $_.Path) }

Section 'App and bundled Python'
$exe = (Get-Process -Name 'Palverse Agent' -ErrorAction SilentlyContinue | Select-Object -First 1).Path
if (-not $exe) { $exe = Get-ChildItem "$env:USERPROFILE\Downloads", "$env:USERPROFILE\Desktop", "$env:LOCALAPPDATA\Programs" -Filter 'Palverse-Agent-win*.exe' -Recurse -Depth 2 -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1 -ExpandProperty FullName }
Add "app: $exe"
$root = Join-Path $env:LOCALAPPDATA 'Palverse Agent\Runtime'
$runtime = Get-ChildItem $root -Directory -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
Get-ChildItem $root -Directory -ErrorAction SilentlyContinue | ForEach-Object { Add "runtime: $($_.FullName)  $($_.LastWriteTime)" }
$python = if ($runtime) { Join-Path $runtime.FullName 'python.exe' } else { $null }
$core = if ($runtime) { Join-Path $runtime.FullName 'palverse_agent.py' } else { $null }
if ($python -and (Test-Path $python)) { Add "python: $(& $python -V 2>&1)"; Add "agent: $(& $python -X utf8 $core version 2>&1)" }
else { Add 'python: NOT FOUND (open Palverse Agent once so it unpacks its runtime)' }

Section 'Settings (secrets masked)'
$conf = Join-Path $env:APPDATA 'Palverse Agent\config.json'
if (Test-Path $conf) {
    try { $c = Get-Content $conf -Raw | ConvertFrom-Json
          foreach ($p in $c.PSObject.Properties) { $v = if ($p.Name -match 'token|secret|password|key') { '***' } else { ($p.Value | ConvertTo-Json -Compress -Depth 3) }; Add "$($p.Name) = $v" } }
    catch { Add "config.json is not valid JSON: $($_.Exception.Message)" }
} else { Add "no config at $conf (not paired yet)" }
Get-ChildItem (Split-Path $conf) -ErrorAction SilentlyContinue | ForEach-Object { Add "file: $($_.Name)  $($_.Length) bytes  $($_.LastWriteTime)" }

Section 'Proxy as the agent''s Python sees it'
if ($python -and (Test-Path $python)) { Add "$(& $python -c "import urllib.request as u; print('proxies', u.getproxies())" 2>&1)" }
$inet = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction SilentlyContinue
Add "Windows proxy: enabled=$($inet.ProxyEnable) server=$($inet.ProxyServer) pac=$($inet.AutoConfigURL) bypass=$($inet.ProxyOverride)"

Section 'Core started the way the app starts it (55 seconds; status asked at 2, 25 and 50 s; its errors appear here)'
if ($python -and (Test-Path $python)) {
    $running = Get-Process -Name 'Palverse Agent' -ErrorAction SilentlyContinue
    if ($running) { Add 'Palverse Agent is open: its own core holds the lock, so this test copy may say "already running". Quit it from the tray and run this again for a full test.' }
    $psi = New-Object Diagnostics.ProcessStartInfo $python
    $psi.Arguments = "-X utf8 `"$core`" run --no-open"
    $psi.WorkingDirectory = $runtime.FullName; $psi.UseShellExecute = $false; $psi.CreateNoWindow = $true
    $psi.RedirectStandardInput = $true; $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.EnvironmentVariables['PALVERSE_NATIVE'] = '1'; $psi.EnvironmentVariables['PALVERSE_PARENT_PID'] = "$PID"
    $psi.EnvironmentVariables['PALVERSE_IPC_CHANNEL'] = 'IPC:'; $psi.EnvironmentVariables['PALVERSE_OVERLAY_CHANNEL'] = 'OVL:'
    try {
        $p = [Diagnostics.Process]::Start($psi)
        $stdout = $p.StandardOutput.ReadToEndAsync(); $stderr = $p.StandardError.ReadToEndAsync()
        foreach ($ask in @(@(2, 'r1'), @(23, 'r2'), @(25, 'r3'))) {
            if ($p.WaitForExit($ask[0] * 1000)) { break }
            $p.StandardInput.WriteLine('{"id":"' + $ask[1] + '","action":null}'); $p.StandardInput.Flush()
        }
        if (-not $p.WaitForExit(5000)) { $p.Kill(); Add '(core kept running: normal)' } else { Add "core EXITED with code $($p.ExitCode)" }
        $o = $stdout.Result; $e = $stderr.Result
        Add '--- core output:'; ($o -split "`n" | Where-Object { $_ } | ForEach-Object { if ($_.Length -gt 600) { $_.Substring(0, 600) + '…' } else { $_ } }) | ForEach-Object { Add $_ }
        if ($o -notmatch 'IPC:\{"id": "r1"') { Add '!!! the core did NOT answer the state request (this is what shows as "Starting…")' }
        foreach ($m in [regex]::Matches($o, 'IPC:\{"id": "(r\d)".*?"status": "([^"]*)", "error": ([^,]*),')) { Add "status at $($m.Groups[1].Value): $($m.Groups[2].Value)  error: $($m.Groups[3].Value)" }
        if ($o -match '"id": "r3".*?"status": "starting"') { Add '!!! still "starting" after 50 s: the first check-in with Palverse never finishes (proxy or network on this PC)' }
        Add '--- core errors:'; ($e -split "`n" | Where-Object { $_ }) | ForEach-Object { Add $_ }
    } catch { Add "could not start the core: $($_.Exception.Message)  (security software may block python.exe in AppData)" }
}

Section 'Connection'
foreach ($h in 'palverse.io', 'agent.palverse.io') { $t = Test-NetConnection $h -Port 443 -WarningAction SilentlyContinue; Add "$h 443: $($t.TcpTestSucceeded)" }

Section 'Microsoft Defender detections about Palverse'
try { Get-MpThreatDetection -ErrorAction Stop | Where-Object { ($_.Resources -join ' ') -match 'Palverse|Runtime\\[0-9a-f]{32}' } |
        ForEach-Object { Add "$($_.InitialDetectionTime)  $($_.ThreatID)  $($_.Resources -join ', ')" } } catch { Add "(not available: $($_.Exception.Message))" }
try { Get-WinEvent -FilterHashtable @{ LogName = 'Microsoft-Windows-Windows Defender/Operational'; Id = 1121, 1122, 1116, 1117; StartTime = (Get-Date).AddDays(-3) } -ErrorAction Stop |
        Where-Object { $_.Message -match 'Palverse|python' } | Select-Object -First 10 | ForEach-Object { Add "$($_.TimeCreated)  event $($_.Id)  $(($_.Message -split "`n")[0..3] -join ' ')" } } catch { }

$lines | Set-Content -Path $out -Encoding UTF8
Write-Host "`nSaved: $out" -ForegroundColor Cyan
