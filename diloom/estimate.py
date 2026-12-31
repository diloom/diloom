#!/usr/bin/env python3
"""diloom estimate: size of each unit, and what extracting it will cost.

    diloom estimate [--repo CODE] [--spec-root SPECS] [--price-in X --price-out Y] [--json]

For every unit: files, lines, behaviour symbols, tests, and the expected tokens
of the three extraction modes:

- bundle: `diloom bundle`, one self-contained request per capability, what the
  editor runs. Calibrated on 23 units really extracted (2026-12): 2.5k tokens +
  375 per non-test symbol, input and output together (half of the units within
  19 %, nine out of ten within a factor of 1.6).
- agent: a tool-using agent reads the code, writes the spec, runs `check` and
  `report` until clean. Calibrated on 23 real runs (2026-12): about
  100k tokens + 120 per non-test symbol, most of them input.
- draft: one model call with the unit's prompt (`extract_specs.py prompt`):
  the prompt size plus about 20k tokens of output. Cheaper, lower coverage
  (63 % of behaviour symbols with a small model in our measurement).

`--json` prints one object per unit, with the requirements already written in
openspec/specs/<unit>/ (what the editor shows as extracted or not).

Prices are per million tokens and not built in (they change): pass them to get
a cost. Units above 2 000 non-test symbols are flagged: split them (`diloom
split`). Rows of data CSV files are not symbols an extraction reads one by one:
they count for neither.
"""
import argparse
import glob
import json
import os
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

AGENT_BASE, AGENT_PER_SYMBOL = 100_000, 120
DRAFT_OUTPUT = 20_000
BUNDLE_BASE, BUNDLE_PER_SYMBOL = 2_500, 375
SPLIT_ABOVE = 2_000
SMALL = 10          # symbols: enough for a first extraction to say something
BEHAVIOUR = {'constraint', 'sql_constraint', 'onchange', 'compute', 'method', 'function',
             'route', 'acl', 'rule', 'cron', 'action', 'livewire_action', 'livewire_hook',
             'validation', 'authorization', 'middleware', 'job', 'command', 'listener',
             'relation', 'scope', 'migration'}


NOT_COUNTED = ('test', 'class', 'csv_row')


def counted(symbols):
    """Symbols an extraction has to read: no classes, data rows, nor anything
    in a test file (the agent reads tests as evidence, not as behaviour)."""
    return sum(1 for s in symbols if s.kind not in NOT_COUNTED and not sl.PROJECT.is_test(s.path))


def units_of(project):
    return project.all_units()


def measure(project, unit):
    files = sl.module_files(project.code_root, unit)
    lines = 0
    for rel in files:
        try:
            with open(os.path.join(project.code_root, rel), encoding='utf-8', errors='replace') as fh:
                lines += sum(1 for _ in fh)
        except OSError:
            pass
    symbols = sl.module_symbols(project.code_root, unit)
    tests = sum(1 for s in symbols if s.kind == 'test')
    behaviour = sum(1 for s in symbols if s.kind in BEHAVIOUR)
    non_test = counted(symbols)
    agent = AGENT_BASE + AGENT_PER_SYMBOL * non_test
    bundle = BUNDLE_BASE + BUNDLE_PER_SYMBOL * non_test
    draft = int(lines * 10 / 4) // 1 + DRAFT_OUTPUT  # ~10 chars per line, 4 per token
    return {'unit': unit, 'files': len(files), 'lines': lines, 'symbols': non_test,
            'behaviour': behaviour, 'tests': tests, 'bundle': bundle, 'agent': agent,
            'draft': min(draft, 400_000)}


def extracted(project, unit):
    """Requirements and spec files already written for a unit."""
    files = glob.glob(os.path.join(project.spec_root, 'openspec', 'specs', unit, '**', 'spec.md'),
                      recursive=True)
    reqs = 0
    for path in files:
        with open(path, encoding='utf-8', errors='replace') as fh:
            reqs += sum(1 for line in fh if line.startswith('### Requirement:'))
    return {'spec_files': len(files), 'requirements': reqs}


