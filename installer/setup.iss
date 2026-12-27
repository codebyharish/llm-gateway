; Inno Setup script. build.py runs it and gives it the version.
[Setup]
AppId={{6E0D0C0B-7C1C-4C52-9A0E-5B8B5C1E8F17}
AppName=LLM Gateway
AppVersion={#Version}
AppPublisher=codebyharish
AppPublisherURL=https://github.com/codebyharish/llm-gateway
; For this user only, so no admin password is needed
PrivilegesRequired=lowest
DefaultDirName={autopf}\LLM Gateway
DisableProgramGroupPage=yes
DisableDirPage=auto
DisableReadyPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
AppMutex=LLMGatewayIsOpen
OutputDir=..\dist
OutputBaseFilename=LLM-Gateway-Setup-{#Version}
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\LLM Gateway.exe
UninstallDisplayName=LLM Gateway
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: desktopicon; Description: "Put a shortcut on the desktop"

[InstallDelete]
; Files of the old version. The user's chats and keys are in other places, so an update keeps them.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\LLM Gateway\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\LLM Gateway"; Filename: "{app}\LLM Gateway.exe"
Name: "{autodesktop}\LLM Gateway"; Filename: "{app}\LLM Gateway.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\LLM Gateway.exe"; Description: "Open LLM Gateway"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Code: Integer;
begin
  if Step = usUninstall then
    if SuppressibleMsgBox('Do you also want to delete your chats, usage and saved AI keys from this computer?' + #13#10#13#10 +
        'Choose No to keep them for later.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      Exec(ExpandConstant('{app}\LLM Gateway.exe'), '--delete-my-data', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;
