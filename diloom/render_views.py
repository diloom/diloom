#!/usr/bin/env python3
"""Render the three reading levels of the specs from openspec/graph.json.

  docs/overview.md            one page, two minutes, no jargon
  docs/guide/<role>.md        per role, then per journey: goal, steps, the
                              rules met on the way (plain wording), access
  docs/summary/<product>.md   one page per product: its domains in order,
                              their counts, the technical capabilities apart
  docs/product/<capability>.md
                              requirements, scenarios, conformance, code and
                              tests folded at the end

Everything is templated except two narrative parts written by a model:
the overview's introduction and the plain wording of each rule. Their text
lives in openspec/narrative.json, keyed by what they were written from
(a hash of the input nodes), so pages only change when the graph does.
Narrative output is checked before use: the overview cites the nodes each
paragraph comes from, and a plain rule may carry no technical identifier.

Never edit docs/ by hand: the next render overwrites it.

Usage:
  tools/render_views.py                 render; ask the model for missing
                                        narrative (SPEC_LLM_*), or fall back
                                        to the requirement's own sentence
  tools/render_views.py --check         exit 1 when docs/ or the narrative
                                        cache is stale
  tools/render_views.py --dump-prompts DIR / --answers DIR
                                        offline narrative, as in spec_drift
  tools/render_views.py --site public   also write a navigable single-file
                                        HTML site (public/index.html), not
                                        versioned: a CI artifact or Pages
"""
import argparse
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forge  # noqa: E402
import review  # noqa: E402
import summary  # noqa: E402
import spec_lib as sl  # noqa: E402
from graph_query import GraphView  # noqa: E402

NARRATIVE = os.path.join('openspec', 'narrative.json')  # relative to the spec root

SYSTEM_OVERVIEW = """You write the overview page of a software product for an
outsider who must understand it in two minutes.
Use ONLY the facts of the nodes you are given (product, capabilities,
roles, journeys). When in doubt, leave it out. Sober, factual tone, no
superlatives or marketing, no technical terms (no module, model, field or
identifier names).

Write 2 to 4 paragraphs, 220 words in total at most: what the product does,
for whom, and how it is used. Each paragraph cites the ids of the nodes its
facts come from.

Answer in strict JSON:
{"paragraphs": [{"text": "...", "sources": ["product.x", "cap.x", ...]}]}"""

SYSTEM_RULES = """You rewrite the requirements of a software product for its users.
For each requirement, write ONE plain sentence, in the present tense,
saying what the user sees or needs to know. No technical terms: no module,
method, field, model, route or identifier names, no backticks. Say nothing
that is not in the requirement. If the requirement cannot be seen from the
user's side (internal mechanics), answer null.

Answer in strict JSON:
{"rules": [{"id": "<requirement id>", "text": "<sentence or null>"}]}"""

TECH_RE = re.compile(r'`|::|\b[a-z]+_[a-z_]+\b|\b[a-z]+\.[a-z_]+\.\d{3}\b|'
                     r'\b(?:res|sale|account|product|credit)\.[a-z]')


def digest(payload):
    return hashlib.sha1(json.dumps(payload, sort_keys=True, ensure_ascii=False)
                        .encode()).hexdigest()[:16]


def safe_name(node_id):
    return re.sub(r'[^A-Za-z0-9_.-]+', '-', node_id.split('.', 1)[-1])


# ---------------------------------------------------------------------------
# Narrative (model output, cached by input hash)
# ---------------------------------------------------------------------------

