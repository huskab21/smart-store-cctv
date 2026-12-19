; Smart Store shelf alerts for the shop's Windows PC, from a USB stick: no Python install, no pip, no internet at install.
; CI (.github/workflows/windows-installer.yml) puts the embeddable Python with its packages in ..\build\python first.
[Setup]
AppId={{B7EFBBA5-7C2F-4A7D-BBE3-2AD252B29F20}
AppName=Smart Store Vision
AppVersion=1.1
DefaultDirName={localappdata}\SmartStore\Vision
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Smart-Store-Vision-Setup
Compression=lzma
SolidCompression=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "..\*.py"; Excludes: "test_*.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\shelf_setup.html"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\windows\*"; DestDir: "{app}\windows"; Flags: ignoreversion
Source: "..\build\python\*"; DestDir: "{app}\python"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autodesktop}\Тавиур тохируулах"; Filename: "{app}\windows\shelf-setup.bat"; WorkingDir: "{app}"
; Startup folder, not a service: it runs as the shop's user, who also sees the setup page.
Name: "{userstartup}\Smart Store тавиур"; Filename: "{app}\windows\shelf-run.bat"; WorkingDir: "{app}"; Flags: runminimized

[Run]
Filename: "{app}\windows\shelf-run.bat"; WorkingDir: "{app}"; Flags: nowait runminimized; Check: not WizardSilent
Filename: "{app}\windows\shelf-setup.bat"; WorkingDir: "{app}"; Flags: postinstall nowait skipifsilent; Description: "Тавиураа одоо зурах"

[UninstallRun]
; The background loop and its Python hold the app's files: stop them so the folder can go. Not "any command line
; with {app}": the uninstaller's own one has it. Not this PowerShell either: its command line holds the pattern.
Filename: "powershell.exe"; Parameters: "-NoProfile -Command ""Get-CimInstance Win32_Process | Where-Object {{ $_.ProcessId -ne $PID -and ($_.ExecutablePath -like '{app}\python\*' -or $_.CommandLine -like '*{app}\windows\shelf-*.bat*') } | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force }"""; Flags: runhidden; RunOnceId: "StopShelf"

[UninstallDelete]
; camera.txt holds the DVR password and telegram.txt the bot token: they go with the program.
Type: filesandordirs; Name: "{app}"

[Code]
var
  CameraPage: TInputQueryWizardPage;
  TelegramPage: TInputQueryWizardPage;

procedure InitializeWizard;
begin
  CameraPage := CreateInputQueryPage(
    wpWelcome,
    'Камер',
    'DVR-ийн RTSP хаяг, эсвэл энэ компьютерийн вебкамер бол 0',
    'Hikvision: rtsp://НЭР:НУУЦҮГ@192.168.1.64:554/Streaming/Channels/101 (101 = 1-р камер). Хаяг энэ компьютерт л үлдэнэ.'
  );
  CameraPage.Add('RTSP хаяг эсвэл 0:', False);

  TelegramPage := CreateInputQueryPage(
    CameraPage.ID,
    'Telegram',
    'Тавиур дуусахад мэдэгдэл очих Telegram (дараа нь нэмж болно)',
    'Ботын token ба chat id. Хоосон орхивол мэдэгдэл явахгүй, зөвхөн logs\shelf.log-д бичигдэнэ.'
  );
  TelegramPage.Add('Bot token:', False);
  TelegramPage.Add('Chat id:', False);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if WizardSilent then
    Exit;  // Inno calls this in a silent install too, where a message box would wait forever
  if (CurPageID = CameraPage.ID) and (Trim(CameraPage.Values[0]) = '') then
  begin
    MsgBox('RTSP хаяг эсвэл 0 оруулна уу.', mbError, MB_OK);
    Result := False;
  end;
  if (CurPageID = TelegramPage.ID) and ((Trim(TelegramPage.Values[0]) = '') <> (Trim(TelegramPage.Values[1]) = '')) then
  begin
    MsgBox('Token ба chat id хоёулаа хэрэгтэй, эсвэл хоёуланг нь хоосон орхино уу.', mbError, MB_OK);
    Result := False;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  App: String;
  Code: Integer;
begin
  Result := '';
  // Installing over a running copy: its loop and Python hold python\*.dll, and replacing those fails with
  // "DeleteFile failed; code 5". Same stop as [UninstallRun]; the new copy is started again by [Run].
  App := ExpandConstant('{app}');
  if DirExists(App + '\python') then
    Exec('powershell.exe', '-NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and ($_.ExecutablePath -like ''' + App
      + '\python\*'' -or $_.CommandLine -like ''*' + App + '\windows\shelf-*.bat*'') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"',
      '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

procedure SaveLine(Name, Text: String);
begin
  if not SaveStringToFile(ExpandConstant('{app}\' + Name), Text, False) then
    MsgBox('Could not save ' + Name + '.', mbError, MB_OK);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep <> ssPostInstall then
    Exit;
  // Empty only in a silent install: keep what a reinstall finds.
  if Trim(CameraPage.Values[0]) <> '' then
    SaveLine('camera.txt', Trim(CameraPage.Values[0]) + #13#10);
  if Trim(TelegramPage.Values[0]) <> '' then
    SaveLine('telegram.txt', Trim(TelegramPage.Values[0]) + #13#10 + Trim(TelegramPage.Values[1]) + #13#10);
end;
