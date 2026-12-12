# -*- coding: utf-8 -*-
"""Noodblad: op papier, met lege vakken waarin de gebruiker zelf het hoofdwachtwoord schrijft.

Het hoofdwachtwoord wordt nooit door NVict Pass geprint. Wel de herstelcode van
het sleutelbestand (als dat gebruikt wordt), zodat dat bestand opnieuw te maken is.
"""
from __future__ import annotations

import html
from datetime import date
from pathlib import Path

from PySide6.QtGui import QPageLayout, QPageSize, QTextDocument
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import QMessageBox, QWidget

from ..core import keyfile as keyfilemod
from .i18n import T

_VIRTUAL_PRINTERS = ("pdf", "xps", "onenote", "fax")


def build_html(db_name: str, db_path: str, keyfile_path: str | None, key: bytes | None) -> str:
    e = html.escape
    today = date.today().strftime("%d-%m-%Y")
    keyfile_block = ""
    if key is not None:
        groups = keyfilemod.recovery_groups(key)
        rows = "".join(
            "<tr>" + "".join(f"<td class='code'>{g}</td>" for g in groups[i:i + 4]) + "</tr>"
            for i in range(0, 16, 4)
        )
        keyfile_block = f"""
        <h2>{T("Sleutelbestand", "Key file")}</h2>
        <p>{T("Deze database heeft ook een sleutelbestand nodig. Het staat hier:",
              "This database also needs a key file. It is stored here:")}<br>
        <b>{e(keyfile_path or "")}</b></p>
        <p>{T("Sleutelbestand kwijt? Kies bij het ontgrendelen <i>Herstel met de code van je noodblad</i> en typ deze code over:",
              "Lost the key file? When unlocking, choose <i>Restore with the code from your emergency sheet</i> and type this code:")}</p>
        <table class='codes' cellspacing='0' cellpadding='6'>{rows}</table>
        <p>{T("Controlegetal:", "Checksum:")} <span class='code'>{keyfilemod.checksum(key)}</span></p>
        """
    elif keyfile_path:
        keyfile_block = f"""
        <h2>{T("Sleutelbestand", "Key file")}</h2>
        <p>{T("Deze database heeft ook dit sleutelbestand nodig. Bewaar er een kopie van op een USB-stick:",
              "This database also needs this key file. Keep a copy on a USB stick:")}<br>
        <b>{e(keyfile_path)}</b></p>
        """

    return f"""
    <html><head><style>
      body {{ font-family: 'Segoe UI', Arial, sans-serif; font-size: 10.5pt; color: #1c1c1c; }}
      h1 {{ font-size: 20pt; color: #10a2dd; margin-bottom: 0; }}
      h2 {{ font-size: 12.5pt; margin-top: 18px; margin-bottom: 4px; }}
      .muted {{ color: #555555; }}
      .warn {{ border: 2px solid #d13438; padding: 8px; }}
      .box {{ border: 1.5px solid #1c1c1c; }}
      .code {{ font-family: 'Consolas', 'Courier New', monospace; font-size: 13pt; letter-spacing: 1px; }}
      table.codes td {{ border: 1px solid #999999; padding: 6px 10px; }}
    </style></head><body>
    <h1>NVict Pass &mdash; {T("Noodblad", "Emergency sheet")}</h1>
    <p class='muted'>{T("Gemaakt op", "Created on")} {today}</p>

    <table class='warn' width='100%' cellpadding='8'><tr><td>
      <b>{T("Bewaar dit blad op een veilige plek</b>, bijvoorbeeld in een kluis of bij je belangrijke papieren.",
            "Keep this sheet in a safe place</b>, for example in a safe or with your important papers.")}
      {T("Wie dit blad heeft, kan bij al je wachtwoorden. Zonder hoofdwachtwoord kan niemand je gegevens terughalen, ook NVict niet.",
         "Anyone who has this sheet can access all your passwords. Without the master password nobody can recover your data, not even NVict.")}
    </td></tr></table>

    <h2>{T("Database", "Database")}</h2>
    <p>{T("Naam:", "Name:")} <b>{e(db_name)}</b><br>
       {T("Bestand:", "File:")} <b>{e(db_path)}</b></p>

    <h2>{T("Hoofdwachtwoord", "Master password")}</h2>
    <p>{T("Schrijf hieronder je hoofdwachtwoord, duidelijk leesbaar. Let op hoofdletters, kleine letters en tekens.",
          "Write your master password below, clearly legible. Mind upper case, lower case and symbols.")}</p>
    <table width='100%' cellspacing='0' cellpadding='0'><tr><td class='box'><span style='font-size:30pt'>&nbsp;</span></td></tr></table>
    <p>&nbsp;</p>
    <table width='100%' cellspacing='0' cellpadding='0'><tr><td class='box'><span style='font-size:30pt'>&nbsp;</span></td></tr></table>
    <p class='muted'>{T("Tweede regel: voor als het wachtwoord niet op één regel past.",
                         "Second line: in case the password does not fit on one line.")}</p>

    {keyfile_block}

    <h2>{T("Pc kwijt of kapot?", "Lost or broken PC?")}</h2>
    <ol>
      <li>{T("Installeer NVict Pass via de Microsoft Store of www.nvict.nl.", "Install NVict Pass from the Microsoft Store or www.nvict.nl.")}</li>
      <li>{T("Kies <i>Database openen</i> en open het bestand hierboven (uit je cloudmap of van je back-up).",
             "Choose <i>Open database</i> and open the file above (from your cloud folder or your backup).")}</li>
      <li>{T("Ontgrendel met het hoofdwachtwoord van dit blad.", "Unlock with the master password from this sheet.")}</li>
    </ol>
    <p class='muted'>NVict Pass &middot; www.nvict.nl</p>
    </body></html>
    """


def print_sheet(parent: QWidget, db_name: str, db_path: str, keyfile_path: str | None,
                key: bytes | None) -> bool:
    """Toon het printvenster en print het noodblad. True als er geprint is."""
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    printer.setPageOrientation(QPageLayout.Orientation.Portrait)
    dialog = QPrintDialog(printer, parent)
    dialog.setWindowTitle(T("Noodblad afdrukken", "Print emergency sheet"))
    if dialog.exec() != QPrintDialog.DialogCode.Accepted:
        return False
    name = (printer.printerName() or "").lower()
    if printer.outputFormat() == QPrinter.OutputFormat.PdfFormat or any(v in name for v in _VIRTUAL_PRINTERS):
        answer = QMessageBox.warning(
            parent, T("Geen papieren printer", "Not a paper printer"),
            T("Je kiest een printer die een bestand maakt in plaats van papier. Een bestand met je herstelgegevens "
              "kan gekopieerd of gestolen worden.\n\nToch doorgaan?",
              "You chose a printer that creates a file instead of paper. A file with your recovery details can be "
              "copied or stolen.\n\nContinue anyway?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return False
    doc = QTextDocument()
    doc.setHtml(build_html(db_name, db_path, keyfile_path, key))
    doc.print_(printer)
    return True


def key_for_sheet(keyfile_path: str | None) -> bytes | None:
    """Lees de herstelbare sleutel uit een sleutelbestand (None als dat niet kan)."""
    if not keyfile_path:
        return None
    try:
        return keyfilemod.key_from_keyfile_xml(Path(keyfile_path).read_bytes())
    except OSError:
        return None
