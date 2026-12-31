#!/usr/bin/env python3
"""diloom validate: the business validation of requirements, product by product.

    diloom validate <product> REQ... [--status validated|rejected|to_review]
                    [--by NAME] [--note TEXT] [--commit --author "Name <mail>"]
    diloom validate <product> --list [--json]

A requirement's status in its spec (confirmed / assumed / contradictory) says
what the code and the tests show; it belongs to the module. Whether the
business accepts it is a different fact, and it is per product: a shared
module may be validated in one product and still under review in another.
It lives in the product's own file, openspec/validations/<product slug>.yml,
one entry per requirement:

    - requirement: shop_credits.purchase.003
      status: validated
      by: Marie Dupont
      date: 2026-12-03
      note: Checked with the accounting team.

The graph reads it (edges product -validates-> requirement) and refuses an
entry for a requirement the product does not hold.

Each entry also keeps `wording`, a fingerprint of what was validated: the title,
the statement and the scenarios of the requirement. When the requirement is
reworded afterwards, its validation no longer holds: the graph marks the edge
`reworded` and counts the requirement as to review for that product, and
`--list` says so. Entries written before the fingerprint existed are taken as
they are.
"""
import hashlib
import argparse
import json
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

STATUSES = ('validated', 'rejected', 'to_review')
HEADER = ('# Business validation of the requirements of {pid}, written by `diloom validate`\n'
          '# (or the application). status: validated | rejected | to_review\n')


def wording(req):
    """Fingerprint of what a person validates in a requirement (a parse_spec
    dict): its title, its statement and its scenarios, with their steps."""
    data = [(req.get('title') or '').strip(), ' '.join((req.get('statement') or '').split()),
            [[(sc.get('title') or '').strip(), [[k, ' '.join((t or '').split())] for k, t in sc.get('steps') or []]]
             for sc in req.get('scenario_details') or []]]
    return hashlib.sha256(json.dumps(data, ensure_ascii=False).encode('utf-8')).hexdigest()[:12]


def current_wordings(project):
    """{requirement id: fingerprint of its current wording} of every spec."""
    import composition as cp
    out = {}
    for path, owner in cp.all_specs(project):
        with cp.using(owner):
            for req in sl.parse_spec(path):
                if req.get('id'):
                    out[req['id']] = wording(req)
    return out


def reworded(entry, wordings):
    """Whether a validated or rejected entry was given on a former wording."""
    return bool(entry.get('wording')) and entry.get('status') in ('validated', 'rejected') \
        and entry['requirement'] in wordings and wordings[entry['requirement']] != str(entry['wording'])


def path_of(project, pid):
    return project.openspec('validations', pid.split('.', 1)[-1] + '.yml')


