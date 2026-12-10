; Установщик DIY Stream Deck (Inno Setup 6): без прав администратора, в %LOCALAPPDATA%\Programs\DIYStreamDeck.
; Сборка: tools\build_installer.ps1 (сначала tools\build_exe.ps1). Значения ниже можно переопределить ключом ISCC /DИмя=значение —
; так делают пробную сборку с другими AppId/именем/mutex, чтобы не задеть настоящую установку.
#ifndef AppVersion
  #error AppVersion is not set: run tools\build_installer.ps1 (it takes APP_VERSION from app/gui/__init__.py)
#endif
#ifndef AppId
  #define AppId "{{6B0F5D1E-3C2A-4E7B-9A41-5D8E27C1F093}"
#endif
#ifndef AppName
  #define AppName "DIY Stream Deck"
#endif
#ifndef ShortcutName
  #define ShortcutName "DIY Stream Deck"      ; = system.SHORTCUT_NAME без .lnk, чтобы ярлык из программы не дублировался
#endif
#ifndef AppDirName
  #define AppDirName "DIYStreamDeck"
#endif
#ifndef Mutex
  #define Mutex "Local\DIYStreamDeck"         ; app/gui/single_instance.py MUTEX_NAME
#endif
#ifndef RunValueName
  #define RunValueName "DIYStreamDeck"        ; app/system.py RUN_NAME
#endif
#ifndef DataDir
  #define DataDir "{localappdata}\DIYStreamDeck"   ; папка данных программы (paths.DATA_DIR)
#endif
#ifndef OutName
  #define OutName "DIYStreamDeck-Setup"
#endif
#define ExeName "DIYStreamDeck.exe"
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"

[Setup]
AppId={#AppId}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=DIY Stream Deck
DefaultDirName={localappdata}\Programs\{#AppDirName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex={#Mutex}
UsePreviousTasks=no
OutputDir=..\dist
OutputBaseFilename={#OutName}
SetupIconFile=..\dist\build\streamdeck.ico
UninstallDisplayIcon={app}\{#ExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Messages]
english.SetupAppRunningError=%1 is running.%n%nThe window's close button only hides it in the tray. Quit it from the tray icon menu (Quit), then click OK to continue, or Cancel to exit.
russian.SetupAppRunningError=%1 запущена.%n%nКрестик окна лишь прячет программу в трей. Выйдите через меню значка в трее (Выход), затем нажмите «ОК», чтобы продолжить, или «Отмена».
english.UninstallAppRunningError=%1 is running.%n%nThe window's close button only hides it in the tray. Quit it from the tray icon menu (Quit), then click OK to continue, or Cancel to exit.
russian.UninstallAppRunningError=%1 запущена.%n%nКрестик окна лишь прячет программу в трей. Выйдите через меню значка в трее (Выход), затем нажмите «ОК», чтобы продолжить, или «Отмена».

[CustomMessages]
english.DesktopIcon=Create a desktop shortcut
russian.DesktopIcon=Создать ярлык на рабочем столе
english.Autostart=Start with Windows (in the tray)
russian.Autostart=Запускать вместе с Windows (в трее)
english.KeepData=Also delete your buttons and settings (config.json, settings.json, logs, backups)?%n%nChoose No to keep them for the next install.
russian.KeepData=Удалить также ваши кнопки и настройки (config.json, settings.json, журнал, резервные копии)?%n%nНажмите «Нет», чтобы сохранить их для следующей установки.

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"; Flags: checkedonce
Name: "autostart"; Description: "{cm:Autostart}"; Flags: unchecked checkedonce

[InstallDelete]
; Старые библиотеки при обновлении не копим. Данные пользователя (папка DataDir) установка не трогает.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\app\DIYStreamDeck\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#ShortcutName}"; Filename: "{app}\{#ExeName}"
Name: "{autodesktop}\{#ShortcutName}"; Filename: "{app}\{#ExeName}"; Tasks: desktopicon

[Registry]
; Ровно как system.launch_command(tray=True) в сборке: тогда галочка в настройках программы её видит.
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "{#RunValueName}"; ValueData: """{app}\{#ExeName}"" --tray"; Tasks: autostart

[Run]
Filename: "{app}\{#ExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure DeleteUserData;
var
  dir: String;
  found: TFindRec;
begin
  dir := ExpandConstant('{#DataDir}');
  DeleteFile(dir + '\config.json');
  DeleteFile(dir + '\config.json.tmp');
  DeleteFile(dir + '\settings.json');
  DeleteFile(dir + '\settings.json.tmp');
  DeleteFile(dir + '\streamdeck.ico');
  if FindFirst(dir + '\streamdeck.log*', found) then
  try
    repeat
      DeleteFile(dir + '\' + found.Name);
    until not FindNext(found);
  finally
    FindClose(found);
  end;
  DelTree(dir + '\backups', True, True, True);
  RemoveDir(dir);      { только если пуста: arduino и build-venv остаются }
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  value: String;
begin
  if CurUninstallStep <> usUninstall then Exit;
  { Автозапуск стираем, только если он указывает на наш exe (у владельца может стоять запись версии из исходников). }
  if RegQueryStringValue(HKCU, '{#RunKey}', '{#RunValueName}', value) and
     (Pos(Lowercase(ExpandConstant('{app}\{#ExeName}')), Lowercase(value)) > 0) then
    RegDeleteValue(HKCU, '{#RunKey}', '{#RunValueName}');
  if (not UninstallSilent) and
     (MsgBox(ExpandConstant('{cm:KeepData}'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES) then
    DeleteUserData;
end;
