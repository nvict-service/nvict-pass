# NVict Pass — overdracht voor een nieuwe sessie

Eigen wachtwoordkluis van Neil Verschoore (NVict Service): KeePass-formaat (KDBX 4), Windows-programma en
Android-app in één repo. Gestart 12-12-2026.

> **Werkwijze met Neil** (zelfde als `nvict-auth` en `nvict-planning`): communicatie in het Nederlands; code in één
> keer definitief. Release-link altijd als `https://github.com/nvict-service/nvict-pass/releases/tag/<tag>`
> (geen directe downloadlink). Commits, release-notes en bestanden **zonder enige verwijzing naar Claude of de
> chatsessie**. Commit-auteur = Neil: `git config user.name "Neil Verschoore"` en
> `git config user.email "250683547+nvict-service@users.noreply.github.com"`. Eerlijk melden wat niet op een toestel
> of pc getest is. Klantgegevens nooit in de repo, ook niet in testdata of schermafbeeldingen.

## Repo

- `nvict-service/nvict-pass`, branch `main`, GPL-3.0. Blijft voorlopig **privé** (besluit Neil 12-12-2026). Geen
  SignPath of eigen certificaat: ondertekenen gebeurt alleen door de Microsoft Store (MSIX) en later Google Play
  (Play App Signing). De Android-keystore (upload-key) staat, zoals bij NVict Auth, in `signing/nvict-pass.jks` met het
  wachtwoord in `android.yml` (keuze Neil 12-12-2026). **Wordt de repo publiek, haal dan eerst de keystore en het
  wachtwoord eruit** en zet ze als secrets `KEYSTORE_BASE64`/`KEYSTORE_PASSWORD` (die gaan nu al voor).
- `nvict_pass/core` (database, samenvoegen, sleutelbestand, generator, Windows Hello via pywinrt + DPAPI, cloudmappen),
  `nvict_pass/ui` (PySide6), `tests/`, `android/` (Kotlin/Compose + kotpass), `msix/`, `legal/`, `web/`.

## Windows: bouwen en publiceren (zoals de andere NVict-programma's)

