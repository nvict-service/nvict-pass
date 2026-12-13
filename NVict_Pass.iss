; NVict Pass Installer Script (Inno Setup 6)
; Wordt aangeroepen door _nvict_build/release.py met /DVERSION=...
; Handmatig compileren kan ook: ISCC NVict_Pass.iss /DVERSION=1.0.0

#ifndef VERSION
  #define VERSION "1.0.0"
#endif

#define MyAppName "NVict Pass"
#define MyAppVersion VERSION
#define MyAppPublisher "NVict Service"
#define MyAppURL "https://www.nvict.nl"
#define MyAppExeName "NVict Pass.exe"

[Setup]
AppId={{A6D4A8C3-2DBA-4484-964C-58D7EBD29872}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}

DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes

OutputDir=Output
OutputBaseFilename=NVict_Pass_Setup
Compression=lzma
SolidCompression=yes

PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
UsedUserAreasWarning=no

SetupIconFile=favicon.ico
; Disclaimer: de gebruiker moet akkoord geven voordat de installatie start.
LicenseFile=legal\disclaimer.txt
UninstallDisplayIcon={app}\favicon.ico

VersionInfoVersion={#MyAppVersion}.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription=NVict Pass Setup
VersionInfoCopyright=Copyright (c) 2026 {#MyAppPublisher}
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}.0

WizardStyle=modern
CloseApplications=yes
CloseApplicationsFilter=NVict Pass.exe
RestartApplications=no
ShowLanguageDialog=no
LanguageDetectionMethod=uilanguage

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "dutch"; MessagesFile: "compiler:Languages\Dutch.isl"

[CustomMessages]
english.OpenWithApp=Open with NVict Pass
dutch.OpenWithApp=Openen met NVict Pass

[Files]
Source: "dist\NVict_Pass\NVict_Pass.exe"; DestDir: "{app}"; DestName: "NVict Pass.exe"; Flags: ignoreversion
Source: "dist\NVict_Pass\*"; DestDir: "{app}"; Excludes: "NVict_Pass.exe"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "favicon.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\favicon.ico"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\favicon.ico"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Registry]
; .kdbx: alleen als extra keuze bij "Openen met" (een bestaande KeePass-koppeling blijft staan)
Root: HKA; Subkey: "Software\Classes\NVictPass.kdbx"; ValueType: string; ValueData: "NVict Pass-database"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\NVictPass.kdbx\DefaultIcon"; ValueType: string; ValueData: "{app}\{#MyAppExeName},0"
Root: HKA; Subkey: "Software\Classes\NVictPass.kdbx\shell\open\command"; ValueType: string; ValueData: """{app}\{#MyAppExeName}"" ""%1"""
Root: HKA; Subkey: "Software\Classes\.kdbx\OpenWithProgids"; ValueType: string; ValueName: "NVictPass.kdbx"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\Applications\{#MyAppExeName}"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "{#MyAppName}"; Flags: uninsdeletekey

; Automatisch starten (Instellingen in het programma): bij verwijderen de regel weghalen
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "NVict Pass"; Flags: dontcreatekey uninsdeletevalue

[UninstallRun]
; Browserkoppeling afmelden (laat een registratie van KeePassXC staan)
Filename: "{app}\NVict_Pass_Browser.exe"; Parameters: "--unregister"; Flags: runhidden waituntilterminated; RunOnceId: "NVictPassBrowser"

[Code]
function GetUninstallString(): String;
var
  sUnInstPath: String;
  sUnInstallString: String;
begin
  sUnInstPath := ExpandConstant('Software\Microsoft\Windows\CurrentVersion\Uninstall\{#emit SetupSetting("AppId")}_is1');
  sUnInstallString := '';
  if not RegQueryStringValue(HKLM, sUnInstPath, 'UninstallString', sUnInstallString) then
    RegQueryStringValue(HKCU, sUnInstPath, 'UninstallString', sUnInstallString);
  Result := sUnInstallString;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  sUnInstallString: String;
  iResultCode: Integer;
begin
  if CurStep = ssInstall then
  begin
    Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM "NVict Pass.exe" /T', '', SW_HIDE, ewWaitUntilTerminated, iResultCode);
    // De browserkoppeling draait zolang de browser open is; anders kan het bestand niet worden vervangen
    Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM "NVict_Pass_Browser.exe" /T', '', SW_HIDE, ewWaitUntilTerminated, iResultCode);
    sUnInstallString := GetUninstallString();
    if sUnInstallString <> '' then
    begin
      sUnInstallString := RemoveQuotes(sUnInstallString);
      Exec(sUnInstallString, '/SILENT /NORESTART /SUPPRESSMSGBOXES', '', SW_HIDE, ewWaitUntilTerminated, iResultCode);
    end;
  end;
end;
