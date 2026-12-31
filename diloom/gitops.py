#!/usr/bin/env python3
"""diloom history, and the commits diloom makes: who changed what, read from git.

    diloom history <id> [--json]     the commits that changed one element of the
                                     specs: a requirement, journey, role, product,
                                     capability or parameter

Commits. A change made through diloom (the CLI with --commit, or the
application) is one commit whose AUTHOR is the person and whose COMMITTER is
the tool when DILOOM_COMMITTER_NAME / DILOOM_COMMITTER_EMAIL are set (the
application sets them), else the local git identity. The message carries
trailers any git tool can read:

    Role Administration: description changed

    Diloom-Requirement: archives.declared.003
    Diloom-Product: product.archives

History of an element = the commits that touched its lines (git log -L: a
requirement is a block of its spec.md, a role a block of roles.yml) and the
commits whose trailers name it, newest first. Pure git: any server, no forge.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

TRAILER_KEYS = ('Diloom-Requirement', 'Diloom-Journey', 'Diloom-Role', 'Diloom-Product',
                'Diloom-Capability', 'Diloom-Parameter', 'Diloom-Element')
SEP, END = '\x1f', '\x1e'
FORMAT = SEP.join(['%H', '%cs', '%an', '%ae', '%s', '%(trailers:only,unfold)']) + END


def _git(root, *args, env=None, check=True):
    res = subprocess.run(['git', '-C', root] + list(args), capture_output=True, text=True,
                         env=dict(os.environ, **(env or {})))
    if check and res.returncode:
        raise RuntimeError('git %s: %s' % (' '.join(args[:2]), (res.stderr or res.stdout).strip()[-300:]))
    return res


def toplevel(root):
    res = _git(root, 'rev-parse', '--show-toplevel', check=False)
    return res.stdout.strip() if res.returncode == 0 else None


def parse_author(text):
    """'Marie Dupont <marie@x.fr>' -> ('Marie Dupont', 'marie@x.fr')."""
    m = re.match(r'^\s*(.+?)\s*<([^<>@\s]+@[^<>\s]+)>\s*$', text or '')
    if not m:
        raise ValueError('author must read "Name <mail>": %r' % text)
    return m.group(1), m.group(2)


def default_author(root):
    name = _git(root, 'config', 'user.name', check=False).stdout.strip()
    mail = _git(root, 'config', 'user.email', check=False).stdout.strip()
    return (name, mail) if name and mail else None


def message(subject, trailers=(), body=''):
    out = subject.strip()
    if body.strip():
        out += '\n\n' + body.strip()
    lines = ['%s: %s' % (k, v) for k, v in trailers]
    if lines:
        out += '\n\n' + '\n'.join(lines)
    return out + '\n'


def commit(root, paths, subject, author=None, trailers=(), body=''):
    """Commit `paths` (and only them) in the repository holding `root`, the
    person as author. Returns one line saying what happened."""
    top = toplevel(root)
    if not top:
        return 'not a git repository (%s): nothing committed' % root
    import links
    beside = [links.file_of(p) for p in paths if os.path.basename(p) == 'spec.md']      # the links go with their spec
    paths = list(paths) + sorted({p for p in beside if p})
    rels = [os.path.relpath(os.path.realpath(p), os.path.realpath(top)) for p in paths]
    _git(top, 'add', '--', *rels)
    if not _git(top, 'diff', '--cached', '--quiet', '--', *rels, check=False).returncode:
        return 'nothing to commit'
    args = ['commit', '--quiet', '-m', message(subject, trailers, body)]
    if author:
        args += ['--author', '%s <%s>' % author]
    env = {}
    if os.environ.get('DILOOM_COMMITTER_NAME'):
        env = {'GIT_COMMITTER_NAME': os.environ['DILOOM_COMMITTER_NAME'],
               'GIT_COMMITTER_EMAIL': os.environ.get('DILOOM_COMMITTER_EMAIL', 'diloom@localhost')}
    _git(top, *args, '--', *rels, env=env)
    sha = _git(top, 'rev-parse', '--short', 'HEAD').stdout.strip()
    return 'committed %s: %s' % (sha, subject)


def _parse_log(text):
    out = []
    for record in text.split(END):
        record = record.strip('\n')
        if SEP not in record:
            continue
        # `git log -L` prints the diff after each record: keep the record only
        head = record[record.rfind('\n', 0, record.find(SEP)) + 1:]
        parts = head.split(SEP)
        if len(parts) < 6 or not re.match(r'^[0-9a-f]{40}$', parts[0]):
            continue
        trailers = {}
        for line in parts[5].splitlines():
            if ':' in line:
                k, v = line.split(':', 1)
                trailers.setdefault(k.strip(), []).append(v.strip())
        out.append({'commit': parts[0], 'date': parts[1], 'author': parts[2], 'email': parts[3],
                    'subject': parts[4], 'trailers': trailers})
    return out


def history(root, path, lines=None, element=None):
    """Commits that changed `path` (lines (start, end) of it when given) or
    whose trailers name `element`, newest first. The repository is the one
    holding the file: a module's spec lives in its own (a submodule)."""
    top = toplevel(os.path.dirname(os.path.abspath(path))) or toplevel(root)
    if not top:
        return []
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(top))
    found = {}
    if lines:
        res = _git(top, 'log', '--format=' + FORMAT, '-L', '%d,%d:%s' % (lines[0], lines[1], rel),
                   check=False)
    else:
        res = _git(top, 'log', '--format=' + FORMAT, '--follow', '--', rel, check=False)
    for c in _parse_log(res.stdout if res.returncode == 0 else ''):
        found[c['commit']] = c
    if element:
        res = _git(top, 'log', '--format=' + FORMAT, '--grep', ': %s' % element, '--fixed-strings',
                   check=False)
        for c in _parse_log(res.stdout if res.returncode == 0 else ''):
            if any(element in vals for k, vals in c['trailers'].items() if k in TRAILER_KEYS):
                found[c['commit']] = c
    order = {c: i for i, c in enumerate(_git(top, 'rev-list', 'HEAD', check=False).stdout.split())}
    return sorted(found.values(), key=lambda c: order.get(c['commit'], 1 << 30))


