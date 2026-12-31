#!/usr/bin/env python3
"""Build openspec/graph.json from the authored spec files, and validate it.

Authored (by hand, versioned):
  openspec/product.md                       Product (front matter + vision)
  openspec/roles.yml                        Roles, mapped to Odoo groups
  openspec/journeys/<slug>.md               Journeys (front matter: role, steps)
  openspec/validations/<product>.yml        Business validation of requirements,
                                            per product
  openspec/suspects.yml                     Triage of the suspects (a false
                                            one is counted nowhere)
  openspec/composition.yml, compositions/   Products made of modules of other
                                            repositories (submodules), variants
  openspec/specs/<module>/_parameters.yml   Parameters a module reads
  openspec/specs/<module>/<capability>/spec.md
                                            Capability (front matter) and its
                                            requirements and scenarios
  openspec/changes/<id>/                    Amendments (OpenSpec deltas)

Derived (never edited by hand):
  openspec/graph.json                       typed nodes + typed edges + the
                                            code/test index the drift check
                                            reads. Contract: graph.schema.json

Exit code 1 when the graph is invalid: unknown link target, duplicate id,
requirement outside its capability, empty capability, requirement without
scenario or code anchor, anchor that no longer resolves (unless
--allow-obsolete, which records the requirement as `obsolete` instead).

Usage: tools/build_graph.py [--repo .] [--check] [--allow-obsolete]
  --check   do not write; fail if graph.json is not what the sources give
"""
import argparse
import collections
import glob
import hashlib
import json
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402
import stated as stated_lib  # noqa: E402
import style  # noqa: E402

SCHEMA_VERSION = 1
CHANGE_ID_RE = re.compile(r'`?([a-z0-9_]+\.[a-z0-9_]+\.\d{3})`?')


class Graph:
    def __init__(self):
        self.nodes = collections.OrderedDict()
        self.edges = []
        self.errors = []
        self.warnings = []
        # current fingerprints of each requirement's code and wording (cap.review.proofs)
        self.prints = {}
        self.wordings = {}

    def node(self, node_id, node_type, title, source, **attrs):
        if node_id in self.nodes:
            self.errors.append('%s: duplicate id %s (first in %s)' % (
                source, node_id, self.nodes[node_id]['source']))
            return
        data = {'id': node_id, 'type': node_type, 'title': title,
                'source': source}
        data.update({k: v for k, v in attrs.items() if v not in (None, '', [])})
        self.nodes[node_id] = data

    def edge(self, src, dst, edge_type, **attrs):
        data = {'from': src, 'to': dst, 'type': edge_type}
        data.update(attrs)
        self.edges.append(data)


def rel(repo, path):
    return os.path.relpath(path, repo)


def load_products(repo, g):
    """openspec/products/<slug>.md, one product each (and the older
    single openspec/product.md)."""
    paths = sorted(glob.glob(sl.PROJECT.openspec('products', '*.md')))
    legacy = sl.PROJECT.openspec('product.md')
    if os.path.exists(legacy):
        paths.append(legacy)
    if not paths:
        g.errors.append('openspec/products/: no product')
    ids = []
    for path in paths:
        fm = sl.read_front_matter(path)
        with open(path, encoding='utf-8') as fh:
            body = sl.split_front_matter(fh.read())[1]
        sections = {}
        current = None
        for line in body.splitlines():
            if line.startswith('## '):
                current = line[3:].strip()
                sections[current] = []
            elif current:
                sections[current].append(line)
        objectives = sections.get('Objectives') or sections.get('Objectifs') or []
        g.node(fm.get('id'), 'product', fm.get('title'), rel(repo, path),
               status=fm.get('status'), modules=fm.get('modules', []),
               indicators=fm.get('indicators', []), domains=fm.get('domains', []),
               vision='\n'.join(sections.get('Vision', [])).strip(),
               objectives=[line[2:].strip() for line in objectives
                           if line.startswith('- ')])
        ids.append(fm.get('id'))
    return ids


def load_roles(repo, g):
    path = sl.PROJECT.openspec('roles.yml')
    if not os.path.exists(path):
        g.errors.append('openspec/roles.yml: missing')
        return
    with open(path, encoding='utf-8') as fh:
        roles = sl.load_yaml(fh.read()) or []
    for role in roles:
        g.node(role['id'], 'role', role.get('title'), rel(repo, path),
               description=role.get('description'), access=role.get('access'),
               odoo_groups=role.get('odoo_groups', []),
               journeys=role.get('journeys', True) is not False)


