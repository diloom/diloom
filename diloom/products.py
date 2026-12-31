#!/usr/bin/env python3
"""diloom product: the products of openspec/products/ and the units each one holds.

    diloom product list [--json]                  products, their units, units in none, problems
    diloom product new "<title>" [--slug S] [UNIT...]   a new product page (Vision/Objectives to fill)
    diloom product add <product> UNIT...          add units to a product (they stay in the others)
    diloom product remove <product> UNIT...       take units out of one product
    diloom product assign <product> UNIT...       move units to a product (out of every other)
    diloom product assign --none UNIT...          take units out of every product

A product lists its units in `modules:` (front matter of
openspec/products/<slug>.md); a unit may serve several products (a shared
module), and a capability names no product. Changing the lists rewrites
`modules:` and nothing else in the product files. <product> is an id
(product.x), a slug (x) or a title.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

TEMPLATE = """---
id: product.{slug}
type: product
title: {title}
status: draft
modules: [{units}]
indicators: []
---
# {plain}

## Vision

TODO: who it is for and what problem it solves, in two or three sentences.

## Objectives

- TODO: what the product guarantees, seen from its users.

<!-- Each objective is measured by an indicator, in the front matter (README:
Objectives and indicators), e.g.
indicators:
  - id: validated
    title: "Requirements validated"
    objective: 1
    measure: validated
    target: ">= 90"
