#!/usr/bin/env python3
"""Reverse-engineer OpenSpec specs from an Odoo module, and keep them linked.

Subcommands (all take the repository root with --repo, default '.'):

  facts MODULE     inventory of the module (models, fields, constraints,
                   views, ACL, rules, data, routes, tests, git log) written to
                   openspec/specs/MODULE/_facts.json. Deterministic.
  prompt MODULE    the extraction prompt built from the facts and the
                   sources, written to openspec/specs/MODULE/_prompt.md. It is
                   what `draft` sends to the model; a human or an agent can
                   also answer it by hand.
  draft MODULE     sends the prompt to the model (see spec_lib.ask_json) and
                   writes one <capability>/spec.md per capability, or
                   spec.draft.md where a spec exists: a reviewed spec is
                   never overwritten.
  check [MODULE]   structural checks: OpenSpec layout, unique ids, status,
                   scenarios, every anchor resolves to a symbol.
  nodes MODULE     role and journey candidates (groups, routes, menus,
                   buttons) written to _nodes_candidates.md.
  report MODULE    writes _extraction_report.md (counts, uncovered code,
                   suspects, test mapping).
  review-sheet MODULE  writes _review.csv for the human review (phase 2).
  score MODULE     reads the filled _review.csv and prints the accuracy.

Spec format: see docs/writing-requirements.md. The graph (openspec/graph.json) is
built by tools/build_graph.py.
"""
import argparse
import collections
import csv
import json
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402
import stated  # noqa: E402
import style  # noqa: E402

SPEC_ROOT = os.path.join('openspec', 'specs')  # relative to the spec root

# Symbols worth a requirement. Plain fields, views and data records are
# described through the requirements that use them, not one by one.
# More anchors than this and a requirement is broad: the report counts its
# coverage apart (cmd_report).
BROAD_ANCHORS = 10

BEHAVIOUR_KINDS = ('constraint', 'sql_constraint', 'onchange', 'compute',
                   'method', 'function', 'route', 'acl', 'rule', 'cron',
                   # Laravel profile
                   'action', 'livewire_action', 'livewire_hook', 'validation',
                   'authorization', 'middleware', 'job', 'command', 'listener',
                   'relation', 'scope', 'migration')


def spec_dir(repo, module):
    return sl.PROJECT.openspec('specs', module)


# ---------------------------------------------------------------------------
# facts
# ---------------------------------------------------------------------------

def test_candidates(symbols):
    """Map code symbol key -> tests that plausibly exercise it.

    A test is a candidate for a method when it calls the method by name, for
    a field when it reads or writes the attribute, for an ACL row or a rule
    when it names the model and switches user. Names that occur in more than
    a third of the tests carry no signal and are ignored.
    """
    tests = [s for s in symbols if s.kind == 'test']
    if not tests:
        return {}
    freq = collections.Counter()
    for test in tests:
        freq.update(set(test.info.get('calls', [])) | set(test.info.get('attrs', [])))
    noisy = {n for n, c in freq.items() if c > max(3, len(tests) / 3)}
    out = collections.defaultdict(list)
    for sym in symbols:
        if sym.kind in ('test', 'class'):
            continue
        short = sym.name.split('.')[-1]
        for test in tests:
            calls = set(test.info.get('calls', []))
            attrs = set(test.info.get('attrs', []))
            strings = set(test.info.get('strings', []))
            hit = False
            if sym.kind in ('method', 'compute', 'onchange', 'route', 'function'):
                hit = short in calls and short not in noisy
            elif sym.kind == 'constraint':
                fields_ = [a.strip("'\"") for d in sym.info.get('decorators', [])
                           for a in d['args']]
                hit = 'assertRaises' in test.info.get('attrs', []) or any(
                    f in attrs for f in fields_)
                hit = hit and any(f in attrs or f in strings for f in fields_)
            elif sym.kind == 'field':
                hit = short in attrs and short not in noisy
            elif sym.kind in ('acl', 'rule'):
                model = (sym.info.get('model_id:id') or '').replace('model_', '')
                if sym.kind == 'rule':
                    model = sym.info.get('fields', {}).get('model_id', '')
                    model = model.replace('ref(model_', '').rstrip(')')
                dotted = model.replace('_', '.')
                hit = bool(model) and (dotted in strings or model in strings) and \
                    bool({'with_user', 'with_user_rights'} & attrs)
            if hit:
                out[sym.key].append(test.key)
    return dict(out)