def load_capabilities(repo, g, index, allow_obsolete, pending, specs, src, products_of):
    """Capabilities and requirements of the specs of one source (this spec
    root, or a module repository of the product); their anchors are keyed
    with the source's prefix."""
    import links
    import proofs
    import review
    import validations as vl
    pre = src.prefix
    triaged = review.by_key(review.read(sl.PROJECT))
    sources = {}
    for path in specs:
        src_path = rel(repo, path)
        fm = sl.read_front_matter(path)
        kept = links.entry(path)
        if not fm.get('id'):
            if links.where(path)[0] and any(r['title'] for r in sl.parse_spec(path)):
                g.warnings.append('%s: a spec of OpenSpec not linked to the code: diloom link' % src_path)
            else:
                g.errors.append('%s: no front matter id (one spec per capability)' % src_path)
            continue
        cap_id = fm['id']
        module = fm.get('module') or sl.spec_module(path)
        cap_slug = cap_id.split('.')[-1]
        g.node(cap_id, 'capability', fm.get('title'), src_path, module=module,
               description=fm.get('description'), status=fm.get('status'),
               scope=fm.get('scope'), origin=src.rel or None, domain=fm.get('domain'),
               technical=fm.get('technical') is True or None)
        # A capability serves every product listing its module (a shared module
        # serves several). `product:` in its front matter is the older form: read
        # only when no product lists the module, so moving a unit moves it.
        products = list(products_of(module))
        if not products and fm.get('product'):
            products = [fm['product']]
        for product in products:
            g.edge(product, cap_id, 'has_capability')
        if not products:
            g.warnings.append('%s: %s belongs to no product: add %s to `modules:` of a product '
                              'in openspec/products/' % (src_path, cap_id, module))
        reqs = sl.parse_spec(path)
        if not reqs:
            g.errors.append('%s: capability %s has no requirement' % (src_path, cap_id))
        grouping = style.feature_problem([r['feature'] for r in reqs if r['id']])
        if grouping:
            g.warnings.append('%s: %s has %s' % (src_path, cap_id, grouping))
        for req in reqs:
            where = '%s:%d' % (src_path, req['start'])
            rid = req['id']
            if not rid and kept:
                g.warnings.append('%s: "%s" is not linked to the code: diloom link' % (where, req['title']))
                continue
            if not rid:
                g.errors.append('%s: requirement without id line' % where)
                continue
            if not rid.startswith('%s.%s.' % (module, cap_slug)):
                g.errors.append('%s: %s outside its capability %s' % (
                    where, rid, cap_id))
            if req['status'] not in sl.STATUSES:
                g.errors.append('%s:%d: %s %s' % (src_path, req.get('id_line', req['start']), rid,
                                                  sl.status_problem(req)))
            proposed = req['status'] == sl.PROPOSED
            if not req['scenarios']:
                (g.warnings if proposed else g.errors).append('%s: %s has no scenario' % (where, rid))
            if not req['code'] and not proposed:
                g.errors.append('%s: %s has no code anchor' % (where, rid))
            if req['code'] and proposed:
                g.warnings.append('%s: %s is proposed but has code: make it assumed, or confirmed '
                                  'when a test verifies it' % (where, rid))
            code = [pre + a for a in req['code']]
            tests = [pre + a for a in req['tests']]
            missing = [a for a in code + tests if a not in index]
            # a file that does not parse: one error for it, not one per anchor
            unreadable = [a for a in missing if sl.parse_error(index, a)]
            for a in unreadable:
                msg = '%s does not parse (%s): its anchors cannot be checked' % (
                    a.split('::')[0], sl.parse_error(index, a))
                if msg not in g.errors:
                    g.errors.append(msg)
            missing = [a for a in missing if a not in unreadable]
            conformance = 'up to date'
            if missing:
                conformance = 'obsolete'
                (g.warnings if allow_obsolete else g.errors).append(
                    '%s: %s anchors no longer resolve: %s' % (
                        where, rid, ', '.join(missing)))
            if rid in pending:
                conformance = 'amendment pending'
            # what a proof of it checked: its code and its wording (review.proofs.001)
            g.prints[rid] = proofs.code_print(src.project.code_root, [(a, index.get(a)) for a in code], sources)
            g.wordings[rid] = vl.wording(req)
            waits = links.to_link(kept['requirements'][rid], g.wordings[rid]) if kept else ''
            if waits in ('reworded', 'proposed'):
                g.warnings.append('%s: %s %s (diloom link)' % (where, rid, links.WHY[waits]))
            if req['status'] == 'confirmed' and not req['tests']:
                g.warnings.append('%s: %s confirmed without test' % (where, rid))
            # stated: where the code writes the rule; inferred otherwise (stated.py)
            stated, basis = [], None
            for key, frag in req['stated']:
                if key not in req['code']:
                    g.warnings.append('%s: %s Stated names %s, not one of its Code anchors' % (where, rid, key))
                elif stated_lib.holds(src.project.code_root, index.get(pre + key), frag):
                    stated.append({'anchor': pre + key, 'code': frag})
                else:
                    g.warnings.append('%s: %s no longer written as stated (`%s` not in %s): check the rule'
                                      % (where, rid, frag, key))
            if not proposed and req['code']:
                basis = 'stated' if stated else 'inferred'
            # a suspect triaged as false is kept, and counted nowhere (review.suspects.004)
            suspect, suspect_triage, dismissed = review.split(rid, req['suspect'], triaged)
            g.node(rid, 'requirement', req['title'], where,
                   capability=cap_id, module=module, status=req['status'],
                   conformance=conformance, feature=req['feature'],
                   statement=req['statement'], suspect=suspect,
                   suspect_triage=suspect_triage if any(suspect_triage) else None,
                   suspect_dismissed=dismissed,
                   contradiction=req['contradiction'], text=req['text'],
                   parameters=req['parameters'], replaces=req['replaces'],
                   basis=basis, stated=stated or None, links=waits or None)
            g.edge(cap_id, rid, 'contains')
            for role in req['roles']:
                g.edge(rid, role, 'concerns')
            for param in req['parameters']:
                g.edge(rid, param, 'uses_parameter')
            for text in req.get('roles_unread', []):
                g.warnings.append('%s: %s Roles line names no role id (role.<slug>): %s'
                                  % (where, rid, text))
            for n, sc in enumerate(req['scenario_details'], start=1):
                sid = '%s#%d' % (rid, n)
                g.node(sid, 'scenario', sc['title'], '%s:%d' % (src_path, sc['line']),
                       requirement=rid,
                       steps=[{'keyword': k, 'text': t} for k, t in sc['steps']])
                g.edge(rid, sid, 'has_scenario')
                for test in sc['tests']:
                    g.edge(artifact_id(pre + test), sid, 'verifies')
            for anchor in code:
                g.edge(artifact_id(anchor), rid, 'implements')
            scenario_tests = {pre + t for sc in req['scenario_details'] for t in sc['tests']}
            for anchor in tests:
                if anchor not in scenario_tests:
                    g.edge(artifact_id(anchor), rid, 'verifies')


