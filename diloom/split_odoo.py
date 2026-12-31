#!/usr/bin/env python3
"""diloom split: cut an Odoo addon too big for one extraction pass into parts.

    diloom split <module> [--write] [--budget N] [--repo CODE] [--spec-root SPECS]
    diloom split --all [--write]          every addon above the threshold

Deterministic, no model call. The files of the addon are linked by what the code
says about them:

- a file that names a model of the addon ('x.y' in Python, model="x.y" in XML,
  model_x_y in ACL and XML references) is linked to the file defining it
  (`_name`);
- a Python import inside the addon links the importer and the imported file.

Files are then merged along their strongest links, the smallest first, as long
as a part stays under the budget of symbols (the ones `diloom estimate` counts).
A file alone above the budget stays a part of its own. Each test file joins the
part it uses most. Parts too small to be worth a pass, and files linked to
nothing, stay in the addon itself, which remains a unit for what no part claims.

Parts are named `<module>__<model>` after the main model they define, and
written to `units:` in openspec/config.yaml with --write (replacing an earlier
split of the same addon). Review the names and the cut, then `diloom estimate`.
"""
import argparse
import ast
import collections
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import estimate  # noqa: E402
import spec_lib as sl  # noqa: E402

TARGET_SHARE = 0.75     # of the split threshold: room for the specs to grow
MIN_SHARE = 0.08        # of the budget: smaller parts stay in the addon
MAX_LINK = 10           # one file naming another 50 times is not 50 links

QUOTED_RE = re.compile(r'''["']([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+)["']''')
XMLREF_RE = re.compile(r'\bmodel_([a-z0-9_]+)\b')


def _read(project, rel):
    try:
        with open(os.path.join(project.code_root, rel), encoding='utf-8', errors='replace') as fh:
            return fh.read()
    except OSError:
        return ''


