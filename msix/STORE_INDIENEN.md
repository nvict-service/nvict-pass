# NVict Pass in de Microsoft Store

Het Store-pakket is `Output/NVictPass.msix`. Het wordt gemaakt door de stap `msix` van
`python build.py` (alleen het pakket: `python build.py --no-sign --only exe,msix`).
Het pakket is niet ondertekend: dat doet de Store na de certificering.

## Stand

- Naam **NVict Pass** gereserveerd op 17-12-2026. Store-ID `9PMB477XZZF3`,
  https://apps.microsoft.com/detail/9PMB477XZZF3
- Productidentiteit gecontroleerd: `NVictService.NVictPass` en de uitgever in `app_meta.yaml` kloppen.
  Package Family Name: `NVictService.NVictPass_dskmrxrxc8dr2`.
- Testpakket (versie 1.1.1) op 17-12-2026 door Neil geïnstalleerd met de gewone versie verwijderd: alles werkte,
  ook de koppeling met de browser. Zelf testen: `msix\Testpakket maken.bat` na een build, daarna
  `Output\storetest\Installeren.bat`; `Verwijderen.bat` haalt het pakket en het certificaat weer weg.
- **Ingediend voor certificering op 17-12-2026** (Submission 1, versie 1.1.1.0): gratis, alle markten, categorie
  Beveiliging › Persoonlijke beveiliging, leeftijd 3+, vermelding Nederlands en Engels (Engels zelf vertaald, niet
  nagelezen) met elk de vijf schermafbeeldingen, toelichting bij runFullTrust onder Aanvullende testgegevens.
  De regel "open source (GPL-3.0)" staat niet in de vermelding zolang de repo privé is.
- Schermafbeeldingen: `msix/store-screenshots/{nl,en}/`, gemaakt door `tools/make_screenshots.py` (het echte venster
  met een testdatabase vol verzonnen items) in de workflow `Schermafbeeldingen`. Verandert een scherm zichtbaar,
  draai de workflow dan opnieuw.

## 1. Eenmalig: de app aanmaken in Partner Center

1. Ga naar https://partner.microsoft.com/dashboard → **Apps en games** → **Nieuw product** →
   **MSIX- of PWA-app**.
2. Reserveer de naam **NVict Pass**.
3. Open **Productbeheer → Productidentiteit** en vergelijk met `app_meta.yaml`:
   - `Package/Identity/Name` → `msix_identity_name`
   - `Package/Identity/Publisher` → `msix_publisher`

   Wijkt er iets af? Pas `app_meta.yaml` aan en bouw opnieuw. Een pakket met een
   verkeerde naam wordt bij het uploaden geweigerd. Zet daarna de Store-ID hier bij **Stand**.

## 2. Privacyverklaring (verplicht)

De pagina's staan in `web/` (gemaakt uit `legal/*.txt` met `python web/make_pages.py`) en gaan met de
stap `website` mee naar `nvict-web\software\NVict_Pass\`. Gebruik in Partner Center:

- https://www.nvict.nl/software/NVict_Pass/privacy.html

Controleer vóór het indienen in de browser of dit adres echt een pagina geeft (bij de
System Tool is een inzending afgewezen omdat de pagina nog niet online stond). Dezelfde pagina
is het privacybeleid in Google Play.

## 3. Inzending

- **Prijs:** gratis. **Categorie:** Beveiliging (of Hulpprogramma's en tools).
- **Leeftijd:** vragenlijst doorlopen; geen gebruikersinhoud, chat of aankopen → 3+.
- **Gebruikt persoonsgegevens:** ja (wachtwoorden van de gebruiker, alleen op zijn eigen apparaat), met de
  privacypagina hierboven.
- **Pakketten:** upload `Output/NVictPass.msix`. Groter dan 10 MB: met de hand in de pagina Pakketten slepen.
- **Beperkte mogelijkheden:** alleen `runFullTrust`. Geen beheerdersrechten en geen
  `unvirtualizedResources` (dat gaf bij de System Tool drie afwijzingen). Toelichting onder
  **Aanvullende testgegevens** (Engels, max. 500 tekens):

  > Desktop (Win32, Python/Qt) password manager by NVict Service, Sluis (NL). Needs runFullTrust
  > to read and write the KeePass database file the user selects (also in OneDrive, Dropbox or a
  > network folder) and to use Windows Hello for unlocking. No elevation, no drivers, no services,
  > no network access except the Store itself. Test: create a new database with any password.
  > Privacy: https://www.nvict.nl/software/NVict_Pass/privacy.html

### Tekst voor de Store (Nederlands)

**Korte omschrijving:** Bewaar al uw wachtwoorden versleuteld op één plek en ontgrendel met Windows Hello.

**Beschrijving:**

NVict Pass is een eenvoudige, veilige wachtwoordkluis. Uw wachtwoorden staan versleuteld in één
bestand dat u zelf kiest, en u opent ze met uw hoofdwachtwoord of met Windows Hello.

- Versleuteld met AES-256 en Argon2id, in het KeePass-formaat (KDBX 4): ook te openen met KeePass en KeePassXC
- Ontgrendelen met Windows Hello; om de 7 dagen (instelbaar) toch het hoofdwachtwoord, zodat u het niet vergeet
- Noodblad om af te drukken, met lege vakken voor uw hoofdwachtwoord
- Optioneel een sleutelbestand, met een herstelcode op het noodblad
- Sterke wachtwoorden maken met de generator
- Delen met uw telefoon en andere pc's via OneDrive, Google Drive, Dropbox, Synology Drive, Nextcloud of een
  netwerkmap; wijzigingen van verschillende apparaten worden vanzelf samengevoegd
- Groepen, extra velden en bijlagen zoals in KeePass; meerdere databases met favorieten
- Inlogvelden in Chrome, Edge en Firefox invullen met de gratis extensie KeePassXC-Browser
- Ook als app voor Android
- Geen account, geen advertenties, open source (GPL-3.0)

Wat past de app aan op uw computer? NVict Pass leest en schrijft alleen het databasebestand dat u kiest.
Instellingen, de laatste 5 reservekopieën van uw database en (als u dat aanzet) de koppeling met Windows Hello
staan in uw eigen profiel. Er gaat niets naar NVict Service.

**Schermafbeeldingen:** minstens één, 1366×768 of groter, in `msix/store-screenshots/`. Gebruik een
testdatabase met verzonnen items, nooit echte wachtwoorden of gegevens van klanten.

## 4. Verschillen met de gewone versie

| Onderdeel | Gewone versie | Store-versie |
|---|---|---|
| Bijwerken | eigen updatecontrole (nvict.nl, met sha256-controle) | de Store; de eigen controle doet niets (`updates.is_packaged()`) |
| Bestandskoppeling `.kdbx` | via de installer (extra keuze bij Openen met) | via het manifest |
| Instellingen | `%APPDATA%\NVict Pass` en `%LOCALAPPDATA%\NVict Pass` | waarschijnlijk dezelfde mappen (zoals bij NVict Sync gezien); niet getest |
| Browserkoppeling | registersleutels in HKCU voor de browsers | Windows schermt het register van Store-apps af: werkt waarschijnlijk niet (het venster meldt dat); niet getest |

## 5. Getest

Nog niets: het pakket is nog niet gebouwd of proefgeïnstalleerd.

Per release: de versie komt uit `version.py` (`1.0.0` → `1.0.0.0`) en moet per inzending
hoger zijn dan de vorige.