def load_parameters(repo, g, index, src, allow_obsolete):
    """openspec/specs/<module>/_parameters.yml of one source: parameter nodes,
    and their anchor (edge artifact -declares-> parameter)."""
    import composition as cp
    for pid, d in sorted(cp.parameters(src.project).items()):
        where = rel(repo, d['path'])
        module = d['module']
        if not pid.startswith(module + '.'):
            g.errors.append('%s: parameter %s not in module %s' % (where, pid, module))
        kind = d.get('type', 'text')
        if kind not in cp.PARAM_TYPES:
            g.errors.append('%s: %s: type %r is not one of %s' % (
                where, pid, kind, ', '.join(cp.PARAM_TYPES)))
        elif d.get('default') is not None and cp.check_value(d, d['default']):
            g.errors.append('%s: %s: default %r: %s' % (
                where, pid, d['default'], cp.check_value(d, d['default'])))
        g.node(pid, 'parameter', d.get('title') or pid, where, module=module, kind=kind,
               default=d.get('default'), choices=d.get('choices'), setting=d.get('setting'),
               origin=src.rel or None)
        if d.get('code'):
            key = src.prefix + sl.PROJECT.anchor_key(module, str(d['code']))
            if key not in index:
                (g.warnings if allow_obsolete else g.errors).append(
                    '%s: %s anchor no longer resolves: %s' % (where, pid, key))
            g.edge(artifact_id(key), pid, 'declares')
        else:
            g.warnings.append('%s: %s has no code anchor: where does the code read it?' % (where, pid))


