#!/usr/bin/env python3
"""diloom journeys: the user journeys of each product, and drafting new ones.

    diloom journeys list [--json]                 journeys by product, requirements no journey meets
    diloom journeys new <product> <role> "<title>"   an empty journey to fill
    diloom journeys draft <product> --run         a model drafts the missing journeys (Claude Code...)
    diloom journeys draft <product> --delegate    the same request, for the coding assistant
    diloom journeys draft <product> --collect     apply the assistant's answer

A journey (openspec/journeys/<slug>.md) is one real task of one role: a goal and
3 to 8 steps, each citing the requirements it meets. They draw the map (role ->
journey -> capabilities). A draft gives the model the product, its roles, its
requirements, the journeys it already has and what the code suggests (Odoo:
portal routes, menus and their buttons); the answer is refused as a whole when
it cites a requirement of another product or a role that does not exist, so a
model cannot invent ids: a mis-copied id is repaired when one requirement is
clearly meant, a journey citing ids of no requirement of the product is refused
on its own and the others are written. The answer of a run is kept, so a refused
journey can be fixed by hand and applied with --collect. Existing journeys are
never rewritten.
"""
import argparse
import collections
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

STEP = 'journeys'
SLUG_RE = re.compile(r'^journey\.[a-z0-9][a-z0-9-]*$')


def _yaml_str(text):
    return json.dumps(str(text), ensure_ascii=False)


# ---------------------------------------------------------------------------
# reading
# ---------------------------------------------------------------------------

def roles(project):
    path = project.openspec('roles.yml')
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as fh:
        return [r for r in (sl.load_yaml(fh.read()) or []) if isinstance(r, dict) and r.get('id')]


def journey_free_roles(project):
    """Roles no user journey performs (roles.yml `journeys: false`, e.g. role.system)."""
    return {r['id'] for r in roles(project) if r.get('journeys') is False}


def is_technical(info, free):
    """A requirement a journey-free role concerns: no journey has to meet it."""
    return bool(set(info['roles']) & free)


def requirements(project):
    """{requirement id: {title, cap, cap_title, products, product, roles, status}} of
    every spec: `products` lists every product the requirement serves (a shared
    module serves several), `product` is the first of them."""
    import composition as cp
    out = {}
    excluded = _not_applicable(project)
    for path, owner in cp.all_specs(project):
        fm = sl.read_front_matter(path)
        module = fm.get('module') or sl.spec_module(path)
        products = list(project.products_of(module))
        if not products and fm.get('product'):     # the older form, when no product lists it
            products = [fm['product']]
        with cp.using(owner):
            reqs = sl.parse_spec(path)
        for req in reqs:
            held = [p for p in products if not ({req['id'], fm.get('id')} & excluded.get(p, set()))]
            if req['id']:
                out[req['id']] = {'title': req['title'], 'cap': fm.get('id'), 'cap_title': fm.get('title'),
                                  'products': held, 'product': held[0] if held else None,
                                  'roles': req['roles'], 'status': req['status'], 'module': module}
    return out


def _not_applicable(project):
    """{product id: ids of the capabilities and requirements its composition
    declares not applicable}."""
    import composition as cp
    out = {}
    for comp in cp.load(project):
        for m in comp['modules']:
            out.setdefault(comp['product'], set()).update(
                str(n.get('id')) for n in m['not_applicable'])
    return out


def _step_lines(path):
    """Line (1-based) of each `- text:` of the front matter, in order."""
    lines = []
    with open(path, encoding='utf-8') as fh:
        for n, line in enumerate(fh, start=1):
            if n > 1 and line.startswith('---'):
                break
            if re.match(r'^\s*-\s+text\s*:', line):
                lines.append(n)
    return lines


