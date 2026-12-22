#!/usr/bin/env python3
# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""For the maintainer: copy deck-visuals and artifact-comments into the skill.

    python scripts/vendor.py                                  # from the sibling folders
    python scripts/vendor.py --deck PATH --comments PATH      # from these clones
    python scripts/vendor.py --check                          # exit 1 if a copy was edited or is behind

The copies in skills/ai-prototype-kit/vendor/ are never edited here. Change the
source repo, then run this script. vendor/VENDORED.json records what was copied.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEST = REPO / 'skills' / 'ai-prototype-kit' / 'vendor'
NAMES = {'deck': 'deck-visuals', 'comments': 'artifact-comments'}
TAKE = ('scripts', 'assets', 'LICENSE', 'NOTICE')        # the parts of the skill folder needed at run time
SKIP_NAMES = {'__pycache__', '.DS_Store', 'Dockerfile', '.dockerignore'}
SKIP_SUFFIX = ('.pyc', '.pyo', '.log', '.db')


def content(path):
    data = path.read_bytes()
    return data if b'\0' in data else data.replace(b'\r\n', b'\n')


def digest(path):
    return hashlib.sha256(content(path)).hexdigest()


def files_of(root):
    """Relative paths, with /, of every file that is taken from a skill folder or a copy."""
    out = []
    for item in TAKE:
        top = root / item
        for f in ([top] if top.is_file() else sorted(top.rglob('*'))):
            rel = f.relative_to(root)
            if f.is_file() and not SKIP_NAMES & set(rel.parts) and not f.name.endswith(SKIP_SUFFIX):
                out.append(rel.as_posix())
    return sorted(out)


def git(clone, *args):
    r = subprocess.run(['git', '-C', str(clone)] + list(args), capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=30)
    return r.stdout.strip() if r.returncode == 0 else ''


def skill_of(clone, name):
    return Path(clone) / 'skills' / name


def vendor(sources, dest):
    for name, clone in sources.items():
        if not (skill_of(clone, name) / 'scripts').is_dir():
            sys.exit('no skills/%s in %s. Pass --deck PATH --comments PATH' % (name, clone))
    manifest = {}
    for name, clone in sources.items():
        src, out = skill_of(clone, name), dest / name
        if out.exists():
            shutil.rmtree(out)
        files = {}
        for rel in files_of(src):
            to = out / rel
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_bytes(content(src / rel))
            files[rel] = digest(to)
        version = Path(clone) / 'VERSION'
        manifest[name] = {'name': name,
                          'version': version.read_text(encoding='utf-8').strip() if version.is_file() else '',
                          'commit': git(clone, 'rev-parse', 'HEAD'),
                          'uncommitted': bool(git(clone, 'status', '--porcelain', '--', 'skills/' + name)),
                          'files': files}
        print('%s %s (%s): %d files, %d KB%s' % (
            name, manifest[name]['version'], manifest[name]['commit'][:7], len(files),
            (sum((out / f).stat().st_size for f in files) + 512) // 1024,
            ', with uncommitted changes' if manifest[name]['uncommitted'] else ''))
    with open(dest / 'VENDORED.json', 'w', encoding='utf-8', newline='\n') as f:
        json.dump(manifest, f, indent=1)
        f.write('\n')
    return 0


def check(sources, dest):
    try:
        manifest = json.loads((dest / 'VENDORED.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        print('no readable %s. Run: python scripts/vendor.py' % (dest / 'VENDORED.json'))
        return 1
    bad, unseen = [], []
    for name, clone in sources.items():
        recorded = manifest.get(name, {}).get('files', {})
        here = files_of(dest / name)
        for rel in sorted(set(recorded) | set(here)):
            if rel not in here:
                bad.append('%s/%s: the copy is missing' % (name, rel))
            elif rel not in recorded:
                bad.append('%s/%s: not in VENDORED.json' % (name, rel))
            elif digest(dest / name / rel) != recorded[rel]:
                bad.append('%s/%s: the copy was changed' % (name, rel))
        src = skill_of(clone, name)
        if not (src / 'scripts').is_dir():
            unseen.append(name)
            continue
        there = files_of(src)
        for rel in sorted(set(there) | set(recorded)):
            if rel not in recorded:
                bad.append('%s/%s: new in the source' % (name, rel))
            elif rel not in there:
                bad.append('%s/%s: gone from the source' % (name, rel))
            elif digest(src / rel) != recorded[rel]:
                bad.append('%s/%s: differs from the source' % (name, rel))
    for line in bad:
        print(line)
    if unseen:
        print('source not here, only compared with VENDORED.json: ' + ', '.join(unseen))
    print('%d file(s) differ' % len(bad) if bad else 'vendor: up to date')
    return 1 if bad else 0


def main(argv=None):
    p = argparse.ArgumentParser(description='Copy deck-visuals and artifact-comments into the skill.')
    p.add_argument('--deck', default=str(REPO.parent / 'deck-visuals'), help='a deck-visuals clone')
    p.add_argument('--comments', default=str(REPO.parent / 'artifact-comments'), help='an artifact-comments clone')
    p.add_argument('--check', action='store_true')
    p.add_argument('--dest', default=str(DEST), help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    sources = {NAMES['deck']: a.deck, NAMES['comments']: a.comments}
    return (check if a.check else vendor)(sources, Path(a.dest))


if __name__ == '__main__':
    sys.exit(main())