def first_unit(rows):
    """The unit to start with: small enough to be read through, big enough to say something."""
    left = sorted((r for r in rows if 0 < r['symbols'] <= SPLIT_ABOVE), key=lambda r: r['symbols'])
    return next((r for r in left if r['symbols'] >= SMALL), left[-1] if left else None)


def fmt(n):
    return '%.1fM' % (n / 1e6) if n >= 1e6 else '%dk' % round(n / 1e3)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    parser.add_argument('--price-in', type=float, help='price per million input tokens')
    parser.add_argument('--price-out', type=float, help='price per million output tokens')
    parser.add_argument('--units', nargs='*', help='only these units')
    parser.add_argument('--json', action='store_true', help='machine-readable output (editors)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    units = args.units or units_of(project)
    rows = [measure(project, u) for u in units]
    rows = [r for r in rows if r['files']]
    if args.json:
        import products as pr
        prods, owner, _unassigned, problems = pr.inventory(project)
        for r in rows:
            r.update(extracted(project, r['unit']), split=r['symbols'] > SPLIT_ABOVE,
                     no_tests=not r['tests'] and r['symbols'] > 50, product=owner.get(r['unit']))
        print(json.dumps({'profile': project.profile, 'code_root': project.code_root,
                          'spec_root': project.spec_root, 'units': rows,
                          'products': [{k: p[k] for k in ('id', 'title', 'path', 'vision')} for p in prods],
                          'product_problems': problems}, indent=1))
        return 0
    print('profile %s · %d unit(s) · code %s\n' % (project.profile, len(rows), project.code_root))
    head = '%-26s %6s %8s %8s %9s %6s %8s %10s %10s' % (
        'unit', 'files', 'lines', 'symbols', 'behaviour', 'tests', 'bundle', 'agent', 'draft')
    print(head)
    print('-' * len(head))
    tot = {k: 0 for k in ('files', 'lines', 'symbols', 'behaviour', 'tests', 'bundle', 'agent', 'draft')}
    for r in sorted(rows, key=lambda r: -r['symbols']):
        flag = '  <- split' if r['symbols'] > SPLIT_ABOVE else ''
        flag += '  (no test: statuses will be "assumed")' if not r['tests'] and r['symbols'] > 50 else ''
        print('%-26s %6d %8d %8d %9d %6d %8s %10s %10s%s' % (
            r['unit'][:26], r['files'], r['lines'], r['symbols'], r['behaviour'], r['tests'],
            fmt(r['bundle']), fmt(r['agent']), fmt(r['draft']), flag))
        for k in tot:
            tot[k] += r[k]
    print('-' * len(head))
    print('%-26s %6d %8d %8d %9d %6d %8s %10s %10s' % (
        'total', tot['files'], tot['lines'], tot['symbols'], tot['behaviour'], tot['tests'],
        fmt(tot['bundle']), fmt(tot['agent']), fmt(tot['draft'])))
    if args.price_in is not None and args.price_out is not None:
        # Agents are ~90 % input (re-reading files and tool results); drafts carry
        # DRAFT_OUTPUT of output per unit.
        agent_cost = tot['agent'] * (0.9 * args.price_in + 0.1 * args.price_out) / 1e6
        out = DRAFT_OUTPUT * len(rows)
        draft_cost = ((tot['draft'] - out) * args.price_in + out * args.price_out) / 1e6
        print('\nestimated cost: agent %.2f · draft %.2f (same currency as the prices)' % (
            agent_cost, draft_cost))
    left = [r for r in rows if not extracted(project, r['unit'])['requirements']]
    first = first_unit(left)
    if first:
        where = ''.join(' --%s %s' % (k, shlex.quote(v)) for k, v in (('repo', args.repo), ('spec-root', args.spec_root)) if v and v != '.')
        print('\n%s: diloom bundle %s --run%s' % ('Start with a small one' if len(left) == len(rows) else 'The next small one',
                                                  first['unit'], where))
    print('\nRule of thumb from our runs: a drift check costs about 1.5k input tokens per '
          'changed symbol\nthat touches a requirement (0 when only comments or formatting '
          'change, 0 when cached).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
