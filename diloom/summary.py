#!/usr/bin/env python3
"""diloom domains: a product read at a glance, domain by domain (cap.review.summary).

    diloom domains propose <product> --run|--delegate   ask the assistant to group the
                                                       capabilities into domains
    diloom domains propose <product> --collect         read its answer: the proposal is
                                                       written for review, no spec changes
    diloom domains show <product>                      the proposal waiting for review
    diloom domains accept <product>                    apply it to the specs
    diloom domains map <product> [--json]              the map of the product: roles,
                                                       journeys, requirements, capabilities

A product declares its domains, in order, in its front matter:

    domains:
      - id: share
        title: Sharing
        description: One sentence saying what the domain does.

and a capability names its domain (`domain: share`), or one per product when
its module serves several (`domain: {product.a: share, product.b: write}`), or
is marked technical (`technical: true`): a small piece of the interface, left
out of the domains of the summary page (docs/summary/<product>.md) and
counted on one line.
"""
import argparse
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402
from graph_query import GraphView  # noqa: E402

STEP = 'domains'
MAX_DOMAINS = 9
SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9-]*$')


# ---------------------------------------------------------------------------
# The graph: domains declared by the products, named by the capabilities
# ---------------------------------------------------------------------------

def check_domains(g):
    """review.summary.001: a capability naming a domain its products do not
    declare is an error; so is a product domain without id or title."""
    declared = {}
    for nid, n in g.nodes.items():
        if n['type'] != 'product':
            continue
        ids = set()
        for d in n.get('domains') or []:
            if not isinstance(d, dict) or not d.get('id') or not d.get('title'):
                g.errors.append('%s: a domain without id or title: %r' % (n['source'], d))
                continue
            if d['id'] in ids:
                g.errors.append('%s: domain %s declared twice' % (n['source'], d['id']))
            ids.add(d['id'])
        declared[nid] = ids
    products_of = collections.defaultdict(list)
    for e in g.edges:
        if e['type'] == 'has_capability':
            products_of[e['to']].append(e['from'])
    for nid, n in g.nodes.items():
        if n['type'] != 'capability' or not n.get('domain'):
            continue
        products = products_of.get(nid, [])
        if n.get('technical'):
            # review.summary.005: counted as technical, the domain is ignored
            g.warnings.append('%s: %s is marked technical and names the domain %s: '
                              'counted as technical' % (n['source'], nid, _domain_text(n['domain'])))
        if isinstance(n['domain'], dict):
            # review.summary.006: each product places a shared capability
            strangers = [k for k in n['domain'] if _product_id(k) not in products]
            if strangers:
                g.errors.append('%s: %s names a domain for %s, not one of its products' % (
                    n['source'], nid, ', '.join(map(str, strangers))))
        elif not products:
            g.errors.append('%s: %s names the domain %s, not declared by any of its products' % (
                n['source'], nid, n['domain']))
        for p in products:
            d = domain_in(n, p)
            if d and d not in declared.get(p, set()):
                g.errors.append('%s: %s names the domain %s, not declared by %s' % (
                    n['source'], nid, d, p))


def _product_id(key):
    key = str(key)
    return key if key.startswith('product.') else 'product.' + key


def _domain_text(domain):
    if isinstance(domain, dict):
        return ', '.join('%s in %s' % (d, p) for p, d in domain.items())
    return domain


def domain_in(cap, pid):
    """The domain of a capability in one product: `domain: share` for all its
    products, or `domain: {product.a: share, b: write}` per product, the key
    the product id or its slug (review.summary.006)."""
    domain = cap.get('domain')
    if isinstance(domain, dict):
        return next((d for k, d in domain.items() if _product_id(k) == pid), None)
    return domain


# ---------------------------------------------------------------------------
# The summary page of a product
# ---------------------------------------------------------------------------

def counts(view, cap_ids):
    """Requirements, confirmed ones and remaining suspects of capabilities."""
    reqs = [view.nodes[e['to']] for c in cap_ids for e in view.out.get(c, [])
            if e['type'] == 'contains']
    return {'requirements': len(reqs),
            'confirmed': sum(1 for r in reqs if r.get('status') == 'confirmed'),
            'suspects': sum(len(r.get('suspect') or []) for r in reqs)}