-->
"""


def _quote(text):
    return json.dumps(text, ensure_ascii=False) if re.search(r'[:#\[\]{},"\']', text) else text


def slugify(title):
    import unicodedata
    text = unicodedata.normalize('NFKD', title).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', text).strip('-') or 'product'


def files(project):
    """[(path, front matter)] of the product pages, in the order the graph reads them."""
    paths = sorted(p for p in (os.path.join(project.openspec('products'), f)
                               for f in (os.listdir(project.openspec('products'))
                                         if os.path.isdir(project.openspec('products')) else []))
                   if p.endswith('.md'))
    if os.path.exists(project.openspec('product.md')):
        paths.append(project.openspec('product.md'))
    return [(p, sl.read_front_matter(p)) for p in paths]


def _units(fm):
    units = fm.get('modules') or []
    return [units] if isinstance(units, str) else [str(u) for u in units]


def _body(path):
    with open(path, encoding='utf-8') as fh:
        text = fh.read()
    parts = text.split('---', 2)
    return parts[2] if text.startswith('---') and len(parts) == 3 else text


def inventory(project):
    """(products, owner, unassigned, problems): `owner` maps a unit to the
    first product listing it (see `owners` for all of them)."""
    products, owners, unassigned, problems = _inventory(project)
    return products, {u: ps[0] for u, ps in owners.items()}, unassigned, problems


def owners(project):
    """{unit: [product ids]}: every product each unit serves."""
    return _inventory(project)[1]


def _inventory(project):
    known = set(project.all_units())
    products, owner, problems = [], {}, []
    for path, fm in files(project):
        pid = fm.get('id')
        rel = os.path.relpath(path, project.spec_root)
        if not pid:
            problems.append('%s: no id in the front matter' % rel)
            continue
        units = _units(fm)
        for u in units:
            if u not in known:
                problems.append('%s: %s is not a unit of this project' % (rel, u))
            if pid not in owner.setdefault(u, []):
                owner[u].append(pid)
        vision = re.search(r'^## Vision\s*\n(.*?)(?=^## |\Z)', _body(path), re.S | re.M)
        vision = vision.group(1).strip() if vision else ''
        if not vision or vision.startswith('TODO'):
            problems.append('%s: Vision still to write' % rel)
        products.append({'id': pid, 'title': fm.get('title') or pid, 'path': path,
                         'units': units, 'vision': bool(vision) and not vision.startswith('TODO')})
    # A part of an Odoo addon follows its addon.
    for u in known:
        if u not in owner and project.module_dir(u) in owner and project.module_dir(u) != u:
            owner[u] = list(owner[project.module_dir(u)])
    if len(products) == 1:
        owner = {u: [products[0]['id']] for u in known} | owner
    unassigned = sorted(u for u in known if u not in owner)
    return products, owner, unassigned, problems


def find(products, name):
    for p in products:
        if name in (p['id'], p['id'].split('.', 1)[-1], p['title']):
            return p
    return None


def set_units(path, units):
    """Rewrite `modules:` in the front matter of one product page, keeping its style."""
    with open(path, encoding='utf-8') as fh:
        text = fh.read()
    if not text.startswith('---'):
        raise SystemExit('%s: no front matter' % path)
    end = text.index('\n---', 3)
    head, rest = text[:end], text[end:]
    lines = head.split('\n')
    at = next((i for i, line in enumerate(lines) if re.match(r'^modules:', line)), None)
    if at is None:
        lines.append('modules: [%s]' % ', '.join(units))
    else:
        stop = at + 1
        while stop < len(lines) and re.match(r'^\s+-\s', lines[stop]):
            stop += 1
        block = stop > at + 1 or lines[at].strip() == 'modules:'
        new = (['modules:'] + ['  - %s' % u for u in units]) if block and units \
            else ['modules: [%s]' % ', '.join(units)]
        lines[at:stop] = new
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + rest)


def assign(project, target, units):
    """Put the units in `target` (a product dict, or None) and out of every other."""
    for path, fm in files(project):
        if not fm.get('id'):
            continue
        current = _units(fm)
        wanted = [u for u in current if u not in units]
        if target and fm['id'] == target['id']:
            wanted += [u for u in units if u not in wanted]
        if wanted != current:
            set_units(path, wanted)


def add(project, target, units):
    """Put the units in `target` too, leaving them in the other products."""
    change(project, target, units, [])


def remove(project, target, units):
    """Take the units out of `target` only."""
    change(project, target, [], units)


def change(project, target, added, removed):
    for path, fm in files(project):
        if fm.get('id') != target['id']:
            continue
        current = _units(fm)
        wanted = [u for u in current if u not in removed] + [u for u in added if u not in current]
        if wanted != current:
            set_units(path, wanted)


def create(project, title, slug=None, units=()):
    slug = slug or slugify(title)
    path = project.openspec('products', '%s.md' % slug)
    if os.path.exists(path):
        raise SystemExit('%s exists already' % path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(TEMPLATE.format(slug=slug, title=_quote(title), plain=title, units=''))
    if units:
        assign(project, {'id': 'product.' + slug}, list(units))
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    sub = parser.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('list')
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('new')
    p.add_argument('title')
    p.add_argument('units', nargs='*')
    p.add_argument('--slug')
    p = sub.add_parser('assign')
    p.add_argument('product', nargs='?')
    p.add_argument('units', nargs='*')
    p.add_argument('--none', action='store_true', help='take the units out of every product')
    for name in ('add', 'remove'):
        p = sub.add_parser(name)
        p.add_argument('product')
        p.add_argument('units', nargs='+')
    # global options may come after the subcommand too (the editor appends them)
    for name in ('list', 'new', 'assign', 'add', 'remove'):
        sp = sub.choices[name]
        sp.add_argument('--repo', dest='repo2')
        sp.add_argument('--spec-root', dest='spec_root2')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo2 or args.repo), args.spec_root2 or args.spec_root)
    if args.cmd == 'list':
        products, every, unassigned, problems = _inventory(project)
        if args.json:
            print(json.dumps({'products': products, 'owner': {u: ps[0] for u, ps in every.items()},
                              'owners': every, 'unassigned': unassigned,
                              'problems': problems}, indent=1))
            return 0
        for prod in products:
            print('%s  %s\n    %s' % (prod['id'], prod['title'], ', '.join(prod['units']) or '(no unit)'))
        shared = sorted(u for u, ps in every.items() if len(ps) > 1)
        if shared:
            print('shared: %s' % ', '.join('%s (%d products)' % (u, len(every[u])) for u in shared))
        print('in no product: %s' % (', '.join(unassigned) or '-'))
        for line in problems:
            print('warn  ' + line)
        return 0
    if args.cmd == 'new':
        path = create(project, args.title, args.slug, args.units)
        print('written %s' % path)
        return 0
    products, _owner, _un, _pb = inventory(project)
    if args.cmd in ('add', 'remove'):
        target = find(products, args.product)
        if not target:
            print('no product %r: %s' % (args.product, ', '.join(p['id'] for p in products)))
            return 1
        unknown = [u for u in args.units if u not in set(project.all_units())]
        if unknown and args.cmd == 'add':
            print('not units of this project: %s' % ', '.join(unknown))
            return 1
        (add if args.cmd == 'add' else remove)(project, target, args.units)
        print('%s %s %s' % (', '.join(args.units), '->' if args.cmd == 'add' else 'out of', target['id']))
        return 0
    units = ([args.product] if args.none and args.product else []) + args.units
    if not units:
        print('diloom product assign: name the units')
        return 1
    target = None
    if not args.none:
        target = find(products, args.product or '')
        if not target:
            print('no product %r: %s' % (args.product, ', '.join(p['id'] for p in products)))
            return 1
    known = set(project.all_units())
    unknown = [u for u in units if u not in known]
    if unknown:
        print('not units of this project: %s' % ', '.join(unknown))
        return 1
    assign(project, target, units)
    print('%s -> %s' % (', '.join(units), target['id'] if target else 'no product'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
