; MarcusRedact - Windows installer for users outside the office (Inno Setup 6).
; Built on GitHub Actions (.github/workflows/release.yml):
;   iscc /DAppVersion=0.0.19 installer\MarcusRedact.iss
; Inputs (created by the workflow, never committed):
;   dist\MarcusRedact\             PyInstaller output (MarcusRedact.spec)
;   dist\MarcusRedact\tesseract\   Tesseract OCR + tessdata\heb.traineddata (copied in by CI)
;
; Contains NO secrets and NO settings: no .env, no API keys, no client data, no office
; config. Each user enters their own keys in the app (Settings). Per-user install
; (no admin) into %LOCALAPPDATA%\Programs\MarcusRedact, so the in-app updater can
; replace the files without elevation.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F2B7C1E-4E0A-4C47-9B7D-5A1D2C3E4F70}
AppName=MarcusRedact
AppVersion={#AppVersion}
AppVerName=MarcusRedact {#AppVersion}
AppPublisher=MarcusRedact
AppPublisherURL=https://github.com/PointStarIL/local_redact
DefaultDirName={localappdata}\Programs\MarcusRedact
DefaultGroupName=MarcusRedact
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=MarcusRedact-Setup
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\MarcusRedact.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "hebrew"; MessagesFile: "compiler:Languages\Hebrew.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\MarcusRedact\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\MarcusRedact"; Filename: "{app}\MarcusRedact.exe"
Name: "{group}\{cm:UninstallProgram,MarcusRedact}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\MarcusRedact"; Filename: "{app}\MarcusRedact.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MarcusRedact.exe"; Description: "{cm:LaunchProgram,MarcusRedact}"; Flags: nowait postinstall skipifsilent

; User data (%APPDATA%\MarcusRedact: settings, keys, client cards, jobs) is left in
; place on uninstall on purpose: it may hold encrypted client cards.