- Release lokaal op Neils pc via `_nvict_build` (repo `nvict-build`, app-id `NVictPass`, map `NVict-Pass`):
  `python build.py --no-sign` = exe (PyInstaller, `NVict_Pass.spec`), installer (`NVict_Pass.iss`, niet ondertekend: `setup_signed: false`;
  disclaimer accepteren via `LicenseFile=legal\disclaimer.txt`), controle, MSIX, `nvict_pass_version.json`
  (met sha256) en kopie naar de websitemap `nvict-web\software\NVict_Pass\` (+ `updates\`), inclusief
  `web/privacy.html` en `web/disclaimer.html`. Neil zet die map zelf online; **niet** via FTP.
- Versie in `version.py` (`APP_VERSION`), wijzigingen in `release_notes.txt` ("Wat is er nieuw in NVict Pass x:",
  u-vorm). `version_info.txt` maakt `_nvict_build`.
- Updatecontrole (`ui/updates.py`): alleen https van nvict.nl, sha256 van de download; doet niets in de Store-versie.
- Store: `msix/STORE_INDIENEN.md` (stand, Partner Center, teksten). Naam gereserveerd en `msix_identity_name`
  gecontroleerd op 17-12-2026 (Store-ID `9PMB477XZZF3`). Testpakket: `msix\Testpakket maken.bat` (`msix/sign-test.ps1`).
  Schermafbeeldingen: `tools/make_screenshots.py` → `msix/store-screenshots/{nl,en}/` (workflow `Schermafbeeldingen`).
- GitHub Actions `windows.yml`: alleen tests + PyInstaller-testbuild als artifact (geen release).

## Android

- `.github/workflows/android.yml`, alleen bij wijzigingen in `android/`: tests, APK + AAB, ondertekend met
  `signing/nvict-pass.jks` (alias `nvict-pass`) → release `android-v1.1.<run>` (versionName `1.1.<run>` sinds de gelijktrekking met Windows 1.1.0, keuze Neil 16-12-2026). (Testversies 1.0.2/1.0.3 waren
  debug-ondertekend; die eerst verwijderen.) Met `PLAY_SERVICE_ACCOUNT_JSON` gaat de AAB naar de interne test van Google Play.
  Details: `android/LEESMIJ.md`, Play-teksten: `android/distribution/play-store/PLAY-STORE.md`.
- `androidx.fragment` 1.8.5 expliciet: zonder dat crasht de app bij de bestandskiezer (biometric 1.1.0 trekt
  fragment 1.2.5 mee; "Can only use lower 16 bits for requestCode"). Gemeld door Neil 12-12-2026 in testversie 1.0.2.

## Functies (wens Neil 12-12-2026, Android én Windows)

- **Groepen/mappen** (ook geneste uit KeePass), extra velden (`CustomField`, geheim = beschermd), notities en
  bijlagen (Windows: openen/opslaan/toevoegen/verwijderen, ook in het venster Bewerken en bij een nieuw item, met slepen;
  bewaard samen met Opslaan via `Vault.add/update(attachments=[NewAttachment])`; `ui/attachments.py`, max. 20 MB per
  bestand; Android: openen/opslaan). Extra velden in het bewerkvenster = rij met twee invulvelden (geen tabel meer: daarin
  was het typen niet te zien, gemeld door Neil 16-12-2026).
- **Uiterlijk** (wens Neil 12-12-2026, gekozen: thema + echt zwart, accentkleur, lijstweergave, pictogrammen per item):
  per toestel, niet in de database. Thema system/light/dark/black; accent blue/purple/green/orange/red/graphite (Android
  ook `dynamic`, Material You vanaf Android 12; "blauw" zonder "NVict", wens Neil); tekstgrootte small/normal/large/
  xlarge; dichtheid compact/normal/comfortable; onder de titel (Windows: kolommen) both/username/website/none;
  pictogrammen letter/keepass (in de UI heet dat gewoon "Pictogram", **niet** "KeePass", wens Neil); sorteren name/
  modified/used/created ("laatst gebruikt" = per toestel bijgehouden); vastgezette items bovenaan; wachtwoord leesbaar.
  Windows: `ui/look.py`, `theme.palette_for/apply(mode, accent, text_size)`, meteen toegepast na Opslaan. Android:
  `data/Appearance.kt` (`Look`), `ui/Theme.kt` (`LocalAppearance`, fontScale), `ui/AppearanceSettings.kt`.
- **Pictogrammen** (wens Neil: eenvoudige, ingebouwde pictogrammen, geen website-iconen/internet): 109 vormen uit
  Material Icons (Apache-2.0) in de accentkleur, `nvict_pass/core/icons.py` = `android/.../ui/IconData.kt` (test
  controleert gelijk; opnieuw maken met `tools/make_icons.py`). Plaats 0-68 = IconID van KeePass; de rest is extra
  (CustomData `NVictPass.Icon` = naam, IconID = terugval voor KeePass). Eigen pictogrammen uit `Meta/CustomIcons`
  worden ook getoond. Meerdere paden per pictogram gescheiden door "|" (niet samenvoegen: relatieve "m").
- **Vastzetten** (CustomData `NVictPass.Favorite`, zonder geschiedenis), **groepskleur** (group CustomData
  `NVictPass.Color`; samenvoegen neemt CustomData/CustomIconUUID van de nieuwste groep), **labels** (KeePass Tags),
  **vervaldatum** (Times/Expires + ExpiryTime, einde van de dag; melding boven de lijst; "binnenkort" = 14 dagen),
  **geschiedenis** (versies nieuwste eerst; terugzetten = huidige naar de geschiedenis, Strings/Binaries/Tags/IconID
  van de oude versie), **wachtwoordcontrole** (`core/health.py` / `data/Health.kt`: zwak = score ≤ 1, dubbel, ouder
  dan 365 dagen sinds het wachtwoord veranderde volgens de geschiedenis, verlopen).
- **Automatische back-up** naar een eigen map (`core/autobackup.py`, `data/AutoBackup.kt`): na elk opslaan
  "<naam> auto jjjj-mm-dd.kdbx", laatste 10. Windows: Instellingen; Android: mappenkiezer (SAF).
- **Importeren/exporteren** (`core/transfer.py`, `data/Transfer.kt`): CSV van Chrome/Edge, Firefox, Bitwarden,
  KeePassXC of algemeen (kolommen herkend); in een nieuwe groep "Geïmporteerd uit …", bestaande items overgeslagen.
  Export = kolommen van KeePassXC (met waarschuwing: niet versleuteld).
- **Woordenzin** in de generator: 4096 Nederlandse woorden (`core/words_nl.py` = `assets/words_nl.txt`), zie
  `THIRD_PARTY_NOTICES.md`.
- **Prullenbak** (wens Neil 12-12-2026): verwijderen (item of groep met inhoud) gaat altijd naar de prullenbak zoals in
  KeePass; die wordt zo nodig gemaakt ("Prullenbak", RecycleBinEnabled aan). Terugzetten naar de oude groep
  (PreviousParentGroup, en omdat KDBX 4.0 dat niet bewaart ook CustomData `NVictPass.PreviousParent`), definitief
  verwijderen, legen. Iets in de prullenbak nogmaals verwijderen = definitief. Samenvoegen volgt ook verplaatste
  groepen en neemt de prullenbak van de andere kant over als deze er geen heeft.
- Samenvoegen (beide kanten): verplaatsing naar een andere groep reist mee via `LocationChanged`.
- **Meerdere databases** (wens Neil 16-12-2026, versie 1.1.0): elke database in een eigen tabblad onder het lint
  (`MainWindow.tabs` = lijst `DbTab(path, vault, view)`, QTabBar `dbtabs` + knop "+" met recente bestanden), meerdere tegelijk
  ontgrendeld. Open tabbladen worden onthouden (`settings.open_tabs`/`active_tab`). `MainWindow.vault` = database van het
  tabblad vooraan; `unlocked_vaults()` = alle open. Vergrendelen-knop heeft een menu "Deze database" / "Alle databases";
  Ctrl+L, automatisch vergrendelen, minimaliseren en slaapstand vergrendelen alles. Browser: koppelen en hash gaan over
  `browser_vault()` (tabblad vooraan, anders de eerste open); `get-logins`/`passkeys-get` zoeken in alle ontgrendelde
  databases waarmee de browser gekoppeld is (groep "<database> / …" als er meer zijn), `set-login` zoekt het item in elke
  gekoppelde database. Favorieten (`favorite` in de recente lijst) staan nog op het beginscherm.
- **Android gelijk met Windows 1.1.0** (wens Neil 16-12-2026, "Alles"): `Session` houdt meerdere databases open
  (per adres; `vault` = tabblad vooraan, `vaults` = alle, `get(uri)`, `close(context, uri)` = één, `close(context)` = alle).
  Tabbladen bovenaan (`ui/Tabs.kt`, `DatabaseTabs`; tik op het actieve tabblad = Vergrendelen / Tabblad sluiten; + =
  beginscherm), onthouden in `Prefs.openTabs/activeTab`. Knop Vergrendelen: met meer open een menu deze / alle
  (`LockButton`). Invuldienst en passkeys zoeken in alle open databases; bijwerken/gebruiken in de database van het
  item, nieuw opslaan in de database vooraan. Instellingen in tabbladen Invullen / Beveiliging / Uiterlijk / Database
  (met noodblad) / Algemeen. Zoeken vindt mappen. Bijlagen toevoegen/verwijderen in Bewerken (`Vault.NewAttachment`,
  max. 20 MB, ongebruikte inhoud gaat uit het bestand). Op de emulator nagelopen (16-12-2026): twee tabbladen,
  wisselen, deze vergrendelen, zoeken naar een map, tabbladen na herstart, bijlage toevoegen en weghalen (gecontroleerd
  met pykeepass). Niet op een echt toestel; invullen en passkeys met meer databases niet getest.
- **Zoeken** (wens Neil 16-12-2026) vindt ook mappen (bovenaan, `_GROUP_PREFIX`; klik = map openen), alleen in de database
  van het tabblad vooraan.
- **Hoofdwachtwoord nooit meer vragen**: `hello_days`/`biometricDays` = 0.
- **Duidelijke lijst**: gekleurd rondje met de eerste letter (kleur = Java `hashCode` van de titel, gelijk op beide)
  of een eenvoudig pictogram; streep in de groepskleur; ★ = vastgezet; ⚠ = verlopen.
- **Invullen**: Android `autofill/` (invuldienst + opslaan); Windows `nvict_pass/browser/`: koppeling met de
  extensie **KeePassXC-Browser** (keuze Neil). `NVict_Pass_Browser.exe` (consoleprogramma in dezelfde map, tweede EXE
  in de spec) is de native-messaging-host: doet de NaCl-versleuteling (`protocol.py`, versie "2.7.7": de extensie
  stuurt dan ook passkeys, zie hieronder) en stuurt verzoeken via een named pipe (`nvict-pass-browser-<hash gebruiker>`) naar het
  venster (`server.py`, `BrowserBridge`). Koppelen vraagt altijd bevestiging; koppelingen staan in
  `settings.browser_keys` per databasehash (SHA-256 van de root-UUID, zoals KeePassXC). Aanmelden in HKCU voor
  Chrome/Edge/Brave/Chromium/Vivaldi/Firefox (`register.py`); de installer meldt af bij verwijderen. Neemt de
  registratie van KeePassXC over als die er is (melding in het venster). Store-versie: register is afgeschermd,
  waarschijnlijk werkt het daar niet (melding). In Chrome getest door Neil (13-12-2026); daarnaast tests met een nagebootste
  extensie (`tests/test_browser.py`) en een rooktest van de gebouwde exe (`tests/smoke_browser_host.py`).

- **Passkeys** (wens Neil 12-12-2026, Android en Windows): opgeslagen zoals KeePassXC/KeePassDX in extra velden
  `KPEX_PASSKEY_*` (CREDENTIAL_ID, PRIVATE_KEY_PEM en USER_HANDLE beschermd; PEM = PKCS#8), label "Passkey", nieuw item in
  groep "Passkeys" of bij een bestaand item (met geschiedenis). De velden staan niet bij de gewone extra velden, maar als
  regel "Passkey voor …" met Weghalen. ES256, anders EdDSA, anders RS256; AAGUID nul; attestation "none"; flags
  UP|UV|BE|BS. Zelfde regels in `core/passkeys.py` en `data/Passkeys.kt` (tests: `tests/test_passkeys.py`,
  `PasskeysTest.kt`, met echte controle van de handtekening).
  Windows: via KeePassXC-Browser (`passkeys-register`/`passkeys-get` in `browser/server.py`, bevestigen in een venster;
  in de extensie "Passkeys inschakelen"). Android (API 34+): Credential Manager-dienst `passkey/PasskeyService` +
  `PasskeyActivity` (ontgrendelen met `QuickUnlock`); browsers alleen uit de lijsten van KeePassDX in `assets/`
  (`Caller`), dan clientDataJSON = "<placeholder>" en de hash van de browser. Een gewone app (origin
  `android:apk-key-hash:…`) kan zonder internet niet tegen assetlinks gecontroleerd worden: altijd bevestigen, onthouden
  per item in CustomData `NVictPass.PasskeyApps` ("pakket|sha256"). Instellingen › Passkeys opent het systeemscherm.
  Grens van de extensie (nagekeken in de broncode van KeePassXC-Browser, 14-12-2026): vóór een passkey-verzoek test de
  extensie de koppeling zónder om ontgrendelen te vragen (`testAssociation(tab, [false])`). Is de kluis vergrendeld of
  het programma niet bereikbaar, dan komt het verzoek nooit bij NVict Pass aan en valt de extensie (met "terugval" aan)
  terug op Windows, dat dan alleen een beveiligingssleutel (USB) aanbiedt. Eerst ontgrendelen dus. Een aanmelding met
  `mediation: "conditional"` (passkey in de invullijst van de site) gaat altijd rechtstreeks naar de browser/Windows.
- **Schermopnames** (wens Neil 12-12-2026): standaard geblokkeerd, instelbaar (`allow_screenshots`/`allowScreenshots`).
  Windows: `SetWindowDisplayAffinity` op elk venster (`ui/winutil.py`, via de eventFilter); Android: FLAG_SECURE via
  `followScreenCapture()`. **Scherm aan houden** zolang een wachtwoord zichtbaar is (`keep_screen_on`, standaard aan):
  Windows `SetThreadExecutionState`, Android `KeepScreenOnWhileShown()`.
- **Hoofdwachtwoord wissen** (keuze Neil 12-12-2026: vast gedrag, geen optie): het invulveld is na elke poging leeg,
  ook bij een fout wachtwoord (Windows `UnlockPage._submit`, Android ontgrendelscherm en `ui/QuickUnlock.kt`).
- **Menupictogrammen** (wens Neil 12-12-2026): elk menu-onderdeel heeft een pictogram. Windows: `look.menu_icon(naam)`
  met `ui/ui_icons.py` (Material Icons, gemaakt door `tools/make_icons.py`); Android: `leadingIcon` bij elk
  `DropdownMenuItem`.

- **Instellingen** (wens Neil 13-12-2026): uitleg nooit direct in beeld maar achter een i-symbool (Android `InfoButton`/
  `SettingSwitch`/`SectionTitle(tekst, uitleg)` in `ui/Screens.kt`; Windows `_with_info()` in `ui/dialogs.py`, opent
  `QWhatsThis`). Volgorde Android: Inloggegevens invullen (invuldienst + passkeys) › Beveiliging › Uiterlijk ›
  Automatische back-up › Deze database. Eén keer na de installatie biedt de app aan de invuldienst aan te zetten
  (`AutofillOffer`, `prefs.autofillOffered`). Twaalf accentkleuren (blue/indigo/purple/pink/red/orange/yellow/green/
  teal/brown/graphite/mono), gelijk in `ui/Theme.kt` en `ui/theme.py`; tekst op het accentvlak donker bij luminantie
  > 0,40. Nergens de naam van Neil in voorbeelden of testdata.
- **Beveiliging nagelopen 13-12-2026** (niet opnieuw losser maken):
  - Zelfde site = `core/sites.py` / `data/Sites.kt` (test controleert dat de lijsten gelijk zijn): gelijk of
    subdomein, maar niet via een gedeeld domein (co.uk, github.io, synology.me …; selectie, geen volledige Public
    Suffix List).
  - Android-invuldienst gelooft het webadres alleen van een vertrouwde browser (`data/Browsers.kt`: pakketnaam én
    ondertekening uit de lijsten in `assets/`); bij elke andere app telt alleen de app zelf. Op een http-pagina staat
    er niets direct in de lijst.
  - Android vergrendelt op de echte klok (`Session.lockAt`, `elapsedRealtime`): de Handler-timer loopt niet door in
    slaapstand. `Session.vault` controleert dat bij elke aanroep.
  - Android wist het klembord ook als de app op de achtergrond is (lezen mag dan niet, wissen wel).
  - Tijdelijke bijlagen worden ook bij het starten gewist (beide).
  - Windows: browserkoppelingen staan in de database (Meta/CustomData `KPXC_BROWSER_<naam>`, zoals KeePassXC), niet
    meer in settings.json (oude verhuizen vanzelf); `set-login` op een bestaand item vraagt bevestiging in het venster;
    een update zonder sha256 wordt niet gedownload.
  - Windows (keuze Neil 13-12-2026, "zoveel mogelijk veiligheid"): `get-logins` geeft een item pas door nadat de
    gebruiker dat in het venster voor die site heeft toegestaan (`BrowserAccessDialog`, Enter = weigeren). "Onthouden"
    staat per item in CustomData `KeePassXC-Browser Settings` (JSON met "Allow", zoals KeePassXC:
    `Vault.browser_sites/allow_browser_site`); "één keer" en weigeren gelden tot de database vergrendelt
    (`BrowserBridge._session`). Zo kan een gekaapte extensie niets ongezien opvragen.
  - Bekende grenzen: een programma dat onder hetzelfde Windows-account draait kan met de pipe praten (zoals bij
    KeePassXC); een gekoppelde app op Android wordt herkend aan de pakketnaam; geheimen staan als gewone tekst in het
    werkgeheugen zolang de kluis open is.

- **Hoofdvenster Windows (wens Neil 13-12-2026, aangepast 16-12-2026):** bovenaan het lint (`pages.Ribbon`, in het
  hoofdvenster, ook op het begin- en ontgrendelscherm): Nieuw / Groep / Generator / Vergrendelen (menu: deze of alle) |
  Controle / Prullenbak | Importeren / Exporteren | Instellingen / Afsluiten (wens Neil 16-12-2026). **Niets met
  instellingen in het lint, ook het noodblad niet** (wens Neil): alles staat op de pagina Instellingen
  (`ui/settings_page.py`, tabbladen Uiterlijk / Beveiliging / Database / Browser / Algemeen zoals in IDP lite; geen knop
  Opslaan, elke wijziging geldt meteen; tabblad Database kiest de open database en heeft hoofdwachtwoord, Windows Hello,
  apparaten, noodblad, favoriet). Daaronder de tabbladen van de databases en het zoekveld. Vergrendelen blijft bruikbaar op een
  vergrendeld tabblad zolang een andere database open is. Vensterformaat: `_restore_window`/`_save_window`
  (`settings.window`), buiten de schermen = midden op het hoofdscherm. `VaultPage.refresh_icons()` tekent de pictogrammen opnieuw na een themawissel (daardoor waren ze in het
  lichte thema bijna onzichtbaar). Gegevens van het item: `settings.detail_position` right / bottom / hidden
  (`set_detail_position`, binnenste splitter `content`). Instellingen › Beveiliging gebruikt alleen keuzelijsten (geen
  getalvelden). Pijltjes van keuzelijsten en getalvelden zijn eigen afbeeldingen in de tekstkleur (`theme._arrow_files`,
  map `%LOCALAPPDATA%\NVict Pass\Thema`). Vinkjes en keuzerondjes hebben een eigen rand en vulling (in het donkere
  thema was een vinkje niet te zien, gemeld door Neil 13-12-2026). "Scherm aan houden bij een getoond wachtwoord" bestaat op Windows niet meer
  (alleen Android). **Starten met Windows:** `core/autostart.py` (HKCU Run "NVict Pass", parameter `--autostart` =
  geminimaliseerd starten); alleen in de geïnstalleerde versie, niet in de Store-versie; de installer haalt de regel weg.
- **Actief blijven bij sluiten** (wens Neil 13-12-2026, standaard aan: `settings.close_to_tray`): het kruisje verbergt
  het venster, het programma blijft in het systeemvak (`MainWindow._setup_tray`, menu Openen / Vergrendelen /
  Afsluiten). Echt afsluiten = `MainWindow.quit()` (knop Afsluiten in het lint, Ctrl+Q, systeemvak); ook de update en
  het afsluiten van Windows (`commitDataRequest`) zetten `_quitting`. `app.py`: `setQuitOnLastWindowClosed(False)`, en
  één exemplaar per gebruiker (QLocalServer `nvict-pass-venster-<hash>`): een tweede start toont het bestaande venster.
  Met `--autostart` roept `app.py` `MainWindow.start_from_windows()` aan (wens Neil 14-12-2026, instelbaar:
  `settings.unlock_on_autostart`, standaard aan): het ontgrendelvenster komt in beeld (Windows Hello vanzelf), en na het
  ontgrendelen gaat het venster naar het systeemvak (`_go_to_background`; zonder systeemvak geminimaliseerd, behalve als
  'vergrendelen bij minimaliseren' aan staat). Uit, of nog geen database: vergrendeld zonder venster zoals voorheen.
- **Vragen van de browser altijd bovenop** (melding Neil 13-12-2026: bij een tweede browser kwam de vraag om te koppelen
  niet in beeld): `MainWindow._ask()` zet koppelen / toestaan per website / wachtwoord bijwerken / passkeys op
  "altijd bovenop" en zonder ouder als het hoofdvenster verborgen of geminimaliseerd is (`_prompt_parent`). Het
  hoofdvenster zelf komt daarbij niet meer naar voren. Oorzaak bij Neil niet zeker vastgesteld. Door Neil bevestigd
  (13-12-2026): actief blijven bij sluiten, één exemplaar en het koppelen van een tweede browser werken.
- **KeePassHttp** (vraag Neil 13-12-2026): wordt niet ondersteund. De instellingen die KeePassHttp in de database zette
  (item "KeePassHttp Settings", veld "KeePassHttp Settings" per item) blijven staan maar worden niet gebruikt; de
  browserkoppeling loopt via KeePassXC-Browser en kiest op het adres van het item.

## Wenslijst (nog niet gebouwd)

- Windows: de knop **Afsluiten** in het lint vraagt eerst of NVict Pass echt helemaal moet afsluiten (daarna werkt
  invullen in de browser niet meer tot het programma weer draait). Wens Neil 16-12-2026.

## Huisstijl

- Pictogram = de ring van de NVict-huisstijl (keuze Neil 16-12-2026 uit een reeks voorbeelden; vervangt het schild):
  donkere schijf `#0F0F18`, dikke open ring in de kleur van het programma (NVict Pass: `#1596BA`) en een wit
  lijnsymbool (sleutel). Alle NVict-programma's hebben zo'n ring met een eigen kleur en symbool. Bron:
  `msix/make_icon.py` (in elk NVict-project hetzelfde bestand, alleen `APP` verschilt; maakt `favicon.ico`, `logo.png`,
  `msix/logo_1024.png`, Store-tegels, Play-icoon, logo in de app en de Android-vectoren
  `res/drawable/ic_launcher_foreground.xml` + `ic_launcher_monochrome.xml`) en draait zelf `msix/make_assets.py`.
  Tot en met 48 pixels (taakbalk, Startmenu) een dikkere ring en een groter symbool (wens Neil 21-12-2026: op de
  taakbalk was de sleutel te klein); `favicon.ico` heeft alle formaten (`ICO_ALL`), ook 20/30/36/40 voor schermschaal
  125-150%. Deze aanpassing staat alleen in de `make_icon.py` van NVict Pass. Niet op een toestel of pc bekeken.
