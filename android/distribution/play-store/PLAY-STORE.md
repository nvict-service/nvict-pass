# NVict Pass — alles voor de Play Console

Kopieer de teksten hieronder in de Play Console. De lengtes zijn gecontroleerd tegen de limieten van Google.

## 1. Winkelvermelding (*Groeien > Winkelvermelding > Standaard winkelvermelding*)

**App-naam** (max. 30 tekens)

```
NVict Pass - wachtwoordkluis
```

**Korte beschrijving** (max. 80 tekens)

```
Al je wachtwoorden versleuteld op één plek. KeePass-formaat, geen advertenties.
```

**Volledige beschrijving** (max. 4000 tekens)

```
NVict Pass is een eenvoudige, veilige wachtwoordkluis van NVict Service. Bewaar al je wachtwoorden versleuteld op één plek en open ze met je vingerafdruk. Zonder account, zonder advertenties en zonder internettoegang.

VEILIG VERSLEUTELD
• Je wachtwoorden staan in één databasebestand, versleuteld met AES-256 en Argon2id
• Alleen te openen met je hoofdwachtwoord, eventueel samen met een sleutelbestand
• Het KeePass-formaat (KDBX 4): ook te openen met KeePass, KeePassXC en KeePassDX
• De app heeft geen internettoegang; schermafbeeldingen van de app zijn geblokkeerd

SNEL ONTGRENDELEN
• Ontgrendelen met je vingerafdruk of gezicht
• Om de 7 dagen (instelbaar) vraagt de app toch je hoofdwachtwoord, zodat je het niet vergeet
• Automatisch vergrendelen als de app in de achtergrond staat

NOODBLAD
• Bij een nieuwe database maak je een noodblad om af te drukken, met lege vakken voor je hoofdwachtwoord
• Gebruik je een sleutelbestand, dan staat er een herstelcode op. Ben je het sleutelbestand kwijt, dan maak je het met die code opnieuw

WACHTWOORDEN BEHEREN
• Titel, gebruikersnaam, wachtwoord en website per item
• Zoeken, kopiëren met één tik; het klembord wordt na 30 seconden (instelbaar) gewist
• Sterke wachtwoorden maken met de generator, met een meter voor de sterkte

OP AL JE APPARATEN
• Zet je database in OneDrive, Google Drive, Dropbox, Synology Drive of Nextcloud en open hem via die app
• Gebruik hem ook met NVict Pass voor Windows
• Wijzigingen van verschillende apparaten worden vanzelf samengevoegd
• De laatste 5 versies van je database blijven als reservekopie in de app bewaard

Beschikbaar in het Nederlands en Engels. Open source onder de GPL-3.0-licentie.

NVict Service uit Sluis helpt particulieren en bedrijven met IT. Meer informatie: www.nvict.nl
```

### Engelse vertaling (*Winkelvermelding > Vertalingen beheren > Engels (Verenigde Staten) – en-US*)

**App name**

```
NVict Pass - password vault
```

**Short description**

```
All your passwords encrypted in one place. KeePass format, no ads.
```

**Full description**

```
NVict Pass is a simple, secure password vault by NVict Service. Keep all your passwords encrypted in one place and open them with your fingerprint. No account, no ads and no internet access.

SECURELY ENCRYPTED
• Your passwords are stored in one database file, encrypted with AES-256 and Argon2id
• Opens only with your master password, optionally together with a key file
• KeePass format (KDBX 4): also opens in KeePass, KeePassXC and KeePassDX
• The app has no internet access; screenshots of the app are blocked

QUICK UNLOCK
• Unlock with your fingerprint or face
• Every 7 days (adjustable) the app still asks for your master password, so you do not forget it
• Locks automatically when the app is in the background

EMERGENCY SHEET
• When you create a database, you make an emergency sheet to print, with empty boxes for your master password
• If you use a key file, the sheet also has a recovery code. Lost the key file? Recreate it with that code

MANAGE YOUR PASSWORDS
• Title, user name, password and website for each item
• Search, copy with one tap; the clipboard is cleared after 30 seconds (adjustable)
• Create strong passwords with the generator, with a strength meter

ON ALL YOUR DEVICES
• Put your database in OneDrive, Google Drive, Dropbox, Synology Drive or Nextcloud and open it through that app
• Use it with NVict Pass for Windows as well
• Changes from different devices are merged automatically
• The last 5 versions of your database are kept in the app as a backup

Available in English and Dutch. Open source under the GPL-3.0 licence.

NVict Service from Sluis (the Netherlands) helps people and businesses with IT. More information: www.nvict.nl
```