def git_history(repo, module, limit=120):
    raw = sl.git(sl.PROJECT.code_root, 'log', '--no-merges', '--date=short',
                 '--format=%h%x09%ad%x09%s', '-n', str(limit), '--',
                 *(sl.PROJECT.units.get(module) or [module]),
                 check=False)
    return [dict(zip(('sha', 'date', 'subject'), line.split('\t', 2)))
            for line in raw.splitlines() if line.count('\t') >= 2]


def build_facts(repo, module):
    manifest_path = os.path.join(sl.PROJECT.code_root, sl.PROJECT.module_dir(module) or module,
                                 '__manifest__.py')
    if sl.PROJECT.profile == 'odoo' and os.path.exists(manifest_path):
        with open(manifest_path, encoding='utf-8') as fh:
            manifest = sl.ast.literal_eval(fh.read())
        if module in sl.PROJECT.units:
            manifest = dict(manifest, part_of=sl.PROJECT.module_dir(module),
                            paths=sl.PROJECT.units[module])
    else:
        manifest = {'name': module, 'summary': 'unit %s of a %s application' % (
            module, sl.PROJECT.profile), 'paths': sl.PROJECT.units.get(module, [])}
    symbols = sl.module_symbols(repo, module)
    return {
        'module': module,
        'generated': date.today().isoformat(),
        'head': sl.git(repo, 'rev-parse', '--short', 'HEAD', check=False).strip(),
        'manifest': {k: manifest.get(k) for k in (
            'name', 'summary', 'paths', 'version', 'depends', 'data', 'demo',
            'post_init_hook', 'pre_init_hook', 'uninstall_hook', 'license')},
        'counts': dict(collections.Counter(s.kind for s in symbols)),
        'symbols': [s.export() for s in symbols],
        'test_candidates': test_candidates(symbols),
        'history': git_history(repo, module),
    }


def cmd_facts(args):
    facts = build_facts(args.repo, args.module)
    out = spec_dir(args.repo, args.module)
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, '_facts.json')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(sl.redact(json.dumps(facts, ensure_ascii=False, indent=1)))
    print('%s: %d symbols %s -> %s' % (args.module, len(facts['symbols']),
                                       facts['counts'], path))


# ---------------------------------------------------------------------------
# prompt / draft
# ---------------------------------------------------------------------------

SYSTEM_EXTRACT = """You reverse-engineer the functional specification of {subject}.
You describe what the code DOES, not what it should do. When a behaviour
looks like a bug, describe it as it is and flag it on a "- Suspect: ..."
line instead of correcting it in the spec. When the code, the tests and the
docs disagree, the status is `contradictory` and a "- Contradiction: ..."
line says what each of them says; it is not a Suspect line.

Split the module into capabilities (a capability = a large functional
block, one stable snake_case word). Each capability is an OpenSpec Markdown
file, in English, exactly:

---
id: cap.<module>.<capability>
type: capability
module: <module>
product: <product id, given>
title: <short title>
description: <one sentence: what the capability is for>
status: draft
scope:
  in: [<what the capability covers>]
  out: [<what it does not cover, and where that lives>]
---
# <title>

## Purpose

<description>

## Requirements

### Requirement: <the rule, in 3-8 words, as a sentence>
`<module>.<capability>.<NNN>` · **<status>** · <feature>

<one observable rule: "[When <condition>,] the system SHALL <response>." (40 words at most)>

- Code: `<path relative to the module>::<Class.symbol>`, ...
- Tests: `<path>::<Class.test_x>`, ...   (or "none")
- Stated: `<one of the Code keys>` · `<the code fragment that writes the rule, copied exactly>`   (omit when the rule is inferred)
- Roles: `role.<slug>`, ...   (among the roles given)
- Suspect: <only when the behaviour looks like a bug>
- Contradiction: <only with status contradictory: what the code, the tests and the docs each say>

#### Scenario: <name>
- **GIVEN** ...
- **WHEN** ...
- **THEN** ...

Rules:
- status = confirmed (a test or documentation backs it), assumed (inferred
  from the code alone), contradictory (code, tests and docs disagree;
  explained on a "- Contradiction:" line, never on a Suspect line);
- NNN numbered per capability;
- every "Code" and "Tests" anchor MUST be a symbol key listed in the
  inventory, without the module prefix;
- cross-cutting requirements go to the `access` (rights) and `integrity`
  (constraints) capabilities;
- at least one scenario per requirement; no requirement without a code
  anchor;
- every behaviour symbol of the inventory (method, constraint, ACL, rule,
  route, cron) is anchored by at least one requirement: on the Code line of
  the requirement whose behaviour it serves, never described in the statement;
- the Purpose says why the capability exists, in 2-4 sentences, not the
  description again.
- {stated}.

{style}
Answer in JSON: {"capabilities": [{"slug": "<capability>", "markdown": "<full file>"}]}."""


