"""Entry point:  streamlit run app/main.py"""

import sys
from pathlib import Path

# `streamlit run app/main.py` only puts app/ on the path; add the project root
# so that `from app.x import ...` works.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.ui import run  # noqa: E402

run()