def load(project, reqs=None):
    """Every journey, with its product (its own, else the one of the requirements it cites)."""
    reqs = requirements(project) if reqs is None else reqs
    out = []
    for path in sorted(glob.glob(project.openspec('journeys', '*.md'))):
        fm = sl.read_front_matter(path)
        if not fm.get('id'):
            continue
        steps, lines = fm.get('steps') or [], _step_lines(path)
        cited = [r for s in steps for r in (s.get('requirements') or [])]
        product = fm.get('product')
        if not product:
            votes = collections.Counter(p for r in cited if r in reqs for p in reqs[r]['products'])
            product = votes.most_common(1)[0][0] if votes else None
        out.append({'id': fm['id'], 'title': fm.get('title') or fm['id'], 'role': fm.get('role'),
                    'product': product, 'status': fm.get('status'), 'goal': fm.get('goal'),
                    'path': path, 'requirements': cited,
                    'steps': [{'text': s.get('text', ''), 'requirements': s.get('requirements') or [],
                               'line': lines[i] if i < len(lines) else 1}
                              for i, s in enumerate(steps)]})
    return out


def inventory(project):
    import products as pr
    prods, _owner, _un, _pb = pr.inventory(project)
    reqs = requirements(project)
    journeys = load(project, reqs)
    known_roles = {r['id'] for r in roles(project)}
    free = journey_free_roles(project)
    out = []
    for prod in prods:
        # met by a journey of THIS product: a shared requirement is met product by product
        met = {r for j in journeys if j['product'] == prod['id'] for r in j['requirements']}
        mine = [r for r, info in reqs.items() if prod['id'] in info['products']]
        own = [r for r in mine if not is_technical(reqs[r], free)]
        out.append({'id': prod['id'], 'title': prod['title'], 'path': prod['path'],
                    'requirements': len(own), 'met': sum(1 for r in own if r in met),
                    'technical': len(mine) - len(own),
                    'journeys': [j for j in journeys if j['product'] == prod['id']]})
    problems = []
    for j in journeys:
        rel = os.path.relpath(j['path'], project.spec_root)
        if j['role'] and j['role'] not in known_roles:
            problems.append('%s: role %s is not in roles.yml' % (rel, j['role']))
        for r in j['requirements']:
            if r not in reqs:
                problems.append('%s: %s is not a requirement' % (rel, r))
    orphans = [j for j in journeys if not any(j['product'] == p['id'] for p in prods)]
    return {'products': out, 'orphans': orphans, 'roles': roles(project), 'problems': problems}


# ---------------------------------------------------------------------------
# writing
# ---------------------------------------------------------------------------

def write_journey(project, j, product, reqs):
    cited = [r for s in j.get('steps') or [] for r in s.get('requirements') or []]
    caps = sorted({reqs[r]['cap'] for r in cited if r in reqs and reqs[r]['cap']})
    out = ['---', 'id: %s' % j['id'], 'type: journey', 'title: %s' % _yaml_str(j['title']),
           'role: %s' % j['role'], 'product: %s' % product, 'status: draft',
           'goal: %s' % _yaml_str(j.get('goal', ''))]
    out += ['capabilities:'] + ['- %s' % c for c in caps] if caps else ['capabilities: []']
    out.append('steps:')
    for s in j.get('steps') or []:
        out.append('- text: %s' % _yaml_str(s.get('text', '')))
        out.append('  requirements: [%s]' % ', '.join(s.get('requirements') or []))
    out += ['---', '# %s' % j['title'], '', j.get('goal', ''), '']
    path = project.openspec('journeys', j['id'].split('.', 1)[1] + '.md')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(out))
    return path


def new(project, product, role, title):
    import products as pr
    prods, _o, _u, _p = pr.inventory(project)
    prod = pr.find(prods, product)
    if not prod:
        raise SystemExit('no product %r: %s' % (product, ', '.join(p['id'] for p in prods)))
    known = {r['id'] for r in roles(project)}
    role = role if role.startswith('role.') else 'role.' + role
    if role not in known:
        raise SystemExit('no role %s in openspec/roles.yml: %s' % (role, ', '.join(sorted(known))))
    slug = pr.slugify(title)
    if os.path.exists(project.openspec('journeys', slug + '.md')):
        raise SystemExit('openspec/journeys/%s.md exists already' % slug)
    return write_journey(project, {'id': 'journey.' + slug, 'title': title, 'role': role,
                                   'goal': 'TODO: what the user gets at the end.',
                                   'steps': [{'text': 'TODO: first step, in the words of the user.',
                                              'requirements': []}]}, prod['id'], {})