class Narrative:
    def __init__(self, repo, args):
        self.repo = repo
        self.path = os.path.join(sl.PROJECT.spec_root, NARRATIVE)
        self.cache = {}
        if os.path.exists(self.path):
            with open(self.path, encoding='utf-8') as fh:
                self.cache = json.load(fh)
        self.args = args
        self.missing = []
        self.used = set()
        self.delegated = []

    def ask(self, key, system, payload, validate):
        """Cached answer for ``key`` written from ``payload``, or None."""
        h = digest(payload)
        self.used.add(key)
        hit = self.cache.get(key)
        if hit and hit['input'] == h:
            return hit['output']
        name = re.sub(r'[^A-Za-z0-9_.-]+', '_', key)
        user = json.dumps(payload, ensure_ascii=False, indent=1)
        answer = None
        if getattr(self.args, 'delegate', False):
            import delegate
            self.delegated.append(delegate.write_request(
                sl.PROJECT, 'render', name, system + '\n\n---\n\n' + user, 'json', 'narrative'))
            self.missing.append(key)
            return None
        if self.args.dump_prompts:
            os.makedirs(self.args.dump_prompts, exist_ok=True)
            with open(os.path.join(self.args.dump_prompts, name + '.md'), 'w',
                      encoding='utf-8') as fh:
                fh.write(system + '\n\n---\n\n' + user)
        if self.args.answers:
            path = os.path.join(self.args.answers, name + '.json')
            if os.path.exists(path):
                with open(path, encoding='utf-8') as fh:
                    answer = sl._extract_json(fh.read())
        elif not self.args.check and not self.args.no_llm and sl.llm_available():
            try:
                answer = sl.ask_json(system, user, label='narrative:%s' % key, task='narrative')
            except sl.LLMUnavailable as exc:
                print('model unavailable for %s: %s' % (key, exc))
        if answer is not None:
            problems = validate(answer)
            if problems:
                print('narrative %s rejected: %s' % (key, '; '.join(problems[:5])))
                answer = None
        if answer is None:
            self.missing.append(key)
            return None
        self.cache[key] = {'input': h, 'output': answer}
        return answer

    def save(self):
        kept = {k: v for k, v in sorted(self.cache.items()) if k in self.used}
        text = json.dumps(kept, ensure_ascii=False, indent=1) + '\n'
        if self.args.check:
            return text
        with open(self.path, 'w', encoding='utf-8') as fh:
            fh.write(text)
        return text


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def md(text):
    """Text of the specs, for a Markdown page: outside code, "<" is written so that it never opens an HTML tag.
    A statement that says "<s> to review" would else strike through the rest of the page."""
    parts = re.split(r'(`[^`]*`)', str(text or ''))
    return ''.join(part if i % 2 else part.replace('<', '&lt;') for i, part in enumerate(parts))


def footer(graph, sources):
    return ['', '---', '',
            '<!-- sources: %s -->' % ', '.join(sources),
            '_Generated from the specification graph (version %s, sources of '
            '%s). Do not edit: the next render (`tools/render_views.py`) '
            'overwrites it._' % (
                graph['version'], graph['source_date'])]


def plain_rules(view, narrative):
    """{requirement id: plain sentence or None} for every met requirement."""
    met = sorted({e['to'] for e in view.graph['edges'] if e['type'] == 'encounters'})
    by_cap = {}
    for rid in met:
        by_cap.setdefault(view.nodes[rid]['capability'], []).append(rid)
    rules = {}
    # One request per capability: the key stays stable when another
    # capability gains a requirement, so only what changed is rewritten.
    for cap_id, batch in sorted(by_cap.items()):
        payload = {'requirements': [{'id': rid, 'title': view.nodes[rid]['title'],
                                     'statement': view.nodes[rid].get('statement', '')}
                                 for rid in batch]}

        def validate(answer, batch=batch):
            problems = []
            got = {r.get('id') for r in answer.get('rules', [])}
            if set(batch) - got:
                problems.append('missing %s' % sorted(set(batch) - got)[:3])
            for r in answer.get('rules', []):
                if r.get('text') and TECH_RE.search(r['text']):
                    problems.append('%s technical: %r' % (
                        r['id'], TECH_RE.search(r['text']).group(0)))
            return problems

        answer = narrative.ask('rules:%s' % cap_id, SYSTEM_RULES,
                               payload, validate)
        for rid in batch:
            rules[rid] = None
        if answer:
            for r in answer['rules']:
                if r['id'] in rules:
                    rules[r['id']] = r.get('text')
        else:
            for rid in batch:
                rules[rid] = ('⟨to rewrite⟩ ' + view.nodes[rid]['title'])
    return rules


