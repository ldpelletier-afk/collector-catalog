; Windows installer.  Build:  iscc /DVersion=0.2.0 installer.iss
[Setup]
AppId={{6B0B4B0E-6A0C-4C0B-9B5B-3C1E5D9F2A71}
AppName=Collector Catalog
AppVersion={#Version}
AppPublisher=Dimitri Pelletier
AppPublisherURL=https://github.com/ldpelletier-afk/collector-catalog
DefaultDirName={autopf}\Collector Catalog
DisableProgramGroupPage=yes
; For the current user only, so it needs no administrator password.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=LICENSE
OutputDir=dist
OutputBaseFilename=CollectorCatalog_{#Version}_windows_setup
UninstallDisplayIcon={app}\CollectorCatalog.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: desktopicon; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
; Clear the last version's bundled files so none are left behind.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\CollectorCatalog\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Collector Catalog"; Filename: "{app}\CollectorCatalog.exe"
Name: "{autodesktop}\Collector Catalog"; Filename: "{app}\CollectorCatalog.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\CollectorCatalog.exe"; Description: "{cm:LaunchProgram,Collector Catalog}"; Flags: nowait postinstall skipifsilent
