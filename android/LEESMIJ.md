# NVict Pass (Android)

Android-versie van NVict Pass, de wachtwoordkluis van NVict Service. Native Kotlin/Jetpack Compose met
[kotpass](https://github.com/keemobile/kotpass) (MIT) voor het KeePass-formaat. Dezelfde database werkt in
NVict Pass voor Windows (map `nvict_pass/` in deze repo), KeePass, KeePassXC en KeePassDX.

## Functies
- Database openen via de bestandskiezer van Android, dus ook uit OneDrive, Google Drive, Dropbox, Synology Drive en
  Nextcloud. Nieuwe database maken met noodblad (afdrukken) en optioneel sleutelbestand met herstelcode.
- Ontgrendelen met vingerafdruk (BiometricPrompt + sleutel in de Android Keystore); na 7 dagen (instelbaar) weer het
  hoofdwachtwoord.
- Items met titel, gebruikersnaam, wachtwoord en website; zoeken, kopiëren (klembord gemarkeerd als gevoelig en na
  30 s gewist), generator met sterktemeter.
- Wijzigingen van een ander apparaat worden vóór het opslaan samengevoegd (zoals KeePassXC: per item de nieuwste
  versie). De laatste 5 versies blijven als reservekopie in de app.
- Geen internettoestemming, geen schermafbeeldingen (`FLAG_SECURE`), `allowBackup=false`.
- Nederlands en Engels (volgt de taal van het toestel).
- Instellingen › Privacyverklaring en Disclaimer openen de pagina's op nvict.nl (bron: `legal/` in de repo).

## Bouwen
Een push naar een branch `test/...` maakt alleen een testbuild (artifact, geen release en geen Play-upload).

Elke push naar `main` die iets in `android/` wijzigt, bouwt via GitHub Actions (`.github/workflows/android.yml`):
- de tests (`testDebugUnitTest`, o.a. een database die door de Windows-versie is gemaakt);
- een ondertekende **APK** als release op GitHub (`android-v1.0.<buildnummer>`, bestand
  `NVictPass-1.0.<buildnummer>.apk`) — voor de download op nvict.nl en om direct te installeren;
- een **AAB** die, als de Play-secret aanwezig is, automatisch naar de **interne test** van Google Play gaat.

De APK en AAB worden ondertekend met `signing/nvict-pass.jks` (alias `nvict-pass`; wachtwoord in de workflow), net als
bij NVict Auth. Dat kan alleen zolang de repo **privé** is. Wordt hij publiek: eerst de keystore en het wachtwoord uit
de repo halen en als secrets `KEYSTORE_BASE64` en `KEYSTORE_PASSWORD` zetten (die gaan nu al voor).
Wijzigingen in `*.md` of in `distribution/play-store/` geven geen nieuwe build.

De tag begint met `android-` omdat de Windows-versie in dezelfde repo releases `v<versie>` krijgt (via `_nvict_build`).

### GitHub-secret (Settings > Secrets and variables > Actions)
| Secret | Inhoud |
|---|---|
| `PLAY_SERVICE_ACCOUNT_JSON` | JSON-sleutel van het serviceaccount voor de Play Console (hetzelfde als bij NVict Reader) |

Bewaar `nvict-pass.jks` en het wachtwoord ook op de NAS en in de wachtwoordkluis. Dit is de **upload-key** voor Google
Play: zonder deze keystore kun je geen nieuwe versies uploaden en geen updates over de geïnstalleerde app heen zetten.

## Google Play: eenmalige stappen
Het ontwikkelaarsaccount (organisatie NVict Service) en het serviceaccount zijn dezelfde als voor NVict Reader; die
richt je één keer in volgens `LEESMIJ.md` in `nvict-reader-android`.

1. **App aanmaken** in de Play Console: naam `NVict Pass`, app/gratis, standaardtaal Nederlands. Alle teksten en
   antwoorden staan in [`distribution/play-store/PLAY-STORE.md`](distribution/play-store/PLAY-STORE.md).
2. **Privacybeleid:** `https://www.nvict.nl/software/NVict_Pass/privacy.html`. De pagina gaat mee met een
   Windows-release naar de websitemap (`web/privacy.html`); controleer in de browser dat hij online staat.
3. **Eerste upload** handmatig: download de `.aab` uit het artifact van de build en upload die bij
   *Testen > Interne test > Nieuwe release*. Daarna werkt de automatische upload.
4. Geef het serviceaccount in de Play Console bij NVict Pass het recht *Releases beheren*, en zet het JSON-bestand
   als secret `PLAY_SERVICE_ACCOUNT_JSON` in deze repo.

Release notes voor Play staan in `distribution/whatsnew/`; pas die aan vóór een push.

## Technisch
- Pakketnaam `nl.nvict.pass`, minimaal Android 8.0 (API 26), target API 36, JDK 21.
- `androidx.fragment` staat expliciet op 1.8.5: biometric 1.1.0 trekt anders fragment 1.2.5 mee, en die oude
  `FragmentActivity` liet de app crashen bij het openen van de bestandskiezer.
- Het pictogram is een vector (`res/drawable/ic_launcher_foreground.xml`), dezelfde vormen als
  `msix/make_icon.py` voor Windows en de Store.
