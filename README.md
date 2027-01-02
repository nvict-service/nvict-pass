# NVict Pass

Eenvoudige wachtwoordkluis van [NVict Service](https://nvict.nl), voor Windows en Android. Dit is de broncode.

Downloaden: [nvict.nl](https://www.nvict.nl/nvict-pass.html) of Google Play en de Microsoft Store.

- **Bestandsformaat:** KeePass (KDBX 4), AES-256 met Argon2id (64 MiB, 5 rondes). Werkt ook met KeePass, KeePassXC en KeePassDX.
- **Noodblad:** na het maken van een database print je een blad waarop je zelf het hoofdwachtwoord schrijft. Met sleutelbestand komt er een herstelcode op.
- **Windows Hello / vingerafdruk:** snel ontgrendelen; na een instelbare tijd toch het hoofdwachtwoord.
- **Sleutelbestand:** optioneel, in het KeePass 2.0-formaat.
- **Generator:** cryptografisch willekeurige wachtwoorden.
- **Groepen, extra velden en bijlagen** zoals in KeePass; meerdere databases met favorieten; prullenbak, labels, vervaldatum en geschiedenis.
- **Uiterlijk:** thema (ook echt zwart), accentkleur, tekstgrootte, lijstweergave, eenvoudige pictogrammen, groepskleuren, vastzetten en sorteren.
- **Wachtwoordcontrole** (zwak, dubbel, oud, verlopen), **automatische back-up** naar een eigen map, **importeren/exporteren** (CSV) en **woordenzinnen**.
- **Invullen:** op Android via de invuldienst (apps en Chrome), op Windows via de browserextensie KeePassXC-Browser.
- **Delen tussen apparaten:** zet de database in OneDrive, Google Drive, Dropbox, Synology Drive, Nextcloud of een netwerkmap. Wijzigingen van verschillende apparaten worden automatisch samengevoegd (zoals KeePassXC: per item de nieuwste versie, verwijderingen reizen mee).
- **Samenvoegen met een ander bestand:** bijvoorbeeld een conflictkopie van de cloud, met eerst een overzicht van de verschillen. Op Windows wordt zo'n kopie vanzelf herkend.

## Mappen

| Map | Inhoud |
|---|---|
| `nvict_pass/core` | Database, samenvoegen, sleutelbestand, generator, Windows Hello, cloudmappen |
| `nvict_pass/ui` | Windows-programma (PySide6) |
| `nvict_pass/browser` | Browserkoppeling (KeePassXC-Browser, native messaging) |
| `android` | Android-app (Kotlin/Compose, kotpass) |
| `tests` | Tests van het Windows-programma |
| `msix` | Manifest, pictogrammen en teksten voor het Windows-pakket |
| `legal` | Privacyverklaring en disclaimer |

## Zelf bouwen

**Windows** (Python 3.12):

    pip install -r requirements.txt
    python NVict_Pass.py                        (starten)
    python -m pytest tests                      (testen)
    pyinstaller --noconfirm NVict_Pass.spec     (programma maken in dist/NVict_Pass)

De installer wordt gemaakt met Inno Setup: `iscc /DVERSION=<versie> NVict_Pass.iss`.

**Android** (JDK 21, Android SDK):

    cd android
    ./gradlew testDebugUnitTest assembleDebug

Een zelf gebouwde app heeft een andere ondertekening dan die van NVict Service en kan dus niet over die app heen
geïnstalleerd worden. De ondertekensleutels staan niet in deze repo.

## Een beveiligingsprobleem melden

Mail naar software@nvict.nl. Zet het niet in een openbaar issue.

## Licentie

GPL-3.0, zie `LICENSE`. Onderdelen van anderen staan in `THIRD_PARTY_NOTICES.md`.
