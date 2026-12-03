# Установка DIY Stream Deck: Python, .venv, библиотеки, проверка импортов, инструменты прошивки, плата, ярлык.
# Повторный запуск безопасен. Ключи: -Yes (на все вопросы «да»), -NoShortcut (без ярлыка).
# Служебные: -ShortcutFolder <папка> (ярлык не на рабочий стол), -DryRunInstall (только печатать команды установки Python и инструментов прошивки).
param([switch]$Yes, [switch]$NoShortcut, [string]$ShortcutFolder = "", [switch]$DryRunInstall)

$PythonVersion = "3.13.7"                  # версия Python для запасного установщика python.org — менять только здесь
$PythonWingetId = "Python.Python.3.13"     # то же для winget (должна совпадать по major.minor)
$MinPython = [version]"3.10"
$ArduinoCliVersion = "1.6.0"               # версия arduino-cli (zip с downloads.arduino.cc) — менять только здесь
$ArduinoPicoVersion = "6.4.0"              # версия ядра rp2040:rp2040 (arduino-pico)
$RpUrl = "https://github.com/earlephilhower/arduino-pico/releases/download/global/package_rp2040_index.json"

$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = "utf-8"
$Root = $PSScriptRoot
Set-Location $Root
$Venv = Join-Path $Root ".venv"
$VenvPy = Join-Path $Venv "Scripts\python.exe"
$report = [ordered]@{}
$ToolsDir = Join-Path $env:LOCALAPPDATA "DIYStreamDeck\arduino"   # тот же путь, что TOOLS_DIR в app/firmware.py

function Ask($question) {
    if ($Yes) { Write-Host "$question [Y/N] Y (-Yes)"; return $true }
    $a = Read-Host "$question [Y/N]"
    return ($a -match '^(y|д)')
}
function Fail($msg) { Write-Host "✘ $msg" -ForegroundColor Red; exit 1 }
$AccessHint = "Если ошибка доступа к файлам — перенесите папку проекта из iCloud/OneDrive в обычную папку."
function Step($msg) { Write-Host ""; Write-Host "== $msg" -ForegroundColor Cyan }

# Запуск Python-кода через временный .py (передача кода через -c ломает кавычки в Windows PowerShell 5.1).
# Возвращает вывод (stdout+stderr), код выхода — в $LASTEXITCODE.
function Run-Py($code, [string[]]$PyArgs) {
    $base = [IO.Path]::GetTempFileName()
    $tmp = [IO.Path]::ChangeExtension($base, ".py")
    try {
        [IO.File]::WriteAllText($tmp, $code, (New-Object Text.UTF8Encoding $false))
        & $VenvPy $tmp @PyArgs 2>&1
    } finally {
        Remove-Item $tmp, $base -Force -ErrorAction SilentlyContinue
    }
}

# .venv живой, только если его python запускается и в нём работает pip.
function Test-Venv {
    if (-not (Test-Path $VenvPy)) { return $false }
    & $VenvPy -m pip --version *> $null
    return ($LASTEXITCODE -eq 0)
}

# Проверка кандидата: вывод --version должен начинаться с "Python 3" (заглушка Microsoft Store этого не даёт).
function Test-Py([string]$exe, [string[]]$pre) {
    try {
        $out = & $exe @pre --version 2>&1 | Out-String
        if ($LASTEXITCODE -eq 0 -and $out.Trim() -match '^Python 3\.(\d+)') { return $out.Trim() }
    } catch { }
    return $null
}

# Ищет системный Python: py -3, python, затем прямые пути. Возвращает @{Cmd=...; Args=...; Version=...} или $null.
function Find-Python {
    $ver = [version]$PythonVersion
    $dir = "Python$($ver.Major)$($ver.Minor)"
    $cands = @(
        @{ Cmd = "py"; Args = @("-3") },
        @{ Cmd = "python"; Args = @() },
        @{ Cmd = "$env:LOCALAPPDATA\Programs\Python\Launcher\py.exe"; Args = @("-3") },
        @{ Cmd = "$env:LOCALAPPDATA\Programs\Python\$dir\python.exe"; Args = @() }
    )
    foreach ($c in $cands) {
        $v = Test-Py $c.Cmd $c.Args
        if ($v) { return @{ Cmd = $c.Cmd; Args = $c.Args; Version = $v } }
    }
    return $null
}

