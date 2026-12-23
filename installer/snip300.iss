; Snip300 setup program (Inno Setup 7). Build: build_setup.bat -> dist\Snip300-Setup-v<version>.exe
; Installs for the current user, without administrator rights.
#define AppVersion "1.3.1"
#ifndef AppName
  #define AppName "Snip300"
  #define AppGuid "{{B7C1E4A2-5D3F-4E86-9A70-3C2F18D6E300}"
#endif

[Setup]
AppId={#AppGuid}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Sinem Guntepe
AppPublisherURL=https://github.com/sinemguntepe/Snip300
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SourceDir=..
OutputDir=dist
OutputBaseFilename={#AppName}-Setup-v{#AppVersion}
SetupIconFile=assets\snip300.ico
UninstallDisplayIcon={app}\Snip300.exe
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
; libraries of an earlier version
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\Snip300\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "installer\THIRD_PARTY_NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "installer\licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\Snip300.exe"; AppUserModelID: "Snip300.App"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Snip300.exe"; AppUserModelID: "Snip300.App"; Tasks: desktopicon

[Run]
Filename: "{app}\Snip300.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
