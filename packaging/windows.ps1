# Build the Windows installer on a Windows computer.
# In PowerShell, from the folder of the project:
#   powershell -ExecutionPolicy Bypass -File packaging\windows.ps1
# Needs uv (https://docs.astral.sh/uv/) and, for the installer, Inno Setup 6
# (https://jrsoftware.org/isdl.php). Without Inno Setup it makes a .zip file instead.
param([switch]$SkipTests)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)

function Invoke-Step([string]$Name, [scriptblock]$Command) {
    Write-Host "== $Name"
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$Name failed" }
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw "uv is not installed, see https://docs.astral.sh/uv/"
}
Invoke-Step "Install the packages" { uv sync --locked }
if (-not $SkipTests) { Invoke-Step "Test" { uv run pytest -q } }
Invoke-Step "Prepare" { uv run python packaging/prepare.py }
Invoke-Step "Build the program" {
    uv run pyinstaller packaging/normia.spec --noconfirm --log-level WARN
}

Write-Host "== Test the program"
$folder = Join-Path ([IO.Path]::GetTempPath()) "normia-self-test"
$run = Start-Process "dist\normia\normia.exe" "--self-test `"$folder`"" -Wait -PassThru
Get-Content (Join-Path $folder "result.txt")
if ($run.ExitCode -ne 0) { throw "The program does not work, see the text above" }

$version = (Get-Content "packaging\generated\version.txt" -Raw).Trim()
New-Item -ItemType Directory -Force "installers" | Out-Null
$compiler = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($compiler) {
    Invoke-Step "Make the installer" { & $compiler "/Qp" "/DVersion=$version" "packaging\windows.iss" }
} else {
    Write-Host "== Inno Setup was not found, so a .zip file is made"
    Compress-Archive "dist\normia" "installers\normia-$version-windows.zip" -Force
}
Write-Host "== Done"
Get-ChildItem "installers"
