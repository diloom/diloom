#!/usr/bin/env python3
"""What a change can break beyond the function it is in (review.drift.005 to 008).

A requirement is written on some functions. It can become false without one of them being edited: a helper they call
answers otherwise, a class attribute they rest on changes. This goes up from the changed code to the code that goes
through it, with the search of callers of `diloom diff --work`, and gives the requirements written there. It also gives
what belongs to no function: the body of a class, the top level of a file. No model here."""
import ast
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

CLASS_BODY, TOP_LEVEL = 'class_body', 'top_level'
AROUND = '(top level)'          # the name of what a file holds outside of its functions and classes
MAX_HOPS = 3                    # calls gone up from the change
MAX_REACHED = 60                # requirements read beyond those written on the changed code, the nearest first
SCRIPT = ('.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs', '.mts', '.cts')
_NOT_CODE = re.compile(r'^\s*(?:#|//|/\*|\*|$)')
_IMPORTS = {'.php': re.compile(r'^(?:use|namespace)\b[^;]*;|^<\?php.*$', re.M)}
_SCRIPT_IMPORTS = re.compile(r'''^import\b(?:[^;'"]*\bfrom\s*)?\s*['"][^'"]*['"];?|^export\s*(?:\*|\{[^}]*\})\s*from\s*['"][^'"]*['"];?''', re.M)


# ---------------------------------------------------------------------------
# what belongs to no function
# ---------------------------------------------------------------------------

def _left_out(path, source):
    """Lines that say nothing of what the code does: imports, docstrings."""
    out = set()
    if path.endswith('.py'):
        try:
            tree = sl.parse_module(source)
        except SyntaxError:
            return None
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                out.update(range(node.lineno, node.end_lineno + 1))
            elif isinstance(node, (ast.Module, ast.ClassDef)) and node.body and isinstance(node.body[0], ast.Expr) \
                    and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str):
                out.update(range(node.body[0].lineno, node.body[0].end_lineno + 1))
        return out
    pattern = _SCRIPT_IMPORTS if path.endswith(SCRIPT) else _IMPORTS.get(os.path.splitext(path)[1])
    if pattern is None:
        return None
    for m in pattern.finditer(source):
        first = source.count('\n', 0, m.start()) + 1
        out.update(range(first, first + m.group(0).count('\n') + 1))
    return out


def beside(path, source, symbols):
    """[Symbol] for what a file holds outside of its functions: one for the body of each class, one for its top level."""
    skip = _left_out(path, source) if source else None
    if skip is None or any(s.kind == 'error' for s in symbols):
        return []
    lines, out = source.split('\n'), []

    def piece(key, name, kind, first, last, inner):
        taken = set(skip)
        for s in inner:
            taken.update(range(s.start, s.end + 1))
        kept = [n for n in range(first, last + 1) if n not in taken and not _NOT_CODE.match(lines[n - 1])]
        said = re.sub(r'\s+', '', ''.join(lines[n - 1] for n in kept))
        if re.search(r'\w', said):
            out.append(sl.Symbol(key, path, name, kind, first, last, {'lines': kept}, said))

    classes = [s for s in symbols if s.kind == 'class']
    for c in classes:
        piece(c.key, c.name, CLASS_BODY, c.start, min(c.end, len(lines)),
              [s for s in symbols if s is not c and s.start >= c.start and s.end <= c.end and (s.start, s.end) != (c.start, c.end)])
    piece('%s::%s' % (path, AROUND), AROUND, TOP_LEVEL, 1, len(lines), [s for s in symbols if s.kind != 'route_group'])
    return out


# ---------------------------------------------------------------------------
# a route moved into a group, or out of it
# ---------------------------------------------------------------------------

def full_path(route, symbols):
    """The path a Laravel route of a file answers at, with the prefixes of the groups around it."""
    around = sorted((g for g in symbols if g.kind == 'route_group' and g.start <= route.start and g.end >= route.end
                     and g is not route), key=lambda g: (g.start, -g.end))
    parts = [re.sub(r"[()'\"\s]", '', g.info.get('prefix') or '') for g in around] + [route.info.get('uri') or '']
    return '/'.join(p.strip('/') for p in parts if p.strip('/'))