SUBJECTS = {'odoo': 'an Odoo module', 'laravel': 'one area (unit) of a Laravel application'}


def system_extract():
    return SYSTEM_EXTRACT.replace('{subject}', SUBJECTS.get(sl.PROJECT.profile, 'a code unit')) \
        .replace('{style}', style.RULES).replace('{stated}', stated.RULE)


def build_prompt(repo, module, facts, max_source=60000):
    lines = ['# Unit `%s`' % module, '',
             '## Manifest', '```json',
             json.dumps(facts['manifest'], ensure_ascii=False, indent=1), '```',
             '', '## Symbol inventory (key · kind · lines · info)', '']
    for sym in facts['symbols']:
        if sym['kind'] in ('class',):
            continue
        info = {k: v for k, v in sym['info'].items()
                if k in ('model', 'type', 'required', 'default', 'compute',
                         'related', 'store', 'groups', 'decorators', 'raises',
                         'doc', 'buttons', 'conditional_fields', 'fields',
                         'perm_read', 'perm_write', 'perm_create',
                         'perm_unlink', 'group_id:id', 'model_id:id', 'action',
                         'parent') and v}
        if sym['kind'] == 'data' and sym['info'].get('model', '').startswith(
                'credit.offer.feature'):
            info = {'model': sym['info']['model']}
        key = sym['key'].split('/', 1)[1]
        lines.append('- `%s` · %s · %d-%d · %s' % (
            key, sym['kind'], sym['start'], sym['end'],
            json.dumps(info, ensure_ascii=False)[:700]))
    lines += ['', '## Candidate tests per symbol', '```json',
              json.dumps(facts['test_candidates'], indent=0), '```', '',
              '## Git history (intent)', '']
    lines += ['- %(date)s %(subject)s' % h for h in facts['history']]
    lines += ['', '## Sources', '']
    budget = max_source
    for rel in sl.module_files(repo, module):
        if sl.PROJECT.is_test(rel) and budget < max_source / 3:
            continue
        source = sl.read_at(repo, None, rel) or ''
        if len(source) > budget:
            continue
        budget -= len(source)
        lines += ['### `%s`' % rel, '```', source, '```', '']
    return '\n'.join(lines)


def cmd_prompt(args):
    facts = build_facts(args.repo, args.module)
    text = sl.redact(system_extract() + '\n\n---\n\n' + build_prompt(
        args.repo, args.module, facts))
    path = os.path.join(spec_dir(args.repo, args.module), '_prompt.md')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)
    print('%s (%d chars)' % (path, len(text)))


def cmd_draft(args):
    facts = build_facts(args.repo, args.module)
    context = '\n'.join([
        '## Product: `%s`' % args.product,
        '## Available roles', '```yaml',
        open(sl.PROJECT.openspec('roles.yml'), encoding='utf-8').read()
        if os.path.exists(sl.PROJECT.openspec('roles.yml')) else '[]',
        '```', ''])
    answer = sl.ask_json(system_extract(), context + build_prompt(args.repo, args.module, facts),
                         label='draft:%s' % args.module, task='extract')
    for cap in answer.get('capabilities', []):
        slug = re.sub(r'[^a-z0-9_]', '_', cap['slug'].lower())
        target = os.path.join(spec_dir(args.repo, args.module), slug, 'spec.md')
        if os.path.exists(target):
            # A reviewed spec only changes through an amendment.
            target = target.replace('spec.md', 'spec.draft.md')
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, 'w', encoding='utf-8') as fh:
            fh.write(cap['markdown'].rstrip() + '\n')
        print(target)


# ---------------------------------------------------------------------------
# check
# ---------------------------------------------------------------------------

def all_symbols(repo, modules):
    index = {}
    for module in modules:
        for sym in sl.module_symbols(repo, module):
            index[sym.key] = sym
    return index


def module_specs(repo, module):
    return [p for p in sl.find_specs(repo) if sl.spec_module(p) == module]


def anchors_from_other_units(repo, module):
    """Code anchors written in the specs of every other unit: a shared service
    specified where it is used counts as covered for the unit that owns it."""
    keys = set()
    for path in sl.find_specs(repo):
        if sl.spec_module(path) == module:
            continue
        try:
            for req in sl.parse_spec(path):
                keys.update(req['code'])
        except (OSError, ValueError):
            continue
    return keys