def read(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as fh:
        data = sl.load_yaml(fh.read()) or []
    return [e for e in data if isinstance(e, dict) and e.get('requirement')]


def load(project):
    """{product id: {requirement id: entry}} of every validations file."""
    out = {}
    folder = project.openspec('validations')
    if not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        if name.endswith(('.yml', '.yaml')):
            pid = 'product.' + name.rsplit('.', 1)[0]
            out[pid] = {e['requirement']: e for e in read(os.path.join(folder, name))}
    return out


def _yaml_value(value):
    return json.dumps(str(value), ensure_ascii=False)


def write(path, pid, entries):
    lines = [HEADER.format(pid=pid).rstrip('\n')]
    for e in sorted(entries, key=lambda e: e['requirement']):
        lines.append('- requirement: %s' % e['requirement'])
        for key in ('status', 'by', 'date', 'note', 'wording'):
            if e.get(key) not in (None, ''):
                lines.append('  %s: %s' % (key, e[key] if key in ('status', 'date') else _yaml_value(e[key])))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')


def set_status(project, pid, rids, status, by=None, note=None, when=None):
    """Record the status of requirements for a product, with the fingerprint of
    their wording; returns the file written."""
    if status not in STATUSES:
        raise ValueError('status must be one of %s' % ', '.join(STATUSES))
    path = path_of(project, pid)
    entries = {e['requirement']: e for e in read(path)}
    wordings = current_wordings(project)
    for rid in rids:
        entries[rid] = {'requirement': rid, 'status': status, 'by': by,
                        'date': (when or date.today()).isoformat(), 'note': note,
                        'wording': wordings.get(rid)}
    write(path, pid, list(entries.values()))
    return path


def check(project, reqs_of_product):
    """Problems of the validation files: unknown product, a requirement the
    product does not hold, an unknown status. `reqs_of_product` maps a
    product id to the set of its requirement ids."""
    problems = []
    for pid, entries in load(project).items():
        rel = os.path.relpath(path_of(project, pid), project.spec_root)
        if pid not in reqs_of_product:
            problems.append('%s: %s is not a product' % (rel, pid))
            continue
        for rid, e in entries.items():
            if e.get('status') not in STATUSES:
                problems.append('%s: %s: status %r is not one of %s' % (
                    rel, rid, e.get('status'), ', '.join(STATUSES)))
            if rid not in reqs_of_product[pid]:
                problems.append('%s: %s is not a requirement of %s' % (rel, rid, pid))
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('product')
    parser.add_argument('requirements', nargs='*')
    parser.add_argument('--status', default='validated', choices=STATUSES)
    parser.add_argument('--by', help='who validates (default: git user.name)')
    parser.add_argument('--note')
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--commit', action='store_true', help='commit the change in the spec repository')
    parser.add_argument('--author', help='"Name <mail>" of the person (default: git config)')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    import journeys as jn
    import products as pr
    prods, _o, _u, _p = pr.inventory(project)
    prod = pr.find(prods, args.product)
    if not prod:
        print('no product %r: %s' % (args.product, ', '.join(p['id'] for p in prods)))
        return 1
    reqs = jn.requirements(project)
    mine = {r for r, info in reqs.items() if prod['id'] in info['products']}
    current = load(project).get(prod['id'], {})
    if args.list or not args.requirements:
        wordings = current_wordings(project)
        rows = [{'requirement': r, 'title': reqs[r]['title'],
                 **{k: current.get(r, {}).get(k) for k in ('status', 'by', 'date', 'note')},
                 'reworded': reworded(current[r], wordings) if r in current else False}
                for r in sorted(mine)]
        if args.json:
            print(json.dumps(rows, indent=1, ensure_ascii=False))
            return 0
        for row in rows:
            status = (row['status'] or '-') + (' (reworded since)' if row['reworded'] else '')
            print('%-34s %-10s %s' % (row['requirement'], status, row['title']))
        done = sum(1 for r in rows if r['status'] == 'validated' and not r['reworded'])
        print('%d/%d validated for %s' % (done, len(rows), prod['id']))
        return 0
    foreign = [r for r in args.requirements if r not in mine]
    if foreign:
        print('not requirements of %s: %s' % (prod['id'], ', '.join(foreign)))
        return 1
    author = None
    if args.commit or not args.by:
        import gitops
        author = gitops.parse_author(args.author) if args.author else gitops.default_author(project.spec_root)
    by = args.by or (author[0] if author else None)
    path = set_status(project, prod['id'], args.requirements, args.status, by, args.note)
    print('%s: %s %s' % (os.path.relpath(path, project.spec_root), ', '.join(args.requirements), args.status))
    if args.commit:
        import gitops
        subject = '%s %s for %s' % (', '.join(args.requirements), args.status.replace('_', ' '),
                                    prod['title'])
        trailers = [('Diloom-Requirement', r) for r in args.requirements] + [('Diloom-Product', prod['id'])]
        print(gitops.commit(project.spec_root, [path], subject, author, trailers))
    return 0


if __name__ == '__main__':
    sys.exit(main())
