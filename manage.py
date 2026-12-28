#!/usr/bin/env python3
"""Installs, checks and runs SUPRfox. Needs only Python 3.9 or newer, no packages: python3 manage.py --help"""
import os
import sys

if sys.version_info < (3, 9):
    sys.exit("manage.py needs Python 3.9 or newer, this is %s." % sys.version.split()[0])
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # the portable Python of ComfyUI does not do that by itself

from installer.cli import main

if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if stream and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
