#!/usr/bin/env python3
"""diloom prove: the tests already written that prove each requirement.

    diloom prove [<unit>...] [--dry-run] [--commit]

For each capability, the requirements with no Tests line and the tests that
call their code (the `exercises` of the python profile, the candidate tests of
the others) go to a model in one request: it keeps, for each requirement, the
tests whose assertions check its rule; a test that only calls the code proves
nothing. The kept tests are written on the Tests line, under the Code line,
and an assumed requirement becomes confirmed. No test is written or run, and a
requirement no test checks stays as it is: proving it means writing a test.
The links are recorded in openspec/proofs.yml as `linked`, with the fingerprints
of the code and wording they were chosen for (review.proofs.004): the graph says
when either changes, and `diloom proofs stamp` records a run of those tests.
"""
import argparse
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

MAX_CANDIDATES = 8
MAX_BODY = 1500

SYSTEM_PROVE = """You link requirements of a product to the tests already written that prove them.
For each requirement you get its rule and the tests that call its code. Keep a test
for a requirement only when its assertions check that rule's outcome; a test that
merely calls the code, or checks another rule, does not prove it. A requirement may
keep none. Use only the test keys given for that requirement.
Answer in JSON: {"tests": {"<requirement id>": ["<test key>", ...]}}."""


def tests_of_code(project, symbols):
    """{code key: [test keys]}: the tests calling each function."""
    out = collections.defaultdict(list)
    if project.profile == 'python':
        import python_profile
        for test, keys in python_profile.exercises(project, symbols).items():
            for k in keys:
                out[k].append(test)
    else:
        import extract_specs
        for k, tests in extract_specs.test_candidates(symbols).items():
            out[k] += tests
    return out


def candidates(project, req, by_code):
    """The tests calling the code of `req`, the most specific first (fewest
    requirements' code called), at most MAX_CANDIDATES."""
    unit = req['id'].split('.')[0]
    seen = collections.Counter()
    for ref in req['code']:
        key = project.anchor_key(unit, ref)
        path, _, name = key.partition('::')
        keys = [key] + (['%s::%s' % (path, name.split('.')[0])] if '.' in name else [])
        for t in {t for k in keys for t in by_code.get(k, [])}:      # Class().method() names the class
            seen[t] += 1
    return [t for t, _n in seen.most_common(MAX_CANDIDATES)]


def body(project, sym):
    path = os.path.join(project.code_root, sym.path)
    try:
        with open(path, encoding='utf-8') as fh:
            lines = fh.read().split('\n')
    except OSError:
        return ''
    return '\n'.join(lines[sym.start - 1:sym.end])[:MAX_BODY]


def prompt(project, cap_id, todo, by_key):
    out, shown = ['# %s' % cap_id, '', '## Requirements', ''], []
    for req, cands in todo:
        out += ['### `%s` %s' % (req['id'], req['title']), req['statement'],
                'Tests that call its code: %s' % ', '.join('`%s`' % c for c in cands), '']
        shown += [c for c in cands if c not in shown]
    out += ['## Tests', '']
    for key in shown:
        out += ['### `%s`' % key, '```', body(project, by_key[key]), '```', '']
    return sl.redact('\n'.join(out))


def check_answer(todo, answer):
    """{requirement id: [test keys]} kept from the answer: only the candidates
    of each requirement, in their order; unknown ids and keys dropped."""
    got = (answer or {}).get('tests') if isinstance(answer, dict) else None
    if not isinstance(got, dict):
        raise ValueError('no "tests" object in the answer')
    out = {}
    for req, cands in todo:
        kept = [c for c in cands if c in set(got.get(req['id']) or [])]
        if kept:
            out[req['id']] = kept
    return out


def ref_of(project, unit, key):
    """The anchor as a spec of `unit` writes it."""
    if project.profile == 'odoo':
        base = project.module_dir(unit).rstrip('/') + '/'
        if key.startswith(base):
            return key[len(base):]
    return key


def write(project, path, reqs, kept):
    import edit
    by_id = {r['id']: r for r in reqs}

    def change(text):
        for rid, keys in kept.items():
            unit = rid.split('.')[0]
            status = 'confirmed' if by_id[rid]['status'] == 'assumed' else None
            text = edit.set_requirement(text, rid, tests=[ref_of(project, unit, k) for k in keys],
                                        status=status)
        return text
    return edit._rewrite(path, change)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='diloom prove', description=__doc__.split('\n')[0])
    parser.add_argument('units', nargs='*', help='the units (default: all)')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    parser.add_argument('--dry-run', action='store_true', help='print, write nothing')
    parser.add_argument('--commit', action='store_true', help='commit the rewritten specs')
    parser.add_argument('--author', help='"Name <mail>" of the person (default: git config)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    import features
    caps = features.capabilities(project, set(args.units))
    if not caps:
        print('no capability%s' % (' in ' + ', '.join(args.units) if args.units else ''))
        return 1
    symbols = []
    for unit in project.all_units():
        symbols += sl.module_symbols(project.code_root, unit)
    by_key = {s.key: s for s in symbols}
    by_code = tests_of_code(project, symbols)
    changed, proven, failed, asked, linked = [], 0, 0, 0, {}
    for path, cap_id, reqs in caps:
        todo = [(r, c) for r in reqs if not r['tests'] and r['status'] != sl.PROPOSED
                for c in [[t for t in candidates(project, r, by_code) if t in by_key]] if c]
        if not todo:
            continue
        asked += 1
        try:
            kept = check_answer(todo, sl.ask_json(SYSTEM_PROVE, prompt(project, cap_id, todo, by_key),
                                                  label='prove %s' % cap_id))
        except (ValueError, sl.LLMUnavailable) as exc:
            print('%s: not linked: %s' % (cap_id, exc))
            failed += 1
            continue
        print('%s · %d of %d requirements proven by a test written' % (cap_id, len(kept), len(reqs)))
        for rid, keys in kept.items():
            print('    %s  %s' % (rid.rsplit('.', 1)[1], ', '.join(k.split('::')[-1] for k in keys)))
        proven += len(kept)
        linked.update({rid: ('linked', keys) for rid, keys in kept.items()})
        if kept and (args.dry_run or write(project, path, reqs, kept)):
            changed.append(path)
    if linked and changed and not args.dry_run:
        import proofs
        _graph, g = proofs.current(project.code_root)
        changed.append(proofs.record(project, linked, g.prints, g.wordings))
    if changed and args.commit and not args.dry_run:
        import gitops
        author = gitops.parse_author(args.author) if args.author else gitops.default_author(project.spec_root)
        print(gitops.commit(project.spec_root, changed, 'Requirements linked to the tests that prove them '
                            '(%d requirements, %d capabilities)' % (proven, len(changed)), author, []))
    print('%d requirements proven in %d capabilities (%d asked%s), %d not linked'
          % (proven, len([c for c in changed if c.endswith('.md')]), asked, ', dry run: nothing written' if args.dry_run else '', failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