def load_variants(repo, g):
    """The compositions of the products: what does not apply (edges product
    -excludes-> capability / requirement; an excluded capability leaves the
    product), the parameter values (product -sets-> parameter), and the
    statements with the values filled in."""
    import composition as cp
    params = {nid: n for nid, n in g.nodes.items() if n['type'] == 'parameter'}
    excluded_caps = set()
    for comp in cp.load(sl.PROJECT):
        where = rel(repo, comp['path'])
        pid = comp['product']
        if not pid or pid not in g.nodes or g.nodes[pid]['type'] != 'product':
            g.errors.append('%s: product %s unknown (name it with `product:`)' % (where, pid))
            continue
        held = {e['to'] for e in g.edges if e['type'] == 'has_capability' and e['from'] == pid}
        modules = {g.nodes[c]['module'] for c in held if c in g.nodes}
        for m in comp['modules']:
            if not m['module']:
                g.errors.append('%s: a module without `module:`' % where)
                continue
            if not m['external'] and m['module'] not in modules:
                g.warnings.append('%s: module %s has no spec%s' % (
                    where, m['module'], ' in ' + m['from'] if m['from'] else ''))
            for na in m['not_applicable']:
                tid, reason = str(na.get('id') or ''), str(na.get('reason') or '').strip()
                target = g.nodes.get(tid)
                if not target or target['type'] not in ('capability', 'requirement'):
                    g.errors.append('%s: not_applicable %s is no capability or requirement '
                                    '(gone in this version of %s?)' % (where, tid, m['module']))
                    continue
                if target.get('module') != m['module']:
                    g.errors.append('%s: not_applicable %s is not of module %s' % (
                        where, tid, m['module']))
                    continue
                if not reason:
                    g.errors.append('%s: not_applicable %s without a reason' % (where, tid))
                g.edge(pid, tid, 'excludes', reason=reason)
                target.setdefault('not_applicable', {})[pid] = reason
                if target['type'] == 'capability':
                    excluded_caps.add((pid, tid))
        for param_id, value in sorted(comp['parameters'].items()):
            decl = params.get(param_id)
            if not decl:
                g.errors.append('%s: parameter %s is declared by no module' % (where, param_id))
                continue
            if decl['module'] not in modules:
                g.errors.append('%s: parameter %s is of module %s, not in %s' % (
                    where, param_id, decl['module'], pid))
                continue
            why = cp.check_value({'type': decl.get('kind'), 'choices': decl.get('choices')}, value)
            if why:
                g.errors.append('%s: parameter %s = %r: %s' % (where, param_id, value, why))
                continue
            g.edge(pid, param_id, 'sets', value=value)
    if excluded_caps:
        g.edges = [e for e in g.edges if not (e['type'] == 'has_capability'
                                              and (e['from'], e['to']) in excluded_caps)]
        for pid, cap in excluded_caps:     # its requirements do not apply either
            for e in g.edges:
                if e['type'] == 'contains' and e['from'] == cap:
                    g.nodes[e['to']].setdefault('not_applicable', {}).setdefault(
                        pid, g.nodes[cap]['not_applicable'][pid])
    # statements: {short} replaced by the product's value (or the default)
    values = collections.defaultdict(dict)
    caps_of = collections.defaultdict(set)
    for e in g.edges:
        if e['type'] == 'sets':
            values[e['from']][e['to']] = e['value']
        elif e['type'] == 'has_capability':
            caps_of[e['to']].add(e['from'])
    for nid, n in g.nodes.items():
        if n['type'] != 'requirement':
            continue
        found = sl.PLACEHOLDER_RE.findall(n.get('statement') or '')
        if not found:
            continue
        mine = {pid: d for pid, d in params.items() if d['module'] == n['module']}
        shorts = {cp.short(pid): pid for pid in mine}
        for name in found:
            if name in shorts and shorts[name] not in n.get('parameters', []):
                g.errors.append('%s: %s quotes {%s}: add `%s` to its Parameters line' % (
                    n['source'], nid, name, shorts[name]))
            elif name not in shorts and n.get('parameters'):
                g.errors.append('%s: %s quotes {%s}, a parameter of no module' % (
                    n['source'], nid, name))
        used = {pid: mine[pid] for pid in n.get('parameters', []) if pid in mine}
        if not used:
            continue
        holders = sorted(p for p in caps_of[n['capability']] if p not in n.get('not_applicable', {}))
        by_product = {p: cp.fill(n['statement'], used, values[p]) for p in holders}
        if by_product:
            n['statement_by_product'] = by_product
        n['statement_filled'] = (next(iter(by_product.values())) if len(by_product) == 1
                                 else cp.fill(n['statement'], used))
    # a journey of a product must not meet what does not apply to it
    for nid, n in g.nodes.items():
        if n['type'] != 'journey' or not n.get('product'):
            continue
        for e in g.edges:
            if e['type'] == 'encounters' and e['from'] == nid and e['to'] in g.nodes \
                    and n['product'] in g.nodes[e['to']].get('not_applicable', {}):
                g.errors.append('%s: step %s meets %s, not applicable in %s' % (
                    nid, e['step'], e['to'], n['product']))


