# NVict Pass

Eenvoudige, veilige wachtwoordkluis van NVict Service, voor Windows en Android.

- **Bestandsformaat:** KeePass (KDBX 4), AES-256 met Argon2id (64 MiB, 5 rondes). Werkt ook met KeePass, KeePassXC en KeePassDX.
- **Noodblad:** na het maken van een database print je een blad waarop je zelf het hoofdwachtwoord schrijft. Met sleutelbestand komt er een herstelcode op.
- **Windows Hello / vingerafdruk:** snel ontgrendelen; om de 7 dagen (instelbaar) toch het hoofdwachtwoord.
- **Sleutelbestand:** optioneel, in het KeePass 2.0-formaat.
- **Generator:** cryptografisch willekeurige wachtwoorden.
- **Groepen, extra velden en bijlagen** zoals in KeePass; meerdere databases met favorieten; prullenbak, labels, vervaldatum en geschiedenis.
- **Uiterlijk:** thema (ook echt zwart), accentkleur, tekstgrootte, lijstweergave, eenvoudige pictogrammen, groepskleuren, vastzetten en sorteren.
- **Wachtwoordcontrole** (zwak, dubbel, oud, verlopen), **automatische back-up** naar een eigen map, **importeren/exporteren** (CSV) en **woordenzinnen**.
- **Invullen:** op Android via de invuldienst (apps en Chrome), op Windows via de browserextensie KeePassXC-Browser.
- **Delen tussen apparaten:** zet de database in OneDrive, Google Drive, Dropbox, Synology Drive, Nextcloud of een netwerkmap. Wijzigingen van verschillende apparaten worden automatisch samengevoegd (zoals KeePassXC: per item de nieuwste versie, verwijderingen reizen mee).

## Mappen

| Map | Inhoud |
|---|---|
| `nvict_pass/core` | Database, samenvoegen, sleutelbestand, generator, Windows Hello, cloudmappen |
| `nvict_pass/ui` | Windows-app (PySide6) |
| `nvict_pass/browser` | Browserkoppeling (KeePassXC-Browser, native messaging; `NVict_Pass_Browser.exe`) |
| `tests` | Tests (`python -m pytest tests`) |
| `msix` | Microsoft Store-pakket (manifest, afbeeldingen, teksten); `make_icon.py` maakt het pictogram |
| `legal`, `web` | Privacyverklaring en disclaimer, en de webpagina's die daaruit gemaakt worden |
| `android` | Android-app (Kotlin/Compose, kotpass) |

## Windows

Ontwikkelen: `pip install -r requirements.txt` en `python NVict_Pass.py`.

Release via `_nvict_build` (zoals de andere NVict-programma's): `python build.py` maakt de exe, de installer
`NVict_Pass_Setup.exe`, het versiebestand voor de update-check en het MSIX-pakket voor de Store.

GitHub Actions test en bouwt bij elke push een testversie (artifact *NVict_Pass-windows-testbuild*).

Microsoft Store: zie `msix/STORE_INDIENEN.md`.

## Android

GitHub Actions bouwt bij elke push in `android/` een APK en een AAB. Met de secrets `KEYSTORE_BASE64` en
`KEYSTORE_PASSWORD` wordt het een ondertekende release (`android-v1.0.<nummer>`) en gaat de AAB, met
`PLAY_SERVICE_ACCOUNT_JSON`, naar de interne test van Google Play; anders komt er een testversie.
Zie `android/LEESMIJ.md`.

## Privacy en disclaimer

De teksten staan in `legal/`. Ze staan in het programma (Over NVict Pass), de installer vraagt akkoord met de
disclaimer, en `python web/make_pages.py` maakt er de webpagina's van (`web/`), die met een release naar
`nvict.nl/software/NVict_Pass/` gaan. De Android-app linkt daarnaar.

## Licentie

GPL-3.0. Gebruikt pykeepass (GPL-3.0) en kotpass (MIT).