### Afbeeldingen

| Onderdeel | Bestand / eis |
|---|---|
| App-icoon 512×512 | `android/distribution/play-icon-512.png` (gemaakt door `msix/make_icon.py`) |
| Feature graphic 1024×500 | nog te maken (verplicht) |
| Telefoonscreenshots | minimaal 2, maximaal 8 |

**Screenshots maken:** de app blokkeert schermafbeeldingen (`FLAG_SECURE`), dus een gewone screenshot op de
telefoon geeft een zwart beeld. Maak ze met een testbuild waarin dat even uit staat, of in de Android-emulator.
Gebruik altijd een **testdatabase met verzonnen items**, nooit je eigen wachtwoorden of gegevens van klanten.

1. Beginscherm met Database openen / Nieuwe database maken
2. Ontgrendelen met vingerafdruk
3. De lijst met items
4. Een item bewerken met de generator
5. Het noodblad

**Overige gegevens**

| Veld | Invullen |
|---|---|
| Categorie | App > **Hulpprogramma's** (Tools) |
| Tags | Wachtwoordbeheer, Beveiliging, Productiviteit |
| E-mailadres | je zakelijke e-mailadres (verplicht, wordt openbaar getoond) |
| Website | `https://www.nvict.nl/software/NVict_Pass/` |

## 2. App-inhoud (*Beleid > App-inhoud*)

| Onderdeel | Antwoord |
|---|---|
| Privacybeleid | `https://www.nvict.nl/software/NVict_Pass/privacy.html` (bron: `legal/privacy.txt`, pagina `web/privacy.html`; gaat mee met de Windows-release naar de websitemap) |
| Advertenties | **Nee**, de app bevat geen advertenties |
| App-toegang | **Alle functionaliteit is beschikbaar zonder speciale toegang** |
| Doelgroep en content | Leeftijdsgroep **18 en ouder**; app is niet bedoeld voor kinderen |
| Overheidsapp | Nee |
| Financiële functies | Mijn app biedt geen financiële functies |
| Gezondheid | Mijn app heeft geen gezondheidsfuncties |
| Nieuwsapp | Nee |

### Gegevensveiligheid (Data safety)

| Vraag | Antwoord |
|---|---|
| Verzamelt of deelt je app een van de vereiste typen gebruikersgegevens? | **Nee** |

Klopt ook technisch: de app vraagt geen internettoestemming aan (geen `INTERNET` in het manifest), bevat geen
analytics- of advertentie-SDK's en verwerkt alles op het toestel. Het databasebestand staat op een plek die de
gebruiker zelf kiest (ook een cloud-app); dat telt niet als verzamelen door de ontwikkelaar.

### Leeftijdsclassificatie (vragenlijst IARC)

- Categorie: **Alle andere app-typen** (hulpprogramma)
- Alle vragen over geweld, angst, seksualiteit, taal, drugs, gokken enz.: **Nee**
- Kunnen gebruikers met elkaar communiceren of content delen in de app? **Nee**
- Deelt de app de locatie van de gebruiker? **Nee**
- Kunnen gebruikers digitale goederen kopen? **Nee**

Verwachte uitkomst: PEGI 3 / Iedereen.

## 3. Prijs en landen

- **Gratis** (een gratis app kan later niet meer betaald worden)
- Landen: alle landen, of alleen Nederland en België

## 4. Release

- Eerste AAB handmatig uploaden bij *Testen > Interne test* (zie `android/LEESMIJ.md`)
- Release notes staan in `android/distribution/whatsnew/whatsnew-nl-NL` en `whatsnew-en-US` (max. 500 tekens per taal)