def covered_by(key, anchors):
    """True when ``key`` is anchored, directly or by a ``Class.*`` wildcard."""
    if key in anchors:
        return True
    path, _, name = key.partition('::')
    cls = name.split('.')[0]
    return '%s::%s.*' % (path, cls) in anchors or '%s::*' % path in anchors


def anchor_index(repo, specs):
    """Symbols of every module the specs anchor into (their own module, and
    the modules whose tests they cite)."""
    modules = {sl.spec_module(p) for p in specs}
    for path in specs:
        for ref in sl.ANCHOR_RE.findall(sl.spec_text(path)):
            unit = sl.PROJECT.unit_of(sl.PROJECT.anchor_key(sl.spec_module(path), ref).split('::')[0])
            if unit:
                modules.add(unit)
    return all_symbols(repo, sorted(modules))


def check_spec(repo, spec_path, index):
    errors, warnings = [], []
    import links
    kept, text = links.entry(spec_path), sl.spec_text(spec_path)
    for heading in ('## Purpose', '## Requirements'):
        if heading not in text:
            errors.append('missing section %s' % heading)
    fm_text = sl.split_front_matter(text)[0]
    if not fm_text:
        warnings.append('%s: no front matter' % os.path.relpath(spec_path, repo))
    else:
        try:
            fm = sl.load_yaml(fm_text) or {}
            if not isinstance(fm, dict) or not fm.get('id'):
                errors.append('%s: front matter has no id' % os.path.relpath(spec_path, repo))
            scope = fm.get('scope') or {} if isinstance(fm, dict) else {}
            for side in ('in', 'out'):
                for item in (scope.get(side) or []) if isinstance(scope, dict) else []:
                    if not isinstance(item, str):
                        errors.append('%s: scope.%s item %r is not text; quote it '
                                      '(a "key: value" item is read as a mapping)' % (
                                          os.path.relpath(spec_path, repo), side, item))
        except ImportError:
            pass  # PyYAML absent: build_graph will validate
        except Exception as exc:  # yaml.YAMLError, without importing yaml here
            errors.append('%s: invalid YAML front matter (%s); quote values '
                          'that contain ": "' % (os.path.relpath(spec_path, repo),
                                                 str(exc).split('\n')[0]))
    reqs = sl.parse_spec(spec_path)
    seen = set()
    module = reqs[0]['module'] if reqs else sl.spec_module(spec_path)
    params = {}
    params_path = os.path.join(os.path.dirname(os.path.dirname(spec_path)), '_parameters.yml')
    if os.path.exists(params_path):
        try:
            with open(params_path, encoding='utf-8') as fh:
                params = {str(p['id']): p for p in (sl.load_yaml(fh.read()) or [])
                          if isinstance(p, dict) and p.get('id')}
        except Exception as exc:  # yaml.YAMLError
            errors.append('%s: invalid YAML (%s)' % (os.path.relpath(params_path, repo),
                                                     str(exc).split('\n')[0]))
    for req in reqs:
        where = '%s:%d' % (os.path.relpath(spec_path, repo), req['start'])
        if not req['id'] and (kept or not fm_text):
            warnings.append('%s "%s" is not linked to the code: diloom link' % (where, req['title']))
            continue
        if not req['id']:
            errors.append('%s no id line' % where)
            continue
        if not req['id'].startswith(module + '.'):
            errors.append('%s id %s not in module %s' % (where, req['id'], module))
        if req['id'] in seen:
            errors.append('%s duplicate id %s' % (where, req['id']))
        seen.add(req['id'])
        if req['status'] not in sl.STATUSES:
            errors.append('%s:%s %s: %s' % (os.path.relpath(spec_path, repo), req.get('id_line', req['start']),
                                             req['id'], sl.status_problem(req)))
        proposed = req['status'] == sl.PROPOSED
        if not req['scenarios']:
            (warnings if proposed else errors).append('%s %s: no scenario' % (where, req['id']))
        if 'DOIT' not in req['text'] and 'SHALL' not in req['text'] \
                and 'MUST' not in req['text']:
            warnings.append('%s %s: no normative verb' % (where, req['id']))
        for problem in style.problems(req.get('statement') or style.statement_of(req['text'])):
            warnings.append('%s %s: %s' % (where, req['id'], problem))
        if not req['code'] and not proposed:
            errors.append('%s %s: no code anchor' % (where, req['id']))
        for ref in req['code'] + req['tests']:
            if ref not in index:
                broken = sl.parse_error(index, ref)
                if broken:
                    msg = '%s does not parse (%s): its anchors cannot be checked' % (
                        ref.split('::')[0], broken)
                    if msg not in errors:
                        errors.append(msg)
                else:
                    errors.append('%s %s: unknown anchor %s' % (where, req['id'], ref))
        if req['status'] == 'contradictory' and not req['contradiction']:
            warnings.append('%s %s: contradictory without a Contradiction line saying what disagrees' % (
                where, req['id']))
        if req['contradiction'] and req['status'] != 'contradictory':
            warnings.append('%s %s: Contradiction line on a %s requirement' % (
                where, req['id'], req['status']))
        if req['status'] == 'confirmed' and not req['tests']:
            warnings.append('%s %s: confirmed without test anchor' % (
                where, req['id']))
        for pid in req['parameters']:
            if pid not in params:
                errors.append('%s %s: parameter %s is not declared in specs/%s/_parameters.yml' % (
                    where, req['id'], pid, module))
        shorts = {p.rsplit('.', 1)[-1]: p for p in params}
        for name in sl.PLACEHOLDER_RE.findall(req['statement']):
            if name in shorts and shorts[name] not in req['parameters']:
                errors.append('%s %s: {%s} quotes parameter %s: add it to the Parameters line' % (
                    where, req['id'], name, shorts[name]))
            elif name not in shorts and req['parameters']:
                errors.append('%s %s: {%s} is no parameter of the module' % (where, req['id'], name))
    return reqs, errors, warnings


