#!/usr/bin/env python3
"""Run ask-humans from a clone of darnit-protocol:  python3 ask-humans/serve.py [command]"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from darnit_ask.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