def product_scope(view, product):
    """Capabilities, journeys and roles of one product."""
    caps = [view.nodes[e['to']] for e in view.out.get(product['id'], [])
            if e['type'] == 'has_capability']
    cap_ids = {c['id'] for c in caps}
    journeys = sorted({e['from'] for c in cap_ids for e in view.inc.get(c, [])
                       if e['type'] == 'uses'})
    role_ids = {e['to'] for j in journeys for e in view.out.get(j, [])
                if e['type'] == 'performed_by'}
    for c in cap_ids:
        for e in view.out.get(c, []):
            if e['type'] == 'contains':
                role_ids.update(x['to'] for x in view.out.get(e['to'], [])
                                if x['type'] == 'concerns')
    roles = [n for n in view.graph['nodes'] if n['type'] == 'role' and n['id'] in role_ids]
    return caps, [view.nodes[j] for j in journeys], roles


def render_index(view):
    """docs/overview.md: the products, one line each."""
    graph = view.graph
    products = [n for n in graph['nodes'] if n['type'] == 'product']
    out = ['# Products', '']
    for p in products:
        caps, journeys, roles = product_scope(view, p)
        first = md(' '.join((p.get('vision') or '').split()).split('. ')[0].rstrip('.'))
        out.append('- **[%s](overview/%s.md)** — %s. %d capabilities, %d journeys, '
                   '%d roles. %s <!-- %s -->' % (
                       md(p['title']), safe_name(p['id']), first, len(caps), len(journeys),
                       len(roles), summary.index_link(safe_name(p['id'])), p['id']))
    out += footer(graph, [p['id'] for p in products])
    return out


def render_overview(view, narrative, product):
    graph = view.graph
    caps, journeys, roles = product_scope(view, product)
    allowed = {product['id']} | {n['id'] for n in caps + roles + journeys}
    payload = {
        'product': {'id': product['id'], 'title': product['title'],
                    'vision': product.get('vision'),
                    'objectives': product.get('objectives', [])},
        'capabilities': [{'id': c['id'], 'title': c['title'],
                          'description': c.get('description'),
                          'scope': c.get('scope')} for c in caps],
        'roles': [{'id': r['id'], 'title': r['title'],
                   'description': r.get('description')} for r in roles],
        'journeys': [{'id': j['id'], 'title': j['title'], 'goal': j.get('goal')}
                     for j in journeys],
    }

    def validate(answer):
        problems = []
        paras = answer.get('paragraphs') or []
        if not 1 <= len(paras) <= 5:
            problems.append('%d paragraphs' % len(paras))
        for p in paras:
            if not p.get('sources'):
                problems.append('paragraph without sources')
            unknown = set(p.get('sources') or []) - allowed
            if unknown:
                problems.append('unknown sources %s' % sorted(unknown))
            if TECH_RE.search(p.get('text', '')):
                problems.append('technical term %r' % TECH_RE.search(p['text']).group(0))
        return problems

    answer = narrative.ask('overview:%s' % product['id'], SYSTEM_OVERVIEW, payload,
                           validate)
    out = ['# %s' % md(product['title']), '']
    if answer:
        for p in answer['paragraphs']:
            out += ['<!-- sources: %s -->' % ', '.join(p['sources']), md(p['text']), '']
    else:
        out += ['<!-- sources: %s -->' % product['id'],
                md(product.get('vision')), '']
    out += ['## What the product does', '']
    for c in sorted(caps, key=lambda c: c['title']):
        out.append('- **%s** — %s <!-- %s -->' % (md(c['title']), md(c.get('description')),
                                                   c['id']))
    if product.get('proof_levels'):     # review.proofs.009
        import proofs
        out += ['', '## How its requirements are proved', '', proofs.counts(product['proof_levels']) + '.']
    out += ['', '## Who it is for', '']
    for r in roles:
        jt = [view.title(e['from']) for e in view.inc.get(r['id'], [])
              if e['type'] == 'performed_by']
        line = '- **%s** — %s' % (md(r['title']), md(r.get('description')))
        if jt:
            line += ' Journeys: %s.' % md(', '.join(sorted(jt)))
        out.append(line + ' <!-- %s -->' % r['id'])
    out += footer(graph, [product['id']] + [c['id'] for c in caps])
    return out


