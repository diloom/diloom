#!/usr/bin/env python3
"""diloom roles: the roles of openspec/roles.yml, and a model to describe them.

    diloom roles list [--json]              roles, and those still marked TODO
    diloom roles describe --run [--all]     a model writes the title and description
                                            of the roles marked TODO (Claude Code...)
    diloom roles describe --delegate        the same request, for the coding assistant
    diloom roles describe --collect         apply the assistant's answer

`diloom init` finds the roles the code asks for (groups, `require("admin")`,
spatie roles...) but not what they mean: it leaves a TODO title and
description. `describe` gives the model, for each such role, the lines of code
that name it (access checks, labels shown to users, group definitions, the
routes it guards), the product vision and the other roles; the model answers a
title (the label users see when the code has one) and a description (who holds
it, what it allows beyond the others). Only the `title:` and `description:`
lines of the roles asked for are rewritten; ids, access and grants are kept.
The answer is refused for a role the request did not ask for, and kept where
--collect reads it, so a refused answer can be fixed by hand.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

STEP = 'roles'
SKIP_DIRS = {'node_modules', '.venv', 'venv', 'build', 'dist', '.git', '__pycache__',
             'site-packages', 'vendor', 'storage', 'coverage', '.next', 'out', 'tests', 'test'}
CODE_EXT = ('.py', '.php', '.ts', '.tsx', '.js', '.jsx', '.vue', '.xml', '.csv',
            '.yml', '.yaml', '.toml', '.blade.php', '.html')
MAX_SNIPPETS = 30       # per role
MAX_CHARS = 9000        # per role
AROUND = 2              # lines of context above and below a hit


def _yaml_str(text):
    return json.dumps(str(text), ensure_ascii=False)


def load(project):
    path = project.openspec('roles.yml')
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as fh:
        return [r for r in (sl.load_yaml(fh.read()) or []) if isinstance(r, dict) and r.get('id')]


def is_todo(role):
    return any('TODO' in str(role.get(k) or 'TODO') for k in ('title', 'description'))


def names(role):
    """What the code calls a role: its grants, groups, spatie roles and its id."""
    out = []
    for key in ('grants', 'odoo_groups', 'groups', 'permissions'):
        for g in role.get(key) or []:
            g = str(g)
            out.append(g)
            tail = g.split('.')[-1]
            if tail != g:
                out.append(tail)
    m = re.match(r'role\s+(\S+)|group\s+(\S+)', str(role.get('access') or ''))
    if m:
        out.append(m.group(1) or m.group(2))
    out.append(role['id'].split('.', 1)[1])
    seen, keep = set(), []
    for n in out:
        n = n.strip('"\'')
        if len(n) >= 3 and n not in seen:
            seen.add(n)
            keep.append(n)
    return keep


def _code_files(code_root):
    for dirpath, dirs, files in os.walk(code_root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith('.'))
        for f in sorted(files):
            if f.endswith(CODE_EXT) and not f.endswith(('.min.js', '.lock')):
                path = os.path.join(dirpath, f)
                try:
                    if os.path.getsize(path) < 400_000:
                        yield path
                except OSError:
                    pass


def evidence(code_root, todo_roles):
    """{role id: [ {file, line, text} ]}: the lines of code naming each role,
    quoted names first (a check or a label), then bare words."""
    patterns = {r['id']: re.compile(r'(?<![\w/-])(%s)(?![\w-])' % '|'.join(map(re.escape, names(r))))
                for r in todo_roles}
    quoted = {r['id']: re.compile(r'["\'](%s)["\']' % '|'.join(map(re.escape, names(r))))
              for r in todo_roles}
    hits = {rid: ([], []) for rid in patterns}
    for path in _code_files(code_root):
        try:
            with open(path, encoding='utf-8', errors='replace') as fh:
                lines = fh.read().splitlines()
        except OSError:
            continue
        rel = os.path.relpath(path, code_root)
        for rid, pat in patterns.items():
            for i, line in enumerate(lines):
                if len(line) > 400 or not pat.search(line):
                    continue
                strong = bool(quoted[rid].search(line))
                hits[rid][0 if strong else 1].append((rel, i, lines))
    out = {}
    for rid, (strong, weak) in hits.items():
        snippets, size, taken = [], 0, set()
        for rel, i, lines in strong + weak:
            if len(snippets) >= MAX_SNIPPETS or size >= MAX_CHARS:
                break
            if any(f == rel and abs(j - i) <= AROUND for f, j in taken):
                continue
            taken.add((rel, i))
            lo, hi = max(0, i - AROUND), min(len(lines), i + AROUND + 1)
            text = '\n'.join(lines[lo:hi])
            snippets.append({'file': rel, 'line': i + 1, 'code': text})
            size += len(text)
        out[rid] = snippets
    return out


def context(project, todo_roles):
    import products as pr
    prods, _o, _u, _p = pr.inventory(project)
    visions = []
    for p in prods:
        path = project.openspec('products', p['id'].split('.', 1)[1] + '.md')
        text = ''
        if os.path.exists(path):
            with open(path, encoding='utf-8') as fh:
                body = fh.read().split('---', 2)[-1]
            m = re.search(r'## Vision\s*(.*?)(?:\n## |\Z)', body, re.S)
            text = '\n'.join(line for line in (m.group(1) if m else '').strip().splitlines()
                             if 'TODO' not in line).strip()
        visions.append({'id': p['id'], 'title': p.get('title', ''), 'vision': text})
    ev = evidence(project.code_root, todo_roles)
    every = load(project)
    return {
        'language': getattr(project, 'language', 'English'),
        'products': visions,
        'other_roles': [{k: r.get(k) for k in ('id', 'title', 'description', 'access')}
                        for r in every if r['id'] not in {t['id'] for t in todo_roles}],
        'roles': [{'id': r['id'], 'access': r.get('access'), 'names_in_code': names(r),
                   'code': ev.get(r['id'], [])} for r in todo_roles],
    }


def request_text(ctx):
    return '''You describe the user roles of a software application, for its product
documentation. For each role of `roles`, the code that names it is quoted
(access checks, labels, group or permission definitions, routes it guards).
Use ONLY these facts; when the code does not say, keep it short rather than guess.

- `title`: the label the application shows its users for this role when the
  code has one (a labels table, a group name, a translation), copied as it is,
  in its own language; else a short title in %(language)s.
- `description`: one or two sentences in %(language)s: who holds the role and
  what it allows, in the words of a user (no class, route or field names). When
  roles are ranked or include one another, say what this one adds to the role
  below it. You may name the group or permission that grants it.
- Answer for every role of `roles`, and only for them, with the ids unchanged.

Answer in YAML only:

roles:
  - id: role.<slug>
    title: <title>
    description: <description>

Facts (JSON):

''' % {'language': ctx['language']} + json.dumps(ctx, indent=1, ensure_ascii=False)


def check(answer, ctx):
    """(roles to write, refused)."""
    asked = {r['id'] for r in ctx['roles']}
    keep, refused, seen = [], [], set()
    items = answer.get('roles') if isinstance(answer, dict) else None
    if not items:
        return [], ['no role in the answer']
    for r in items:
        rid, why = str(r.get('id')), []
        if rid not in asked:
            why.append('not a role of the request')
        if rid in seen:
            why.append('twice in the answer')
        for k in ('title', 'description'):
            v = str(r.get(k) or '').strip()
            if not v or 'TODO' in v:
                why.append('no %s' % k)
            elif '\n' in v:
                r[k] = ' '.join(v.split())
        if why:
            refused += ['%s: %s' % (rid, w) for w in why]
        else:
            keep.append(r)
            seen.add(rid)
    return keep, refused


def rewrite(text, described):
    """roles.yml with the title and description lines of the described roles
    replaced; every other line (comments, access, grants) kept as it is."""
    lines = text.split('\n')
    by_id = {r['id']: r for r in described}
    out, current, done = [], None, set()

    def flush():
        if current and current in by_id:
            for k in ('description', 'title'):     # each inserted right under the id
                if (current, k) not in done:
                    out.insert(start + 1, '  %s: %s' % (k, _yaml_str(by_id[current][k])))

    start = 0
    for line in lines:
        m = re.match(r'^-\s+id:\s*(\S+)', line)
        if m or (line and not line.startswith((' ', '-'))):
            flush()
            current = m.group(1).strip('"\'') if m else None
            start = len(out)
            out.append(line)
            continue
        k = re.match(r'^\s+(title|description):', line)
        if current in by_id and k:
            out.append('  %s: %s' % (k.group(1), _yaml_str(by_id[current][k.group(1)])))
            done.add((current, k.group(1)))
            continue
        out.append(line)
    flush()
    return '\n'.join(out)


def apply(project, answer, ctx):
    keep, refused = check(answer, ctx)
    if not keep:
        return [], refused
    path = project.openspec('roles.yml')
    with open(path, encoding='utf-8') as fh:
        text = rewrite(fh.read(), keep)
    if not any(is_todo(r) for r in (sl.load_yaml(text) or []) if isinstance(r, dict)):
        text = re.sub(r'(?m)^# TODO: keep the real ones.*\n', '', text)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)
    return keep, refused


def _parse(text):
    text = text.strip()
    fence = re.search(r'```(?:ya?ml)?\s*\n(.*?)```', text, re.S)
    return sl.load_yaml(fence.group(1) if fence else text) or {}


def _finish(project, answer, ctx, item, done):
    written, refused = apply(project, answer, ctx)
    for e in refused:
        print('  REFUSED ' + e)
    for r in written:
        print('  %-28s %s' % (r['id'], r['title']))
    if refused:
        print('%d role(s) refused: fix them in %s, then: diloom roles describe --collect' % (
            len({e.split(':', 1)[0] for e in refused}), item['answer']))
    else:
        done()
    if not written:
        print('nothing written')
        return 1
    print('%d role(s) described in openspec/roles.yml; now: diloom graph' % len(written))
    return 0


def describe(project, mode, every=False):
    import delegate
    work = os.path.join(delegate.base(project), STEP)
    ctx_path = os.path.join(work, 'context.json')
    if mode == 'collect':
        entry = delegate._load(project).get(STEP)
        if not entry or not delegate.answered(project, entry['items'][0]):
            print('diloom roles: no answer yet (see diloom next)')
            return 1
        with open(ctx_path, encoding='utf-8') as fh:
            ctx = json.load(fh)
        item = entry['items'][0]
        return _finish(project, _parse(delegate.read_answer(project, item)), ctx, item,
                       lambda: delegate.clear(project, STEP))
    todo = [r for r in load(project) if (every or is_todo(r)) and r.get('journeys') is not False]
    if not todo:
        print('no role marked TODO in openspec/roles.yml (--all to describe them all again)')
        return 0
    ctx = context(project, todo)
    os.makedirs(work, exist_ok=True)
    with open(ctx_path, 'w', encoding='utf-8') as fh:
        json.dump(ctx, fh, ensure_ascii=False)
    text = request_text(ctx)
    print('%d role(s) to describe (%s), %d lines of code quoted, request %dk chars' % (
        len(todo), ', '.join(r['id'] for r in todo), sum(len(r['code']) for r in ctx['roles']),
        len(text) // 1000))
    item = delegate.write_request(project, STEP, 'roles', text, 'yml', 'roles')
    delegate.register(project, STEP, [item], 'diloom roles describe --collect', 'roles to describe')
    if mode == 'delegate':
        print('request: %s -> answer %s, then: diloom roles describe --collect' % (
            item['request'], item['answer']))
        return 0
    print('calling the model...', flush=True)
    answer_text = sl.ask_text('You describe user roles for product documentation. Answer in YAML only.',
                              text, label='roles', task='roles')
    with open(os.path.join(project.spec_root, item['answer']), 'w', encoding='utf-8') as fh:
        fh.write(answer_text)
    return _finish(project, _parse(answer_text), ctx, item, lambda: delegate.clear(project, STEP))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--repo', default='.', help='code root')
    common.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    sub = parser.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('list', parents=[common])
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('describe', parents=[common])
    p.add_argument('--all', action='store_true', help='describe every role again, not only the TODO ones')
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run', action='store_true', help='call the model now (SPEC_LLM_PROVIDER, auto)')
    mode.add_argument('--delegate', action='store_true', help='write the request for the coding assistant')
    mode.add_argument('--collect', action='store_true', help="apply the assistant's answer")
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    if args.cmd == 'list':
        data = [dict(r, todo=is_todo(r)) for r in load(project)]
        if args.json:
            print(json.dumps(data, indent=1, ensure_ascii=False))
            return 0
        for r in data:
            print('%-28s %-30s%s' % (r['id'], r.get('title', ''), '  TODO' if r['todo'] else ''))
        return 0
    return describe(project, 'run' if args.run else 'delegate' if args.delegate else 'collect',
                    every=args.all)


if __name__ == '__main__':
    sys.exit(main())
