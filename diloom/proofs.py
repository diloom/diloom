#!/usr/bin/env python3
"""diloom proofs: what each proof checked, and whether it still holds.

    diloom proofs print [ID...] [--json]      the fingerprints of the code of the requirements
                                              a journey meets (or of one requirement); the
                                              runner of the journeys records them
    diloom proofs stamp --results PATH...     record a test run: each requirement whose tests
                       [--dry-run] [--commit]  all ran, passed or failed, with the fingerprints
                                              of its code and wording
    diloom proofs list [--json]               the recorded proofs, current or stale

A proof (a played journey, a test run, tests linked by `diloom prove`) holds for
the code and the wording it checked. The fingerprint of the code of a
requirement is that of the source of its Code anchors, spaces ignored; the one
of its wording is the one `diloom validate` keeps. The graph compares the
recorded fingerprints with the current ones: a journey played on other code no
longer counts as passed, a proof whose code or wording changed is stale.

Proofs of tests live in openspec/proofs.yml, one entry per requirement:

    - requirement: shop.orders.003
      result: passed            # passed | failed (a run) | linked (diloom prove)
      date: 2026-12-11
      tests: ["tests/test_orders.py::TestOrders.test_refund"]
      code: "3f2a9c0b1d4e"
      wording: "9c1d4e3f2a0b"

Played journeys keep theirs in openspec/journeys/_played.json (`code`: the
fingerprint of each requirement met). An entry or a run without fingerprints,
written before they existed, is read as it is.

Each requirement then gets the level of its strongest proof that still holds
(`proof_level` in the graph), from the weakest:

    none       no code anchor that resolves
    anchored   its Code anchors resolve
    stated     a Stated fragment is still in its code
    tested     tests are linked and their proof is not stale (nor a failed run)
    passed     its tests passed in a run recorded on the current code and wording
    played     a journey meeting it passed on the current code
"""
import argparse
import hashlib
import json
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

RESULTS = ('passed', 'failed', 'linked')
LEVELS = ('none', 'anchored', 'stated', 'tested', 'passed', 'played')
PROVED = 'tested'           # from this level up, a proof that holds
HEADER = ('# Proofs of the requirements, written by `diloom proofs stamp` (a test run) and\n'
          '# `diloom prove` (tests linked, not run). code / wording: fingerprints of what was\n'
          '# proved; the graph says when either has changed since.\n')
_SPACE = re.compile(r'\s+')


def path_of(project):
    return project.openspec('proofs.yml')


# ---------------------------------------------------------------------------
# Fingerprints
# ---------------------------------------------------------------------------

def _source(code_root, sym, cache):
    path = os.path.join(code_root, sym.path)
    if path not in cache:
        try:
            with open(path, encoding='utf-8', errors='replace') as fh:
                cache[path] = fh.read().split('\n')
        except OSError:
            cache[path] = []
    return '\n'.join(cache[path][sym.start - 1:sym.end])


def code_print(code_root, anchors, cache=None):
    """Fingerprint of the code of a requirement: `anchors` is [(key, symbol or
    None)]; the source of each symbol, spaces ignored, an unresolved anchor
    counted as absent. 12 hex characters."""
    cache = {} if cache is None else cache
    items = sorted([key, _SPACE.sub('', _source(code_root, sym, cache)) if sym else None]
                   for key, sym in anchors)
    return hashlib.sha256(json.dumps(items, ensure_ascii=False).encode('utf-8')).hexdigest()[:12]


def current(repo):
    """Build the graph of the configured project: (graph, g), `g.prints` and
    `g.wordings` holding the current fingerprints of every requirement."""
    import build_graph
    return build_graph.build(repo)


def met_by(graph, jid):
    """The requirements a journey meets, in the order of its steps."""
    out = []
    for e in graph['edges']:
        if e['type'] == 'encounters' and e['from'] == jid and e['to'] not in out:
            out.append(e['to'])
    return out


def journey_prints(graph, prints, ids):
    """{id: {requirement id: fingerprint}} for journey ids (the requirements
    they meet) and requirement ids (themselves)."""
    out = {}
    types = {n['id']: n['type'] for n in graph['nodes']}
    for nid in ids:
        if types.get(nid) == 'journey':
            out[nid] = {rid: prints[rid] for rid in met_by(graph, nid) if rid in prints}
        elif types.get(nid) == 'requirement':
            out[nid] = {nid: prints.get(nid)}
        else:
            raise KeyError(nid)
    return out


