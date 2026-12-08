; Installateur « Niran Échecs » pour les amis (compilé par partager.py avec Inno Setup, gratuit).
; Tout est inclus (l'application compilée, les fiches) : rien d'autre à installer. Stockfish, Niran et Maia sont
; proposés par l'application au premier lancement (bouton « Installer »). Installation pour l'utilisateur seul,
; sans droits d'administrateur, dans %LOCALAPPDATA%\Programs\Niran Échecs.
; Les valeurs STAGE, OUT, VERSION (et PUBLISHER, URL : compte GitHub des mises à jour) sont données par partager.py.

#define AppName "Niran Échecs"
#define AppExe "Niran Échecs.exe"
#ifndef PUBLISHER
  #define PUBLISHER AppName
#endif
#ifndef URL
  #define URL "https://github.com"
#endif
; Installateur d'une langue (partager.py --langues) : LANGUE_SETUP = langue des fenêtres d'installation (sans
; question), LANGUE_APP = langue de l'application au premier lancement (chinois : fenêtres en anglais, faute de
; traduction officielle d'Inno Setup). Sans eux : langue de Windows, et l'application prend celle choisie ici.
#ifndef LANGUE_SETUP
  #define LANGUE_SETUP ""
#endif
#ifndef LANGUE_APP
  #define LANGUE_APP "{language}"
#endif
#define Isl(str L) L == "fr" ? "Languages\French.isl" : L == "en" ? "Default.isl" : L == "de" ? "Languages\German.isl" : \
  L == "nl" ? "Languages\Dutch.isl" : L == "es" ? "Languages\Spanish.isl" : L == "pt" ? "Languages\BrazilianPortuguese.isl" : \
  L == "ru" ? "Languages\Russian.isl" : "Languages\Japanese.isl"

[Setup]
AppId={{B3E7A1D4-58C2-4F9A-A6E1-2D7C9F40E8B5}
AppName={#AppName}
AppVersion={#VERSION}
AppPublisher={#PUBLISHER}
AppPublisherURL={#URL}
AppSupportURL={#URL}
AppUpdatesURL={#URL}/releases/latest
AppCopyright=Gratuit, à partager librement
VersionInfoCompany={#PUBLISHER}
VersionInfoDescription=Installation de {#AppName} (coach d'échecs local et gratuit)
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#VERSION}
VersionInfoVersion={#VERSION}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OUT}
OutputBaseFilename=Niran Echecs - Installation
SetupIconFile={#STAGE}\programme\static\niran.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
RestartApplications=no
#if LANGUE_SETUP == ""
ShowLanguageDialog=auto
#else
; la langue de l'installateur est la première de [Languages], sans détection ni question
ShowLanguageDialog=no
LanguageDetectionMethod=none
#endif

[Languages]
#if LANGUE_SETUP != ""
Name: "{#LANGUE_SETUP}"; MessagesFile: "compiler:{#Isl(LANGUE_SETUP)}"
#endif
#if LANGUE_SETUP != "fr"
Name: "fr"; MessagesFile: "compiler:{#Isl("fr")}"
#endif
#if LANGUE_SETUP != "en"
Name: "en"; MessagesFile: "compiler:{#Isl("en")}"
#endif
#if LANGUE_SETUP != "de"
Name: "de"; MessagesFile: "compiler:{#Isl("de")}"
#endif
#if LANGUE_SETUP != "nl"
Name: "nl"; MessagesFile: "compiler:{#Isl("nl")}"
#endif
#if LANGUE_SETUP != "es"
Name: "es"; MessagesFile: "compiler:{#Isl("es")}"
#endif
#if LANGUE_SETUP != "pt"
Name: "pt"; MessagesFile: "compiler:{#Isl("pt")}"
#endif
#if LANGUE_SETUP != "ru"
Name: "ru"; MessagesFile: "compiler:{#Isl("ru")}"
#endif
#if LANGUE_SETUP != "ja"
Name: "ja"; MessagesFile: "compiler:{#Isl("ja")}"
#endif
; (chinois : Inno Setup ne fournit pas de traduction officielle ; un Windows chinois a l'installateur en anglais)

[CustomMessages]
es.Bureau=Crear un icono en el escritorio
pt.Bureau=Criar um ícone na área de trabalho
ru.Bureau=Создать значок на рабочем столе
es.Raccourcis=Accesos directos:
pt.Raccourcis=Atalhos:
ru.Raccourcis=Ярлыки:
es.Ouvrir=Abrir Niran Échecs
pt.Ouvrir=Abrir o Niran Échecs
ru.Ouvrir=Открыть Niran Échecs
es.Commentaire=Entrenador de ajedrez local y gratuito
pt.Commentaire=Treinador de xadrez local e gratuito
ru.Commentaire=Бесплатный локальный шахматный тренер
es.SupprimerDonnees=¿Borrar también tus partidas, tus ajustes, Stockfish, Niran y Maia (varios GB)?%n%nElige «No» para recuperarlos si vuelves a instalar la aplicación más adelante.
pt.SupprimerDonnees=Apagar também suas partidas, suas configurações, Stockfish, Niran e Maia (vários GB)?%n%nEscolha «Não» para recuperá-los se você reinstalar o aplicativo mais tarde.
ru.SupprimerDonnees=Удалить также твои партии, настройки, Stockfish, Niran и Maia (несколько ГБ)?%n%nВыбери «Нет», чтобы сохранить их на случай повторной установки приложения.
ja.Bureau=デスクトップにアイコンを作成
ja.Raccourcis=ショートカット:
ja.Ouvrir=Niran Échecsを開く
ja.Commentaire=無料のローカル・チェスコーチ
ja.SupprimerDonnees=対局、設定、Stockfish、Niran、Maia（数GB）も削除する？%n%nあとでアプリを再インストールしたときに使えるよう残すなら「いいえ」を選んでね。
fr.Bureau=Créer une icône sur le Bureau
en.Bureau=Create a desktop icon
de.Bureau=Ein Desktop-Symbol erstellen
nl.Bureau=Een snelkoppeling op het bureaublad maken
fr.Raccourcis=Raccourcis :
en.Raccourcis=Shortcuts:
de.Raccourcis=Verknüpfungen:
nl.Raccourcis=Snelkoppelingen:
fr.Ouvrir=Ouvrir Niran Échecs
en.Ouvrir=Open Niran Échecs
de.Ouvrir=Niran Échecs öffnen
nl.Ouvrir=Niran Échecs openen
fr.Commentaire=Coach d'échecs local et gratuit
en.Commentaire=Free local chess coach
de.Commentaire=Kostenloser lokaler Schachtrainer
nl.Commentaire=Gratis lokale schaakcoach
fr.SupprimerDonnees=Supprimer aussi tes parties, tes réglages, Stockfish, Niran et Maia (plusieurs Go) ?%n%nChoisis « Non » pour les retrouver si tu réinstalles l'application plus tard.
en.SupprimerDonnees=Also delete your games, your settings, Stockfish, Niran and Maia (several GB)?%n%nChoose "No" to keep them if you reinstall the application later.
de.SupprimerDonnees=Auch deine Partien, deine Einstellungen, Stockfish, Niran und Maia löschen (mehrere GB)?%n%nWähle „Nein“, um sie bei einer späteren Neuinstallation wiederzufinden.
nl.SupprimerDonnees=Ook je partijen, je instellingen, Stockfish, Niran en Maia verwijderen (meerdere GB)?%n%nKies „Nee” om ze terug te vinden als je de toepassing later opnieuw installeert.

[Tasks]
Name: "bureau"; Description: "{cm:Bureau}"; GroupDescription: "{cm:Raccourcis}"

[Files]
Source: "{#STAGE}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[INI]
; langue de l'application à son premier lancement (i18n.langue_installation) ; une mise à jour, elle, ne change
; rien : la copie a déjà ses données (et sa langue gardée dans data\)
Filename: "{app}\langue.ini"; Section: "niran"; Key: "langue"; String: "{#LANGUE_APP}"; Flags: uninsdeletesection; Check: PremiereInstallation

[InstallDelete]
; mise à jour : le programme et les fiches sont remplacés en entier (les données, dans data\, ne sont pas touchées)
Type: filesandordirs; Name: "{app}\programme"
Type: filesandordirs; Name: "{app}\fiches"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Comment: "{cm:Commentaire}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Comment: "{cm:Commentaire}"; Tasks: bureau

[Run]
Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Description: "{cm:Ouvrir}"; Flags: postinstall nowait skipifsilent
; mise à jour lancée depuis l'application (/RELANCER=1) : elle se rouvre toute seule
Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Flags: nowait; Check: Relancer

[UninstallRun]
; l'application et ses moteurs (noms propres à Niran Échecs) sont fermés avant la désinstallation
Filename: "{sys}\taskkill.exe"; Parameters: "/F /T /IM ""{#AppExe}"""; Flags: runhidden; RunOnceId: "fermer-app"
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM niran-echecs-server.exe"; Flags: runhidden; RunOnceId: "fermer-niran"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\programme"
Type: filesandordirs; Name: "{app}\fiches"

[Code]
function Relancer: Boolean;
begin
  Result := ExpandConstant('{param:relancer|0}') = '1';
end;

function PremiereInstallation: Boolean;
begin
  Result := not DirExists(ExpandConstant('{app}\data'));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  if Relancer then
  begin
    // L'application se ferme d'elle-même juste après avoir lancé la mise à jour : on lui laisse le temps,
    // puis on s'assure qu'elle est bien fermée (ses fichiers vont être remplacés).
    Sleep(4000);
    Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM "{#AppExe}"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and DirExists(ExpandConstant('{app}\data')) then
    if SuppressibleMsgBox(CustomMessage('SupprimerDonnees'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      DelTree(ExpandConstant('{app}'), True, True, True);
end;