def render_guide(view, role, rules):
    graph = view.graph
    journeys = sorted((e['from'] for e in view.inc.get(role['id'], [])
                       if e['type'] == 'performed_by'), key=view.title)
    out = ['# Guide — %s' % md(role['title']), '', md(role.get('description')), '']
    if role.get('access'):
        out += ['Access needed: %s.' % md(role['access']), '']
    if not journeys:
        out += ['_No journey is described for this role._']
    for jid in journeys:
        j = view.nodes[jid]
        out += ['## %s' % md(j['title']), '<!-- %s -->' % jid, '',
                '**Goal.** %s' % md(j.get('goal')), '']
        for n, step in enumerate(j['steps'], start=1):
            out.append('%d. %s' % (n, md(step['text'])))
            seen = []
            for rid in step['requirements']:
                text = rules.get(rid)
                if text and text not in seen:
                    seen.append(text)
                    out.append('   - %s <!-- %s -->' % (md(text), rid))
        out.append('')
    out += footer(graph, [role['id']] + journeys)
    return out


def render_capability(view, cap):
    graph = view.graph
    reqs = [e['to'] for e in view.out.get(cap['id'], []) if e['type'] == 'contains']
    scope = cap.get('scope') or {}
    out = ['# %s' % md(cap['title']), '', md(cap.get('description')), '',
           'Module `%s` · capability `%s` · status %s' % (
               cap.get('module'), cap['id'], cap.get('status', '?')), '']
    if scope.get('in'):
        out += ['**In scope:** ' + md('; '.join(map(str, scope['in']))) + '.', '']
    if scope.get('out'):
        out += ['**Out of scope:** ' + md('; '.join(map(str, scope['out']))) + '.', '']
    # The pages of docs/ may be read outside the team: they leave out the
    # suspects a published site leaves out, and say how many (review.suspects.007).
    shown = {rid: review.publishable(view.nodes[rid]) for rid in reqs}
    out += review.withheld_quote(sum(r.get('suspect_withheld', 0) for r in shown.values()))
    import proofs
    out += ['| Requirement | Status | Conformance | Tests | Proof |', '|---|---|---|---:|---|']
    for rid in reqs:
        r = view.nodes[rid]
        n_tests = sum(1 for e in view.inc.get(rid, []) if e['type'] == 'verifies') + sum(
            1 for s in view.out.get(rid, []) if s['type'] == 'has_scenario'
            for e in view.inc.get(s['to'], []) if e['type'] == 'verifies')
        out.append('| [%s](#%s) `%s` | %s | %s | %d | %s |' % (
            md(r['title']), rid.replace('.', ''), rid, r.get('status') or '—', r['conformance'], n_tests,
            r.get('proof_level') or '—'))
    out.append('')
    for rid in reqs:
        r = shown[rid]
        out += ['## %s' % md(r['title']), '<a id="%s"></a>' % rid.replace('.', ''), '',
                '`%s` · %s · %s · %s' % (rid, r.get('status') or '—', r['conformance'],
                                         r.get('feature', '')), '',
                md(r.get('statement_filled') or r.get('statement')), '']
        if r.get('proof_level'):
            out += ['Proof: %s.' % proofs.says(r), '']
        by_product = r.get('statement_by_product') or {}
        if len(by_product) > 1:
            out += ['- %s: %s' % (md(view.title(p)), md(s)) for p, s in sorted(by_product.items())] + ['']
        for p, reason in sorted((r.get('not_applicable') or {}).items()):
            out += ['> ⊘ **Not applicable in %s:** %s' % (md(view.title(p)), md(reason)), '']
        for c in r.get('contradiction', []):
            out += ['> ⛔ **Contradiction:** %s' % md(c), '']
        triage = r.get('suspect_triage') or []
        for i, s in enumerate(r.get('suspect', [])):
            out += ['> ⚠️ **Suspect behaviour:** %s%s' % (md(s), review.mark(triage[i] if i < len(triage) else {})), '']
        out += review.withheld_quote(r.get('suspect_withheld', 0))
        journeys = sorted({e['from'] for e in view.inc.get(rid, [])
                           if e['type'] == 'encounters'}, key=view.title)
        if journeys:
            out += ['Journeys: ' + md(', '.join(view.title(j) for j in journeys)) + '.', '']
        roles = [e['to'] for e in view.out.get(rid, []) if e['type'] == 'concerns']
        if roles:
            out += ['Roles: ' + md(', '.join(view.title(x) for x in roles)) + '.', '']
        for e in view.out.get(rid, []):
            if e['type'] != 'has_scenario':
                continue
            sc = view.nodes[e['to']]
            out.append('**Scenario — %s**' % md(sc['title']))
            for step in sc.get('steps', []):
                out.append('- *%s* %s' % (step['keyword'], md(step['text'])))
            out.append('')
        links = []
        for e in view.inc.get(rid, []):
            if e['type'] in ('implements', 'verifies'):
                a = view.nodes[e['from']]
                where = '../../%s' % a['path']
                if a.get('lines'):
                    where += forge.line_anchor(view.forge, *a['lines'])
                links.append('- %s [`%s`](%s)%s' % (
                    'code' if e['type'] == 'implements' else 'test',
                    a['symbol'], where, '' if a.get('resolved') else ' — not found'))
        if links:
            out += ['<details><summary>Code and tests (%d)</summary>' % len(links), '']
            out += links + ['', '</details>', '']
    out += footer(graph, [cap['id']] + reqs)
    return out