def summary(view, product):
    """{domains: [{id, title, description, capabilities, counts}], none: [...],
    technical: [...]} for one product (review.summary.002/003)."""
    caps = [view.nodes[e['to']] for e in view.out.get(product['id'], [])
            if e['type'] == 'has_capability']
    technical = sorted((c for c in caps if c.get('technical')), key=lambda c: c['title'] or '')
    business = [c for c in caps if not c.get('technical')]
    domains = []
    for d in product.get('domains') or []:
        if not isinstance(d, dict) or not d.get('id'):
            continue
        held = sorted((c for c in business if domain_in(c, product['id']) == d['id']),
                      key=lambda c: c['title'] or '')
        domains.append({'id': d['id'], 'title': d.get('title') or d['id'],
                        'description': d.get('description') or '', 'capabilities': held,
                        'counts': counts(view, [c['id'] for c in held])})
    placed = {c['id'] for d in domains for c in d['capabilities']}
    none = sorted((c for c in business if c['id'] not in placed), key=lambda c: c['title'] or '')
    return {'domains': domains, 'none': none, 'technical': technical}


def count(n, word, plural=None):
    """`n word`, the word in the singular for one and in the plural otherwise
    (review.summary.008): 1 suspect, 0 suspects, 2 capabilities."""
    return '%d %s' % (n, word if n == 1 else plural or word + 's')


def _caps(n):
    return count(n, 'capability', 'capabilities')


def _counts_line(k):
    return '%s, %d confirmed, %s remaining' % (
        count(k['requirements'], 'requirement'), k['confirmed'], count(k['suspects'], 'suspect'))


def _cap_line(view, c, link):
    k = counts(view, [c['id']])
    return '- [%s](%s) — %s, %d confirmed%s <!-- %s -->' % (
        c['title'], link(c), count(k['requirements'], 'requirement'), k['confirmed'],
        ', ' + count(k['suspects'], 'suspect') if k['suspects'] else '', c['id'])


def render_summary(view, product, link):
    """docs/summary/<product>.md: the domains in order, then the capabilities in
    no domain, then one line for the technical ones. `link(cap)`: its page."""
    s = summary(view, product)
    out = ['# %s — summary' % product['title'], '']
    for d in s['domains']:
        out += ['## %s' % d['title'], '<!-- domain %s -->' % d['id'], '']
        if d['description']:
            out += [d['description'], '']
        out += ['%s · %s.' % (_caps(len(d['capabilities'])), _counts_line(d['counts'])), '']
        out += [_cap_line(view, c, link) for c in d['capabilities']] + ['']
    if s['none']:
        k = counts(view, [c['id'] for c in s['none']])
        out += ['## In no domain', '',
                '%s · %s.' % (_caps(len(s['none'])), _counts_line(k)), '']
        out += [_cap_line(view, c, link) for c in s['none']] + ['']
    if s['technical']:
        out += ['**Technical %s: %d** — %s.' % (
            'capability' if len(s['technical']) == 1 else 'capabilities', len(s['technical']), ', '.join('[%s](%s)' % (c['title'], link(c))
                                           for c in s['technical'])), '']
    return out, [product['id']] + [c['id'] for d in s['domains'] for c in d['capabilities']] \
        + [c['id'] for c in s['none'] + s['technical']]


def index_link(page_name):
    """The link of a product line of docs/overview.md to its summary page
    (review.summary.007); `page_name`: the page's file name, no extension."""
    return '[Summary](summary/%s.md)' % page_name


def site_data(view):
    """The summary of each product, by product id, for its page of the HTML
    site (review.summary.007): capability ids and counts."""
    data = {}
    for product in (n for n in view.graph['nodes'] if n['type'] == 'product'):
        s = summary(view, product)
        data[product['id']] = {
            'domains': [{'id': d['id'], 'title': d['title'], 'description': d['description'],
                         'capabilities': [c['id'] for c in d['capabilities']],
                         'counts': d['counts']} for d in s['domains']],
            'none': [c['id'] for c in s['none']],
            'none_counts': counts(view, [c['id'] for c in s['none']]),
            'technical': [c['id'] for c in s['technical']]}
    return data


# ---------------------------------------------------------------------------
# The map of a product (review.summary.009)
# ---------------------------------------------------------------------------

MAP = 'Map'
MAP_COLUMNS = (('roles', 'Roles'), ('journeys', 'Journeys'),
               ('requirements', 'Requirements'), ('capabilities', 'Capabilities'))


