<#
.SYNOPSIS
  Lets Palverse Agent run and reach Palverse on a Windows PC: checks the network, then allows the app through
  Windows Firewall and Microsoft Defender, removes the download block, and sets a proxy for the agent if needed.

.DESCRIPTION
  Run in PowerShell as Administrator (Windows 10/11, PowerShell 5.1 or later):
    powershell -ExecutionPolicy Bypass -File .\allow-network.ps1
    powershell -ExecutionPolicy Bypass -File .\allow-network.ps1 -ExePath "D:\Apps\Palverse-Agent-win-x64.exe"
    powershell -ExecutionPolicy Bypass -File .\allow-network.ps1 -Proxy "http://proxy.company.local:8080"
    powershell -ExecutionPolicy Bypass -File .\allow-network.ps1 -CheckOnly
  The agent only makes outgoing HTTPS (port 443) connections to palverse.io and agent.palverse.io; it opens no
  incoming port (its settings page listens on 127.0.0.1:47860, this PC only). Run again after updating the app:
  the bundled Python moves to a new folder with each version.
#>
param(
    [string]$ExePath,            # Palverse-Agent-win-*.exe; found automatically if omitted
    [string]$Proxy,              # e.g. http://proxy:8080, for networks that need one (PAC-only proxies are not read by the agent)
    [switch]$NoDefender,         # do not add Microsoft Defender exclusions
    [switch]$CheckOnly           # only report, change nothing
)
$ErrorActionPreference = 'Stop'
$Hosts = @('palverse.io', 'agent.palverse.io')
$RulePrefix = 'Palverse Agent'

function Say($text, $color = 'Gray') { Write-Host $text -ForegroundColor $color }
function Ok($text) { Say "  [ok]   $text" 'Green' }
function Warn($text) { Say "  [warn] $text" 'Yellow' }
function Bad($text) { Say "  [fail] $text" 'Red' }

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin -and -not $CheckOnly) { Bad 'Run PowerShell as Administrator (or add -CheckOnly).'; exit 1 }

# ---------------------------------------------------------------- 1. network checks
Say "`n1. Network" 'Cyan'
$netOk = $true
foreach ($h in $Hosts) {
    try { $ip = (Resolve-DnsName $h -ErrorAction Stop | Where-Object { $_.IPAddress } | Select-Object -First 1).IPAddress; Ok "$h resolves to $ip" }
    catch { Bad "$h does not resolve: DNS is blocked or filtered. Ask IT to allow *.palverse.io."; $netOk = $false; continue }
    $tcp = Test-NetConnection $h -Port 443 -WarningAction SilentlyContinue
    if ($tcp.TcpTestSucceeded) { Ok "$h port 443 reachable" } else { Bad "$h port 443 blocked: a firewall or the network blocks outgoing HTTPS to it."; $netOk = $false }
}
try {
    $r = Invoke-WebRequest 'https://palverse.io/login' -UseBasicParsing -TimeoutSec 20
    Ok "HTTPS to palverse.io works ($($r.StatusCode))"
} catch { Bad "HTTPS to palverse.io failed: $($_.Exception.Message)"; $netOk = $false }

# TLS inspection: a company root certificate in front of palverse.io. Python on Windows trusts the Windows
# certificate store, so this works when IT installed its root there; otherwise HTTPS fails in the agent.
try {
    $client = New-Object Net.Sockets.TcpClient('palverse.io', 443)
    $ssl = New-Object Net.Security.SslStream($client.GetStream(), $false, { $true })
    $ssl.AuthenticateAsClient('palverse.io')
    $issuer = ([Security.Cryptography.X509Certificates.X509Certificate2]$ssl.RemoteCertificate).Issuer
    $ssl.Dispose(); $client.Dispose()
    if ($issuer -match "Let's Encrypt|Google Trust|Cloudflare|DigiCert|Sectigo|ISRG|GlobalSign|ZeroSSL") { Ok "certificate issuer: $issuer" }
    else { Warn "certificate issued by '$issuer': traffic is inspected by a company proxy. Its root certificate must be in Windows' Trusted Root store, or IT must exempt palverse.io." }
} catch { Warn "could not read palverse.io's certificate: $($_.Exception.Message)" }

# Proxy: the agent (Python) reads the Windows proxy server setting and HTTPS_PROXY, but not a PAC script or WinHTTP-only proxy.
$inet = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction SilentlyContinue
$winhttp = (netsh winhttp show proxy) -join ' '
if ($inet.ProxyEnable -eq 1 -and $inet.ProxyServer) { Ok "Windows proxy $($inet.ProxyServer) (the agent uses it)" }
if ($inet.AutoConfigURL) { Warn "proxy set by a PAC script ($($inet.AutoConfigURL)); the agent cannot read it. Re-run with -Proxy http://host:port." }
if ($winhttp -notmatch 'Direct access') { Warn "WinHTTP proxy is set ($winhttp); if the agent cannot connect, re-run with -Proxy using that address." }