def web_url(repo):
    url = sl.git(repo, 'remote', 'get-url', 'origin', check=False).strip()
    url = re.sub(r'^git@([^:]+):', r'https://\1/', url)
    url = re.sub(r'^https://[^@/]+@', 'https://', url)
    return re.sub(r'\.git$', '', url)


def render_site(repo, view, overviews, rules, target):
    """public/index.html: the template with the graph and narrative inlined."""
    template = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            'spec_site.html')
    with open(template, encoding='utf-8') as fh:
        html = fh.read()
    graph = {k: v for k, v in view.graph.items() if k != 'index'}
    # The requirement's full Markdown repeats its statement and scenarios,
    # which the page renders from their own nodes: ~20 % of the data.
    graph['nodes'] = [{k: v for k, v in n.items() if k != 'text'}
                      for n in graph['nodes']]
    # A site is for publication: no text of a security suspect, nor of one not
    # triaged yet, and the page says how many (review.suspects.005).
    graph['nodes'] = [review.publishable(n) if n['type'] == 'requirement' else n
                      for n in graph['nodes']]
    withheld = sum(n.get('suspect_withheld', 0) for n in graph['nodes'])
    data = {
        'graph': graph,
        'summaries': summary.site_data(view),
        'maps': summary.site_maps(view),
        'overview': {pid: (o or {}).get('paragraphs', []) for pid, o in overviews.items()},
        # A fallback is not a plain rewording: the site shows nothing then.
        'rules': {k: v for k, v in rules.items() if v and not v.startswith('⟨')},
        'suspects_withheld': withheld,
        'repo': {'forge': view.forge, 'web_url': web_url(repo),
                 'ref': sl.git(repo, 'rev-parse', 'HEAD', check=False).strip()},
    }
    blob = json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
    os.makedirs(target, exist_ok=True)
    path = os.path.join(target, 'index.html')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(html.replace('/*__DATA__*/', blob).replace('<!--__WITHHELD__-->', review.withheld_notice(withheld)))
    return path


