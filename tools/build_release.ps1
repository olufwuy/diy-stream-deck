# Сборка «чистой» папки для установки на другой ПК: dist\DIYStreamDeck (только нужное для setup.bat и работы).
# Ключ -Zip — дополнительно dist\DIYStreamDeck.zip.
param([switch]$Zip)
$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Dist = Join-Path $Root "dist"
$Out = Join-Path $Dist "DIYStreamDeck"
$Warnings = @()

function Fail($msg) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }

# 1. Проверяем дефолтный конфиг парсером проекта.
$ReleaseConfig = Join-Path $Root "release\config.json"
if (-not (Test-Path -LiteralPath $ReleaseConfig)) { Fail "release\config.json not found" }
$Py = (Get-Command py -ErrorAction SilentlyContinue)
if (-not $Py) { $Py = Get-Command python -ErrorAction SilentlyContinue }
if (-not $Py) { Fail "Python not found (py / python)" }
$check = "import sys; sys.path.insert(0, sys.argv[1]); from pathlib import Path; from config import load_config; load_config(Path(sys.argv[2])); print('ok')"
$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
$res = & $Py.Source -c $check (Join-Path $Root "app") $ReleaseConfig 2>&1 | Out-String
$code = $LASTEXITCODE
$ErrorActionPreference = $prevEap
if ($code -ne 0) { Fail "release\config.json failed the load_config check:`n$res" }
Write-Host "release\config.json: check passed"

# 2. Пересоздаём dist\DIYStreamDeck (удаляем только внутри dist).
if (Test-Path -LiteralPath $Out) {
    $item = Get-Item -LiteralPath $Out -Force
    if ($item.LinkType -in "Junction", "SymbolicLink") { Fail "$Out is a link (junction/symlink), delete it manually and run again" }
    $full = $item.FullName
    if (-not $full.StartsWith($Dist + "\", [StringComparison]::OrdinalIgnoreCase)) { Fail "unexpected path to delete: $full" }
    Remove-Item -LiteralPath $full -Recurse -Force
}
New-Item -ItemType Directory -Path $Out -Force | Out-Null

function Copy-To($rel, $srcFile) {
    $dst = Join-Path $Out $rel
    $dir = Split-Path $dst -Parent
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    Copy-Item -LiteralPath $srcFile -Destination $dst -Force
}
function Copy-Glob($relDir, $filter, $exclude = $null) {
    $src = Join-Path $Root $relDir
    Get-ChildItem -LiteralPath $src -Filter $filter -File | Where-Object { -not $exclude -or $_.Name -notlike $exclude } |
        ForEach-Object { Copy-To (Join-Path $relDir $_.Name) $_.FullName }
}

# 3. Копируем состав.
foreach ($f in "setup.bat", "setup.ps1") { Copy-To $f (Join-Path $Root $f) }
Copy-Glob "app" "*.py" "test_*.py"
Copy-To "app\requirements.txt" (Join-Path $Root "app\requirements.txt")
Copy-To "app\streamdeck.pyw" (Join-Path $Root "app\streamdeck.pyw")
Copy-Glob "app\gui" "*.py"
Copy-Glob "app\lang" "*.py"
Copy-Glob "app\gui\assets" "*.svg"
Copy-To "app\config.json" $ReleaseConfig
Copy-To "firmware\streamdeck\streamdeck.ino" (Join-Path $Root "firmware\streamdeck\streamdeck.ino")

$uf2 = Join-Path $Root "firmware\streamdeck.uf2"
if (Test-Path -LiteralPath $uf2) { Copy-To "firmware\streamdeck.uf2" $uf2 }
else { $Warnings += "firmware\streamdeck.uf2 not found - not included in the build" }
$readme = Join-Path $Root "README.md"
if (Test-Path -LiteralPath $readme) { Copy-To "README.md" $readme }
else { $Warnings += "README.md not found - not included in the build" }

# 4. Итог.
$files = Get-ChildItem -LiteralPath $Out -Recurse -File
Write-Host ""
$files | ForEach-Object { Write-Host ("  " + $_.FullName.Substring($Out.Length + 1)) }
$size = ($files | Measure-Object Length -Sum).Sum
Write-Host ""
Write-Host ("Done: {0} files, {1:N0} KB -> {2}" -f $files.Count, ($size / 1KB), $Out) -ForegroundColor Green

if ($Zip) {
    $zipPath = Join-Path $Dist "DIYStreamDeck.zip"
    if (Test-Path -LiteralPath $zipPath) { Remove-Item -LiteralPath $zipPath -Force }
    Compress-Archive -LiteralPath $Out -DestinationPath $zipPath
    Write-Host "Archive: $zipPath" -ForegroundColor Green
}
foreach ($w in $Warnings) { Write-Host "WARNING: $w" -ForegroundColor Yellow }
