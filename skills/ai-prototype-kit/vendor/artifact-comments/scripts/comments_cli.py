#!/usr/bin/env python3
# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The 1.x owner CLI. Same commands and flags, now inside comments.py (see owner.py)."""
import sys

from owner import main

if __name__ == '__main__':
    sys.exit(main())