function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
}

# Установка Python: winget, при неудаче — установщик с python.org. Возвращает $true при успехе.
function Install-Python {
    $wingetArgs = @("install", "-e", "--id", $PythonWingetId, "--scope", "user",
        "--accept-package-agreements", "--accept-source-agreements", "--silent")
    $url = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-amd64.exe"
    $installer = Join-Path $env:TEMP "python-$PythonVersion-amd64.exe"
    $instArgs = @("/quiet", "InstallAllUsers=0", "PrependPath=1", "Include_launcher=1", "Include_test=0")
    $hasWinget = [bool](Get-Command winget -ErrorAction SilentlyContinue)

    if ($DryRunInstall) {
        if ($hasWinget) { Write-Host "[dry-run] winget $($wingetArgs -join ' ')" }
        else { Write-Host "[dry-run] winget не найден" }
        Write-Host "[dry-run] запасной путь: Invoke-WebRequest -Uri $url -OutFile $installer"
        Write-Host "[dry-run] Start-Process -FilePath $installer -ArgumentList '$($instArgs -join ' ')' -Wait -PassThru"
        return [bool]$false
    }

    if ($hasWinget) {
        Write-Host "Устанавливаю Python через winget ($PythonWingetId) ..."
        & winget @wingetArgs | Out-Host
        $wc = $LASTEXITCODE
        if ($wc -eq 0) { return [bool]$true }
        Write-Host "! winget завершился с кодом $wc" -ForegroundColor Yellow
        Refresh-Path
        if (Find-Python) { return [bool]$true }
        Write-Host "пробую установщик с python.org" -ForegroundColor Yellow
    } else {
        Write-Host "winget не найден, пробую установщик с python.org"
    }
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $ProgressPreference = 'SilentlyContinue'
        Write-Host "Скачиваю $url ..."
        Invoke-WebRequest -Uri $url -OutFile $installer -UseBasicParsing
        Write-Host "Запускаю установщик (тихо, только для текущего пользователя) ..."
        $p = Start-Process -FilePath $installer -ArgumentList $instArgs -Wait -PassThru
        # 0 — успех, 3010 — нужна перезагрузка, 1638 — уже стоит другая версия; дальше всё равно ищем Python
        if (@(0, 3010, 1638) -notcontains $p.ExitCode) { Write-Host "! установщик Python завершился с кодом $($p.ExitCode)" -ForegroundColor Yellow }
        return [bool]$true
    } catch {
        Write-Host "✘ не удалось скачать/запустить установщик: $_" -ForegroundColor Red
        return [bool]$false
    } finally {
        Remove-Item $installer -Force -ErrorAction SilentlyContinue
    }
}

# --- a. Python ---
Step "1. Python"
$py = Find-Python
$venvOk = Test-Venv
$needInstall = $false
if (-not $py) {
    Write-Host "Python не найден."
    $needInstall = -not $venvOk
} else {
    $m = [regex]::Match($py.Version, 'Python (\d+\.\d+)')
    if ([version]$m.Groups[1].Value -lt $MinPython) {
        Write-Host "Найден $($py.Version), нужен Python $MinPython или новее." -ForegroundColor Yellow
        $needInstall = -not $venvOk
        $py = $null
    }
}
if ($needInstall) {
    if (-not (Ask "Установить Python ${PythonVersion}?")) { Fail "Без Python продолжить нельзя." }
    $ok = Install-Python
    if ($DryRunInstall) { Write-Host "[dry-run] установка пропущена, выхожу."; exit 0 }
    Refresh-Path
    $py = Find-Python
    if (-not $py) {
        if (-not $ok) { Fail "Не удалось установить Python. Установите его вручную с python.org (галочка Add to PATH) и запустите setup.bat снова." }
        Fail "Python установлен, но не найден. Закройте окно и запустите setup.bat ещё раз."
    }
}
if ($py) { Write-Host "✔ $($py.Version)" }
$report["Python"] = [bool]$py -or $venvOk

# --- b. .venv ---
Step "2. Виртуальное окружение .venv"
if ($venvOk) { Write-Host "✔ .venv уже есть" }
else {
    if (Test-Path $Venv) { Write-Host ".venv повреждён, пересоздаю (--clear) ..." } else { Write-Host "Создаю .venv ..." }
    & $py.Cmd @($py.Args) -m venv --clear $Venv | Out-Host
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $VenvPy)) { Fail "не удалось создать .venv. $AccessHint" }
    Write-Host "✔ .venv создан"
}
$report[".venv"] = $true

