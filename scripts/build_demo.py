"""Build the static GitHub Pages demo from the real CLI."""

import os
from pathlib import Path
import subprocess
import sys


root = Path(__file__).resolve().parents[1]
site = root / "site"
site.mkdir(exist_ok=True)
page = subprocess.check_output([sys.executable, "-m", "plancanary", "demo", "--format", "html"],
                               cwd=root, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
(site / "index.html").write_bytes(page)