def moved_routes(old, new, names_old, names_new):
    """{name before: name now} of the routes written otherwise that still answer at the same path, by the same action."""
    def seen(symbols, others):
        out = collections.defaultdict(list)
        for s in symbols:
            if s.kind == 'route' and s.path.endswith('.php') and s.name not in others:
                action = re.sub(r'^\(\s*[\'"][^\'"]*[\'"]\s*,?|\s+', '', s.info.get('action') or '')
                out[(s.info.get('verb'), full_path(s, symbols), action)].append(s.name)
        return out
    before, now = seen(old, names_new), seen(new, names_old)
    return {b[0]: now[k][0] for k, b in before.items() if len(b) == 1 and len(now.get(k, ())) == 1}


# ---------------------------------------------------------------------------
# the requirements reached
# ---------------------------------------------------------------------------

def cited_by(index, key):
    """The requirements written on a symbol or on the class that holds it."""
    path, _, name = key.partition('::')
    keys = [key] + ['%s::%s' % (path, name.rsplit('.', i)[0]) for i in range(1, name.count('.') + 1)]
    return list(dict.fromkeys(r for k in keys for r in index.get(k, ())))


def parents(source, name):
    """The classes a class is written on, as its own line names them."""
    m = re.search(r'\bclass\s+%s\b\s*(?:\(([^)]*)\)|extends\s+([\w.\\]+))' % re.escape(name), source or '')
    return {w.split('.')[-1].split('\\')[-1] for w in re.findall(r'[\w.\\]+', (m.group(1) or m.group(2)) if m else '')}


def _said_again(ch):
    """(class, the names it gives) of what a change writes in a class: they may replace those of its parents."""
    s = ch.new or ch.old
    if s.kind != CLASS_BODY:
        owner, _, name = s.name.rpartition('.')
        return owner, {name}
    names = lambda side, source: set(re.findall(       # noqa: E731
        r'^\s*(?:(?:public|protected|private|static|readonly|const)\s+)*\$?(\w+)\s*(?::[^=\n]+)?=(?!=)',
        '\n'.join(source.split('\n')[n - 1] for n in side.info['lines']), re.M)) if side else set()
    return s.name, names(ch.old, ch.base_src) | names(ch.new, ch.head_src)


def _holding(sources, reader, row):
    """What holds a class or a function by its name, out of any function: [the body of a class that says
    `form = Form`], [the single instance a module makes of it, `repository = Repository()`]."""
    import behaviour_work as work
    name, bodies, single = work.searched(row), [], []
    near = sorted(sources.said.get(name, ()), key=lambda p: (p != row['file'], os.path.dirname(p) != os.path.dirname(row['file']), p))
    for path in near[:work.MAX_CALLING_FILES]:
        source = sl.read_at(sources.top, None, path) or ''
        call = sources.call(row, path, source)
        if not call:
            continue
        lines = source.split('\n')
        for s in beside(path, source, reader.symbols(path, source)):
            kept = [lines[n - 1] for n in s.info['lines']]
            if s.kind == CLASS_BODY:
                if s.key != row['key'] and any(call[0].search('\n' + text + '\n') for text in kept if not re.match(r'\s*(?:export\s+)?class\b', text)):
                    bodies.append({'key': s.key, 'name': s.name, 'kind': 'class', 'file': path, 'line': s.start, 'info': {},
                                   'profile': reader.of(path)[0], 'owner': {}})
            elif row['kind'] == 'class':
                for text in kept:
                    m = re.match(r'(?:export\s+)?(?:const\s+|let\s+)?(\w+)\s*(?::[^=]+)?=\s*(?:new\s+)?%s\(' % re.escape(name), text)
                    if m:
                        single.append({'key': '%s::%s' % (path, m.group(1)), 'name': m.group(1), 'kind': 'variable', 'file': path,
                                       'line': 1, 'info': {}, 'profile': reader.of(path)[0], 'owner': {}})
    return bodies, single


def _rows(changes, reader):
    import behaviour_work as work
    out = []
    for ch in changes:
        s = ch.new or ch.old
        if s.kind == TOP_LEVEL:
            continue
        row = work._row(s, ch.path, reader.of(ch.path)[0], {})
        if s.kind == CLASS_BODY:
            row['kind'] = 'class'
        out.append((ch, row))
    return out


def _body(sources, row):
    """The text of a function the search of callers already read."""
    return next((text for c, text in sources.code.get(row['file'], ('', []))[1] if c['key'] == row['key']), '')