def _ends(view, nid, kind):
    return [e['to'] for e in view.out.get(nid, []) if e['type'] == kind]


def product_map(view, product):
    """The map of a product, the one every view draws (review.summary.009):
    the columns from left to right (roles, the journeys they perform, the
    requirements each journey meets in the order of its steps, the
    capabilities holding them), the requirements no journey meets apart, and
    the links: `performs`, `meets` (with its step), `held_by`, and `concerns`
    for a role concerned by a capability no journey of it links (dashed)."""
    pid = product['id']
    caps = [view.nodes[c] for c in _ends(view, pid, 'has_capability') if c in view.nodes]
    cap_ids = {c['id'] for c in caps}
    reqs = {r: c['id'] for c in caps for r in _ends(view, c['id'], 'contains') if r in view.nodes}
    journeys = {e['from'] for c in cap_ids for e in view.inc.get(c, []) if e['type'] == 'uses'}
    journeys |= {n['id'] for n in view.graph['nodes']
                 if n['type'] == 'journey' and n.get('product') == pid}
    journeys = sorted((view.nodes[j] for j in journeys), key=lambda j: (j['title'] or '', j['id']))
    concerned = {r: set(_ends(view, r, 'concerns')) for r in reqs}
    role_ids = {r for j in journeys for r in _ends(view, j['id'], 'performed_by')}
    role_ids |= {x for rs in concerned.values() for x in rs}
    roles = sorted((view.nodes[r] for r in role_ids if r in view.nodes),
                   key=lambda r: (r['title'] or '', r['id']))
    links, met, reached = [], [], set()
    for j in journeys:
        for r in _ends(view, j['id'], 'performed_by'):
            if r in view.nodes:
                links.append({'from': r, 'to': j['id'], 'kind': 'performs'})
        # the order of the steps, then of the requirements a step cites
        steps = sorted((e for e in view.out.get(j['id'], []) if e['type'] == 'encounters'
                        and e['to'] in reqs), key=lambda e: e.get('step') or 0)
        seen = set()
        for e in steps:
            if e['to'] in seen:
                continue
            seen.add(e['to'])
            links.append({'from': j['id'], 'to': e['to'], 'kind': 'meets', 'step': e.get('step')})
            if e['to'] not in met:
                met.append(e['to'])
            for r in _ends(view, j['id'], 'performed_by'):
                reached.add((r, reqs[e['to']]))
    links += [{'from': r, 'to': reqs[r], 'kind': 'held_by'} for r in met]
    # the capabilities holding a met requirement first, in the order they are met
    order = {}
    for r in met:
        order.setdefault(reqs[r], len(order))
    caps.sort(key=lambda c: (order.get(c['id'], len(order)), (c.get('module') or '') + (c['title'] or '')))
    for c in caps:
        for r in sorted({x for rid, held in reqs.items() if held == c['id'] for x in concerned[rid]}):
            if r in view.nodes and (r, c['id']) not in reached:
                links.append({'from': r, 'to': c['id'], 'kind': 'concerns', 'dashed': True})
    node = lambda n: {'id': n['id'], 'title': n['title']}  # noqa: E731
    req = lambda r: dict(node(view.nodes[r]), capability=reqs[r])  # noqa: E731
    return {'title': MAP, 'product': pid,
            'columns': [{'key': k, 'title': t} for k, t in MAP_COLUMNS],
            'roles': [node(r) for r in roles], 'journeys': [node(j) for j in journeys],
            'requirements': [req(r) for r in met],
            'capabilities': [node(c) for c in caps],
            'apart': [req(r) for r in sorted(r for r in reqs if r not in met)],
            'links': links}


