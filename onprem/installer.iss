; Inno Setup 6：把 build.ps1 組好的 dist\app 包成單一安裝檔。安裝到使用者自己的資料夾，不需要系統管理員權限
#ifndef Version
  #define Version "0.1.0"
#endif
[Setup]
AppId={{6E0B6E0C-6B2F-4F5D-9C1C-2D1B7A0C5A11}
AppName=數位育種地端版
AppVersion={#Version}
AppPublisher=Digital Breeding
DefaultDirName={localappdata}\Programs\DigitalBreeding
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
SetupIconFile=dist\app\app\icon.ico
UninstallDisplayIcon={app}\app\icon.ico
OutputDir=dist
OutputBaseFilename=DigitalBreeding-Setup-{#Version}

[Languages]
Name: "tw"; MessagesFile: "dist\ChineseTraditional.isl"

[Files]
Source: "dist\app\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[InstallDelete]
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\python"

[Icons]
Name: "{autoprograms}\數位育種地端版"; Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\app.py"""; WorkingDir: "{app}"; IconFilename: "{app}\app\icon.ico"
Name: "{autodesktop}\數位育種地端版"; Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\app.py"""; WorkingDir: "{app}"; IconFilename: "{app}\app\icon.ico"

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\app.py"""; WorkingDir: "{app}"; Description: "立即開啟數位育種地端版"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; 使用者的專案資料在 {localappdata}\DigitalBreeding，解除安裝時保留
Filename: "{app}\python\python.exe"; Parameters: "-X utf8 ""{app}\app\app.py"" --quit"; Flags: runhidden; RunOnceId: "quit"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\python"

[Code]
{ 更新版本時，先結束正在執行的舊版，檔案才不會被占用 }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var Code: Integer;
begin
  if FileExists(ExpandConstant('{app}\app\app.py')) then
    Exec(ExpandConstant('{app}\python\python.exe'), '-X utf8 "' + ExpandConstant('{app}\app\app.py') + '" --quit', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;
