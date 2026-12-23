"""The recorder as Windows starts it: by the base Python, outside the virtual environment, so it may only use the standard library."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from portmaster_mcp import history  # noqa: E402

history.record(stop=lambda: not history.wanted())  # ends by itself after: portmaster-mcp history off