def artifact_id(key):
    return 'artifact:' + key


def load_artifacts(g, index, module_of=None):
    used = {e['from'] for e in g.edges if e['from'].startswith('artifact:')}
    for aid in sorted(used):
        key = aid[len('artifact:'):]
        sym = index.get(key)
        path, _sep, name = key.partition('::')
        g.node(aid, 'artifact', name, path,
               kind=sym.kind if sym else 'introuvable', path=path, symbol=name,
               module=(module_of or {}).get(key) or sl.module_of(path), resolved=bool(sym),
               lines=[sym.start, sym.end] if sym else None)


def load_played():
    """openspec/journeys/_played.json: the last run of each journey's scenario
    (written by the runner that plays it, e.g. editors/vscode/e2e/run.js)."""
    path = sl.PROJECT.openspec('journeys', '_played.json')
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def load_proofs(g):
    """Proofs bound to what they checked (cap.review.proofs): journeys played
    on other code, and the entries of openspec/proofs.yml gone stale."""
    import proofs
    proofs.check_journeys(g)
    proofs.check_requirements(g, proofs.load(sl.PROJECT))
    proofs.check_levels(g)


def load_journeys(repo, g):
    played = load_played()
    for path in sorted(glob.glob(sl.PROJECT.openspec('journeys', '*.md'))):
        src = rel(repo, path)
        fm = sl.read_front_matter(path)
        jid = fm.get('id')
        if not jid:
            g.errors.append('%s: no id' % src)
            continue
        steps = fm.get('steps') or []
        if not steps:
            g.errors.append('%s: journey without steps' % src)
        # played_by: the scenario that plays the journey in the real application;
        # its last run (passed / failed at step n) comes from _played.json
        script = fm.get('played_by')
        run = None
        if script:
            if not os.path.exists(os.path.join(sl.PROJECT.code_root, str(script))):
                g.errors.append('%s: played_by %s: no such file' % (src, script))
            run = played.get(jid)
            if run and run.get('script') and run['script'] != script:
                run = None          # a run of another scenario: not this one's
            if not run:
                g.warnings.append('%s: never played (run %s)' % (jid, script))
            elif run.get('result') != 'passed':
                g.warnings.append('%s: failed when played at step %s: %s' % (
                    jid, run.get('step'), run.get('error')))
        # objectives: the numbers of the objectives of its product the journey serves
        objectives = fm.get('objectives') or []
        prod = g.nodes.get(fm.get('product')) or {}
        count = len(prod.get('objectives') or [])
        if not isinstance(objectives, list) or any(
                not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= count for n in objectives):
            g.errors.append('%s: objectives %r: numbers of the %d objectives of %s' % (
                src, objectives, count, fm.get('product') or 'its product'))
            objectives = []
        g.node(jid, 'journey', fm.get('title'), src, goal=fm.get('goal'),
               status=fm.get('status'), product=fm.get('product'), objectives=objectives,
               played_by=script, played=run,
               steps=[{'text': s.get('text'), 'requirements': s.get('requirements', [])}
                      for s in steps])
        if fm.get('role'):
            g.edge(jid, fm['role'], 'performed_by')
        else:
            g.errors.append('%s: journey without role' % src)
        for cap in fm.get('capabilities') or []:
            g.edge(jid, cap, 'uses')
        for n, step in enumerate(steps, start=1):
            for rid in step.get('requirements') or []:
                g.edge(jid, rid, 'encounters', step=n)


