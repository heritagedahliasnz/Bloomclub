"""pytest conftest, adds the tests dir to sys.path so `_helpers` is importable."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