def render_all(repo, args):
    graph = sl.load_graph(repo)
    if not graph:
        raise SystemExit('openspec/graph.json absent: run tools/build_graph.py')
    view = GraphView(graph)
    view.forge = forge.detect(repo)
    narrative = Narrative(repo, args)
    pages = {}
    pages['docs/overview.md'] = render_index(view)
    overviews = {}
    for product in (n for n in graph['nodes'] if n['type'] == 'product'):
        pages['docs/overview/%s.md' % safe_name(product['id'])] = render_overview(
            view, narrative, product)
        lines, sources = summary.render_summary(
            view, product, lambda c: '../product/%s.md' % safe_name(c['id']))
        pages['docs/summary/%s.md' % safe_name(product['id'])] = lines + footer(graph, sources)
        overviews[product['id']] = (narrative.cache.get(
            'overview:%s' % product['id']) or {}).get('output')
    rules = plain_rules(view, narrative)
    if getattr(args, 'site', None):
        print('site:', render_site(repo, view, overviews, rules,
                                   os.path.join(sl.PROJECT.spec_root, args.site)))
    for role in (n for n in graph['nodes'] if n['type'] == 'role'):
        pages['docs/guide/%s.md' % safe_name(role['id'])] = render_guide(view, role, rules)
    for cap in (n for n in graph['nodes'] if n['type'] == 'capability'):
        pages['docs/product/%s.md' % safe_name(cap['id'])] = render_capability(view, cap)
    pages = {p: '\n'.join(lines).rstrip() + '\n' for p, lines in pages.items()}
    return pages, narrative


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--no-llm', action='store_true')
    parser.add_argument('--dump-prompts')
    parser.add_argument('--answers')
    parser.add_argument('--delegate', action='store_true',
                        help='write the narrative requests for the coding assistant (see `diloom next`)')
    parser.add_argument('--collect', action='store_true',
                        help='read the answers the assistant wrote after --delegate')
    parser.add_argument('--site', help='directory for the HTML site, e.g. public')
    args = parser.parse_args(argv)
    repo = sl.configure(os.path.abspath(args.repo), args.spec_root).code_root
    if args.collect:
        import delegate
        args.answers = os.path.join(delegate.base(sl.PROJECT), 'answers', 'render')
    pages, narrative = render_all(repo, args)
    if args.delegate:
        import delegate
        if narrative.delegated:
            collect = 'diloom render --collect' + (' --site %s' % args.site if args.site else '')
            delegate.register(sl.PROJECT, 'render', narrative.delegated, collect,
                              'plain-language texts (small-model task)')
            print('%d narrative request(s) written for the coding assistant; see `diloom next`, '
                  'then run: %s' % (len(narrative.delegated), collect))
        else:
            print('narrative up to date: nothing to delegate')
    elif args.collect:
        import delegate
        delegate.clear(sl.PROJECT, 'render')
    cache_text = narrative.save()
    stale = []
    if args.check:
        for path, text in pages.items():
            full = os.path.join(sl.PROJECT.spec_root, path)
            if not os.path.exists(full) or open(full, encoding='utf-8').read() != text:
                stale.append(path)
        existing = open(os.path.join(sl.PROJECT.spec_root, NARRATIVE), encoding='utf-8').read() \
            if os.path.exists(os.path.join(sl.PROJECT.spec_root, NARRATIVE)) else ''
        if existing != cache_text:
            stale.append(NARRATIVE)
        on_disk = set()
        for sub in ('docs/guide', 'docs/product', 'docs/overview', 'docs/summary'):
            base = os.path.join(sl.PROJECT.spec_root, sub)
            if os.path.isdir(base):
                on_disk.update(os.path.join(sub, f) for f in os.listdir(base))
        stale += sorted(p for p in on_disk - set(pages))
    else:
        for path, text in pages.items():
            full = os.path.join(sl.PROJECT.spec_root, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, 'w', encoding='utf-8') as fh:
                fh.write(text)
        for sub in ('docs/guide', 'docs/product', 'docs/overview', 'docs/summary'):
            base = os.path.join(sl.PROJECT.spec_root, sub)
            # agent.local.048: no capability yet, no docs/product/ to clean
            for name in (os.listdir(base) if os.path.isdir(base) else ()):
                if os.path.join(sub, name) not in pages:
                    os.remove(os.path.join(base, name))
    print('%d page(s), narrative missing: %d%s' % (
        len(pages), len(narrative.missing),
        (' (%s)' % ', '.join(narrative.missing[:4])) if narrative.missing else ''))
    if args.check:
        if stale or narrative.missing:
            for path in stale:
                print('stale: ' + path)
            print('docs/ is stale: run tools/render_views.py')
            return 1
        print('docs/ is up to date')
    return 0


if __name__ == '__main__':
    sys.exit(main())
