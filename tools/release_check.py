#!/usr/bin/env python3
"""Is the content ready for the release TAG?
  tools/release_check.py TAG           v0.1.4: the command; extension-0.1.4: the VS Code extension
  tools/release_check.py TAG --notes   prints the release notes of this version, and nothing else
A tag never moves: a version made again before it went out takes a suffix, extension-0.1.4-2.
Run by release.yml and extension.yml, in a rehearsal and before they publish."""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAG = re.compile(r'(v|extension-)(\d+\.\d+\.\d+)(?:-[2-9])?')


def read(root, *path):
    with open(os.path.join(root, *path), encoding='utf-8') as fh:
        return fh.read()


def sections(text):
    """The parts of release notes, in their order: [(title, body)]."""
    parts = re.split(r'(?m)^## +(.+?) *$', text)
    return [(title, body.strip()) for title, body in zip(parts[1::2], parts[2::2])]


def newest(text, before=''):
    """(version, notes) of the first part whose title is a version, after the words `before`; (None, '') without one."""
    for title, body in sections(text):
        m = re.fullmatch(re.escape(before) + r'(\d+\.\d+\.\d+)(?: - \d{4}-\d\d-\d\d)?', title)
        if m:
            return m.group(1), body
    return None, ''


def check(tag, root=ROOT):
    """(the problems found, the release notes)"""
    m = TAG.fullmatch(tag)
    if not m:
        return ['%r is no release tag: v0.1.4 or extension-0.1.4, with -2 to -9 for a version made again' % tag], ''
    kind, version = m.groups()
    if kind == 'v':
        found = re.search(r'(?m)^version *= *"([^"]+)"', read(root, 'pyproject.toml'))
        versions = {'pyproject.toml': found and found.group(1)}
        notes = {'CHANGELOG.md': newest(read(root, 'CHANGELOG.md'))}
        shown = notes['CHANGELOG.md']
    else:
        lock = json.loads(read(root, 'editors', 'vscode', 'package-lock.json'))
        versions = {'editors/vscode/package.json': json.loads(read(root, 'editors', 'vscode', 'package.json'))['version'],
                    'editors/vscode/package-lock.json': lock['version'],
                    'editors/vscode/package-lock.json (packages)': lock['packages']['']['version']}
        notes = {'CHANGELOG.md': newest(read(root, 'CHANGELOG.md'), 'VS Code extension '),
                 'editors/vscode/CHANGELOG.md': newest(read(root, 'editors', 'vscode', 'CHANGELOG.md'))}
        shown = notes['editors/vscode/CHANGELOG.md']
    bad = ['the tag is %s and %s says %s' % (tag, where, got) for where, got in versions.items() if got != version]
    for where, (got, body) in notes.items():
        if got != version:
            bad.append('the newest notes of %s are for %s, not %s' % (where, got, version))
        elif not body:
            bad.append('the notes of %s in %s are empty' % (version, where))
    waiting = [body for title, body in sections(read(root, 'CHANGELOG.md')) if title.lower() == 'unreleased' and body]
    if waiting:
        bad.append('CHANGELOG.md still has notes under "Unreleased": give them their version')
    return bad, shown[1]


def main(argv):
    args = [a for a in argv if a != '--notes']
    if len(args) != 1:
        sys.exit(__doc__)
    bad, notes = check(args[0])
    for problem in bad:
        print(('::error::' if os.environ.get('GITHUB_ACTIONS') else '') + problem, file=sys.stderr)
    if bad:
        return 1
    print(notes if '--notes' in argv else 'ok: %s' % args[0])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
