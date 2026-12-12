import sys
from pathlib import Path

# `python -m nvict_pass` vanuit de projectmap: version.py staat in de map erboven
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nvict_pass.ui.app import main  # noqa: E402

sys.exit(main())
