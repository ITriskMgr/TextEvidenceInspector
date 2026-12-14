; Inno Setup 6 script: per-user installer for Windows 11 x64 (no administrator rights).
; Build: ISCC.exe /DAppVersion=0.2.0 /DSourceDir=..\out\windows\dist\TextEvidenceInspector packaging\windows\installer.iss
#ifndef AppVersion
  #define AppVersion "0.2.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\out\windows\dist\TextEvidenceInspector"
#endif

[Setup]
AppId={{6B0E4C1E-6C55-4F7E-9A55-3C6F2E7A1D20}
AppName=Text Evidence Inspector
AppVersion={#AppVersion}
AppPublisher=Text Evidence Inspector contributors
AppPublisherURL=https://github.com/ITriskMgr/TextEvidenceInspector
DefaultDirName={localappdata}\Programs\Text Evidence Inspector
DefaultGroupName=Text Evidence Inspector
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\out\windows
OutputBaseFilename=TextEvidenceInspector-{#AppVersion}-windows-x64-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
LicenseFile=..\..\LICENSE
UninstallDisplayIcon={app}\TextEvidenceInspector.exe
ShowLanguageDialog=auto

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[CustomMessages]
en.LaunchApp=Launch Text Evidence Inspector
fr.LaunchApp=Lancer Text Evidence Inspector
en.CliNote=The tei command-line tool is installed in the application folder.
fr.CliNote=L’outil en ligne de commande tei est installé dans le dossier de l’application.

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\..\docs\QUICKSTART.en.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\..\docs\QUICKSTART.fr-CA.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\..\docs\CLI.md"; DestDir: "{app}\docs"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Text Evidence Inspector"; Filename: "{app}\TextEvidenceInspector.exe"

[Run]
Filename: "{app}\TextEvidenceInspector.exe"; Description: "{cm:LaunchApp}"; Flags: nowait postinstall skipifsilent
