#define MyAppName "ResearchTrace"
#define MyAppVersion "0.1.0"
#define MyAppPublisher "ResearchTrace Contributors"
#define MyAppExeName "runtime\pythonw.exe"

[Setup]
AppId={{4D7A06BB-264A-4F34-A81A-98D6233E62D2}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\ResearchTrace
DefaultGroupName=ResearchTrace
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\..\dist\windows
OutputBaseFilename=ResearchTrace-Setup-0.1.0
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=ResearchTrace 0.1.0
Uninstallable=yes
SetupLogging=yes
ChangesEnvironment=no
ChangesAssociations=no

[Languages]
Name: "chinesesimp"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加快捷方式："; Flags: unchecked

[Files]
Source: "..\..\dist\windows\runtime\*"; DestDir: "{app}\runtime"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\ResearchTrace"; Filename: "{app}\{#MyAppExeName}"; Parameters: """{app}\runtime\launcher\researchtrace_launcher.pyw"""; WorkingDir: "{app}"
Name: "{group}\停止ResearchTrace"; Filename: "{app}\{#MyAppExeName}"; Parameters: """{app}\runtime\launcher\researchtrace_stop.pyw"""; WorkingDir: "{app}"
Name: "{group}\卸载ResearchTrace"; Filename: "{uninstallexe}"
Name: "{autodesktop}\ResearchTrace"; Filename: "{app}\{#MyAppExeName}"; Parameters: """{app}\runtime\launcher\researchtrace_launcher.pyw"""; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Parameters: """{app}\runtime\launcher\researchtrace_launcher.pyw"""; Description: "启动ResearchTrace"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\runtime"