def reached(repo, changes, index, profile, seen=()):
    """({requirement: [the keys from the changed code to the code it is written on]}, how many were left out): those
    written on code that goes through what changed, without the ones of `seen`."""
    import behaviour_work as work
    found = collections.OrderedDict()

    def note(key, way):
        for rid in cited_by(index, key):
            if rid not in seen:
                found.setdefault(rid, way)

    in_file = collections.defaultdict(list)
    for key in index:
        in_file[key.partition('::')[0]].append(key)
    held = sl.PROJECT
    try:
        reader = work.Reader(repo, [('', profile)])
        sources = work.Sources(repo, reader)
        rows = _rows(changes, reader)
        ways, wave, done = {}, [], set()
        for ch in changes:                      # what shares the class or the file of what no function holds
            s = ch.new or ch.old
            whole = s.name if s.kind == CLASS_BODY else s.name.rpartition('.')[0] if s.name.rpartition('.')[2] in work.BUILDERS else None
            for key in sorted(in_file.get(ch.path, ())):
                if s.kind == TOP_LEVEL or whole and key.partition('::')[2].startswith(whole + '.'):
                    note(key, [ch.key, key])
            owner, names = _said_again(ch) if s.kind != TOP_LEVEL else ('', ())
            for parent in parents(ch.head_src or ch.base_src, owner) if owner else ():
                for key in index:
                    if key.partition('::')[2] in {'%s.%s' % (parent, n) for n in names}:
                        note(key, [ch.key, key])
        for ch, row in rows:
            ways[row['key']] = [ch.key]
            wave.append(row)
            done.add(row['key'])
        for hop in range(MAX_HOPS):
            if not wave:
                break
            calling = sources.callers(wave)
            alone = []
            for r in wave:                      # a method: what holds its class goes through it too
                owner = r['name'].rpartition('.')[0]
                if r['profile'] == 'odoo' or r['kind'] == 'class' or not owner or hop:
                    continue
                if not calling[r['key']]:       # a framework calls it by itself, beside the others of its class
                    for key in sorted(in_file.get(r['file'], ())):
                        if key.partition('::')[2].startswith(owner + '.'):
                            note(key, [r['key'], key])
                alone.append((r, dict(r, name=owner, kind='class', key='%s::%s' % (r['file'], owner), info={})))
            whole = {c['key']: c for _r, c in alone}
            more = sources.callers(list(whole.values())) if whole else {}
            for r, c in alone:
                if not calling[r['key']]:
                    calling[r['key']] = list(more[c['key']])
            held_by = {k: _holding(sources, reader, c) for k, c in
                       list(whole.items()) + [(r['key'], r) for r in wave]}
            singles = {s['key']: s for _b, single in held_by.values() for s in single}
            through = sources.callers(list(singles.values())) if singles else {}
            for r in wave:
                owner = r['name'].rpartition('.')[0]
                said = '' if r['kind'] == 'class' or not owner or hop else work.searched(r)
                for key in dict.fromkeys([r['key']] + (['%s::%s' % (r['file'], owner)] if said else [])):
                    bodies, single = held_by.get(key, ([], []))
                    if key == r['key'] or not calling[r['key']]:
                        calling[r['key']] = calling[r['key']] + bodies
                    for one in single:          # only those that ask the instance for this method
                        calling[r['key']] = calling[r['key']] + [
                            c for c in through[one['key']] if not said or re.search(
                                r'\b%s\b\s*(?:\.|->)\s*%s\b' % (re.escape(one['name']), re.escape(said)), _body(sources, c))]
            following = []
            for r in wave:
                for c in calling[r['key']]:
                    if c['key'] in done:
                        continue
                    done.add(c['key'])
                    ways[c['key']] = ways[r['key']] + [c['key']]
                    note(c['key'], ways[c['key']])
                    if c['kind'] == 'class':    # the body of a class serves its functions
                        for key in sorted(in_file.get(c['file'], ())):
                            if key.partition('::')[2].startswith(c['name'] + '.'):
                                note(key, ways[c['key']] + [key])
                    following.append(c)
            wave = following[:work.MAX_WAVE * 2]
    finally:
        sl.PROJECT = held
    kept = sorted(found, key=lambda rid: (len(found[rid]), rid))
    return {rid: found[rid] for rid in kept[:MAX_REACHED]}, len(kept[MAX_REACHED:])