# --- c. pip ---
Step "3. Библиотеки (pip)"
& $VenvPy -m pip install --upgrade pip --quiet --disable-pip-version-check
if ($LASTEXITCODE -ne 0) { Write-Host "! pip не обновился (не критично, нужен интернет)" -ForegroundColor Yellow }
& $VenvPy -m pip install -r (Join-Path $Root "app\requirements.txt") --disable-pip-version-check
if ($LASTEXITCODE -ne 0) { Fail "не удалось установить библиотеки из app\requirements.txt. Проверьте интернет и запустите setup.bat снова. $AccessHint" }
Write-Host "✔ библиотеки установлены"
$report["Библиотеки"] = $true

# --- d. импорты ---
Step "4. Проверка импортов"
$allImports = $true
foreach ($m in "serial", "winrt.windows.media.control", "PySide6.QtWidgets") {
    $err = & $VenvPy -c "import $m" 2>&1 | Select-Object -Last 1
    if ($LASTEXITCODE -eq 0) { Write-Host "✔ $m" -ForegroundColor Green }
    else {
        Write-Host "✘ $m" -ForegroundColor Red
        if ($err) { Write-Host "    $err" -ForegroundColor Red }
        if ("$err" -match "DLL load failed") { Write-Host "    Установите Microsoft Visual C++ Redistributable x64: https://aka.ms/vs/17/release/vc_redist.x64.exe" -ForegroundColor Yellow }
        $allImports = $false
    }
}
$report["Импорт модулей"] = $allImports

# --- e. инструменты прошивки ---
Step "5. Инструменты прошивки"
$FlashCli = Join-Path $ToolsDir "arduino-cli.exe"
$FlashYaml = Join-Path $ToolsDir "arduino-cli.yaml"

function Test-FlashTools {
    if (-not (Test-Path $FlashCli) -or -not (Test-Path $FlashYaml)) { return $false }
    $list = & $FlashCli --config-file $FlashYaml core list 2>&1 | Out-String
    $code = $LASTEXITCODE
    return ($code -eq 0 -and $list -match 'rp2040:rp2040')
}

# Возвращает $true при успехе; при ошибке печатает причину (скрипт при этом идёт дальше).
function Install-FlashTools {
    $zipUrl = "https://downloads.arduino.cc/arduino-cli/arduino-cli_${ArduinoCliVersion}_Windows_64bit.zip"
    $zip = Join-Path $env:TEMP "arduino-cli_${ArduinoCliVersion}.zip"
    $cfg = @("--config-file", $FlashYaml)
    $q = $ToolsDir.Replace("'", "''")      # апострофы в путях удваиваются (YAML, одинарные кавычки)
    $yaml = @"
directories:
  data: '$q\data'
  downloads: '$q\downloads'
  user: '$q\user'
board_manager:
  additional_urls:
    - $RpUrl
"@
    if ($DryRunInstall) {
        Write-Host "[dry-run] Invoke-WebRequest -Uri $zipUrl -OutFile $zip"
        Write-Host "[dry-run] Expand-Archive -Path $zip -DestinationPath $ToolsDir -Force"
        Write-Host "[dry-run] запись ${FlashYaml}:"
        Write-Host $yaml
        Write-Host "[dry-run] $FlashCli $($cfg -join ' ') core update-index"
        Write-Host "[dry-run] $FlashCli $($cfg -join ' ') core install rp2040:rp2040@$ArduinoPicoVersion"
        return $false
    }
    try {
        New-Item -ItemType Directory -Force -Path $ToolsDir | Out-Null
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $ProgressPreference = 'SilentlyContinue'
        if (-not (Test-Path $FlashCli)) {
            Write-Host "Скачиваю arduino-cli $ArduinoCliVersion ..."
            Invoke-WebRequest -Uri $zipUrl -OutFile $zip -UseBasicParsing
            Expand-Archive -Path $zip -DestinationPath $ToolsDir -Force
        }
        if (-not (Test-Path $FlashCli)) { throw "arduino-cli.exe не появился в $ToolsDir" }
        [IO.File]::WriteAllText($FlashYaml, $yaml, (New-Object Text.UTF8Encoding $false))
        Write-Host "Обновляю список плат ..."
        & $FlashCli @cfg core update-index | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "core update-index завершился с кодом $LASTEXITCODE" }
        Write-Host "Устанавливаю ядро arduino-pico $ArduinoPicoVersion (долго, ~300 МБ) ..."
        & $FlashCli @cfg core install "rp2040:rp2040@$ArduinoPicoVersion" | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "core install завершился с кодом $LASTEXITCODE" }
        return (Test-FlashTools)
    } catch {
        Write-Host "✘ не удалось установить инструменты прошивки: $_" -ForegroundColor Red
        Write-Host "  Нужен интернет. Запустите setup.bat ещё раз — установка продолжится." -ForegroundColor Yellow
        return $false
    } finally {
        Remove-Item $zip -Force -ErrorAction SilentlyContinue
    }
}