def cmd_check(args):
    specs = sl.find_specs(args.repo)
    if args.module:
        specs = [s for s in specs if sl.spec_module(s) == args.module]
    index = anchor_index(args.repo, specs)
    failed = False
    for spec in specs:
        reqs, errors, warnings = check_spec(args.repo, spec, index)
        print('%s: %d requirements, %d errors, %d warnings' % (
            os.path.relpath(spec, args.repo), len(reqs), len(errors), len(warnings)))
        for msg in errors:
            print('  ERROR ' + msg)
        for msg in warnings:
            print('  warn  ' + msg)
        failed = failed or bool(errors)
    return 1 if failed else 0


# ---------------------------------------------------------------------------
# typed node candidates (roles, journeys)
# ---------------------------------------------------------------------------

def cmd_nodes_laravel(args):
    """Project-wide role and journey candidates of a Laravel code base; with
    --delegate a request to write them, with --collect the answer applied."""
    import delegate
    import nodes_laravel
    project = sl.PROJECT
    graph_path = project.openspec('graph.json')
    if not os.path.exists(graph_path):
        print('diloom nodes: build the graph first (diloom graph)')
        return 1
    with open(graph_path, encoding='utf-8') as fh:
        graph = json.load(fh)
    work = os.path.join(delegate.base(project), 'nodes')
    cand_path = os.path.join(work, 'candidates.json')
    if args.collect:
        entry = next((e for e in delegate.status(project) if e['step'] == 'nodes'), None)
        if not entry or entry['answered'] < entry['total']:
            print('diloom nodes: no answer yet (see diloom next)')
            return 1
        item = delegate._load(project)['nodes']['items'][0]
        answer = sl.load_yaml(delegate.read_answer(project, item)) or {}
        with open(cand_path, encoding='utf-8') as fh:
            candidates = json.load(fh)
        written, errors = nodes_laravel.apply(answer, candidates, graph, project.openspec(),
                                              sl.find_specs(args.repo))
        for e in errors:
            print('  ERROR ' + e)
        if errors:
            return 1
        delegate.clear(project, 'nodes')
        print('%d file(s) written; now: diloom graph' % len(written))
        return 0
    candidates = nodes_laravel.collect(args.repo, graph)
    os.makedirs(work, exist_ok=True)
    with open(cand_path, 'w', encoding='utf-8') as fh:
        json.dump(candidates, fh, indent=1, ensure_ascii=False)
    path = project.openspec('_nodes_candidates.md')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(nodes_laravel.markdown(candidates))
    print(path)
    print('%d role(s), %d menu profile(s), %d state machine(s)' % (
        len(candidates['roles']), len(candidates['menus']), len(candidates['machines'])))
    if args.delegate:
        item = delegate.write_request(project, 'nodes', 'journeys',
                                      nodes_laravel.request_text(candidates), 'yml', 'journeys')
        delegate.register(project, 'nodes', [item], 'diloom nodes --collect',
                          'roles and journeys from the code candidates')
        print('request: %s -> answer %s, then: diloom nodes --collect' % (
            item['request'], item['answer']))
    return 0