- Privacyverklaring en disclaimer: `legal/*.txt` (UTF-8 met BOM) → in het programma (Over), de installer en via
  `python web/make_pages.py` op de website. De Android-app linkt naar de webpagina's.

## Stand (13-12-2026)

- Windows: op Neils pc gebouwd met het Release-programma van `_nvict_build` (NVictPass aanvinken, "Code signen" uit) en
  geïnstalleerd. Door Neil bevestigd in Chrome met KeePassXC-Browser: koppelen, invullen en de bevestiging per website
  werken. In Chrome moet de sitetoegang van de extensie op "Op alle sites" staan, anders vraagt Chrome steeds om de
  pagina opnieuw te laden. Een passkey opslaan via de extensie werkt ook (Neil 13-12-2026; in de
  extensie moet "Passkeys inschakelen" aan staan, anders slaat Windows hem zelf op). Inloggen met een passkey werkt ook (Neil
  14-12-2026, na opnieuw aanmaken: de sleutel van een dag eerder gaf "Geen inloggegevens aangetroffen" = de site vroeg
  een andere sleutel op dan in de kluis stond; oorzaak niet vastgesteld. Zoeken: "Passkey-terugval" in de extensie
  tijdelijk uit, dan is de foutmelding te zien in plaats van het venster van Windows). Nog niet door Neil bevestigd:
  Windows Hello, starten met Windows, de Store-versie.