def load_amendments(repo, g):
    """openspec/changes/<id>/: requirement ids named by the delta specs."""
    import links
    pending = {}
    for change in sorted(glob.glob(sl.PROJECT.openspec('changes', '*'))):
        if not os.path.isdir(change) or os.path.basename(change) == 'archive':     # archived: no longer pending
            continue
        name = os.path.basename(change)
        ids = set()
        for spec in glob.glob(os.path.join(change, 'specs', '**', 'spec.md'),
                              recursive=True):
            with open(spec, encoding='utf-8') as fh:
                text = fh.read()
            if '## MODIFIED' in text or '## REMOVED' in text:
                ids.update(CHANGE_ID_RE.findall(text))
            key = os.path.relpath(os.path.dirname(spec), os.path.join(change, 'specs')).replace(os.sep, '/')
            known, section = links.ids_by_title(sl.PROJECT.openspec(), key), ''
            for line in text.split('\n') if known else []:      # a spec of OpenSpec names its requirements by title
                section = line if line.startswith('## ') else section
                title = sl.REQ_RE.match(line)
                if title and title.group(1) in known and section.startswith(('## MODIFIED', '## REMOVED')):
                    ids.add(known[title.group(1)])
        for rid in ids:
            pending.setdefault(rid, []).append(name)
        g.node('amendment.' + name, 'amendment', name, rel(repo, change),
               status='pending', requirements=sorted(ids))
        for rid in sorted(ids):
            g.edge('amendment.' + name, rid, 'amends')
    return pending


def load_validations(g):
    """openspec/validations/<product>.yml: the business validation of each
    requirement, per product (edges product -validates-> requirement)."""
    import validations as vl
    caps = collections.defaultdict(set)
    reqs_of = collections.defaultdict(set)
    for e in g.edges:
        if e['type'] == 'has_capability':
            caps[e['from']].add(e['to'])
    for e in g.edges:
        if e['type'] == 'contains':
            for pid, held in caps.items():
                if e['from'] in held:
                    reqs_of[pid].add(e['to'])
    products = {nid: {r for r in reqs_of.get(nid, set())
                      if nid not in g.nodes[r].get('not_applicable', {})}
                for nid, n in g.nodes.items() if n['type'] == 'product'}
    g.errors.extend(vl.check(sl.PROJECT, products))
    _validate(g, vl, products)
    return products


def _validate(g, vl, products):
    wordings = None
    for pid, entries in vl.load(sl.PROJECT).items():
        if pid not in products:
            continue
        for rid, e in sorted(entries.items()):
            if rid not in products[pid]:
                continue
            if wordings is None:
                wordings = vl.current_wordings(sl.PROJECT)
            # validated or rejected on a former wording: no longer holds, to review
            stale = vl.reworded(e, wordings)
            g.edge(pid, rid, 'validates', status=e.get('status'), by=e.get('by'),
                   date=str(e.get('date') or ''), note=e.get('note'), reworded=stale)
            g.nodes[rid].setdefault('validation', {})[pid] = 'to_review' if stale else e.get('status')
            if stale:
                g.warnings.append('%s: %s for %s on %s by %s, reworded since: to review' % (
                    rid, e.get('status'), pid, e.get('date') or '?', e.get('by') or '?'))


def load_suspects(g):
    """openspec/suspects.yml: the triage of the suspects, checked against the
    requirements (cap.review.suspects)."""
    import review
    reqs = {nid: n for nid, n in g.nodes.items() if n['type'] == 'requirement'}
    errors, warnings = review.check(sl.PROJECT, reqs)
    g.errors.extend(errors)
    g.warnings.extend(warnings)