def odoo_node_candidates(repo, module):
    """Roles and journeys an Odoo addon suggests, read from its code: the
    groups its ACL, record rules, fields and buttons name; its portal routes
    (with the role their auth implies); its menus with their model and the
    object buttons of that model's forms."""
    symbols = sl.module_symbols(repo, module)
    groups = collections.Counter()
    for sym in symbols:
        if sym.kind == 'acl' and sym.info.get('group_id:id'):
            groups[sym.info['group_id:id']] += 1
        elif sym.kind == 'rule':
            groups.update(re.findall(r"ref\('([\w.]+)'\)",
                                     sym.info.get('fields', {}).get('groups', '')))
        elif sym.kind == 'field' and sym.info.get('groups'):
            groups.update(g.strip(" '\"") for g in sym.info['groups'].split(','))
        elif sym.kind == 'view':
            for item in sym.info.get('buttons', []) + sym.info.get('conditional_fields', []):
                if item.get('groups'):
                    groups.update(g.strip() for g in item['groups'].split(','))
    actions = {s.name: s for s in symbols if s.kind == 'action'}
    forms = collections.defaultdict(list)
    for sym in symbols:
        if sym.kind == 'view':
            model = sym.info.get('fields', {}).get('model', '')
            forms[model] += [b.get('name') for b in sym.info.get('buttons', [])
                             if b.get('type') == 'object']
    routes = []
    for sym in symbols:
        if sym.kind != 'route':
            continue
        deco = next((d for d in sym.info['decorators'] if 'route' in d['name']), {})
        args_ = ' '.join(deco.get('args', []))
        auth = re.search(r"auth=['\"](\w+)", args_)
        routes.append({'role': {'public': 'role.visitor', 'user': 'role.customer',
                                'none': '—'}.get(auth.group(1) if auth else 'user', '?'),
                       'urls': re.findall(r"'(/[^']*)'", args_), 'symbol': sym.key,
                       'doc': (sym.info.get('doc') or '').split('\n')[0][:100]})
    menus = []
    for sym in symbols:
        if sym.kind != 'menu' or not sym.info.get('action'):
            continue
        action = actions.get(sym.info['action'])
        model = action.info.get('fields', {}).get('res_model', '') if action else ''
        menus.append({'menu': sym.name, 'model': model or sym.info['action'],
                      'groups': sym.info.get('groups', ''),
                      'buttons': sorted({b for b in forms.get(model, []) if b})})
    return {'module': module, 'groups': groups.most_common(), 'routes': routes, 'menus': menus}


def cmd_nodes(args):
    """Roles and journeys a module suggests, for openspec/roles.yml and
    openspec/journeys/ (see odoo_node_candidates). `diloom journeys draft`
    hands the same candidates to a model, product by product."""
    if sl.PROJECT.profile != 'odoo':
        return cmd_nodes_laravel(args)
    if not args.module:
        print('diloom nodes: name the module')
        return 1
    c = odoo_node_candidates(args.repo, args.module)
    out = ['# Node candidates — `%s`' % args.module, '',
           'Suggestions to copy into `openspec/roles.yml` and '
           '`openspec/journeys/` after review. Nothing is applied.', '',
           '## Roles (Odoo groups named)', '', '```yaml']
    for group, n in c['groups']:
        slug = group.split('.')[-1].replace('group_', '').replace('_', '-')
        out += ['- id: role.%s' % slug, '  title: ', '  description: ',
                '  odoo_groups: [%s]   # named %d time(s)' % (group, n)]
    out += ['```', '', '## Web journeys (routes)', '']
    for r in c['routes']:
        out.append('- %s `%s` → %s — %s' % (r['role'], ', '.join(r['urls']) or r['symbol'],
                                            r['symbol'].split('::')[-1], r['doc']))
    out += ['', '## Back-office journeys (menus, actions, buttons)', '']
    for m in c['menus']:
        out.append('- menu `%s` → `%s`%s%s' % (
            m['menu'], m['model'],
            ' — groups %s' % m['groups'] if m['groups'] else '',
            ' — buttons: %s' % ', '.join(m['buttons']) if m['buttons'] else ''))
    path = os.path.join(spec_dir(args.repo, args.module), '_nodes_candidates.md')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(out) + '\n')
    print(path)


# ---------------------------------------------------------------------------
# report / review
# ---------------------------------------------------------------------------