- De map `NVict-Pass` op Neils pc is met losse bestanden bijgewerkt (niet met git): vóór een `git pull` daar eerst
  `git fetch` en `git reset --hard origin/main`.
- Android: testversie 1.0.2 crashte bij Database openen; opgelost (fragment). Latere functies zijn gebouwd en door de
  tests, **niet op een toestel getest** (groepen, bijlagen, invuldienst, passkeys, wisselen, wachtwoord wijzigen).
  Wel bevestigd door Neil (14-12-2026): op de telefoon inloggen met een passkey die op de pc is aangemaakt.
- Versie 1.1.0 (16-12-2026, keuze Neil): tabbladen, instellingenpagina, zoeken naar mappen, bijlagen in Bewerken. Het
  versienummer alleen wijzigen na overleg met Neil.
- De keystore staat ook op de NAS: de map `NVictPython` op Neils pc (met `NVict-Pass\signing\nvict-pass.jks`) wordt naar de
  NAS gesynchroniseerd (Neil, 13-12-2026).
- Website (13-12-2026): in de lokale map `nvict-web` staan `nvict-pass.html` + `nvict-pass.css` (opzet van
  `nvict-auth.html`), `images\nvict_pass_logo.png` (= `msix/logo_1024.png`) en een blok `sec-nvpass` op
  `Software-Download.html`. Nog zonder schermafbeelding; Neil zet de map zelf online. Bij een functiewijziging de tekst
  daar bijwerken.