def render_map(view, product):
    """The map of a product as text, its columns from left to right."""
    m = product_map(view, product)
    title = lambda nid: view.nodes[nid]['title']  # noqa: E731
    by = collections.defaultdict(list)
    for link in m['links']:
        by[link['kind'], link['from']].append(link)
    out = ['%s — %s' % (m['title'], product['title']), '']
    out += ['Roles'] + ['  %s' % r['title'] for r in m['roles']] + ['']
    out += ['Journeys']
    for j in m['journeys']:
        roles = [title(link['from']) for link in m['links']
                 if link['kind'] == 'performs' and link['to'] == j['id']]
        out.append('  %s (%s)' % (j['title'], ', '.join(roles) or 'no role'))
        out += ['    step %s: %s  %s' % (link['step'], link['to'], title(link['to']))
                for link in by['meets', j['id']]]
    out += ['', 'Requirements'] + ['  %s  %s → %s' % (r['id'], r['title'], title(r['capability']))
                                   for r in m['requirements']]
    out += ['', 'Capabilities'] + ['  %s' % c['title'] for c in m['capabilities']]
    out += ['', 'Met by no journey'] + (['  %s  %s → %s' % (r['id'], r['title'], title(r['capability']))
                                         for r in m['apart']] or ['  none'])
    dashed = [link for link in m['links'] if link.get('dashed')]
    if dashed:
        out += ['', 'Dashed (a role concerned by a capability no journey of it links)']
        out += ['  %s - - > %s' % (title(link['from']), title(link['to'])) for link in dashed]
    return out


def site_maps(view):
    """The map of each product, by product id, inlined in the HTML site so its
    map page draws the same map as the terminal and the cockpit, with no
    cockpit plugged in (review.summary.010)."""
    return {n['id']: product_map(view, n) for n in view.graph['nodes'] if n['type'] == 'product'}


def _print_map(project, pid, as_json):
    graph = sl.load_graph(project.code_root)
    if not graph:
        print('openspec/graph.json absent: run diloom graph')
        return 1
    view = GraphView(graph)
    product = view.nodes.get(pid)
    if not product or product['type'] != 'product':
        print('unknown product %s' % pid)
        return 1
    if as_json:
        print(json.dumps(product_map(view, product), indent=1, ensure_ascii=False))
    else:
        print('\n'.join(render_map(view, product)))
    return 0


# ---------------------------------------------------------------------------
# The assistant proposes the domains (review.summary.004)
# ---------------------------------------------------------------------------

def capabilities(repo, pid):
    """The product and its capabilities, from a graph built in memory (an
    error elsewhere in the specs must not stop a proposal)."""
    import build_graph
    graph, _g = build_graph.build(repo)
    from graph_query import GraphView
    view = GraphView(graph)
    product = view.nodes.get(pid)
    caps = [view.nodes[e['to']] for e in view.out.get(pid, []) if e['type'] == 'has_capability']
    return product, sorted(caps, key=lambda c: c['id']), view


def request_text(product, caps, view):
    lines = ['# Group the capabilities of %s into business domains' % product['title'], '',
             'Product vision: %s' % ' '.join((product.get('vision') or '').split()), '',
             'Group the capabilities below into AT MOST %d business domains, the way a product '
             'owner or an executive would describe what the product does. Give each domain a '
             'short id (lowercase, dashes), a title and ONE sentence saying what it does. '
             'Name apart the technical capabilities: small pieces of the interface or of the '
             'plumbing (an icon, a button, a helper) that no executive would look for; they go '
             'in no domain. Every capability goes in one domain or in the technical list, '
             'never both.' % MAX_DOMAINS, '',
             'Answer in YAML only:', '',
             'domains:', '  - id: <slug>', '    title: <title>',
             '    description: <one sentence>', '    capabilities: [<capability id>, ...]',
             'technical: [<capability id>, ...]', '', '## Capabilities', '']
    for c in caps:
        n = counts(view, [c['id']])['requirements']
        lines.append('- `%s` %s — %s (%d requirements)' % (
            c['id'], c['title'], ' '.join((c.get('description') or '').split()), n))
    return '\n'.join(lines) + '\n'


def parse(text):
    text = text.strip()
    fence = re.search(r'```(?:ya?ml)?\s*\n(.*?)```', text, re.S)
    return sl.load_yaml(fence.group(1) if fence else text) or {}