def check_links(g):
    for edge in g.edges:
        for end in ('from', 'to'):
            target = edge[end]
            if target not in g.nodes:
                g.errors.append('edge %s %s -> %s: unknown %s %s' % (
                    edge['type'], edge['from'], edge['to'], end, target))
    # an id kept as replaced (profiles.django.018) is not the id of another requirement
    for nid, node in g.nodes.items():
        for former in node.get('replaces') or []:
            if former in g.nodes:
                g.errors.append('%s: replaces %s, still the id of a requirement (%s)' % (
                    nid, former, g.nodes[former]['source']))
    caps_of = {nid: n['capability'] for nid, n in g.nodes.items()
               if n['type'] == 'requirement'}
    uses = collections.defaultdict(set)
    for edge in g.edges:
        if edge['type'] == 'uses':
            uses[edge['from']].add(edge['to'])
    for edge in g.edges:
        if edge['type'] == 'encounters' and edge['to'] in caps_of:
            if caps_of[edge['to']] not in uses[edge['from']]:
                g.errors.append('%s: step %s meets %s whose capability %s is '
                                'not in its capabilities' % (
                                    edge['from'], edge['step'], edge['to'],
                                    caps_of[edge['to']]))
    # a journey of a product using a capability the product does not hold (its
    # unit moved to another product, or the product does not list the module)
    held = collections.defaultdict(set)
    for edge in g.edges:
        if edge['type'] == 'has_capability':
            held[edge['from']].add(edge['to'])
    for jid, caps in sorted(uses.items()):
        product = g.nodes.get(jid, {}).get('product')
        if product and product in g.nodes:
            for cap in sorted(c for c in caps if c in g.nodes and c not in held[product]):
                g.warnings.append('%s: uses %s, not a capability of %s (moved to another '
                                  'product?)' % (jid, cap, product))
    met = {e['to'] for e in g.edges if e['type'] == 'encounters'}
    # A requirement a journey-free role concerns (roles.yml `journeys: false`, e.g.
    # the system running crons and hooks) is technical: no journey has to meet it.
    # Its other roles stay: they say whom the mechanism serves.
    free = {nid for nid, n in g.nodes.items() if n['type'] == 'role' and n.get('journeys') is False}
    roles_of = collections.defaultdict(set)
    for edge in g.edges:
        if edge['type'] == 'concerns':
            roles_of[edge['from']].add(edge['to'])
    for nid, node in g.nodes.items():
        if node['type'] != 'requirement':
            continue
        if roles_of[nid] & free:
            node['technical'] = True
        elif nid not in met and not node.get('not_applicable'):
            g.warnings.append('%s: met by no journey' % nid)


def build_index(g, index, module_of=None):
    """The code/test → requirement index spec_drift.py reads."""
    code, tests = collections.defaultdict(list), collections.defaultdict(list)
    for edge in g.edges:
        if edge['type'] not in ('implements', 'verifies'):
            continue
        key = edge['from'][len('artifact:'):]
        rid = edge['to'].split('#')[0]
        target = code if edge['type'] == 'implements' else tests
        if rid not in target[key]:
            target[key].append(rid)
    reqs = {nid: n for nid, n in g.nodes.items() if n['type'] == 'requirement'}
    modules = sorted({n['module'] for n in reqs.values()})
    tested = {r for rs in tests.values() for r in rs}
    journeys = collections.defaultdict(list)
    for edge in g.edges:
        if edge['type'] == 'encounters' and edge['from'] not in journeys[edge['to']]:
            journeys[edge['to']].append(edge['from'])
    return {
        'modules': modules,
        'requirements': {rid: {'title': n['title'], 'status': n.get('status'),
                               'spec': n['source'].rsplit(':', 1)[0],
                               'suspect': bool(n.get('suspect')),
                               'contradiction': bool(n.get('contradiction'))}
                         for rid, n in reqs.items()},
        'code': dict(sorted(code.items())),
        'tests': dict(sorted(tests.items())),
        'journeys': dict(sorted(journeys.items())),
        'orphan_tests': sorted(k for k, s in index.items()
                               if s.kind == 'test' and k not in tests
                               and ((module_of or {}).get(k) or sl.module_of(k)) in modules),
        'untested_requirements': sorted(r for r in reqs if r not in tested),
    }


def source_date(repo):
    out = sl.git(sl.PROJECT.spec_root, 'log', '-1', '--format=%cs', '--', 'openspec', check=False)
    return out.strip() or date.today().isoformat()