def _imports(module, rel, source, files):
    """Files of the addon a Python file imports."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    here = os.path.dirname(rel).split('/')
    out = []

    def resolve(parts):
        base = '/'.join(parts)
        for cand in (base + '.py', base + '/__init__.py'):
            if cand in files:
                return cand
        return None

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            mod = (node.module or '').split('.') if node.module else []
            if node.level:
                pkg = here[:len(here) - node.level + 1] if node.level > 1 else here
                if node.level - 1 > len(here):
                    continue
                parts = pkg + mod
            elif mod[:3] == ['odoo', 'addons', module]:
                parts = [module] + mod[3:]
            else:
                continue
            target = resolve(parts)
            if target:
                out.append(target)
            for alias in node.names:       # from ..utils import eh_parser
                sub = resolve(parts + [alias.name])
                if sub and sub != target:
                    out.append(sub)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                mod = alias.name.split('.')
                if mod[:3] == ['odoo', 'addons', module]:
                    target = resolve([module] + mod[3:])
                    if target:
                        out.append(target)
    return out


def file_graph(project, module):
    """(sizes, models, links, tests): symbols counted per code file, model -> its
    defining file, {file: Counter(file)} of the code files, and the same for
    each test file."""
    files = project.unit_files(module)
    fileset = set(files)
    sizes, models, symbols_of = {}, {}, collections.defaultdict(list)
    for sym in sl.module_symbols(project.code_root, module):
        symbols_of[sym.path].append(sym)
    for rel in files:
        syms = symbols_of.get(rel, [])
        if not project.is_test(rel):
            sizes[rel] = estimate.counted(syms)
        for sym in syms:
            if sym.kind == 'class' and not project.is_test(rel):
                info = sym.info or {}
                name, inherit = info.get('model'), info.get('inherit') or []
                if name and name not in inherit:     # defines it, not only extends it
                    models.setdefault(name, rel)
    by_xmlref = {m.replace('.', '_'): f for m, f in models.items()}

    def refs(rel):
        source = _read(project, rel)
        found = collections.Counter()
        for name in QUOTED_RE.findall(source):
            if name in models:
                found[models[name]] += 1
        for name in XMLREF_RE.findall(source):
            if name in by_xmlref:
                found[by_xmlref[name]] += 1
        if rel.endswith('.py'):
            for target in _imports(module, rel, source, fileset):
                found[target] += 3              # an import is a strong link
        found.pop(rel, None)
        return found

    links = {rel: refs(rel) for rel in sizes}
    tests = {rel: refs(rel) for rel in files if project.is_test(rel)}
    return sizes, models, links, tests


def cluster(sizes, links, budget):
    """Greedy agglomeration: merge the pair of parts with the strongest link
    relative to their sizes, while the merged part fits in the budget."""
    parts = {rel: {rel} for rel in sizes if sizes[rel]}
    size = {rel: sizes[rel] for rel in parts}
    weight = collections.defaultdict(float)
    for a, targets in links.items():
        for b, n in targets.items():
            if a in parts and b in parts and a != b:
                key = (a, b) if a < b else (b, a)
                weight[key] += min(n, MAX_LINK)
    while True:
        best, best_score = None, 0.0
        for (a, b), w in weight.items():
            if w <= 0 or size[a] + size[b] > budget:
                continue
            score = w / ((size[a] + 1) * (size[b] + 1)) ** 0.5
            if score > best_score:
                best, best_score = (a, b), score
        if not best:
            break
        a, b = best
        parts[a] |= parts.pop(b)
        size[a] += size.pop(b)
        merged = collections.defaultdict(float)
        for (x, y), w in weight.items():
            x, y = (a if x == b else x), (a if y == b else y)
            if x != y:
                merged[(x, y) if x < y else (y, x)] += w
        weight = merged
    return [(size[k], sorted(v)) for k, v in parts.items()]


def _slug(text):
    return re.sub(r'[^a-z0-9]+', '_', text.lower()).strip('_')


def name_parts(module, parts, sizes, models, links=None):
    """`<module>__<slug>`: the model of the part the rest of the part names most
    (its hub), without the prefix most of the addon's models share; else its
    biggest file."""
    defined = collections.defaultdict(list)
    for model, rel in models.items():
        defined[rel].append(model)
    firsts = collections.Counter(m.split('.')[0] for m in models)
    common = {t for t, n in firsts.items() if n >= max(2, 0.3 * len(models))}
    stems = [os.path.splitext(os.path.basename(f))[0] for _s, files in parts for f in files]
    lead = os.path.commonprefix(stems) if len(stems) > 1 else ''
    lead = lead[:lead.rfind('_') + 1] if '_' in lead else ''
    names, seen = [], set()
    for _size, files in parts:
        inbound = collections.Counter()
        for f in files:
            for target, n in (links or {}).get(f, {}).items():
                if target in files:
                    inbound[target] += n
        ranked = sorted(files, key=lambda f: (-inbound[f], -sizes.get(f, 0), f))
        slug = ''
        for rel in ranked:
            if defined.get(rel):
                tokens = min(defined[rel], key=len).split('.')
                if len(tokens) > 1 and tokens[0] in common:
                    tokens = tokens[1:]
                slug = _slug('_'.join(tokens))
                break
        if not slug:
            stem = os.path.splitext(os.path.basename(ranked[0]))[0]
            slug = _slug(stem[len(lead):] if lead and stem.startswith(lead) else stem)
        name, n = '%s__%s' % (module, slug or 'part'), 2
        while name in seen:
            name, n = '%s__%s_%d' % (module, slug or 'part', n), n + 1
        seen.add(name)
        names.append(name)
    return names


def compress(module_files, assigned):
    """Shortest path prefixes: a folder when all its files go to the same part."""
    owner = dict(assigned)

    def walk(prefix):
        inside = [f for f in module_files if f.startswith(prefix + '/')]
        owners = {owner.get(f) for f in inside}
        if len(owners) == 1 and None not in owners:
            return {owners.pop(): [prefix]}
        out = collections.defaultdict(list)
        subdirs = sorted({prefix + '/' + f[len(prefix) + 1:].split('/', 1)[0]
                          for f in inside if '/' in f[len(prefix) + 1:]})
        for d in subdirs:
            for part, paths in walk(d).items():
                out[part].extend(paths)
        for f in inside:
            if '/' not in f[len(prefix) + 1:] and f in owner:
                out[owner[f]].append(f)
        return out

    top = sorted({f.split('/', 1)[0] + '/' + f.split('/', 2)[1]
                  for f in module_files if f.count('/') >= 2})
    result = collections.defaultdict(list)
    for d in top:
        for part, paths in walk(d).items():
            result[part].extend(paths)
    for f in module_files:
        if f.count('/') == 1 and f in owner:
            result[owner[f]].append(f)
    return result


def propose(project, module, budget=None):
    """Parts of an addon: [(name, symbols, tests, [path prefixes])], and the
    symbols left in the addon itself."""
    budget = budget or int(estimate.SPLIT_ABOVE * TARGET_SHARE)
    declared = project.units        # cut the whole addon, not what an earlier split left
    project.units = {k: v for k, v in declared.items() if project.module_dir(k) != module}
    try:
        return _propose(project, module, budget)
    finally:
        project.units = declared


def _propose(project, module, budget):
    sizes, models, links, tests = file_graph(project, module)
    parts = [p for p in cluster(sizes, links, budget) if p[0] >= budget * MIN_SHARE]
    parts.sort(key=lambda p: -p[0])
    names = name_parts(module, parts, sizes, models, links)
    assigned = {f: name for name, (_s, files) in zip(names, parts) for f in files}
    test_count = collections.Counter()
    for rel, found in tests.items():
        votes = collections.Counter()
        for target, n in found.items():
            if target in assigned:
                votes[assigned[target]] += n
        if votes:
            part = votes.most_common(1)[0][0]
            assigned[rel] = part
            test_count[part] += 1
    paths = compress(project.unit_files(module), assigned)
    left = sum(s for f, s in sizes.items() if f not in assigned)
    return [(name, size, test_count[name], sorted(paths[name]))
            for name, (size, _files) in zip(names, parts)], left


def yaml_lines(module, parts, left):
    lines = ['  # %s: split by `diloom split` on %s (symbols per part; %d left in %s).'
             ' Review the names.' % (module, datetime.date.today().isoformat(), left, module)]
    for name, size, tests, paths in parts:
        lines.append('  %s: [%s]   # %d symbols, %d test files' % (
            name, ', '.join(paths), size, tests))
    return lines


def write_config(project, module, lines):
    """Put the lines under `units:` of openspec/config.yaml, in place of an
    earlier split of the same addon."""
    path = sl.config_path(project.spec_root)
    text = open(path, encoding='utf-8').read() if os.path.exists(path) else 'profile: odoo\n'
    own = re.compile(r'^  (?:%s__[a-z0-9_]+:|# %s: split by `diloom split`)' % (
        re.escape(module), re.escape(module)))
    kept = [line for line in text.splitlines() if not own.match(line)]
    at = next((i for i, line in enumerate(kept) if re.match(r'^units:\s*(#.*)?$', line)), None)
    if at is None:
        if any(re.match(r'^units:', line) for line in kept):
            raise SystemExit('%s: write `units:` as a block to let diloom add the parts' % path)
        kept += ['units:']
        at = len(kept) - 1
    kept[at + 1:at + 1] = lines
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(kept) + '\n')
    return path


def too_big(project):
    out = []
    for unit in project.all_units():
        if unit in project.units:
            continue
        n = estimate.counted(sl.module_symbols(project.code_root, unit))
        if n > estimate.SPLIT_ABOVE:
            out.append(unit)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('module', nargs='?', help='the addon to split')
    parser.add_argument('--all', action='store_true', help='every addon above the threshold')
    parser.add_argument('--write', action='store_true', help='write the parts to openspec/config.yaml')
    parser.add_argument('--budget', type=int, help='symbols per part (default %d)'
                        % int(estimate.SPLIT_ABOVE * TARGET_SHARE))
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    if project.profile != 'odoo':
        print('diloom split cuts Odoo addons; for %s, edit units: in openspec/config.yaml'
              % project.profile)
        return 1
    modules = too_big(project) if args.all else [args.module] if args.module else []
    if not modules:
        print('diloom split: name an addon, or --all' if not args.all
              else 'no addon above %d symbols' % estimate.SPLIT_ABOVE)
        return 0 if args.all else 1
    for module in modules:
        if module in project.units or not project.is_unit(module):
            print('%s: not an addon of %s' % (module, project.code_root))
            return 1
        parts, left = propose(project, module, args.budget)
        if len(parts) < 2:
            print('%s: no cut found (its files are not linked enough, or one file holds it all)'
                  % module)
            continue
        lines = yaml_lines(module, parts, left)
        if args.write:
            path = write_config(project, module, lines)
            print('%s: %d parts written to %s' % (module, len(parts), path))
        print('\n'.join(lines))
    return 0


if __name__ == '__main__':
    sys.exit(main())
