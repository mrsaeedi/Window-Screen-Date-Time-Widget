#ifndef AppVersion
  #error AppVersion must be supplied with /DAppVersion
#endif

[Setup]
AppId={{75D1C92A-9E49-4870-A065-C4A41FFC1817}
AppName=Time Widget
AppVersion={#AppVersion}
AppPublisher=Hossin Saeedi
DefaultDirName={autopf}\Time Widget
DefaultGroupName=Time Widget
UninstallDisplayIcon={app}\TimeWidget.exe
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=ScreenTimeWidget_Setup
CloseApplications=yes
RestartApplications=no

[Files]
Source: "..\dist\TimeWidget\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Time Widget"; Filename: "{app}\TimeWidget.exe"