def build(repo, allow_obsolete=False):
    if os.path.abspath(repo) not in (sl.PROJECT.code_root, sl.PROJECT.spec_root):
        sl.configure(repo)  # called as a library, e.g. from the tests
    import composition as cp
    main = sl.PROJECT
    g = Graph()
    load_products(repo, g)
    load_roles(repo, g)
    pending = load_amendments(repo, g)
    index, module_of = {}, {}
    # The spec root, then each module repository the compositions take modules
    # from (a submodule: its pointer pins the version the product uses).
    for src in cp.sources(main):
        if not src.exists:
            g.errors.append('%s: module source missing (git submodule update --init?)' % src.rel)
            continue
        if src.rel:
            g.node('source:' + src.rel, 'source', src.rel, src.rel, path=src.rel,
                   modules=sorted(src.modules), commit=(src.pin or {}).get('commit'),
                   url=(src.pin or {}).get('url'))
        with cp.using(src.project):
            specs = src.specs()
            modules = {d['module'] for d in cp.parameters(src.project).values()}
            for path in specs:
                modules.add(sl.spec_module(path))
                for ref in sl.ANCHOR_RE.findall(sl.spec_text(path)):
                    unit = sl.PROJECT.unit_of(sl.PROJECT.anchor_key(sl.spec_module(path), ref).split('::')[0])
                    if unit:
                        modules.add(unit)
            for module in sorted(modules):
                for sym in sl.module_symbols(src.project.code_root, module):
                    index[src.prefix + sym.key] = sym
                    module_of[src.prefix + sym.key] = sl.module_of(sym.key.partition('::')[0])
            load_capabilities(repo, g, index, allow_obsolete, pending, specs, src, main.products_of)
            load_parameters(repo, g, index, src, allow_obsolete)
    load_artifacts(g, index, module_of)
    load_journeys(repo, g)
    load_variants(repo, g)
    load_proofs(g)
    import summary
    summary.check_domains(g)
    import indicators
    indicators.compute(g, load_validations(g))
    load_suspects(g)
    check_links(g)
    body = {'nodes': list(g.nodes.values()), 'edges': g.edges,
            'index': build_index(g, index, module_of)}
    if main.profile == 'django':
        import django_profile           # each test with the routes and functions it exercises
        body['index']['exercises'] = django_profile.graph_exercises(main)
    elif main.profile == 'python':
        import python_profile           # each test with the functions it exercises (profiles.python.004)
        body['index']['exercises'] = python_profile.graph_exercises(main)
    digest = hashlib.sha1(json.dumps(body, sort_keys=True, ensure_ascii=False)
                          .encode()).hexdigest()[:12]
    graph = {'schema': SCHEMA_VERSION, 'version': digest,
             'source_date': source_date(repo)}
    graph.update(body)
    return graph, g


def summary(graph):
    count = collections.Counter(n['type'] for n in graph['nodes'])
    edges = collections.Counter(e['type'] for e in graph['edges'])
    return '%s · nodes %s · edges %s' % (
        graph['version'], dict(sorted(count.items())), dict(sorted(edges.items())))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--allow-obsolete', action='store_true')
    parser.add_argument('--quiet', action='store_true')
    args = parser.parse_args(argv)
    repo = sl.configure(os.path.abspath(args.repo), args.spec_root).code_root
    graph, g = build(repo, args.allow_obsolete)
    for msg in g.errors:
        print('ERROR ' + msg)
    if not args.quiet:
        for msg in g.warnings:
            print('warn  ' + msg)
    print(summary(graph))
    path = sl.PROJECT.openspec('graph.json')
    text = json.dumps(graph, ensure_ascii=False, indent=1) + '\n'
    if args.check:
        current = open(path, encoding='utf-8').read() if os.path.exists(path) else ''
        # the date is that of the last commit on the specs: the commit that holds the graph changes it
        if re.sub(r'"source_date": "[^"]*"', '', current, count=1) != re.sub(r'"source_date": "[^"]*"', '', text, count=1):
            print('openspec/graph.json is stale: run tools/build_graph.py')
            return 1
    elif not g.errors:
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text)
        print('written', os.path.relpath(path, repo))
    print('%d error(s), %d warning(s)' % (len(g.errors), len(g.warnings)))
    return 1 if g.errors else 0


if __name__ == '__main__':
    sys.exit(main())
