# NVict Pass (Android)

Android-versie van NVict Pass, de wachtwoordkluis van NVict Service. Native Kotlin/Jetpack Compose met
[kotpass](https://github.com/keemobile/kotpass) (MIT) voor het KeePass-formaat. Dezelfde database werkt in
NVict Pass voor Windows (map `nvict_pass/` in deze repo), KeePass, KeePassXC en KeePassDX.

## Functies
- Database openen via de bestandskiezer van Android, dus ook uit OneDrive, Google Drive, Dropbox, Synology Drive en
  Nextcloud. Nieuwe database maken met noodblad (afdrukken) en optioneel sleutelbestand met herstelcode.
- **Meerdere databases**: favorieten (ster) op het beginscherm; wisselen via de titel bovenaan of Menu › Andere
  database (de open database wordt eerst vergrendeld).
- Ontgrendelen met vingerafdruk (BiometricPrompt + sleutel in de Android Keystore); na 7 dagen (instelbaar, of
  **nooit**) weer het hoofdwachtwoord.
- **Groepen**: de mappen van een KeePass-database (ook genest) met een broodkruimelpad; groepen maken, hernoemen,
  verplaatsen en verwijderen.
- **Uiterlijk** (Instellingen › Uiterlijk, per toestel, meteen zichtbaar): thema zoals het toestel / licht / donker /
  echt zwart; accentkleur (blauw, paars, groen, oranje, rood, grafiet, of vanaf Android 12 de kleuren van de
  achtergrond); tekstgrootte; lijst compact / normaal / ruim; wat onder de titel staat; pictogrammen als gekleurd
  rondje of als eenvoudig pictogram (109 ingebouwde vormen, `ui/IconData.kt`; kiezen bij Bewerken); vastgezette items
  bovenaan; wachtwoord leesbaar (gekleurde cijfers en tekens). Sorteren via Menu › Sorteren. Code: `data/Appearance.kt`
  (`Look`), `ui/Theme.kt`, `ui/EntryIcons.kt`, `ui/AppearanceSettings.kt`.
- **Vastzetten** (ster bij een item), **groepskleur** (groepsmenu › Kleur), **labels** (bij Bewerken; filteren met de
  chips boven de lijst), **vervaldatum** (bij Bewerken; melding boven de lijst), **geschiedenis** (klokje bij een
  item; versie terugzetten), **wachtwoordcontrole** (Menu), **woordenzin** in de generator (`assets/words_nl.txt`).
- **Automatische back-up** (Instellingen): map kiezen via de mappenkiezer van Android; na elk opslaan een kopie
  "<naam> auto jjjj-mm-dd.kdbx", laatste 10 blijven (`data/AutoBackup.kt`). **Importeren/exporteren** (Instellingen ›
  Deze database): CSV van Chrome, Edge, Firefox, Bitwarden, KeePassXC of algemeen (`data/Transfer.kt`).
- **Prullenbak** (Menu › Prullenbak): verwijderde items en groepen terugzetten naar hun oude groep, definitief
  verwijderen of de prullenbak legen. Dezelfde prullenbak als in KeePass en op Windows.
- **Duidelijke lijst**: kaarten met een gekleurd rondje met de eerste letter (zelfde kleur als op Windows), groepen
  als paarse mappen; zoeken gaat door alle groepen en toont de groep.
- **Item**: gebruikersnaam, wachtwoord, website, **extra velden** (geheim = verborgen), notities en **bijlagen**
  (openen met een andere app via een tijdelijke kopie die bij vergrendelen wordt gewist, of opslaan als bestand).
  Bewerken: ook notities, extra velden en de groep. Bijlagen toevoegen kan (nog) alleen op Windows.
- **Hoofdwachtwoord wijzigen** (Instellingen), daarna een nieuw noodblad afdrukken.
- **Invuldienst** (Instellingen › Inloggegevens invullen): herkent inlogvelden in apps en browsers; met een open
  database staan de passende items direct in de lijst, anders "Ontgrendel NVict Pass". Na inloggen biedt Android aan
  de gegevens op te slaan (nieuw item of wachtwoord van een bestaand item bijwerken). Een item dat je voor een app
  kiest, krijgt het veld `AndroidApp` (zoals KeePassDX), zodat het de volgende keer herkend wordt.
  In Chrome ook: Instellingen › Automatisch invullen-services › Automatisch invullen via een andere service.
- Wijzigingen van een ander apparaat worden vóór het opslaan samengevoegd (zoals KeePassXC: per item de nieuwste
  versie; een verplaatsing naar een andere groep reist mee). De laatste 5 versies blijven als reservekopie in de app.
- **Samenvoegen met ander bestand** (menu): een tweede `.kdbx` (bijvoorbeeld een conflictkopie van de cloud) samenvoegen met de
  open database, na een overzicht van wat nieuw, gewijzigd en verwijderd is (`Vault.previewMerge`/`merge`, `ui/MergeScreens.kt`).
- Automatisch vergrendelen voor de hele app (ook het invulscherm) als hij een ingestelde tijd niet in beeld is.
- Geen internettoestemming, geen schermafbeeldingen (`FLAG_SECURE`), `allowBackup=false`.
- Nederlands en Engels (volgt de taal van het toestel).
- Instellingen › Privacyverklaring en Disclaimer openen de pagina's op nvict.nl (bron: `legal/` in de repo).

## Bouwen

    ./gradlew testDebugUnitTest assembleDebug

Met `KEYSTORE_PATH`, `KEYSTORE_PASSWORD` en `KEY_ALIAS` in de omgeving maakt `assembleRelease` een ondertekende versie.

## Technisch
- Pakketnaam `nl.nvict.pass`, minimaal Android 8.0 (API 26), target API 36, JDK 21.
- `androidx.fragment` staat expliciet op 1.8.5: biometric 1.1.0 trekt anders fragment 1.2.5 mee, en die oude
  `FragmentActivity` liet de app crashen bij het openen van de bestandskiezer.
- Code: `data/` (Vault, Merge, Session = de open database voor app én invuldienst, Prefs), `ui/` (MainViewModel,
  Screens.kt = start/ontgrendelen/nieuw/instellingen, VaultScreens.kt = groepen/lijst/item/bewerken),
  `autofill/` (PassAutofillService, AutofillActivity, FormParser/Matcher), `security/BiometricVault`.
- Het pictogram is een vector (`res/drawable/ic_launcher_foreground.xml`), dezelfde vormen als
  `msix/make_icon.py` voor Windows en de Store.