def cmd_report(args):
    module = args.module
    specs = module_specs(args.repo, module)
    index = anchor_index(args.repo, specs)
    reqs, errors, warnings = [], [], []
    for spec in specs:
        r, e, w = check_spec(args.repo, spec, index)
        reqs += r
        errors += e
        warnings += w
    own = {k: s for k, s in index.items() if sl.module_of(k) == module}
    anchored = {ref for r in reqs for ref in r['code']}
    tested = {ref for r in reqs for ref in r['tests']}
    by_status = collections.Counter(r['status'] for r in reqs)
    by_cap = collections.Counter(r['id'].split('.')[1] for r in reqs if r['id'])
    behaviour = [s for s in own.values() if s.kind in BEHAVIOUR_KINDS
                 and not sl.PROJECT.is_test(s.path)]
    elsewhere = anchors_from_other_units(args.repo, module)
    uncovered = [s for s in behaviour if s.key not in anchored]
    by_others = [s for s in uncovered if covered_by(s.key, elsewhere)]
    uncovered = [s for s in uncovered if not covered_by(s.key, elsewhere)]
    # A requirement anchoring many symbols covers them in name only: the coverage
    # without those broad ones says how much code a precise requirement describes.
    broad = [r for r in reqs if len(r['code']) > BROAD_ANCHORS]
    narrow = {ref for r in reqs if len(r['code']) <= BROAD_ANCHORS for ref in r['code']}
    strict = [s for s in behaviour if s.key in narrow or covered_by(s.key, elsewhere)]
    tests = [s for s in own.values() if s.kind == 'test']
    orphan = [t for t in tests if t.key not in tested]
    # Odoo keys start with the module name; other profiles are root-relative.
    strip = len(sl.PROJECT.module_dir(module)) + 1 if sl.PROJECT.profile == 'odoo' else 0
    out = ['# Extraction report — `%s`' % module, '',
           'Generated on %s at `%s` by `tools/extract_specs.py report`.' % (
               date.today().isoformat(),
               sl.git(args.repo, 'rev-parse', '--short', 'HEAD',
                      check=False).strip()), '',
           '## Requirements', '',
           '| Status | Count |', '|---|---:|']
    for status in sl.STATUSES:
        out.append('| %s | %d |' % (status, by_status.get(status, 0)))
    out += ['| **total** | **%d** |' % len(reqs), '',
            '| Capability | Requirements |', '|---|---:|']
    out += ['| %s | %d |' % kv for kv in sorted(by_cap.items())]
    out += ['', '## Code coverage', '',
            ('%d behaviour symbols (methods, constraints, ACLs, rules...), '
             '%d anchored by a requirement (%.0f %%), %d of them by another unit\'s spec.' % (
                 len(behaviour), len(behaviour) - len(uncovered),
                 100.0 * (len(behaviour) - len(uncovered)) / len(behaviour), len(by_others)))
            if behaviour else 'No behaviour symbol found in the unit: coverage not measured.']
    if behaviour and broad:
        out += ['', '%d requirement(s) anchor more than %d symbols each (broad: they cover code in name '
                'only); without them, %d symbols anchored (%.0f %%). Split them:' % (
                    len(broad), BROAD_ANCHORS, len(strict), 100.0 * len(strict) / len(behaviour))]
        out += ['- `%s` %s: %d symbols' % (r['id'], r['title'], len(r['code']))
                for r in sorted(broad, key=lambda r: -len(r['code']))]
    out += ['', '### Uncovered code', '']
    by_file = collections.defaultdict(list)
    for sym in sorted(uncovered, key=lambda s: (s.path, s.start)):
        by_file[sym.path[strip:]].append('`%s` (%s)' % (sym.name, sym.kind))
    for path, names in by_file.items():
        out.append('- `%s` : %s' % (path, ', '.join(names)))
    out += ['', '## Tests', '',
            '%d tests in the module, %d linked to at least one requirement.' % (
                len(tests), len(tests) - len(orphan)), '']
    if orphan:
        out.append('Orphan tests:')
        out += ['- `%s`' % t.key[strip:] for t in orphan]
    suspects = [r for r in reqs if r['suspect']]
    out += ['', '## Suspect behaviour (%d)' % len(suspects), '']
    for req in suspects:
        for note in req['suspect']:
            out.append('- `%s` %s — %s' % (req['id'], req['title'], note))
    out += ['', '## Structure check', '',
            '%d error(s), %d warning(s).' % (len(errors), len(warnings))]
    out += ['- ' + m for m in errors + warnings]
    path = os.path.join(spec_dir(args.repo, module), '_extraction_report.md')
    notes = ''
    if args.notes and os.path.exists(args.notes):
        with open(args.notes, encoding='utf-8') as fh:
            notes = fh.read()
    elif os.path.exists(path):
        # Hand-written method notes survive a regeneration.
        with open(path, encoding='utf-8') as fh:
            previous = fh.read()
        for marker in ('\n## Method', '\n## Méthode'):
            if marker in previous:
                notes = previous[previous.index(marker):]
                break
    if notes:
        out += ['', notes.strip()]
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(out) + '\n')
    print(path)


