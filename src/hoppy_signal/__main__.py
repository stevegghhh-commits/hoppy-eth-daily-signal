"""Allow `python -m hoppy_signal`."""

from __future__ import annotations

import sys

from hoppy_signal.cli import main

if __name__ == "__main__":
    sys.exit(main())
