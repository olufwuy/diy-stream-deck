# Сборка программы в папку PyInstaller (onedir, без консоли): dist\app\DIYStreamDeck\DIYStreamDeck.exe, затем --self-check.
# Окружение сборки: %LOCALAPPDATA%\DIYStreamDeck\build-venv (создаётся само). Установщик (Inno Setup) - отдельный шаг.
$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Dist = Join-Path $Root "dist"
$Work = Join-Path $Dist "build"
$OutRoot = Join-Path $Dist "app"
$Out = Join-Path $OutRoot "DIYStreamDeck"
$Venv = Join-Path ($env:LOCALAPPDATA) "DIYStreamDeck\build-venv"
$VenvPy = Join-Path $Venv "Scripts\python.exe"

function Fail($msg) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }
function Run($exe, $arguments) {
    & $exe @arguments
    if ($LASTEXITCODE -ne 0) { Fail "command failed ($LASTEXITCODE): $exe $($arguments -join ' ')" }
}

# 1. Дефолтный конфиг - парсером проекта (как в build_release.ps1).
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
if (-not (Test-Path -LiteralPath (Join-Path $Root "firmware\streamdeck.uf2"))) { Fail "firmware\streamdeck.uf2 not found" }

# 2. Окружение сборки.
if (-not (Test-Path -LiteralPath $VenvPy)) {
    Write-Host "Creating the build environment: $Venv"
    Run $Py.Source @("-m", "venv", $Venv)
    Run $VenvPy @("-m", "pip", "install", "-r", (Join-Path $Root "app\requirements.txt"), "pyinstaller==6.22.3")
}

# 3. Чистим только внутри dist.
foreach ($dir in $Work, $OutRoot) {
    if (Test-Path -LiteralPath $dir) {
        $item = Get-Item -LiteralPath $dir -Force
        if ($item.LinkType -in "Junction", "SymbolicLink") { Fail "$dir is a link (junction/symlink), delete it manually and run again" }
        if (-not $item.FullName.StartsWith($Dist + "\", [StringComparison]::OrdinalIgnoreCase)) { Fail "unexpected path to delete: $($item.FullName)" }
        Remove-Item -LiteralPath $item.FullName -Recurse -Force
    }
}
New-Item -ItemType Directory -Path $Work -Force | Out-Null

# 4. Иконка .ico из логотипа (как ensure_icon в settings_page.py).
$Ico = Join-Path $Work "streamdeck.ico"
$mkico = "import sys; sys.path.insert(0, sys.argv[1]); from PySide6.QtWidgets import QApplication; from gui import icons; app = QApplication([]); sys.exit(0 if icons.logo_icon().pixmap(256, 256).save(sys.argv[2], 'ICO') else 1)"
Run $VenvPy @("-c", $mkico, (Join-Path $Root "app"), $Ico)

# 5. Сборка. Личные config.json / settings.json / логи / test_*.py не попадают: берутся только импортируемые модули и перечисленные данные.
$App = Join-Path $Root "app"
$env:PYTHONPATH = $App     # collect-submodules ищет пакеты (lang) в подпроцессе, --paths ему не передаётся
Run $VenvPy @("-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onedir", "--name", "DIYStreamDeck",
    "--icon", $Ico, "--paths", $App, "--distpath", $OutRoot, "--workpath", $Work, "--specpath", $Work,
    "--collect-submodules", "lang", "--collect-submodules", "gui",
    "--hidden-import", "winrt.windows.media.control", "--hidden-import", "winrt.windows.foundation",
    "--add-data", "$(Join-Path $App 'gui\assets\check.svg');gui\assets",
    "--add-data", "$(Join-Path $App 'gui\assets\chevron.svg');gui\assets",
    "--add-data", "$(Join-Path $Root 'firmware\streamdeck.uf2');firmware",
    "--add-data", "${ReleaseConfig};release",
    (Join-Path $App "main.py"))

# 6. Проверка собранного exe (--self-check пишет результат в файл: консоли у программы нет).
$Exe = Join-Path $Out "DIYStreamDeck.exe"
if (-not (Test-Path -LiteralPath $Exe)) { Fail "DIYStreamDeck.exe was not built" }
$Report = Join-Path $Work "self-check.txt"
$proc = Start-Process -FilePath $Exe -ArgumentList @("--self-check", "`"$Report`"") -Wait -PassThru
$reportText = if (Test-Path -LiteralPath $Report) { Get-Content -LiteralPath $Report -Raw } else { "(no report file)" }
Write-Host $reportText
if ($proc.ExitCode -ne 0) { Fail "self-check failed (exit code $($proc.ExitCode))" }

$files = Get-ChildItem -LiteralPath $Out -Recurse -File
$size = ($files | Measure-Object Length -Sum).Sum
Write-Host ("Done: {0} files, {1:N1} MB -> {2}" -f $files.Count, ($size / 1MB), $Out) -ForegroundColor Green
