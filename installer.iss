#define AppName "云盘侠"
#define AppVer "1.0.0"
#define SrcDir "dist-small\YunPanXia"

[Setup]
AppId={{8F3C1B22-9E1A-4B77-9A2C-7D5E2B6C0A31}
AppName={#AppName}
AppVersion={#AppVer}
AppVerName={#AppName} {#AppVer}
AppPublisher=邓晖
; {autopf64}：系统 64 位程序目录（C:\Program Files），按环境变量解析
DefaultDirName={autopf64}\YunPanXia
DefaultGroupName={#AppName}
DisableProgramGroupPage=no
OutputBaseFilename=YunPanXia_Setup_{#AppVer}
OutputDir=installer
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
WizardSmallImageFile=assets\app.bmp
SetupIconFile=assets\app.ico
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\YunPanXia.exe
VersionInfoVersion={#AppVer}.0
VersionInfoProductName={#AppName}
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "cn"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："; Flags: checkedonce

[Files]
Source: "{#SrcDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\YunPanXia.exe"
Name: "{group}\卸载 {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\YunPanXia.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\YunPanXia.exe"; Description: "立即运行 {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: dirifempty; Name: "{app}\_internal"
Type: dirifempty; Name: "{app}"

[Code]
// 卸载时询问是否删除用户数据（登录态、设置、下载文件）
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
  Res: Integer;
begin
  if CurUninstallStep = usUninstall then
  begin
    DataDir := ExpandConstant('{userappdata}\YunPanXia');
    if DirExists(DataDir) then
    begin
      Res := MsgBox('是否同时删除用户数据（登录状态、软件设置）？' + #13#10 +
        '位置：' + DataDir + #13#10 + #13#10 +
        '已下载到下载文件夹的文件不会被删除。' + #13#10 + #13#10 +
        '「是」= 删除用户数据，重装后需重新登录' + #13#10 +
        '「否」= 保留用户数据，重装后免登录（推荐）',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2);
      if Res = IDYES then
        DelTree(DataDir, True, True, True);
    end;
  end;
end;