if (Test-FlashTools) { Write-Host "✔ инструменты прошивки уже установлены ($ToolsDir)" -ForegroundColor Green; $report["Инструменты прошивки"] = $true }
elseif (Ask "Установить инструменты прошивки (arduino-cli + ядро arduino-pico, ~300 МБ, 5–15 минут)? Нужны, чтобы прошивать плату из программы") {
    $okTools = [bool](Install-FlashTools | Select-Object -Last 1)
    if ($DryRunInstall) { $report["Инструменты прошивки"] = $null }
    elseif ($okTools) { Write-Host "✔ инструменты прошивки установлены" -ForegroundColor Green; $report["Инструменты прошивки"] = $true }
    else { $report["Инструменты прошивки"] = $false }
} else { Write-Host "пропущено"; $report["Инструменты прошивки"] = $null }

# --- f. плата ---
Step "6. Поиск платы"
$AppDir = Join-Path $Root "app"
$findCode = @'
import sys
sys.path.insert(0, sys.argv[1])
from serial.tools import list_ports
from device import PICO_USB_IDS
for p in list_ports.comports():
    for vid, pid in PICO_USB_IDS:
        if p.vid == vid and (pid is None or p.pid == pid):
            print(p.device); break
'@
$ports = @(Run-Py $findCode @($AppDir) | Where-Object { $_ -is [string] -and $_ })
if ($ports.Count -gt 0) { Write-Host "✔ плата найдена: $($ports -join ', ')" -ForegroundColor Green }
else { Write-Host "✘ плата не найдена — подключите и проверьте кабель" -ForegroundColor Yellow }
$report["Плата (COM-порт)"] = ($ports.Count -gt 0)

# --- g. ярлык ---
Step "7. Ярлык на рабочем столе"
if ($NoShortcut) { Write-Host "пропущено (-NoShortcut)"; $report["Ярлык"] = $null }
elseif (Ask "Создать ярлык на рабочем столе?") {
    $lnkCode = @'
import sys, os
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import system
folder = Path(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] else None
icon = None
try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication([])
    from gui.settings_page import ensure_icon
    icon = ensure_icon()
except Exception as e:
    print("иконка недоступна:", e, file=sys.stderr)
print(system.create_desktop_shortcut(icon, folder=folder))
'@
    if ($ShortcutFolder) { New-Item -ItemType Directory -Force -Path $ShortcutFolder | Out-Null }
    $out = Run-Py $lnkCode @($AppDir, $ShortcutFolder)
    if ($LASTEXITCODE -eq 0) { Write-Host "✔ ярлык: $($out | Select-Object -Last 1)" -ForegroundColor Green; $report["Ярлык"] = $true }
    else { Write-Host "✘ ярлык не создан: $out" -ForegroundColor Red; $report["Ярлык"] = $false }
} else { Write-Host "пропущено"; $report["Ярлык"] = $null }

# --- h. итог ---
Step "Итог"
foreach ($k in $report.Keys) {
    $v = $report[$k]
    if ($v -eq $true) { Write-Host ("  ✔ " + $k) -ForegroundColor Green }
    elseif ($v -eq $false) { Write-Host ("  ✘ " + $k + " — не хватает") -ForegroundColor Red }
    else { Write-Host ("  - " + $k + " — пропущено") }
}
Write-Host ""
Write-Host "Запуск: ярлык «Стримдек» на рабочем столе или"
Write-Host "  .venv\Scripts\pythonw.exe app\main.py"
if (-not $allImports) { exit 1 }
exit 0