def check(answer, cap_ids):
    """Problems of an answer: more than nine domains, a domain without id or
    title, an unknown capability, a capability placed twice."""
    if not isinstance(answer, dict):
        return ['the answer is not a mapping with domains and technical']
    problems = []
    domains = answer.get('domains') or []
    technical = answer.get('technical') or []
    if len(domains) > MAX_DOMAINS:
        problems.append('%d domains: at most %d' % (len(domains), MAX_DOMAINS))
    seen, ids = {}, set()
    for d in domains:
        if not isinstance(d, dict) or not d.get('title') or not SLUG_RE.match(str(d.get('id') or '')):
            problems.append('a domain without a slug id or a title: %r' % (d,))
            continue
        if d['id'] in ids:
            problems.append('domain %s twice' % d['id'])
        ids.add(d['id'])
        for c in d.get('capabilities') or []:
            if c in seen:
                problems.append('%s in %s and %s' % (c, seen[c], d['id']))
            seen[c] = d['id']
    for c in technical:
        if c in seen:
            problems.append('%s in %s and technical' % (c, seen[c]))
        seen[c] = 'technical'
    unknown = sorted(set(seen) - set(cap_ids))
    if unknown:
        problems.append('unknown capabilities: %s' % ', '.join(unknown[:5]))
    return problems


def proposal_path(project, pid):
    import delegate
    return os.path.join(delegate.base(project), STEP, '%s.yml' % pid.split('.', 1)[-1])


def write_proposal(project, pid, answer, cap_ids):
    """The answer kept for review, under .diloom/ (never in the specs)."""
    placed = {c for d in answer.get('domains') or [] for c in d.get('capabilities') or []}
    placed |= set(answer.get('technical') or [])
    data = {'product': pid,
            'domains': [{'id': d['id'], 'title': d['title'],
                         'description': d.get('description') or '',
                         'capabilities': list(d.get('capabilities') or [])}
                        for d in answer.get('domains') or []],
            'technical': list(answer.get('technical') or []),
            'unplaced': [c for c in cap_ids if c not in placed]}
    path = proposal_path(project, pid)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    import yaml
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('# Domains proposed by the assistant for %s: review, edit, then\n'
                 '#   diloom domains accept %s\n' % (pid, pid))
        yaml.safe_dump(data, fh, sort_keys=False, allow_unicode=True, width=100)
    return path, data


def _print(data):
    for d in data['domains']:
        print('  %-20s %-30s %d capabilities' % (d['id'], d['title'], len(d['capabilities'])))
    print('  technical: %d · in no domain: %d' % (len(data['technical']), len(data['unplaced'])))


def _collect(project, pid, cap_ids, text, item):
    import delegate
    answer = parse(text)
    problems = check(answer, cap_ids)
    if problems:
        for p in problems:
            print('  REFUSED ' + p)
        print('answer refused: fix %s, then: diloom domains propose %s --collect' % (
            item['answer'], pid))
        return 1
    path, data = write_proposal(project, pid, answer, cap_ids)
    delegate.clear(project, STEP)
    _print(data)
    print('proposal written to %s; no spec changed. Review it, then: diloom domains accept %s' % (
        os.path.relpath(path, project.spec_root), pid))
    return 0


