; Installer di BeatSync per Windows (Inno Setup 6).
; Si compila su GitHub Actions dopo PyInstaller:  iscc /DAppVersion=0.6.0 installer\beatsync.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{8F6D3C2A-5B1E-4C7A-9E2F-0BEA7550C0DE}
AppName=BeatSync
AppVersion={#AppVersion}
AppVerName=BeatSync {#AppVersion}
AppPublisher=BeatSync
AppPublisherURL=https://github.com/paolopapinutto-rgb/BeatSync
AppUpdatesURL=https://github.com/paolopapinutto-rgb/BeatSync/releases
DefaultDirName={localappdata}\Programs\BeatSync
DefaultGroupName=BeatSync
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\installer_out
OutputBaseFilename=BeatSync_Setup
SetupIconFile=..\beatsync.ico
UninstallDisplayIcon={app}\BeatSync.exe
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\BeatSync\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\LEGGIMI.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\BeatSync_Guida.pdf"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]
; versione precedente installata: si tolgono i file vecchi della cartella _internal
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{group}\BeatSync"; Filename: "{app}\BeatSync.exe"
Name: "{group}\Guida di BeatSync"; Filename: "{app}\BeatSync_Guida.pdf"
Name: "{group}\Disinstalla BeatSync"; Filename: "{uninstallexe}"
Name: "{userdesktop}\BeatSync"; Filename: "{app}\BeatSync.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\BeatSync.exe"; Description: "{cm:LaunchProgram,BeatSync}"; Flags: nowait postinstall skipifsilent
