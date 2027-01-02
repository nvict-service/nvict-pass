# -*- coding: utf-8 -*-
"""Maakt nvict_pass/core/icons.py (lijst ICONS) en android/.../ui/IconData.kt opnieuw uit Material Icons (outlined).

Gebruik: npm pack @material-design-icons/svg && tar xzf material-design-icons-svg-*.tgz
         python tools/make_icons.py package/outlined
Licentie van de vormen: Apache-2.0 (Google)."""
import re, sys
from pathlib import Path

KEEPASS = ["key","public","warning","dns","folder_special","forum","extension","edit_note","lan","badge",
 "description","photo_camera","settings_remote","vpn_key","bolt","scanner","stars","album","monitor","mail",
 "settings","content_paste","note_add","tv","power","inbox","save","storage","help_center","terminal",
 "keyboard","print","apps","play_circle","build","computer","archive","account_balance","desktop_windows","schedule",
 "manage_search","flag","memory","delete","sticky_note_2","block","info","inventory_2","folder","folder_open",
 "topic","lock_open","lock","check_circle","edit","image","menu_book","checklist","manage_accounts","handyman",
 "home","star","code","history_edu","phone_iphone","auto_stories","payments","workspace_premium","smartphone"]
# extra: (naam, KeePass-id)
EXTRA = [("shopping_cart",66),("storefront",66),("credit_card",37),("savings",37),("account_balance_wallet",66),
 ("receipt_long",10),("shield",52),("health_and_safety",9),("local_hospital",9),("school",56),("work",59),
 ("business",59),("groups",5),("chat",5),("movie",23),("music_note",23),("sports_esports",33),("wifi",8),
 ("router",3),("cloud",1),("vpn_lock",13),("directions_car",1),("ev_station",14),("solar_power",14),
 ("flight",1),("restaurant",1),("local_shipping",47),("fingerprint",9),("person",9),("family_restroom",9),
 ("pets",9),("gavel",67),("newspaper",10),("fitness_center",9),("videocam",11),("headset_mic",5),
 ("water_drop",14),("local_gas_station",14),("sports_soccer",9),("travel_explore",1)]

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "package/outlined")
ROOT = Path(__file__).resolve().parents[1]


def paths(name):
    s = (SRC / f"{name}.svg").read_text()
    out = []
    for m in re.finditer(r'<(path|circle)\b([^>]*)/?>', s):
        tag, attrs = m.group(1), m.group(2)
        a = dict(re.findall(r'([\w-]+)="([^"]*)"', attrs))
        if tag == "path":
            out.append(a["d"].strip())
        else:
            cx, cy, r = float(a["cx"]), float(a["cy"]), float(a["r"])
            f = lambda v: "%g" % v
            out.append(f"M{f(cx - r)} {f(cy)}a{f(r)} {f(r)} 0 1 0 {f(2 * r)} 0a{f(r)} {f(r)} 0 1 0 {f(-2 * r)} 0z")
    # elk <path> apart houden (gescheiden door "|"): een relatieve "m" aan het begin hoort bij dat pad alleen
    return "|".join(out)


items = [(n, i, paths(n)) for i, n in enumerate(KEEPASS)] + [(n, fb, paths(n)) for n, fb in EXTRA]
py_file = ROOT / "nvict_pass/core/icons.py"
py = py_file.read_text(encoding="utf-8")
start = py.index("ICONS: list[tuple[str, int, str]] = [\n") + len("ICONS: list[tuple[str, int, str]] = [\n")
end = py.index("]\n\n_BY_NAME")
py_file.write_text(py[:start] + "".join(f"    ({n!r}, {fb}, {d!r}),\n" for n, fb, d in items) + py[end:], encoding="utf-8")
kt_file = ROOT / "android/app/src/main/java/nl/nvict/pass/ui/IconData.kt"
kt = kt_file.read_text(encoding="utf-8")
start = kt.index("val ICONS: List<IconDef> = listOf(\n") + len("val ICONS: List<IconDef> = listOf(\n")
kt_file.write_text(kt[:start] + "".join(f'    IconDef("{n}", {fb}, "{d}"),\n' for n, fb, d in items) + ")\n", encoding="utf-8")
print(len(items), "pictogrammen")

# ------------------------------------------------------------------ pictogrammen voor menu's (Windows)
UI = ["devices", "print", "key", "fingerprint", "star", "delete", "health_and_safety", "file_download",
      "file_upload", "extension", "settings", "system_update", "info", "content_copy", "person", "open_in_new",
      "push_pin", "edit", "create_new_folder", "drive_file_move", "palette", "add", "folder_open", "close",
      "restore", "history", "label", "lock", "qr_code_2", "call_merge"]
ui_file = ROOT / "nvict_pass/ui/ui_icons.py"
lines = ['# -*- coding: utf-8 -*-', '"""Pictogrammen voor menu\'s en knoppen (Material Icons outlined, Apache-2.0). Gemaakt met',
         'tools/make_icons.py; meerdere paden gescheiden door "|"."""', "", "UI_ICONS: dict[str, str] = {"]
lines += [f"    {n!r}: {paths(n)!r}," for n in UI]
lines += ["}", ""]
ui_file.write_text("\n".join(lines), encoding="utf-8")
print(len(UI), "menupictogrammen")