# ---------------------------------------------------------------- 2. find the app and its bundled Python
Say "`n2. Palverse Agent files" 'Cyan'
if (-not $ExePath) {
    $roots = @("$env:USERPROFILE\Downloads", "$env:USERPROFILE\Desktop", "$env:ProgramFiles", "${env:ProgramFiles(x86)}", "$env:LOCALAPPDATA\Programs")
    $ExePath = Get-ChildItem $roots -Filter 'Palverse-Agent-win*.exe' -Recurse -Depth 2 -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1 -ExpandProperty FullName
}
$programs = @()
if ($ExePath -and (Test-Path $ExePath)) { Ok "app: $ExePath"; $programs += (Resolve-Path $ExePath).Path }
else { Warn 'app exe not found; pass -ExePath "C:\path\Palverse-Agent-win-x64.exe".' }
# every user's runtime (the script may run as a different admin account than the person using the PC)
$runtimes = Get-ChildItem 'C:\Users\*\AppData\Local\Palverse Agent\Runtime\*\python*.exe' -ErrorAction SilentlyContinue
foreach ($p in $runtimes) { Ok "bundled Python: $($p.FullName)"; $programs += $p.FullName }
if (-not $runtimes) { Warn 'bundled Python not unpacked yet: open Palverse Agent once, then run this script again.' }

if ($CheckOnly) { Say "`nCheck only: nothing changed." 'Cyan'; exit [int](-not $netOk) }

# ---------------------------------------------------------------- 3. allow it
Say "`n3. Allow" 'Cyan'
# download block (Mark of the Web) that makes SmartScreen stop the unsigned exe
if ($ExePath -and (Test-Path $ExePath)) { Unblock-File $ExePath; Ok 'removed the download block (SmartScreen)' }

# Windows Firewall: outgoing HTTPS for the app and its Python. Old Palverse rules are replaced.
Get-NetFirewallRule -DisplayName "$RulePrefix*" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
foreach ($prog in ($programs | Select-Object -Unique)) {
    $name = "$RulePrefix - $([IO.Path]::GetFileName($prog)) - $([IO.Path]::GetFileName([IO.Path]::GetDirectoryName($prog)))"
    New-NetFirewallRule -DisplayName $name -Direction Outbound -Program $prog -Protocol TCP -RemotePort 443 -Action Allow -Profile Any | Out-Null
    Ok "firewall: outgoing 443 allowed for $prog"
}
$blockOut = Get-NetFirewallProfile | Where-Object { $_.Enabled -and $_.DefaultOutboundAction -eq 'Block' }
if ($blockOut) { Say "        outgoing traffic is blocked by default on: $(($blockOut.Name) -join ', ') (the rules above cover the agent)" }

# Microsoft Defender: exclude the app and its runtime so the unsigned exe and its Python are not quarantined
if (-not $NoDefender -and (Get-Command Add-MpPreference -ErrorAction SilentlyContinue)) {
    $paths = @()
    if ($ExePath -and (Test-Path $ExePath)) { $paths += (Resolve-Path $ExePath).Path }
    $paths += Get-ChildItem 'C:\Users\*\AppData\Local\Palverse Agent' -Directory -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }
    foreach ($p in $paths) { try { Add-MpPreference -ExclusionPath $p; Ok "Defender exclusion: $p" } catch { Warn "Defender exclusion failed for ${p}: $($_.Exception.Message) (managed by company policy?)" } }
    if (-not $paths) { Warn 'no path to exclude yet; open the app once and run again.' }
}

# Proxy for the agent: a user environment variable the agent's Python reads at start
if ($Proxy) {
    [Environment]::SetEnvironmentVariable('HTTPS_PROXY', $Proxy, 'User')
    [Environment]::SetEnvironmentVariable('HTTP_PROXY', $Proxy, 'User')
    [Environment]::SetEnvironmentVariable('NO_PROXY', 'localhost,127.0.0.1', 'User')
    Ok "HTTPS_PROXY=$Proxy for this user (quit and reopen Palverse Agent to use it)"
    $console = (Get-CimInstance Win32_ComputerSystem).UserName
    if ($console -and $env:USERNAME -ne $console.Split('\')[-1]) { Warn 'the proxy was set for the admin account running this script; run it once more in the PC user''s own session with -Proxy.' }
}

Say "`nDone. Quit Palverse Agent from the tray, open it again, and check Computers in Palverse shows it Online." 'Cyan'
if (-not $netOk) { Say 'The network checks failed above: those need IT to allow outgoing HTTPS to palverse.io and agent.palverse.io.' 'Yellow' }
