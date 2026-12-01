"""Pytest configuration and environment hook for Opportunity Scout."""

import sys
from pathlib import Path

# Ensure local virtual environment site-packages are accessible if present
root_dir = Path(__file__).resolve().parent.parent
venv_site = root_dir / ".venv" / "Lib" / "site-packages"
if venv_site.exists() and str(venv_site) not in sys.path:
    sys.path.insert(0, str(venv_site))
