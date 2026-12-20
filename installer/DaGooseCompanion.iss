; Inno Setup 6 installer script for Da Goose Companion.
; Build after PyInstaller:  iscc installer\DaGooseCompanion.iss
; Output: installer\Output\DaGooseCompanion-Setup-<version>.exe
; Keep MyAppVersion in sync with da_goose/__init__.py __version__.

#define MyAppName "Da Goose Companion"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "DaGoose"
#define MyAppExeName "DaGooseCompanion.exe"
#define MyAppId "{{8E2C0A1E-5D8B-4E4F-9C1A-7F3B7A2D9C41}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL=https://github.com/Belal-ElKhayat/Da-Goose-Companion
AppSupportURL=https://github.com/Belal-ElKhayat/Da-Goose-Companion/issues
AppUpdatesURL=https://github.com/Belal-ElKhayat/Da-Goose-Companion/releases/latest
DefaultDirName={autopf}\DaGooseCompanion
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=Output
OutputBaseFilename=DaGooseCompanion-Setup-{#MyAppVersion}
SetupIconFile=..\assets\da_goose.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
InfoBeforeFile=..\PRIVACY.md

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"
Name: "startup"; Description: "Start {#MyAppName} when I sign in to Windows"; GroupDescription: "Startup:"; Flags: unchecked

[Files]
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\PRIVACY.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\CHANGELOG.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "DaGooseCompanion"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: startup

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; Nothing to run: the app is a single EXE and stops cleanly from its tray menu.

; Settings, logs and the DPAPI-encrypted API key live in %APPDATA%\DaGooseCompanion.
; They are intentionally left in place on uninstall so users do not lose their
; preferences by accident. Delete that folder manually to remove all local data.