# ---------------------------------------------------------------------------
# draft: request, validation, application
# ---------------------------------------------------------------------------

def context(project, prod):
    """Everything the model may use for one product, and nothing else."""
    reqs = requirements(project)
    free = journey_free_roles(project)
    own = {r: i for r, i in reqs.items() if prod['id'] in i['products'] and not is_technical(i, free)}
    caps = collections.OrderedDict()
    for rid, info in sorted(own.items()):
        cap = caps.setdefault(info['cap'], {'id': info['cap'], 'title': info['cap_title'],
                                            'module': info['module'], 'requirements': []})
        cap['requirements'].append({'id': rid, 'title': info['title'], 'roles': info['roles'],
                                    'status': info['status']})
    journeys = [j for j in load(project, reqs) if j['product'] == prod['id']]
    code = []
    if project.profile == 'odoo':
        import extract_specs
        for unit in prod['units']:
            if project.is_unit(unit) and unit not in project.units:
                c = extract_specs.odoo_node_candidates(project.code_root, unit)
                code.append({'module': unit, 'routes': c['routes'], 'menus': c['menus']})
    with open(prod['path'], encoding='utf-8') as fh:
        page = fh.read().split('---', 2)[-1].strip()
    return {'product': {'id': prod['id'], 'title': prod['title'], 'page': page[:4000]},
            'roles': [{k: r.get(k) for k in ('id', 'title', 'description')} for r in roles(project)
                      if r['id'] not in free],
            'capabilities': list(caps.values()),
            'existing_journeys': [{'id': j['id'], 'title': j['title'], 'role': j['role'],
                                   'steps': [s['text'] for s in j['steps']]} for j in journeys],
            'met_already': sorted({r for j in journeys for r in j['requirements'] if r in own}),
            'code': code}


def request_text(ctx):
    return '''You write the user journeys of one product of a software application.
A journey is one real task of one role, from where the user starts to the
outcome they want, in 3 to 8 steps. Use ONLY the facts below; when in doubt,
leave it out.

- Write the journeys this product is MISSING: do not repeat an existing journey
  (`existing_journeys`); aim at the requirements no journey meets yet (every
  requirement not in `met_already`), but never force a requirement into a
  journey it does not belong to.
- `role`: one of `roles` (ids). If a task clearly needs a role that is not
  there, add it under `new_roles` and use it.
- A step is a short sentence a user would say (no class, field, model or route
  names). Each step cites the ids of the requirements it meets, copied EXACTLY,
  character for character, from `capabilities[].requirements[].id` (they read
  `<module>.<capability>.<nnn>`); a step may cite none.
- `code` lists what the code offers (portal routes and their role, back-office
  menus and the buttons of their forms): use it for the order of the steps and
  where a task starts.
- Ids: `journey.<kebab-case>`, unique, not one of `existing_journeys`.
- Write in English.

Answer in YAML only:

new_roles:            # usually empty
  - id: role.<slug>
    title: <Title>
    description: <who, what for>
journeys:
  - id: journey.<slug>
    title: <Title, a task: "Review a KYC decision">
    role: role.<slug>
    goal: <one sentence: what the user gets>
    steps:
      - text: <sentence>
        requirements: [<id>, ...]

Facts (JSON):

''' + json.dumps(ctx, indent=1, ensure_ascii=False)


def near_miss(rid, allowed):
    """The requirement id a model meant when it mis-copied one (a dropped or
    swapped separator, a doubled prefix): the only allowed id with the same
    number that is clearly the closest; else None."""
    import difflib
    num = str(rid).rsplit('.', 1)[-1]
    pool = [a for a in allowed if a.rsplit('.', 1)[-1] == num]
    scored = sorted(((difflib.SequenceMatcher(None, str(rid), a).ratio(), a) for a in pool), reverse=True)
    if scored and scored[0][0] >= 0.9 and (len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.03):
        return scored[0][1]
    return None


