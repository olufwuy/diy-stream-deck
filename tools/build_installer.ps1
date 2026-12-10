# Установщик: dist\DIYStreamDeck-Setup.exe (сначала собирает программу через build_exe.ps1, затем Inno Setup).
# Дополнительные ключи ISCC (например /DAppName=...) можно передать аргументами - для пробных сборок.
$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
function Fail($msg) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }

$candidates = @(
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
    (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
    (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
)
$Iscc = $candidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
if (-not $Iscc) { Fail "Inno Setup 6 (ISCC.exe) not found. Install it: winget install JRSoftware.InnoSetup" }

& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build_exe.ps1")
if ($LASTEXITCODE -ne 0) { Fail "build_exe.ps1 failed" }

$init = Get-Content -LiteralPath (Join-Path $Root "app\gui\__init__.py") -Raw
if ($init -notmatch 'APP_VERSION = "([^"]+)"') { Fail "APP_VERSION not found in app\gui\__init__.py" }
& $Iscc "/DAppVersion=$($Matches[1])" @args (Join-Path $Root "installer\streamdeck.iss")
if ($LASTEXITCODE -ne 0) { Fail "ISCC failed ($LASTEXITCODE)" }

$setup = Get-ChildItem -LiteralPath (Join-Path $Root "dist") -Filter "*-Setup.exe" | Sort-Object LastWriteTime | Select-Object -Last 1
Write-Host ("Done: {0:N1} MB -> {1}" -f ($setup.Length / 1MB), $setup.FullName) -ForegroundColor Green
