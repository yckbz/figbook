#!/usr/bin/env python3
"""Entry point of figbook. Run "fig.py --help" for the commands."""
import sys

if sys.version_info < (3, 9):
    sys.exit("figbook needs Python 3.9 or newer, this is " + sys.version.split()[0])

from figbook.cli import main  # noqa: E402  (after the version check, which must run on old versions)

if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")        # Windows would fail on Chinese folder names
    sys.exit(main())