def check(answer, ctx, existing_ids):
    """(journeys to write, notes, refused): mis-copied requirement ids are
    repaired; a journey citing an id of no requirement of the product, an
    unknown role or an existing id is refused on its own, the others are kept."""
    allowed = {r['id'] for c in ctx['capabilities'] for r in c['requirements']}
    notes, refused, keep, seen = [], [], [], set()
    new_roles = []
    for r in answer.get('new_roles') or []:
        if re.match(r'^role\.[a-z0-9][a-z0-9_-]*$', str(r.get('id'))):
            new_roles.append(r)
        else:
            refused.append('new role %r: id must be role.<slug>' % r.get('id'))
    role_ids = {r['id'] for r in ctx['roles']} | {r['id'] for r in new_roles}
    journeys = answer.get('journeys') or []
    if not journeys:
        refused.append('no journey in the answer')
    for j in journeys:
        jid, why = str(j.get('id')), []
        if jid in existing_ids:          # written by an earlier pass, or there before: kept as is
            notes.append('%s exists already, kept as is' % jid)
            continue
        if not SLUG_RE.match(jid):
            why.append('id must be journey.<kebab-case>')
        if jid in seen:
            why.append('twice in the answer')
        if not j.get('title'):
            why.append('no title')
        if j.get('role') not in role_ids:
            why.append('role %s is not in roles.yml nor in new_roles' % j.get('role'))
        steps = j.get('steps') or []
        if not steps:
            why.append('no step')
        for s in steps:
            fixed = []
            for rid in s.get('requirements') or []:
                if rid in allowed:
                    fixed.append(rid)
                    continue
                meant = near_miss(rid, allowed)
                if meant:
                    notes.append('%s: %s read as %s' % (jid, rid, meant))
                    fixed.append(meant)
                else:
                    why.append('%s is not a requirement of %s' % (rid, ctx['product']['id']))
            s['requirements'] = fixed
        if why:
            refused += ['%s: %s' % (jid, w) for w in why]
        else:
            keep.append(j)
            seen.add(jid)
    used = {j.get('role') for j in keep}
    return keep, [r for r in new_roles if r['id'] in used], notes, refused


def apply(project, answer, ctx):
    """Write the journeys that pass `check`. Returns (written, notes, refused)."""
    reqs = requirements(project)
    keep, new_roles, notes, refused = check(answer, ctx, {j['id'] for j in load(project, reqs)})
    written = []
    if new_roles:
        path = project.openspec('roles.yml')
        with open(path, 'a', encoding='utf-8') as fh:
            for r in new_roles:
                fh.write('- id: %s\n  title: %s\n  description: %s\n  odoo_groups: []\n' % (
                    r['id'], _yaml_str(r.get('title', '')), _yaml_str(r.get('description', ''))))
        written.append(path)
    for j in keep:
        written.append(write_journey(project, j, ctx['product']['id'], reqs))
    return written, notes, refused


def _parse(text):
    text = text.strip()
    fence = re.search(r'```(?:ya?ml)?\s*\n(.*?)```', text, re.S)
    return sl.load_yaml(fence.group(1) if fence else text) or {}


