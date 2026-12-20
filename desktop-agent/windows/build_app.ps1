param(
    [ValidateSet('win-x64', 'win-arm64')]
    [string] $Runtime = 'win-x64'
)

$ErrorActionPreference = 'Stop'
$dist = Join-Path (Split-Path -Parent $PSScriptRoot) 'dist'
$destination = Join-Path $dist "Palverse-Agent-$Runtime.exe"
$staging = Join-Path ([IO.Path]::GetTempPath()) ("palverse-agent-" + [guid]::NewGuid())

# Python.org release files and published SHA-256 checksums.
$pythonVersion = '3.14.11'
$pythonPackages = @{
    'win-x64'   = @{ Arch = 'amd64'; SHA256 = '52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964' }
    'win-arm64' = @{ Arch = 'arm64'; SHA256 = 'e3468b4af2bec7dd6390a271f347213b1a18658b0bf33a9d2b73554a2fba536e' }
}
$package = $pythonPackages[$Runtime]

try {
    New-Item -ItemType Directory -Path $staging -Force | Out-Null
    $pythonZip = Join-Path $staging 'python.zip'
    $pythonUrl = "https://www.python.org/ftp/python/$pythonVersion/python-$pythonVersion-embed-$($package.Arch).zip"
    Invoke-WebRequest -Uri $pythonUrl -OutFile $pythonZip -UseBasicParsing
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $pythonZip).Hash -ne $package.SHA256) {
        throw "The downloaded Python runtime failed its SHA-256 check."
    }

    # Package pinned WebRTC wheels in the isolated embedded interpreter.
    python (Join-Path $PSScriptRoot 'rtc_pack.py') $pythonZip $package.Arch
    if ($LASTEXITCODE -ne 0) { throw 'WebRTC packaging failed' }

    $publish = Join-Path $staging 'publish'
    dotnet publish (Join-Path $PSScriptRoot 'PalverseAgent.csproj') -c Release -r $Runtime --self-contained true `
        "-p:PythonRuntimeZip=$pythonZip" -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true `
        -p:DebugType=None -o $publish
    if ($LASTEXITCODE -ne 0) { throw "dotnet publish failed ($LASTEXITCODE)" }

    New-Item -ItemType Directory -Path $dist -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $publish 'Palverse Agent.exe') -Destination $destination -Force
    # The version this exe carries, for the deploy script's update manifest (agent-latest.json).
    $agent = Get-Content -LiteralPath (Join-Path (Split-Path -Parent $PSScriptRoot) 'palverse_agent.py') -Raw -Encoding UTF8
    if ($agent -notmatch "(?m)^VERSION = '([0-9.]+)'") { throw 'VERSION not found in palverse_agent.py' }
    [IO.File]::WriteAllText("$destination.version", $Matches[1])
    Write-Output $destination
} finally {
    if (Test-Path -LiteralPath $staging) { Remove-Item -LiteralPath $staging -Recurse -Force }
}
