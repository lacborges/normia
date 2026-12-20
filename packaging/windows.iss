; Inno Setup: ISCC.exe /DVersion=0.1.0 packaging\windows.iss
; Installs for the present user only, so no administrator is needed.
#ifndef Version
  #error Give the version with /DVersion=...
#endif

[Setup]
AppId={{7C0B6C0E-6C2B-4E0B-9A57-5E1D3C0A9F41}
AppName=normia
AppVersion={#Version}
AppPublisher=normia
DefaultDirName={autopf}\normia
DefaultGroupName=normia
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE
SetupIconFile=generated\normia.ico
UninstallDisplayIcon={app}\normia.exe
OutputDir=..\installers
OutputBaseFilename=normia-{#Version}-windows-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[InstallDelete]
; Files of an older version must not stay beside the new ones.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\normia\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\normia"; Filename: "{app}\normia.exe"
Name: "{autodesktop}\normia"; Filename: "{app}\normia.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\normia.exe"; Description: "{cm:LaunchProgram,normia}"; Flags: nowait postinstall skipifsilent