def draft(project, prod, mode):
    """--run calls the model; --delegate writes the request; --collect applies
    an answer. The answer of --run is kept where --collect reads it, so a
    refused journey can be fixed by hand and applied without a new call."""
    import delegate
    work = os.path.join(delegate.base(project), STEP)
    ctx_path = os.path.join(work, prod['id'] + '.context.json')
    slug = prod['id'].split('.', 1)[-1]
    step = '%s-%s' % (STEP, slug)
    if mode == 'collect':
        entry = delegate._load(project).get(step)
        if not entry or not delegate.answered(project, entry['items'][0]):
            print('diloom journeys: no answer yet for %s (see diloom next)' % prod['id'])
            return 1
        with open(ctx_path, encoding='utf-8') as fh:
            ctx = json.load(fh)
        item = entry['items'][0]
        return _finish(project, _parse(delegate.read_answer(project, item)), ctx, item,
                       lambda: delegate.clear(project, step))
    ctx = context(project, prod)
    if not ctx['capabilities']:
        print('%s has no requirement yet: extract its units first' % prod['id'])
        return 1
    os.makedirs(work, exist_ok=True)
    with open(ctx_path, 'w', encoding='utf-8') as fh:
        json.dump(ctx, fh, ensure_ascii=False)
    text = request_text(ctx)
    print('%s: %d capabilities, %d requirements (%d met already), %d journeys, request %dk chars' % (
        prod['id'], len(ctx['capabilities']), sum(len(c['requirements']) for c in ctx['capabilities']),
        len(ctx['met_already']), len(ctx['existing_journeys']), len(text) // 1000))
    item = delegate.write_request(project, step, slug, text, 'yml', 'journeys')
    delegate.register(project, step, [item], 'diloom journeys draft %s --collect' % prod['id'],
                      'journeys of %s' % prod['title'])
    if mode == 'delegate':
        print('request: %s -> answer %s, then: diloom journeys draft %s --collect' % (
            item['request'], item['answer'], prod['id']))
        return 0
    answer_text = sl.ask_text('You write user journeys for product documentation. Answer in YAML only.',
                              text, label='journeys:' + prod['id'], task='journeys')
    with open(os.path.join(project.spec_root, item['answer']), 'w', encoding='utf-8') as fh:
        fh.write(answer_text)
    return _finish(project, _parse(answer_text), ctx, item, lambda: delegate.clear(project, step))


def _finish(project, answer, ctx, item, done):
    written, notes, refused = apply(project, answer, ctx)
    for n in notes:
        print('  fixed  ' + n)
    for e in refused:
        print('  REFUSED ' + e)
    for path in written:
        print('written %s' % os.path.relpath(path, project.spec_root))
    if refused:
        print('%d journey(s) refused: fix them in %s, then: diloom journeys draft %s --collect '
              '(the journeys written are kept)' % (
                  len({e.split(':', 1)[0] for e in refused}), item['answer'], ctx['product']['id']))
    else:
        done()
    if not written:
        print('nothing written')
        return 1
    print('%d file(s) written; now: diloom graph' % len(written))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--repo', default='.', help='code root')
    common.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    sub = parser.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('list', parents=[common])
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('new', parents=[common])
    p.add_argument('product')
    p.add_argument('role')
    p.add_argument('title')
    p = sub.add_parser('draft', parents=[common])
    p.add_argument('product')
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run', action='store_true', help='call the model now (SPEC_LLM_PROVIDER, auto)')
    mode.add_argument('--delegate', action='store_true', help='write the request for the coding assistant')
    mode.add_argument('--collect', action='store_true', help="apply the assistant's answer")
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    if args.cmd == 'list':
        data = inventory(project)
        if args.json:
            print(json.dumps(data, indent=1, ensure_ascii=False))
            return 0
        for prod in data['products']:
            print('%s  %s · %d/%d requirements met%s' % (
                prod['id'], prod['title'], prod['met'], prod['requirements'],
                ' · %d technical' % prod['technical'] if prod['technical'] else ''))
            for j in prod['journeys']:
                print('    %-40s %s · %d steps' % (j['id'], j['role'], len(j['steps'])))
        for j in data['orphans']:
            print('in no product: %s' % j['id'])
        for line in data['problems']:
            print('warn  ' + line)
        return 0
    if args.cmd == 'new':
        print('written %s' % new(project, args.product, args.role, args.title))
        return 0
    import products as pr
    prods, _o, _u, _p = pr.inventory(project)
    prod = pr.find(prods, args.product)
    if not prod:
        print('no product %r: %s' % (args.product, ', '.join(p['id'] for p in prods)))
        return 1
    return draft(project, prod, 'run' if args.run else 'delegate' if args.delegate else 'collect')


if __name__ == '__main__':
    sys.exit(main())
