# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The vendored deck.py, told that a header may say `type: deck`. Run as a script by deckcli.py."""
import sys
from pathlib import Path

if __name__ == '__main__':
    sys.path[0] = str(Path(__file__).resolve().parents[2] / 'vendor' / 'deck-visuals' / 'scripts')
    sys.dont_write_bytecode = True
    import deck

    real = deck.catalog

    def catalog():
        cat = real()
        cat['meta'].setdefault('type', 'deck')
        return cat

    deck.catalog = catalog
    sys.exit(deck.main(sys.argv[1:]))
