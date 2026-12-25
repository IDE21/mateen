; The Windows installer: for the user who runs it, without an administrator.
; iscc /DVersion=0.1.0 packaging\mateen.iss   (after PyInstaller has made dist\Mateen)
#ifndef Version
  #error Give the version with /DVersion=
#endif
[Setup]
AppId={{6E0B3B52-0C0B-4C0E-9A55-6D1B6C8E3F27}
AppName=Mateen
AppVersion={#Version}
VersionInfoVersion={#Version}
AppMutex=MateenIsOpen
PrivilegesRequired=lowest
DefaultDirName={autopf}\Mateen
DisableDirPage=yes
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
SetupIconFile=mateen.ico
UninstallDisplayIcon={app}\Mateen.exe
Compression=lzma2
SolidCompression=yes
OutputDir=..\dist
OutputBaseFilename=Mateen-setup

[Languages]
Name: "ar"; MessagesFile: "compiler:Languages\Arabic.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
ar.Icon=متين
en.Icon=Mateen
ar.Desktop=حط أيقونة على سطح المكتب
en.Desktop=Put an icon on the desktop
ar.Open=افتح متين
en.Open=Open Mateen
ar.NoWebView=متين يحتاج برنامج Microsoft Edge WebView2 Runtime، وما لقيته على جهازك. نزّله من موقع مايكروسوفت قبل ما تفتح متين.
en.NoWebView=Mateen needs Microsoft Edge WebView2 Runtime, which was not found on this computer. Get it from Microsoft before you open Mateen.
ar.RemoveModel=تبي تحذف النموذج (3 GB) وإعدادات متين بعد؟ ملفات مقرراتك ما ألمسها.
en.RemoveModel=Remove the model (3 GB) and Mateen's settings too? Your course files are not touched.

[Tasks]
Name: "desktop"; Description: "{cm:Desktop}"

[InstallDelete]
; Parts of an earlier version must not stay beside the new ones.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Mateen\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{cm:Icon}"; Filename: "{app}\Mateen.exe"
Name: "{autodesktop}\{cm:Icon}"; Filename: "{app}\Mateen.exe"; Tasks: desktop

[Run]
Filename: "{app}\Mateen.exe"; Description: "{cm:Open}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\Mateen.exe"; Flags: nowait; Check: IsUpdate

[Code]
const
  WebView = 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

function IsUpdate: Boolean;
begin
  Result := ExpandConstant('{param:update|no}') = 'yes';
end;

// Started by Mateen itself, which is still closing.
function InitializeSetup: Boolean;
var
  Tries: Integer;
begin
  Tries := 0;
  while IsUpdate and CheckForMutexes('MateenIsOpen') and (Tries < 300) do begin
    Sleep(200);
    Tries := Tries + 1;
  end;
  Result := True;
end;

function Found(Root: Integer; Key: String): Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(Root, Key, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0');
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and not Found(HKLM, 'SOFTWARE\WOW6432Node\' + WebView) and not Found(HKCU, 'Software\' + WebView) then
    SuppressibleMsgBox(CustomMessage('NoWebView'), mbInformation, MB_OK, IDOK);
end;

// Only what Mateen itself keeps there. Without a question (a silent removal) it stays.
procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Home: String;
begin
  Home := ExpandConstant('{localappdata}\Mateen');
  if (Step = usPostUninstall) and DirExists(Home) and
     (SuppressibleMsgBox(CustomMessage('RemoveModel'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES) then
  begin
    DelTree(Home + '\model', True, True, True);
    DelTree(Home + '\update', True, True, True);
    DeleteFile(Home + '\settings.json');
    RemoveDir(Home);
  end;
end;
