[Setup]
AppName=Shiro Boost
AppVersion=1.4.0
AppPublisher=Daniel Melo (shiro-fps)
AppPublisherURL=https://github.com/shiro-fps/shiroboost
AppSupportURL=https://github.com/shiro-fps/shiroboost/issues
AppUpdatesURL=https://github.com/shiro-fps/shiroboost/releases
DefaultDirName={autopf}\ShiroBoost
DefaultGroupName=Shiro Boost
OutputDir=Output
OutputBaseFilename=ShiroBoost_Setup
SetupIconFile=shiro_boost.ico
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\ShiroBoost.exe
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktop"; Description: "Criar atalho na Área de Trabalho"

[Files]
Source: "dist\ShiroBoost\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Dirs]
Name: "{app}\app"

[Icons]
Name: "{group}\Shiro Boost"; Filename: "{app}\ShiroBoost.exe"; IconFilename: "{app}\ShiroBoost.exe"
Name: "{autodesktop}\Shiro Boost"; Filename: "{app}\ShiroBoost.exe"; IconFilename: "{app}\ShiroBoost.exe"; Tasks: desktop

[Run]
Filename: "{app}\ShiroBoost.exe"; Description: "Abrir o Shiro Boost"; Flags: nowait postinstall skipifsilent runascurrentuser
