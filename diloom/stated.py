#!/usr/bin/env python3
"""diloom stated: where the code writes each requirement's rule, or that it is inferred.

    diloom stated [<unit>...] [--all] [--dry-run] [--commit]

A requirement read from the code is either written there (a condition, a
constant, an expression of one of its anchored symbols states the rule) or
inferred (from several functions, a name, a docstring, an absence). The first
are checked at a glance, the second are where an extraction goes wrong. A
`- Stated:` line names the symbol and copies the fragment that writes the rule:

    - Code: `src/sizing.py::cap_weights`
    - Stated: `src/sizing.py::cap_weights` · `min(w, W_MAX)`

The graph checks that the fragment is still in that symbol (spaces ignored);
when the code changes and it no longer is, the requirement reads inferred again
and the graph says so. This command has a model name the fragment for the
requirements of the existing specs with no Stated line (every one with --all);
only fragments found in an anchored symbol are written.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

MAX_BODY = 4000
MAX_FRAGMENT = 120

# shared by the extraction prompts
RULE = ('when one expression, condition or constant of an anchored symbol writes the rule, a '
        '"- Stated: `<that symbol key>` · `<the fragment, copied exactly, one line, at most %d '
        'characters>`" line; none when the rule is inferred (from several symbols, a name, a '
        'docstring, an absence)' % MAX_FRAGMENT)

SYSTEM = """You tell, for each requirement of one capability, where the code writes its rule.
For each requirement you get its rule and the source of the symbols it is anchored to.
When one expression, condition or constant of one of these symbols writes the rule (the
reader sees the rule in it), copy that fragment exactly as written, on one line, at most
%d characters, and name its symbol. When the rule is only inferred (it takes several
symbols, a name, a docstring or the absence of code), answer null. Never paraphrase code.
Answer in JSON: {"stated": {"<requirement id>": {"symbol": "<key>", "code": "<fragment>"} | null}}.""" % MAX_FRAGMENT

_SPACE = re.compile(r'\s+')
_LINES = {}


def _squash(text):
    return _SPACE.sub('', text or '')


def body(code_root, sym):
    """The source of a symbol, from its file."""
    path = os.path.join(code_root, sym.path)
    if path not in _LINES:
        try:
            with open(path, encoding='utf-8') as fh:
                _LINES[path] = fh.read().split('\n')
        except OSError:
            _LINES[path] = []
    return '\n'.join(_LINES[path][sym.start - 1:sym.end])


def holds(code_root, sym, fragment):
    """True when `fragment` is in the source of `sym`, spaces ignored."""
    frag = _squash(fragment)
    return bool(frag) and sym is not None and frag in _squash(body(code_root, sym))


def usable(fragment):
    return bool(fragment) and '`' not in fragment and '\n' not in fragment.strip() \
        and len(fragment.strip()) <= MAX_FRAGMENT


def prompt(project, cap_id, reqs, index):
    out, shown = ['# %s' % cap_id, '', '## Requirements', ''], []
    for r in reqs:
        unit = r['id'].split('.')[0]
        keys = [project.anchor_key(unit, c) for c in r['code']]
        out += ['### `%s` %s' % (r['id'], r['title']), r['statement'],
                'Anchored to: %s' % ', '.join('`%s`' % k for k in keys), '']
        shown += [k for k in keys if k not in shown and k in index]
    out += ['## Sources', '']
    for k in shown:
        out += ['### `%s`' % k, '```', body(project.code_root, index[k])[:MAX_BODY], '```', '']
    return sl.redact('\n'.join(out))


def check_answer(project, reqs, index, answer):
    """{requirement id: (symbol key, fragment)} kept from the answer: the symbol
    one of the requirement's anchors, the fragment found in it."""
    got = (answer or {}).get('stated') if isinstance(answer, dict) else None
    if not isinstance(got, dict):
        raise ValueError('no "stated" object in the answer')
    out = {}
    for r in reqs:
        item = got.get(r['id'])
        if not isinstance(item, dict):
            continue
        unit = r['id'].split('.')[0]
        keys = {project.anchor_key(unit, c): c for c in r['code']}
        key, frag = str(item.get('symbol') or '').strip('` '), str(item.get('code') or '').strip()
        if key in keys and usable(frag) and holds(project.code_root, index.get(key), frag):
            out[r['id']] = (keys[key], frag)
    return out


def write(path, kept):
    import edit

    def change(text):
        for rid, pair in kept.items():
            text = edit.set_requirement(text, rid, stated=[pair])
        return text
    return edit._rewrite(path, change)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='diloom stated', description=__doc__.split('\n')[0])
    parser.add_argument('units', nargs='*', help='the units (default: all)')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    parser.add_argument('--all', action='store_true', help='ask again for the requirements with a Stated line')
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
    index = {}
    for unit in project.all_units():
        for sym in sl.module_symbols(project.code_root, unit):
            index[sym.key] = sym
    changed, stated, inferred, failed = [], 0, 0, 0
    for path, cap_id, reqs in caps:
        todo = [r for r in reqs if r['status'] != sl.PROPOSED and r['code'] and (args.all or not r['stated'])]
        if not todo:
            continue
        try:
            kept = check_answer(project, todo, index, sl.ask_json(SYSTEM, prompt(project, cap_id, todo, index),
                                                                  label='stated %s' % cap_id))
        except (ValueError, sl.LLMUnavailable) as exc:
            print('%s: not asked: %s' % (cap_id, exc))
            failed += 1
            continue
        stated += len(kept)
        inferred += len(todo) - len(kept)
        print('%s · %d written in the code, %d inferred' % (cap_id, len(kept), len(todo) - len(kept)))
        for rid, (_key, frag) in kept.items():
            print('    %s  %s' % (rid.rsplit('.', 1)[1], frag))
        if kept and (args.dry_run or write(path, kept)):
            changed.append(path)
    if changed and args.commit and not args.dry_run:
        import gitops
        author = gitops.parse_author(args.author) if args.author else gitops.default_author(project.spec_root)
        print(gitops.commit(project.spec_root, changed, 'Where the code writes each rule: %d requirements '
                            'stated, %d inferred' % (stated, inferred), author, []))
    print('%d written in the code, %d inferred, in %d capabilities%s; %d not asked'
          % (stated, inferred, len(changed), ' (dry run: nothing written)' if args.dry_run else '', failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