REVIEW_FIELDS = ['id', 'status', 'title', 'verdict', 'error_category',
                 'comment']
VERDICTS = {'correct': 'correct', 'partial': 'partial', 'wrong': 'wrong',
            'juste': 'correct', 'partielle': 'partial', 'fausse': 'wrong'}


def cmd_review_sheet(args):
    specs = module_specs(args.repo, args.module)
    path = os.path.join(spec_dir(args.repo, args.module), '_review.csv')
    existing = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            existing = {row['id']: row for row in csv.DictReader(fh)}

    def kept(row, field, old):
        return row.get(field) or row.get(old, '')

    with open(path, 'w', encoding='utf-8', newline='') as fh:
        writer = csv.DictWriter(fh, REVIEW_FIELDS, lineterminator='\n')
        writer.writeheader()
        for req in (r for spec in specs for r in sl.parse_spec(spec)):
            row = existing.get(req['id'], {})
            writer.writerow({
                'id': req['id'], 'status': req['status'], 'title': req['title'],
                'verdict': row.get('verdict', ''),
                'error_category': kept(row, 'error_category', 'categorie_erreur'),
                'comment': kept(row, 'comment', 'commentaire'),
            })
        for rid, row in existing.items():
            if rid.startswith(('missing', 'manquante')):
                writer.writerow({f: row.get(f, '') for f in REVIEW_FIELDS})
    print(path + ' — verdict: correct | partial | wrong; '
          'add one row id=missing-N per missing requirement')


def cmd_score(args):
    path = os.path.join(spec_dir(args.repo, args.module), '_review.csv')
    with open(path, encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh))
    is_missing = lambda r: r['id'].startswith(('missing', 'manquante'))  # noqa: E731
    verdicts = collections.Counter(
        VERDICTS.get((r['verdict'] or '').strip().lower(), '')
        for r in rows if not is_missing(r))
    missing = sum(1 for r in rows if is_missing(r))
    judged = sum(v for k, v in verdicts.items() if k)
    good = verdicts.get('correct', 0) + 0.5 * verdicts.get('partial', 0)
    cats = collections.Counter(r.get('error_category') for r in rows
                               if r.get('error_category'))
    print('reviewed: %d/%d  correct: %d  partial: %d  wrong: %d  missing: %d'
          % (judged, len(rows) - missing, verdicts.get('correct', 0),
             verdicts.get('partial', 0), verdicts.get('wrong', 0), missing))
    if judged:
        print('accuracy (correct + half partial) / reviewed: %.0f %%' % (
            100.0 * good / judged))
        print('recall (correct / (reviewed + missing)): %.0f %%' % (
            100.0 * good / (judged + missing)))
    for cat, n in cats.most_common():
        print('  %-30s %d' % (cat, n))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    sub = parser.add_subparsers(dest='cmd', required=True)
    for name in ('facts', 'prompt', 'draft', 'report', 'review-sheet', 'score',
                 'nodes'):
        p = sub.add_parser(name)
        p.add_argument('module', nargs='?' if name == 'nodes' else None)
        if name == 'nodes':
            p.add_argument('--delegate', action='store_true',
                           help='Laravel: write the request to draft roles and journeys')
            p.add_argument('--collect', action='store_true',
                           help='Laravel: apply the answer (roles.yml, journeys/, Roles lines)')
        if name == 'report':
            p.add_argument('--notes', help='Markdown appended to the report')
        if name == 'draft':
            p.add_argument('--product', default='product.credits')
    p = sub.add_parser('check')
    p.add_argument('module', nargs='?')
    args = parser.parse_args(argv)
    args.repo = os.path.abspath(args.repo)
    args.repo = sl.configure(args.repo, args.spec_root).code_root
    handler = {'facts': cmd_facts, 'prompt': cmd_prompt, 'draft': cmd_draft,
               'check': cmd_check, 'report': cmd_report, 'nodes': cmd_nodes,
               'review-sheet': cmd_review_sheet, 'score': cmd_score}[args.cmd]
    return handler(args) or 0


if __name__ == '__main__':
    sys.exit(main())
