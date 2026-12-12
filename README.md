# NVict Pass

Eenvoudige, veilige wachtwoordkluis van NVict Service, voor Windows en Android.

- **Bestandsformaat:** KeePass (KDBX 4), AES-256 met Argon2id (64 MiB, 5 rondes). Werkt ook met KeePass, KeePassXC en KeePassDX.
- **Noodblad:** na het maken van een database print je een blad waarop je zelf het hoofdwachtwoord schrijft. Met sleutelbestand komt er een herstelcode op.
- **Windows Hello / vingerafdruk:** snel ontgrendelen; om de 7 dagen (instelbaar) toch het hoofdwachtwoord.
- **Sleutelbestand:** optioneel, in het KeePass 2.0-formaat.
- **Generator:** cryptografisch willekeurige wachtwoorden.
- **Delen tussen apparaten:** zet de database in OneDrive, Google Drive, Dropbox, Synology Drive, Nextcloud of een netwerkmap. Wijzigingen van verschillende apparaten worden automatisch samengevoegd (zoals KeePassXC: per item de nieuwste versie, verwijderingen reizen mee).

## Mappen

| Map | Inhoud |
|---|---|
| `nvict_pass/core` | Database, samenvoegen, sleutelbestand, generator, Windows Hello, cloudmappen |
| `nvict_pass/ui` | Windows-app (PySide6) |
| `tests` | Tests (`python -m pytest tests`) |
| `msix` | Microsoft Store-pakket (manifest, afbeeldingen, teksten) |
| `android` | Android-app (Kotlin/Compose, kotpass) |

## Windows

Ontwikkelen: `pip install -r requirements.txt` en `python NVict_Pass.py`.

Release via `_nvict_build` (zoals de andere NVict-programma's): `python build.py` maakt de exe, de installer
`NVict_Pass_Setup.exe`, het versiebestand voor de update-check en het MSIX-pakket voor de Store.

GitHub Actions test en bouwt bij elke push een testversie (artifact *NVict_Pass-windows-testbuild*).

## Android

GitHub Actions bouwt bij elke push in `android/` een APK. Met de secrets `KEYSTORE_BASE64`, `KEYSTORE_PASSWORD`
(en eventueel `KEY_ALIAS`) wordt het een ondertekende release, anders een testversie.

## Licentie

GPL-3.0. Gebruikt pykeepass (GPL-3.0) en kotpass (MIT).
