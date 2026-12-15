[Setup]
AppId={{B7EFBBA5-7C2F-4A7D-BBE3-2AD252B29F20}
AppName=Smart Store Vision
AppVersion=1.0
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
Source: "..\*.py"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs
Source: "..\requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\windows\*"; DestDir: "{app}\windows"; Flags: ignoreversion recursesubdirs
Source: "..\..\..\landing\demo\action-model.json"; DestDir: "{app}\landing\demo"; Flags: ignoreversion skipifsourcedoesntexist
Source: "..\models\*"; DestDir: "{app}\models"; Flags: ignoreversion recursesubdirs skipifsourcedoesntexist

[Icons]
; runminimized: show.bat's own console stays out of the way, only the camera window shows.
Name: "{autodesktop}\Камер харах"; Filename: "{app}\windows\show.bat"; WorkingDir: "{app}"; Flags: runminimized

[Code]
var
  CameraPage: TInputQueryWizardPage;

procedure InitializeWizard;
begin
  CameraPage := CreateInputQueryPage(
    wpWelcome,
    'Camera source',
    'Enter the DVR RTSP address or 0 for this PC webcam',
    'The address stays on this laptop.'
  );
  CameraPage.Add('RTSP URL or 0:', False);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = CameraPage.ID then
  begin
    if Trim(CameraPage.Values[0]) = '' then
    begin
      MsgBox('Enter an RTSP URL or 0.', mbError, MB_OK);
      Result := False;
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if not SaveStringToFile(
      ExpandConstant('{app}\camera.txt'),
      Trim(CameraPage.Values[0]) + #13#10,
      False
    ) then
      MsgBox('Could not save camera.txt.', mbError, MB_OK);
  end;
end;

[Run]
Filename: "{app}\windows\install.bat"; Flags: waituntilterminated; Description: "Install Python packages and draw the shelf zone"
