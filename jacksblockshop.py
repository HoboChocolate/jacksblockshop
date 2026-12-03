#!/usr/bin/env python3
"""Jack's Block Shop - JackCraft.  Run me:  python3 jacksblockshop.py"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import tkinter  # noqa: F401
except ImportError:
    sys.stderr.write(
        "Jack's Block Shop needs Python's tkinter, which is missing.\n"
        "On Linux Mint or Ubuntu, install it with:\n\n"
        "    sudo apt install python3-tk\n\n"
    )
    raise SystemExit(1)

from blockshop.app import main

if __name__ == "__main__":
    main()
