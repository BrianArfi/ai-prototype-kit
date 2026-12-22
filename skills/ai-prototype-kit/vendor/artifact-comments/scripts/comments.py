#!/usr/bin/env python3
# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""artifact-comments: pinned comments on HTML pages.

  open TARGET          serve an HTML file, a folder or a running app with comments on
  add PAGE / remove    put the script tag into a page, or take it out
  todo                 open threads, numbered (--new: since the last look)
  reply N "text"       answer a thread
  done N ["what"]      mark threads done (reopen N takes that back)
  apply FILE           make the suggested text changes in a source file (--dry-run)
  export / import      md, csv or json out; reviewer files back in
  doctor --base URL    check a published page
  list delete restore repair setup    owner tools (comments_cli.py)

Each command has --help. Exit codes: 0 ok, 1 a problem to fix, 2 wrong usage.
"""
import sys

VERSION = '2.0.0'
OWNER = ('list', 'delete', 'restore', 'repair', 'setup')
OWNER_FLAGS = ('--backend', '--creds', '--namespace-id', '--namespace-title', '--base', '--token')


def command_of(argv):
    """The command word, skipping the owner flags that may stand before it."""
    skip = False
    for a in argv:
        if skip:
            skip = False
        elif a in OWNER_FLAGS:
            skip = True
        elif not a.startswith('-'):
            return a
    return ''


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, ValueError):
            pass
    first = argv[0] if argv else ''
    if first in ('--version', '-V'):
        print('artifact-comments ' + VERSION)
        return 0
    if command_of(argv) in OWNER:
        import owner
        return owner.main(argv, 'comments.py')
    rest = argv[1:]
    if first == 'open':
        import server
        return server.main(rest)
    if first in ('todo', 'reply', 'done', 'reopen', 'export', 'import'):
        import loop
        return loop.main(first, rest)
    if first == 'apply':
        import apply
        return apply.main(rest)
    if first in ('add', 'remove', 'doctor'):
        import pages
        return pages.main(first, rest)
    print(__doc__.strip())
    return 0 if first in ('', '-h', '--help') else 2


if __name__ == '__main__':
    sys.exit(main())