- Software-overzicht (13-12-2026, wens Neil): op `Software-Download.html` staat per programma een banner van 1024x500
  (`images\nvict_<naam>_banner.png`, klasse `nvict-banner`, regels onderaan `Software-Download.css`) in plaats van het
  logo. Maken: `NVictPython\_website_banners\make_banners.py` (zie LEESMIJ daar). De schermafbeelding in de banner van
  NVict Pass is nagemaakt met voorbeeldgegevens (`src\pass.png`); vervangen door een echte als Neil die heeft.
- Nog te doen door Neil: naam reserveren in Partner Center, schermafbeeldingen (ook één voor de productpagina),
  website online zetten.
- Google Play (17-12-2026): de app "NVict Pass - wachtwoordkluis" (`nl.nvict.pass`) is aangemaakt in de Play Console
  (gratis, standaardtaal Nederlands). Ingevuld: Nederlandse naam en teksten (concept, uit `PLAY-STORE.md`; de regel
  "Open source onder de GPL-3.0-licentie" is weggelaten zolang de repo privé is), categorie Tools, contact
  software@nvict.nl / https://nvict.nl, en alle verklaringen bij App-content (privacybeleid, geen advertenties, geen
  beperkte toegang, classificatie "alle leeftijden", doelgroep 13 jaar en ouder, geen gegevensverzameling, geen
  advertentie-ID, handelaarsstatus van toepassing). Later die dag ook: pictogram, functieafbeelding NL/EN,
  vijf schermafbeeldingen per taal (1080x1920) en de Engelse vermelding (en-US). Nog niet: de keuze bij "Verklaring over
  AI-items" (Neil), landen en de eerste AAB. De AAB staat sinds deze dag ook in de release op GitHub (`android-v1.1.N`); de eerste keer zet Neil hem
  zelf in Testen > Interne test.
- Schermafbeeldingen Android voor Google Play (17-12-2026): `android/app/src/test/.../ScreenshotTest.kt` (Robolectric,
  twee testdatabases met verzonnen items, de echte schermen via `App(vm)`, venster zelf getekend omdat `captureToImage`
  onder Robolectric blijft wachten) → workflow `Schermafbeeldingen Android` (`screenshots-android.yml`) zet ze in
  `android/distribution/play-store/schermafbeeldingen/{nl,en}/` (1080x1920). Functieafbeelding:
  `python android/distribution/play-store/make_feature_graphic.py` (na nieuwe schermafbeeldingen opnieuw draaien).
