#!/usr/bin/env python3
"""Run directly with any Python 3.9+; everything needed is in this folder."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from letztools.cli import main

if __name__ == '__main__':
    raise SystemExit(main())