def propose(project, pid, mode):
    import delegate
    product, caps, view = capabilities(project.code_root, pid)
    if not product or product['type'] != 'product':
        print('diloom domains: no product %s' % pid)
        return 1
    cap_ids = [c['id'] for c in caps]
    if mode == 'collect':
        entry = delegate._load(project).get(STEP)
        item = entry and next((i for i in entry['items'] if i['id'] == pid), None)
        if not item or not delegate.answered(project, item):
            print('diloom domains: no answer yet (see diloom next)')
            return 1
        return _collect(project, pid, cap_ids, delegate.read_answer(project, item), item)
    if not caps:
        print('%s has no capability' % pid)
        return 1
    text = request_text(product, caps, view)
    item = delegate.write_request(project, STEP, pid, text, 'yml', 'domains')
    collect = 'diloom domains propose %s --collect' % pid
    delegate.register(project, STEP, [item], collect, 'domains of %s' % pid)
    print('%d capabilities to group, request %dk chars' % (len(caps), len(text) // 1000))
    if mode == 'delegate':
        print('request: %s -> answer %s, then: %s' % (item['request'], item['answer'], collect))
        return 0
    print('calling the model...', flush=True)
    answer_text = sl.ask_text('You group the capabilities of a software product into business '
                              'domains. Answer in YAML only.', text, label='domains', task='domains')
    with open(os.path.join(project.spec_root, item['answer']), 'w', encoding='utf-8') as fh:
        fh.write(answer_text)
    return _collect(project, pid, cap_ids, answer_text, item)


def _drop_front_matter(text, key):
    lines = text.split('\n')
    end = next(i for i in range(1, len(lines)) if lines[i].strip() == '---')
    return '\n'.join(l for i, l in enumerate(lines)
                     if not (0 < i < end and re.match(r'^%s\s*:' % re.escape(key), l)))


def _rewrite(path, change):
    with open(path, encoding='utf-8') as fh:
        text = fh.read()
    new = change(text)
    if new != text:
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(new)
    return new != text


def accept(project, pid):
    """Apply the reviewed proposal: the product's `domains:`, each capability's
    `domain:` or `technical: true`; every other byte kept."""
    import edit
    path = proposal_path(project, pid)
    if not os.path.exists(path):
        print('diloom domains: no proposal for %s (diloom domains propose %s)' % (pid, pid))
        return 1
    with open(path, encoding='utf-8') as fh:
        data = sl.load_yaml(fh.read()) or {}
    product, caps, view = capabilities(project.code_root, pid)
    if not product or product['type'] != 'product':
        print('diloom domains: no product %s' % pid)
        return 1
    cap_ids = [c['id'] for c in caps]
    problems = check(data, cap_ids)
    if problems:
        for p in problems:
            print('  REFUSED ' + p)
        return 1
    block = ['domains:']
    for d in data['domains']:
        block += ['  - id: %s' % d['id'], '    title: %s' % edit._scalar(d['title'])]
        if d.get('description'):
            block.append('    description: %s' % edit._scalar(d['description']))
    product_path = os.path.join(project.code_root, product['source'])
    _rewrite(product_path, lambda t: edit.set_front_matter(t, 'domains', None, block=block))
    where = {c: d['id'] for d in data['domains'] for c in d.get('capabilities') or []}
    where.update({c: None for c in data.get('technical') or []})
    for c in caps:
        if c['id'] not in where:
            continue
        domain = where[c['id']]
        # A capability shared with other products keeps their domains (review.summary.006)
        others = [e['from'] for e in view.inc.get(c['id'], [])
                  if e['type'] == 'has_capability' and e['from'] != pid]
        per_product = None
        if domain and (others or isinstance(c.get('domain'), dict)):
            per_product = {p: domain_in(c, p) for p in others if domain_in(c, p)}
            per_product[pid] = domain

        def change(text, domain=domain, per_product=per_product):
            if per_product:
                block = ['domain:'] + ['  %s: %s' % (p, d) for p, d in sorted(per_product.items())]
                return edit.set_front_matter(_drop_front_matter(text, 'technical'), 'domain', None,
                                             block=block)
            if domain:
                return edit.set_front_matter(_drop_front_matter(text, 'technical'), 'domain', domain)
            return edit.set_front_matter(_drop_front_matter(text, 'domain'), 'technical', True)
        _rewrite(os.path.join(project.code_root, c['source']), change)
    os.remove(path)
    print('%d domains in %s, %d capabilities placed, %d technical; now: diloom graph' % (
        len(data['domains']), os.path.relpath(product_path, project.code_root),
        sum(1 for v in where.values() if v), len(data.get('technical') or [])))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--repo', default='.', help='code root')
    common.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    sub = parser.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('propose', parents=[common])
    p.add_argument('product', help='product id (product.x) or slug')
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run', action='store_true', help='call the model now (SPEC_LLM_PROVIDER, auto)')
    mode.add_argument('--delegate', action='store_true', help='write the request for the coding assistant')
    mode.add_argument('--collect', action='store_true', help="read the assistant's answer")
    p = sub.add_parser('show', parents=[common])
    p.add_argument('product')
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('accept', parents=[common])
    p.add_argument('product')
    p = sub.add_parser('map', parents=[common], help='the map of the product (review.summary.009)')
    p.add_argument('product')
    p.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    pid = args.product if args.product.startswith('product.') else 'product.' + args.product
    if args.cmd == 'map':
        return _print_map(project, pid, args.json)
    if args.cmd == 'propose':
        return propose(project, pid, 'run' if args.run else 'delegate' if args.delegate else 'collect')
    if args.cmd == 'accept':
        return accept(project, pid)
    path = proposal_path(project, pid)
    if not os.path.exists(path):
        print('no proposal for %s' % pid)
        return 1
    with open(path, encoding='utf-8') as fh:
        data = sl.load_yaml(fh.read()) or {}
    if args.json:
        print(json.dumps(data, indent=1, ensure_ascii=False))
    else:
        _print(data)
    return 0


if __name__ == '__main__':
    sys.exit(main())