# ---------------------------------------------------------------------------
# The graph: journeys played on other code, stale proofs
# ---------------------------------------------------------------------------

def check_journeys(g):
    """Mark each played journey `played_on`: current, other code (with the
    requirements changed since, `played_changed`) or unbound (a run recorded
    without fingerprints, read as it is)."""
    met = {}
    for e in g.edges:
        if e['type'] == 'encounters':
            met.setdefault(e['from'], [])
            if e['to'] not in met[e['from']]:
                met[e['from']].append(e['to'])
    for jid, node in g.nodes.items():
        run = node.get('played') if node['type'] == 'journey' else None
        if not isinstance(run, dict):
            continue
        code = run.get('code')
        if not isinstance(code, dict):
            node['played_on'] = 'unbound'
            continue
        changed = [rid for rid in met.get(jid, []) if rid in g.prints and code.get(rid) != g.prints[rid]]
        node['played_on'] = 'other code' if changed else 'current'
        if changed:
            node['played_changed'] = changed
            if run.get('result') == 'passed':
                g.warnings.append('%s: played on other code (passed on %s): changed since: %s'
                                  % (jid, str(run.get('date') or '?')[:10], ', '.join(changed)))


def check_requirements(g, entries):
    """Attach to each requirement its recorded proof (`proof`: result, date,
    tests, state current or stale, what changed); warn on a stale proof, a
    current failed run and an entry for no requirement."""
    for e in entries:
        rid = e['requirement']
        node = g.nodes.get(rid)
        if not node or node['type'] != 'requirement':
            g.warnings.append('openspec/proofs.yml: %s is no requirement (removed or renamed?)' % rid)
            continue
        changed = []
        if e.get('code') and str(e['code']) != g.prints.get(rid):
            changed.append('code')
        if e.get('wording') and str(e['wording']) != g.wordings.get(rid):
            changed.append('wording')
        when = str(e.get('date') or '?')
        node['proof'] = {'result': e.get('result'), 'date': when, 'tests': e.get('tests') or [],
                         'state': 'stale' if changed else 'current', 'changed': changed}
        if changed:
            g.warnings.append('%s: %s on %s, its %s changed since: run its tests again (diloom proofs stamp)'
                              % (rid, e.get('result'), when, ' and '.join(changed)))
        elif e.get('result') == 'failed':
            g.warnings.append('%s: its tests failed on %s' % (rid, when))


def level(node, tested, played):
    """The level of the strongest proof of a requirement node that still holds
    (LEVELS); `tested`: tests verify it; `played`: a journey meeting it passed
    on the current code (or was recorded without fingerprints)."""
    proof = node.get('proof') or {}
    holds = proof.get('state') != 'stale'
    if played:
        return 'played'
    if holds and proof.get('result') == 'passed':
        return 'passed'
    if tested and (not proof or (holds and proof.get('result') != 'failed')):
        return 'tested'
    if node.get('basis') == 'stated':
        return 'stated'
    if node.get('basis') and node.get('conformance') != 'obsolete':
        return 'anchored'
    return 'none'


def check_levels(g):
    """Give each requirement node its `proof_level` (review.proofs.006)."""
    tested = {e['to'].split('#')[0] for e in g.edges if e['type'] == 'verifies'}
    played = set()
    for e in g.edges:
        journey = g.nodes.get(e['from']) if e['type'] == 'encounters' else None
        run = (journey or {}).get('played') or {}
        if run.get('result') == 'passed' and journey.get('played_on') != 'other code':
            played.add(e['to'])
    for rid, node in g.nodes.items():
        if node['type'] == 'requirement':
            node['proof_level'] = level(node, rid in tested, rid in played)


SAYS = {
    'played': 'played in a journey on the current code',
    'passed': 'its tests passed on {date}',
    'tested': 'tests linked, no run recorded on this code',
    'stated': 'rule written in the code, no test',
    'anchored': 'code anchored, no test',
    'none': 'no code yet',
}


def says(node):
    """How a requirement node is proved, in words for a person (review.proofs.009):
    its level, then a proof that no longer holds or a failed run."""
    level_ = node.get('proof_level') or 'none'
    proof = node.get('proof') or {}
    text = SAYS[level_].format(date=proof.get('date') or '?')
    if proof.get('state') == 'stale':
        text += '; the proof of %s no longer holds: its %s changed' % (proof.get('date') or '?',
                                                                      ' and '.join(proof.get('changed') or []))
    elif proof.get('result') == 'failed':
        text += '; its tests failed on %s' % (proof.get('date') or '?')
    return text


