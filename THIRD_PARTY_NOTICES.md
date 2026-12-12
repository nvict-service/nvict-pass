# Onderdelen van anderen

- **Pictogrammen** (`nvict_pass/core/icons.py`, `android/.../ui/IconData.kt`): vormen uit Material Icons (outlined) van
  Google, Apache License 2.0 — https://github.com/google/material-design-icons. Gemaakt met `tools/make_icons.py`.
- **Woordenlijst voor woordenzinnen** (`nvict_pass/core/words_nl.py`, `android/app/src/main/assets/words_nl.txt`):
  woorden uit de woordenlijst van OpenTaal (www.opentaal.org; BSD of CC BY 3.0), gekozen op volgorde van
  FrequencyWords van Hermit Dave (CC BY-SA 4.0, https://github.com/hermitdave/FrequencyWords).
- **Lijsten met vertrouwde browsers voor passkeys** (`android/app/src/main/assets/passkeys_privileged_apps_*.json`):
  overgenomen uit KeePassDX (https://github.com/Kunzisoft/KeePassDX, GPL-3.0); de lijst van Google komt oorspronkelijk
  van https://www.gstatic.com/gpm-passkeys-privileged-apps/apps.json.
- **Menupictogrammen** (`nvict_pass/ui/ui_icons.py`): ook uit Material Icons (Apache License 2.0), gemaakt met
  `tools/make_icons.py`.
- Python-bibliotheken en Android-bibliotheken: zie `requirements.txt` en `android/app/build.gradle.kts`.
