; DocRedact - Windows installer for users outside the office (Inno Setup 6).
; Built on GitHub Actions (.github/workflows/release.yml):
;   iscc /DAppVersion=0.0.19 installer\DocRedact.iss
; Inputs (created by the workflow, never committed):
;   dist\DocRedact\             PyInstaller output (MarcusRedact.spec)
;   dist\DocRedact\tesseract\   Tesseract OCR + tessdata\heb.traineddata (copied in by CI)
;
; Contains NO secrets and NO settings: no .env, no API keys, no client data, no office
; config. Each user enters their own keys in the app (Settings). Per-user install
; (no admin) into %LOCALAPPDATA%\Programs\DocRedact, so the in-app updater can
; replace the files without elevation.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F2B7C1E-4E0A-4C47-9B7D-5A1D2C3E4F70}
AppName=DocRedact
AppVersion={#AppVersion}
AppVerName=DocRedact {#AppVersion}
AppPublisher=DocRedact
AppPublisherURL=https://github.com/PointStarIL/local_redact
DefaultDirName={localappdata}\Programs\DocRedact
DefaultGroupName=DocRedact
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=DocRedact-Setup
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\DocRedact.exe
UninstallDisplayName=DocRedact
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force

[Languages]
Name: "hebrew"; MessagesFile: "compiler:Languages\Hebrew.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\DocRedact\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "runpod-guide.html"; DestDir: "{app}\docs"; Flags: ignoreversion

[Icons]
; Shortcut names are Hebrew on purpose (this file is UTF-8 with BOM).
Name: "{group}\השחרת מסמכים"; Filename: "{app}\DocRedact.exe"
Name: "{group}\איך פותחים חשבון RunPod"; Filename: "{app}\docs\runpod-guide.html"
Name: "{group}\{cm:UninstallProgram,DocRedact}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\השחרת מסמכים"; Filename: "{app}\DocRedact.exe"; Tasks: desktopicon
Name: "{userdesktop}\איך פותחים חשבון RunPod"; Filename: "{app}\docs\runpod-guide.html"; Tasks: desktopicon

[Run]
Filename: "{app}\DocRedact.exe"; Description: "{cm:LaunchProgram,השחרת מסמכים}"; Flags: nowait postinstall skipifsilent

; User data (%APPDATA%\MarcusRedact, internal folder name kept: settings, keys, client cards, jobs) is left in
; place on uninstall on purpose: it may hold encrypted client cards.