def counts(levels):
    """'played 3 · passed 10 · ...' from {level: count}, strongest first, zeros left out."""
    return ' · '.join('%s %d' % (lv, levels[lv]) for lv in reversed(LEVELS) if levels.get(lv))


def at_least(node, lowest):
    return LEVELS.index(node.get('proof_level') or 'none') >= LEVELS.index(lowest)


# ---------------------------------------------------------------------------
# negative cases (review.proofs.011): information, never a warning
# ---------------------------------------------------------------------------

# Words of a refusal, a failure or a negation: a scenario holding one says what goes wrong
# or what does not happen. A reading of words, broad on purpose: it misses no negative case
# written plainly, and may take a positive one for negative.
NEGATIVE = re.compile(
    r"\b(refus\w*|reject\w*|errors?|fail\w*|invalid|denied|forbidden|cannot|can't|not|no|nobody|"
    r"nothing|none|neither|nor|never|missing|unknown|warn\w*|rais(?:e|es|ed)|abort\w*|conflict\w*|too|"
    r"without|absent|empty|outside|unless|stale|wrong|broken|removed|lost|unclear)\b", re.I)


def negative(scenario):
    """Whether a scenario describes a refusal, an error or what does not happen: a word of
    refusal, failure or negation in its title or its WHEN and THEN steps (an AND or BUT
    continues the step before it; a GIVEN only sets the scene)."""
    texts, current = [scenario.get('title') or ''], None
    for step in scenario.get('steps') or []:
        keyword = (step.get('keyword') or '').upper()
        if keyword not in ('AND', 'BUT'):
            current = keyword
        if current in ('WHEN', 'THEN'):
            texts.append(step.get('text') or '')
    return any(NEGATIVE.search(t) for t in texts)


def without_negative(graph, capability=None):
    """(the requirements read, those of them none of whose scenarios is negative): the
    requirements not proposed that have scenarios, of one capability if given."""
    nodes = {n['id']: n for n in graph['nodes']}
    scenarios = {}
    for edge in graph['edges']:
        if edge['type'] == 'has_scenario' and edge['to'] in nodes:
            scenarios.setdefault(edge['from'], []).append(nodes[edge['to']])
    read = [n for n in graph['nodes'] if n.get('type') == 'requirement' and n.get('status') != 'proposed'
            and scenarios.get(n['id']) and (not capability or n.get('capability') == capability)]
    read.sort(key=lambda n: n['id'])
    return read, [(n, scenarios[n['id']]) for n in read if not any(negative(s) for s in scenarios[n['id']])]


# ---------------------------------------------------------------------------
# openspec/proofs.yml
# ---------------------------------------------------------------------------

def load(project):
    path = path_of(project)
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as fh:
        data = sl.load_yaml(fh.read()) or []
    return [e for e in data if isinstance(e, dict) and e.get('requirement')] if isinstance(data, list) else []


def write(path, entries):
    lines = [HEADER.rstrip('\n')]
    for e in sorted(entries, key=lambda e: e['requirement']):
        lines.append('- requirement: %s' % e['requirement'])
        for key in ('result', 'date', 'tests', 'code', 'wording'):
            value = e.get(key)
            if value in (None, '', []):
                continue
            if key == 'tests':
                lines.append('  tests: %s' % json.dumps(list(value), ensure_ascii=False))
            elif key in ('result', 'date'):
                lines.append('  %s: %s' % (key, value))
            else:
                lines.append('  %s: %s' % (key, json.dumps(str(value), ensure_ascii=False)))
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')


def record(project, proofs, prints, wordings, when=None):
    """Write `proofs` ({requirement id: (result, [test keys])}) into
    openspec/proofs.yml with the current fingerprints; the other entries are
    kept. Returns the path written."""
    path = path_of(project)
    entries = {e['requirement']: e for e in load(project)}
    day = (when or date.today()).isoformat()
    for rid, (result, tests) in proofs.items():
        if result not in RESULTS:
            raise ValueError('result must be one of %s' % ', '.join(RESULTS))
        entries[rid] = {'requirement': rid, 'result': result, 'date': day, 'tests': sorted(tests),
                        'code': prints.get(rid), 'wording': wordings.get(rid)}
    write(path, list(entries.values()))
    return path


