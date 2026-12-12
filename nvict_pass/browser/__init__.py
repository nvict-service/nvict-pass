# -*- coding: utf-8 -*-
"""Koppeling met de browserextensie KeePassXC-Browser (Chrome, Edge, Brave, Firefox).

- `host.py`: klein programma dat de browser start (native messaging). Doet de versleuteling
  van het KeePassXC-protocol en stuurt de verzoeken door naar het open NVict Pass-venster.
- `server.py`: de kant in NVict Pass zelf: koppelen (met bevestiging), inloggegevens zoeken,
  opslaan, groepen en de generator.
- `register.py`: aanmelden bij de browsers (register van Windows).
"""