# ---------------------------------------------------------------------------
# where an element lives
# ---------------------------------------------------------------------------

def _block(path, start_re, stop_re):
    """(start, end) lines (1-based) of the block starting at the first line
    matching start_re and ending before the next line matching stop_re."""
    with open(path, encoding='utf-8') as fh:
        lines = fh.read().split('\n')
    start = next((i for i, line in enumerate(lines) if re.match(start_re, line)), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if re.match(stop_re, lines[i])), len(lines))
    while end - 1 > start and not lines[end - 1].strip():
        end -= 1
    return start + 1, end


def locate(project, element):
    """(path, (start, end) or None) of an element of the specs, or None."""
    if element.startswith('role.'):
        path = project.openspec('roles.yml')
        if os.path.exists(path):
            span = _block(path, r'^-\s+id:\s*["\']?%s["\']?\s*$' % re.escape(element), r'^\S')
            return (path, span) if span else None
    if element.startswith(('journey.', 'product.')):
        folder = 'journeys' if element.startswith('journey.') else 'products'
        for path in sorted(glob.glob(project.openspec(folder, '*.md'))):
            if sl.read_front_matter(path).get('id') == element:
                return path, None
        return None
    import composition as cp
    if element.startswith('cap.'):
        for path, _owner in cp.all_specs(project):
            if sl.read_front_matter(path).get('id') == element:
                return path, None
        return None
    for path, owner in cp.all_specs(project):
        with cp.using(owner):
            reqs = sl.parse_spec(path)
        for req in reqs:
            if req['id'] == element:
                return path, (req['start'], req['end'])
    for src in cp.sources(project):
        for path in glob.glob(src.project.openspec('specs', '*', '_parameters.yml')):
            span = _block(path, r'^-\s+id:\s*%s\s*$' % re.escape(element), r'^\S')
            if span:
                return path, span
    return None


# ---------------------------------------------------------------------------
# what a commit changed in an element
# ---------------------------------------------------------------------------

def element_text(text, element, rel):
    """The part of `text` (a file of the specs, at `rel`) that is `element`:
    a requirement's block in a spec, its entry in a validations file, a role's
    block; a whole product, journey or capability file. '' when absent."""
    if not text:
        return ''
    lines = text.split('\n')
    if '/validations/' in '/' + rel:
        start = next((i for i, line in enumerate(lines)
                      if re.match(r'^-\s+requirement:\s*%s\s*$' % re.escape(element), line)), None)
        if start is None:
            return ''
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith('- ')), len(lines))
        return '\n'.join(lines[start:end]).strip()
    if element.startswith('role.') or rel.endswith('.yml'):
        start = next((i for i, line in enumerate(lines)
                      if re.match(r'^-\s+id:\s*["\']?%s["\']?\s*$' % re.escape(element), line)), None)
        if start is None:
            return ''
        end = next((i for i in range(start + 1, len(lines)) if re.match(r'^\S', lines[i])), len(lines))
        return '\n'.join(lines[start:end]).strip()
    if element.startswith(('journey.', 'product.', 'cap.')):
        return text.strip()
    import edit
    try:
        start, end = edit._requirement_span(lines, element)
    except KeyError:
        return ''
    return '\n'.join(lines[start:end]).strip()


def changes(root, commit, element, path):
    """[{file, before, after}] of `element` in the files `commit` changed."""
    top = toplevel(os.path.dirname(os.path.abspath(path))) or toplevel(root)
    if not top:
        return []
    files = _git(top, 'show', '--name-only', '--format=', commit, check=False).stdout.split()
    home = os.path.relpath(os.path.realpath(path), os.path.realpath(top))
    out = []
    for rel in files:
        if rel != home and '/validations/' not in '/' + rel:
            continue
        after = _git(top, 'show', '%s:%s' % (commit, rel), check=False)
        before = _git(top, 'show', '%s^:%s' % (commit, rel), check=False)
        a = element_text(after.stdout if after.returncode == 0 else '', element, rel)
        b = element_text(before.stdout if before.returncode == 0 else '', element, rel)
        if a != b:
            out.append({'file': rel, 'before': b, 'after': a})
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('element', help='requirement, journey, role, product, capability or parameter id')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--diff', action='store_true',
                        help='with each commit, the element before and after it (with --json)')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    where = locate(project, args.element)
    if not where:
        print('%s: no such element in the specs' % args.element)
        return 1
    path, lines = where
    commits = history(project.spec_root, path, lines, args.element)
    if args.diff:
        for c in commits:
            c['changes'] = changes(project.spec_root, c['commit'], args.element, path)
    if args.json:
        print(json.dumps({'element': args.element, 'path': os.path.relpath(path, project.spec_root),
                          'lines': lines, 'commits': commits}, indent=1, ensure_ascii=False))
        return 0
    print('%s  (%s%s)' % (args.element, os.path.relpath(path, project.spec_root),
                          ':%d-%d' % lines if lines else ''))
    if not commits:
        print('  no commit yet%s' % ('' if toplevel(project.spec_root) else ' (not a git repository)'))
    for c in commits:
        print('  %s  %s  %-22s %s' % (c['commit'][:8], c['date'], c['author'], c['subject']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