def tests_of(graph):
    """{requirement id: [test keys]}: the tests verifying each requirement or
    one of its scenarios."""
    out = {}
    for e in graph['edges']:
        if e['type'] == 'verifies' and e['from'].startswith('artifact:'):
            rid = e['to'].split('#')[0]
            key = e['from'][len('artifact:'):]
            out.setdefault(rid, [])
            if key not in out[rid]:
                out[rid].append(key)
    return out


def outcomes(tests, matched):
    """{requirement id: (passed|failed, tests)} for the requirements whose
    tests all ran (`matched`: {test key: passed|failed|skipped}); one failed
    test fails the requirement. A test missing or skipped leaves it out."""
    out = {}
    for rid, keys in tests.items():
        got = [matched.get(k) for k in keys]
        if not keys or any(o not in ('passed', 'failed') for o in got):
            continue
        out[rid] = ('failed' if 'failed' in got else 'passed', keys)
    return out


def stamp(project, paths, when=None, dry_run=False):
    """Record the test results in `paths`: (proofs written, requirements left
    out because some of their tests did not run, path or None)."""
    import entries as en
    import test_results
    graph, g = current(project.code_root)
    tests = tests_of(graph)
    keys = sorted({k for ks in tests.values() for k in ks})
    matched = test_results.match(test_results.read(paths, en.load_pack(project.profile)), keys)
    done = outcomes(tests, matched)
    left = sorted(r for r in tests if r not in done)
    path = None if dry_run or not done else record(project, done, g.prints, g.wordings, when)
    return done, left, path


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(prog='diloom proofs', description=__doc__.split('\n')[0])
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    sub = parser.add_subparsers(dest='command', required=True)
    p_print = sub.add_parser('print', help='the fingerprints a journey or a requirement holds now')
    p_print.add_argument('ids', nargs='*', help='journey or requirement ids (default: every journey)')
    p_print.add_argument('--json', action='store_true')
    p_stamp = sub.add_parser('stamp', help='record a test run')
    p_stamp.add_argument('--results', nargs='+', required=True,
                         help='JUnit XML files or logs of the run (globs accepted)')
    p_stamp.add_argument('--dry-run', action='store_true', help='print, write nothing')
    p_stamp.add_argument('--commit', action='store_true', help='commit openspec/proofs.yml')
    p_stamp.add_argument('--author', help='"Name <mail>" of the person (default: git config)')
    p_list = sub.add_parser('list', help='the recorded proofs, current or stale')
    p_list.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)

    if args.command == 'print':
        graph, g = current(project.code_root)
        ids = args.ids or [n['id'] for n in graph['nodes'] if n['type'] == 'journey']
        try:
            out = journey_prints(graph, g.prints, ids)
        except KeyError as exc:
            print('%s: no journey or requirement' % exc.args[0], file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(out, ensure_ascii=False, indent=1))
        else:
            for nid, prints in out.items():
                print(nid)
                for rid, fp in prints.items():
                    print('    %s  %s' % (fp, rid))
        return 0

    if args.command == 'stamp':
        done, left, path = stamp(project, args.results, dry_run=args.dry_run)
        for rid, (result, _tests) in sorted(done.items()):
            print('%-7s %s' % (result, rid))
        failed = sum(1 for r, _t in done.values() if r == 'failed')
        print('%d requirements proved by the run (%d failed), %d left: some of their tests did not run%s'
              % (len(done), failed, len(left), ' (dry run: nothing written)' if args.dry_run else ''))
        if path and args.commit:
            import gitops
            author = gitops.parse_author(args.author) if args.author else gitops.default_author(project.spec_root)
            print(gitops.commit(project.spec_root, [path], 'Test run recorded: %d requirements proved, %d failed'
                                % (len(done) - failed, failed), author, []))
        return 0

    graph, _g = current(project.code_root)
    rows = [dict(n['proof'], requirement=n['id']) for n in graph['nodes']
            if n['type'] == 'requirement' and n.get('proof')]
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        for r in rows:
            print('%-7s %-7s %s  %s%s' % (r['state'], r['result'], r['date'], r['requirement'],
                                          ' (%s changed)' % ' and '.join(r['changed']) if r['changed'] else ''))
        print('%d proofs, %d stale' % (len(rows), sum(1 for r in rows if r['state'] == 'stale')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
