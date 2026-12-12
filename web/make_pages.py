"""Maak web/privacy.html en web/disclaimer.html uit legal/*.txt.

Zo staat dezelfde tekst in de app, in de installer en op de website.
De pagina's horen op https://www.nvict.nl/software/NVict_Pass/ (de Store en
Google Play verwijzen naar .../privacy). Draai opnieuw na een wijziging in legal/:

    python web/make_pages.py
"""
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PAGE = """<!doctype html>
<html lang="nl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{ --text:#1f2430; --muted:#5b6475; --accent:#8559a5; --bg:#f6f7fb; --card:#fff; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --text:#e8ecf4; --muted:#a2abbd; --accent:#b38ad4; --bg:#0c0f16; --card:#151a24; }}
  }}
  body {{ margin:0; background:var(--bg); color:var(--text);
         font:16px/1.6 "Segoe UI", system-ui, sans-serif; }}
  main {{ max-width:760px; margin:0 auto; padding:40px 16px 64px; }}
  .card {{ background:var(--card); border-radius:14px; padding:28px 32px;
          box-shadow:0 1px 3px rgba(0,0,0,.08); }}
  h1 {{ font-size:28px; margin:0 0 6px; }}
  .sub {{ color:var(--muted); margin:0 0 24px; font-size:14px; }}
  h2 {{ font-size:18px; margin:28px 0 6px; color:var(--accent); }}
  p, li {{ color:var(--muted); }}
  ul {{ padding-left:20px; }}
  a {{ color:var(--accent); }}
  footer {{ text-align:center; color:var(--muted); font-size:13px; margin-top:24px; }}
</style>
</head>
<body>
<main>
  <div class="card">
    <h1>{title}</h1>
    <p class="sub">NVict Service Sluis &middot; NVict Pass</p>
{body}
  </div>
  <footer>&copy; NVict Service Sluis &middot; <a href="https://www.nvict.nl">www.nvict.nl</a></footer>
</main>
</body>
</html>
"""


def _is_heading(line):
    # Zelfde regel als LegalDialog in nvict_pass/ui/dialogs.py
    return len(line) <= 40 and not line.endswith((".", ":")) and not line.startswith("- ")


def render(text):
    lines = [line.strip() for line in text.splitlines()]
    title = lines[0]
    parts, in_list = [], False
    for line in lines[1:]:
        if not line:
            continue
        if line.startswith("- "):
            if not in_list:
                parts.append("    <ul>")
                in_list = True
            parts.append(f"      <li>{escape(line[2:])}</li>")
            continue
        if in_list:
            parts.append("    </ul>")
            in_list = False
        tag = "h2" if _is_heading(line) else "p"
        parts.append(f"    <{tag}>{escape(line)}</{tag}>")
    if in_list:
        parts.append("    </ul>")
    return PAGE.format(title=escape(title), body="\n".join(parts))


def main():
    out = ROOT / "web"
    for name in ("privacy", "disclaimer"):
        text = (ROOT / "legal" / f"{name}.txt").read_text(encoding="utf-8-sig")
        (out / f"{name}.html").write_text(render(text), encoding="utf-8")
        print("Opgeslagen:", out / f"{name}.html")


if __name__ == "__main__":
    main()
