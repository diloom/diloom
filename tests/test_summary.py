"""A product read at a glance, domain by domain (cap.review.summary): the domains
a product declares, the technical capabilities set apart, the summary page, and
the domains the assistant proposes (needs PyYAML)."""
import contextlib
import glob
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import build_graph  # noqa: E402
import cli  # noqa: E402
import render_views  # noqa: E402
import summary  # noqa: E402
import spec_lib as sl  # noqa: E402
from graph_query import GraphView  # noqa: E402

NODE = shutil.which('node')

PRODUCT = textwrap.dedent('''\
    ---
    id: product.docs
    type: product
    title: Docs
    status: draft
    modules: [m]
    {domains}
    ---
    # Docs

    ## Vision

    Write documents together and share them.
    ''')

SPEC = textwrap.dedent('''\
    ---
    id: cap.m.{slug}
    module: m
    title: {title}
    description: What {title} does.
    {extra}
    ---
    # {title}

    ## Purpose

    {title}.

    ## Requirements

    ### Requirement: {title} works
    `m.{slug}.001` · **{status}** · {slug}

    The system SHALL do {title}.
    {anchors}{suspect}
    #### Scenario: it works
    - **WHEN** a user does {title}
    - **THEN** it is done
    ''')

ANCHORS = '\n- Code: `models/o.py::Offer.go`\n- Tests: `tests/test_o.py::TestO.test_go`\n'
TWO_DOMAINS = textwrap.dedent('''\
    domains:
      - id: share
        title: Sharing
        description: Give others access to a document.
      - id: write
        title: Writing
        description: Write and format a document.''')


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(argv)
    return code, out.getvalue()


class ReviewCase(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        self.put('m/__manifest__.py', "{'name': 'm', 'depends': []}")
        self.put('m/models/o.py', 'class Offer:\n    def go(self):\n        pass\n')
        self.put('m/tests/test_o.py', 'class TestO:\n    def test_go(self):\n        pass\n')
        self.put('openspec/roles.yml', '- id: role.user\n  title: User\n')

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, rel, text):
        path = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text)

    def product(self, domains=''):
        self.put('openspec/products/docs.md', PRODUCT.format(domains=domains))

    def capability(self, slug, extra='', confirmed=False, suspect=''):
        self.put('openspec/specs/m/%s/spec.md' % slug, SPEC.format(
            slug=slug, title=slug.replace('-', ' ').capitalize(), extra=extra,
            status='confirmed' if confirmed else 'proposed',
            anchors=ANCHORS if confirmed else '',
            suspect='- Suspect: %s\n' % suspect if suspect else ''))

    def specs_digest(self):
        h = hashlib.sha1()
        for path in sorted(glob.glob(os.path.join(self.repo, 'openspec', '**', '*'), recursive=True)):
            if os.path.isfile(path) and not path.endswith('graph.json'):
                h.update(path.encode())
                with open(path, 'rb') as fh:
                    h.update(fh.read())
        return h.hexdigest()


class TestDomains(ReviewCase):

    def test_a_capability_in_an_unknown_domain(self):
        # review.summary.001
        self.product(TWO_DOMAINS)
        self.capability('links', 'domain: share')
        self.capability('finder', 'domain: search')
        graph, g = build_graph.build(self.repo)
        wrong = [e for e in g.errors if 'domain' in e]
        self.assertEqual(len(wrong), 1, g.errors)
        self.assertIn('cap.m.finder names the domain search', wrong[0])
        nodes = {n['id']: n for n in graph['nodes']}
        self.assertEqual([d['id'] for d in nodes['product.docs']['domains']], ['share', 'write'])
        self.assertEqual(nodes['cap.m.links']['domain'], 'share')

    def test_a_domain_without_title_is_an_error(self):
        self.product('domains:\n  - id: share')
        self.capability('links', 'domain: share')
        _graph, g = build_graph.build(self.repo)
        self.assertTrue(any('a domain without id or title' in e for e in g.errors), g.errors)


class TestSummary(ReviewCase):

    def build_view(self):
        graph, g = build_graph.build(self.repo)
        self.assertEqual(g.errors, [])
        view = GraphView(graph)
        return view, view.nodes['product.docs']

    def test_an_icon_component(self):
        # review.summary.002
        self.product(TWO_DOMAINS)
        self.capability('links', 'domain: share')
        self.capability('icon', 'technical: true')
        view, product = self.build_view()
        s = summary.summary(view, product)
        self.assertNotIn('cap.m.icon', [c['id'] for d in s['domains'] for c in d['capabilities']])
        self.assertNotIn('cap.m.icon', [c['id'] for c in s['none']])
        self.assertEqual([c['id'] for c in s['technical']], ['cap.m.icon'])
        lines, _sources = summary.render_summary(view, product, lambda c: c['id'] + '.md')
        self.assertIn('**Technical capability: 1** — [Icon](cap.m.icon.md).', lines)

    def test_a_product_of_two_domains(self):
        # review.summary.003
        self.product(TWO_DOMAINS)
        self.capability('links', 'domain: share', confirmed=True, suspect='a link never expires.')
        self.capability('invite', 'domain: share')
        self.capability('editor', 'domain: write', confirmed=True)
        self.capability('tables', 'domain: write')
        self.capability('export')
        self.capability('icon', 'technical: true')
        code, out = run(['graph', '--repo', self.repo, '--quiet'])
        self.assertEqual(code, 0, out)
        code, out = run(['render', '--repo', self.repo, '--no-llm'])
        self.assertEqual(code, 0, out)
        with open(os.path.join(self.repo, 'docs', 'summary', 'docs.md'), encoding='utf-8') as fh:
            page = fh.read()
        self.assertLess(page.index('## Sharing'), page.index('## Writing'))
        self.assertLess(page.index('## Writing'), page.index('## In no domain'))
        self.assertIn('Give others access to a document.\n\n2 capabilities · 2 requirements, '
                      '1 confirmed, 1 suspect remaining.', page)
        self.assertIn('Write and format a document.\n\n2 capabilities · 2 requirements, '
                      '1 confirmed, 0 suspects remaining.', page)
        self.assertIn('[Export](../product/m.export.md)', page)
        self.assertIn('**Technical capability: 1** — [Icon](../product/m.icon.md).', page)
        # the technical capability keeps its own page
        self.assertTrue(os.path.exists(os.path.join(self.repo, 'docs', 'product', 'm.icon.md')))

    def test_an_icon_placed_in_a_domain(self):
        # review.summary.005
        self.product(TWO_DOMAINS)
        self.capability('links', 'domain: share')
        self.capability('icon', 'technical: true\ndomain: share')
        graph, g = build_graph.build(self.repo)
        self.assertEqual(g.errors, [])
        warned = [w for w in g.warnings if 'cap.m.icon' in w and 'technical' in w]
        self.assertEqual(len(warned), 1, g.warnings)
        self.assertIn('names the domain share', warned[0])
        view = GraphView(graph)
        s = summary.summary(view, view.nodes['product.docs'])
        self.assertEqual([c['id'] for c in s['technical']], ['cap.m.icon'])
        self.assertEqual([c['id'] for d in s['domains'] for c in d['capabilities']], ['cap.m.links'])

    def test_a_shared_capability(self):
        # review.summary.006
        self.product(TWO_DOMAINS)
        self.put('openspec/products/notes.md', PRODUCT.replace('product.docs', 'product.notes')
                 .replace('title: Docs', 'title: Notes').format(domains=textwrap.dedent('''\
                     domains:
                       - id: publish
                         title: Publishing''')))
        self.capability('links', 'domain:\n  product.docs: share\n  notes: publish')
        code, out = run(['graph', '--repo', self.repo, '--quiet'])
        self.assertEqual(code, 0, out)
        code, out = run(['render', '--repo', self.repo, '--no-llm'])
        self.assertEqual(code, 0, out)
        pages = {}
        for name in ('docs', 'notes'):
            with open(os.path.join(self.repo, 'docs', 'summary', '%s.md' % name), encoding='utf-8') as fh:
                pages[name] = fh.read()
        self.assertIn('## Sharing\n<!-- domain share -->\n\nGive others access to a document.\n\n'
                      '1 capability', pages['docs'])
        self.assertIn('## Publishing\n<!-- domain publish -->\n\n1 capability', pages['notes'])
        self.assertNotIn('In no domain', pages['docs'] + pages['notes'])

    def test_a_shared_capability_in_a_domain_another_product_does_not_declare(self):
        self.product(TWO_DOMAINS)
        self.put('openspec/products/notes.md', PRODUCT.replace('product.docs', 'product.notes')
                 .format(domains='domains:\n  - id: publish\n    title: Publishing'))
        self.capability('links', 'domain:\n  product.docs: share\n  product.notes: share\n'
                        '  product.mail: share')
        _graph, g = build_graph.build(self.repo)
        wrong = sorted(e for e in g.errors if 'domain' in e)
        self.assertEqual(len(wrong), 2, g.errors)
        self.assertIn('names a domain for product.mail, not one of its products', wrong[0])
        self.assertIn('names the domain share, not declared by product.notes', wrong[1])

    def test_an_accepted_proposal_keeps_the_domain_of_the_other_product(self):
        self.product()
        self.put('openspec/products/notes.md', PRODUCT.replace('product.docs', 'product.notes')
                 .format(domains='domains:\n  - id: publish\n    title: Publishing'))
        self.capability('links', 'domain:\n  notes: publish')
        self.put('.diloom/domains/docs.yml', 'product: product.docs\ndomains:\n'
                 '  - {id: share, title: Sharing, capabilities: [cap.m.links]}\ntechnical: []\n')
        code, out = run(['domains', 'accept', 'docs', '--repo', self.repo])
        self.assertEqual(code, 0, out)
        fm = sl.read_front_matter(os.path.join(self.repo, 'openspec', 'specs', 'm', 'links', 'spec.md'))
        self.assertEqual(fm['domain'], {'product.docs': 'share', 'product.notes': 'publish'})
        _graph, g = build_graph.build(self.repo)
        self.assertEqual([e for e in g.errors if 'domain' in e], [])

    def test_from_the_list_of_products(self):
        # review.summary.007
        self.product(TWO_DOMAINS)
        self.capability('links', 'domain: share')
        view, product = self.build_view()
        view.forge = 'none'
        index = '\n'.join(render_views.render_index(view))
        self.assertIn('[Summary](summary/docs.md)', index)
        path = render_views.render_site(self.repo, view, {}, {}, os.path.join(self.repo, 'public'))
        with open(path, encoding='utf-8') as fh:
            html = fh.read()
        self.assertIn('href="#/summary/${encodeURIComponent(p.id)}">Summary', html)
        self.assertIn('summary: pageSummary', html)
        self.assertIn('"summaries": {"product.docs": {"domains": [{"id": "share"', html)
        self.assertIn('"capabilities": ["cap.m.links"]', html)

    def test_one_suspect_left(self):
        # review.summary.008
        self.product(TWO_DOMAINS)
        self.capability('links', 'domain: share', confirmed=True, suspect='a link never expires.')
        self.capability('icon', 'technical: true')
        view, product = self.build_view()
        lines, _sources = summary.render_summary(view, product, lambda c: c['id'] + '.md')
        self.assertIn('- [Links](cap.m.links.md) — 1 requirement, 1 confirmed, 1 suspect <!-- cap.m.links -->',
                      lines)
        self.assertIn('1 capability · 1 requirement, 1 confirmed, 1 suspect remaining.', lines)
        self.assertIn('**Technical capability: 1** — [Icon](cap.m.icon.md).', lines)
        # none is plural, as more than one
        self.assertEqual(summary.count(0, 'suspect'), '0 suspects')
        self.assertEqual(summary.count(2, 'capability', 'capabilities'), '2 capabilities')
        # the summary page of the site words its counts the same way
        view.forge = 'none'
        path = render_views.render_site(self.repo, view, {}, {}, os.path.join(self.repo, 'public'))
        with open(path, encoding='utf-8') as fh:
            html = fh.read()
        self.assertIn('${n(k.suspects, "suspect")} remaining', html)
        self.assertNotIn('suspects remaining`', html)


class TestMap(ReviewCase):

    def test_a_product_with_a_gap(self):
        # review.summary.009
        self.put('openspec/roles.yml', '- id: role.user\n  title: User\n'
                 '- id: role.admin\n  title: Admin\n')
        self.product()
        self.capability('editor')
        # the editor concerns the admin too, whom no journey brings to it
        self.put('openspec/specs/m/editor/spec.md', SPEC.format(
            slug='editor', title='Editor', extra='', status='proposed',
            anchors='\n- Roles: `role.user`, `role.admin`\n', suspect=''))
        # links holds a second requirement, met by no journey
        self.put('openspec/specs/m/links/spec.md', SPEC.format(
            slug='links', title='Links', extra='', status='proposed', anchors='', suspect='')
            + textwrap.dedent('''
                ### Requirement: A link expires
                `m.links.002` · **proposed** · links

                The system SHALL expire a link after a week.

                #### Scenario: an old link
                - **WHEN** a week has passed
                - **THEN** the link no longer opens
                '''))
        self.put('openspec/journeys/share.md', textwrap.dedent('''\
            ---
            id: journey.share
            type: journey
            title: Share a document
            role: role.user
            product: product.docs
            goal: I write a document and share it.
            capabilities: [cap.m.editor, cap.m.links]
            steps:
              - text: I write the document.
                requirements: [m.editor.001]
              - text: I copy its link.
                requirements: [m.links.001]
            ---
            # Share a document
            '''))
        graph, g = build_graph.build(self.repo)
        self.assertEqual(g.errors, [])
        view = GraphView(graph)
        m = summary.product_map(view, view.nodes['product.docs'])
        self.assertEqual(m['title'], 'Map')
        self.assertEqual([c['title'] for c in m['columns']],
                         ['Roles', 'Journeys', 'Requirements', 'Capabilities'])
        # the requirement stands apart
        self.assertEqual([r['id'] for r in m['apart']], ['m.links.002'])
        self.assertNotIn('m.links.002', [r['id'] for r in m['requirements']])
        self.assertNotIn('m.links.002', [k['to'] for k in m['links']])
        # the others in the order of the steps, each held by its capability
        self.assertEqual([r['id'] for r in m['requirements']], ['m.editor.001', 'm.links.001'])
        self.assertEqual([(k['from'], k['step']) for k in m['links'] if k['kind'] == 'meets'],
                         [('journey.share', 1), ('journey.share', 2)])
        self.assertIn({'from': 'm.links.001', 'to': 'cap.m.links', 'kind': 'held_by'}, m['links'])
        # every role, journey and capability of the product shows
        self.assertEqual(sorted(r['id'] for r in m['roles']), ['role.admin', 'role.user'])
        self.assertEqual([j['id'] for j in m['journeys']], ['journey.share'])
        self.assertEqual([c['id'] for c in m['capabilities']], ['cap.m.editor', 'cap.m.links'])
        self.assertIn({'from': 'role.user', 'to': 'journey.share', 'kind': 'performs'}, m['links'])
        # a role concerned by a capability no journey links: a dashed line
        self.assertEqual([(k['from'], k['to']) for k in m['links'] if k.get('dashed')],
                         [('role.admin', 'cap.m.editor')])
        # the product owner opens it by its name, Map
        code, out = run(['graph', '--repo', self.repo, '--quiet'])
        self.assertEqual(code, 0, out)
        code, out = run(['domains', 'map', 'docs', '--repo', self.repo])
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith('Map — Docs\n'), out)
        self.assertIn('Met by no journey\n  m.links.002  A link expires → Links', out)
        self.assertIn('Admin - - > Editor', out)


# Runs the script of the site against a stub DOM at a page, and prints the HTML of the page.
SITE_PAGE = r'''
const fs = require('fs');
const [html, hash] = process.argv.slice(1);
const page = fs.readFileSync(html, 'utf8');
const data = page.match(/<script type="application\/json" id="data">([\s\S]*?)<\/script>/)[1];
const script = page.match(/<script>\n("use strict";[\s\S]*?)<\/script>/)[1];
const els = {};
const el = id => els[id] = els[id] || {innerHTML: '', textContent: id === 'data' ? data : '',
                                       addEventListener() {}, scrollTop: 0};
global.document = {getElementById: el, querySelector: el, querySelectorAll: () => [], title: ''};
global.location = {hash};
global.window = {addEventListener() {}};
new Function(script)();
process.stdout.write(els.page.innerHTML);
'''


class TestSiteMap(ReviewCase):

    @unittest.skipUnless(NODE, 'node is not installed')
    def test_site_without_the_cockpit(self):
        # review.summary.010
        self.product()
        self.capability('editor')
        # links holds a second requirement, met by no journey
        self.put('openspec/specs/m/links/spec.md', SPEC.format(
            slug='links', title='Links', extra='', status='proposed', anchors='', suspect='')
            + textwrap.dedent('''
                ### Requirement: A link expires
                `m.links.002` · **proposed** · links

                The system SHALL expire a link after a week.

                #### Scenario: an old link
                - **WHEN** a week has passed
                - **THEN** the link no longer opens
                '''))
        self.put('openspec/journeys/share.md', textwrap.dedent('''\
            ---
            id: journey.share
            type: journey
            title: Share a document
            role: role.user
            product: product.docs
            goal: I write a document and share it.
            capabilities: [cap.m.editor, cap.m.links]
            steps:
              - text: I write the document.
                requirements: [m.editor.001]
              - text: I copy its link.
                requirements: [m.links.001]
            ---
            # Share a document
            '''))
        # no cockpit plugged in: the site as VS Code builds it, the graph then the site, no model
        code, out = run(['graph', '--repo', self.repo, '--quiet'])
        self.assertEqual(code, 0, out)
        code, out = run(['render', '--repo', self.repo, '--site', 'public', '--no-llm'])
        self.assertEqual(code, 0, out)
        site = os.path.join(self.repo, 'public', 'index.html')
        with open(site, encoding='utf-8') as fh:
            html = fh.read()
        # the site carries the map of the product, as defined
        data = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>',
                                    html, re.S).group(1))
        view = GraphView(sl.load_graph(self.repo))
        self.assertEqual(data['maps']['product.docs'],
                         json.loads(json.dumps(summary.product_map(view, view.nodes['product.docs']))))
        # the developer opens the map of the product, at the page VS Code opens
        page = subprocess.run([NODE, '-e', SITE_PAGE, site, '#/graph?product=product.docs'],
                              capture_output=True, text=True, check=True).stdout
        svg = page[page.index('<svg'):page.index('</svg>')]
        for title in ('Roles', 'Journeys', 'Requirements', 'Capabilities'):
            self.assertIn('>%s</text>' % title, svg)
        # the requirements each journey meets show, linked to it and to their capability
        for rid, cap in (('m.editor.001', 'cap.m.editor'), ('m.links.001', 'cap.m.links')):
            self.assertIn('class="node" data-id="%s"' % rid, svg)
            self.assertIn('data-a="journey.share" data-b="%s"' % rid, svg)
            self.assertIn('data-a="%s" data-b="%s"' % (rid, cap), svg)
        self.assertLess(svg.index('data-id="m.editor.001"'), svg.index('data-id="m.links.001"'))
        # those no journey meets stand apart, under their own title, linked to nothing
        self.assertIn('>Met by no journey</text>', svg)
        self.assertIn('class="node apart" data-id="m.links.002"', svg)
        self.assertNotIn('data-a="m.links.002"', svg)
        self.assertNotIn('data-b="m.links.002"', svg)


class TestProposal(ReviewCase):

    def setUp(self):
        super().setUp()
        self.product()
        for n in range(180):
            self.capability('part-%03d' % n)

    def answer(self, domains):
        caps = ['cap.m.part-%03d' % n for n in range(180)]
        per = 170 // domains + 1
        lines = ['domains:']
        for d in range(domains):
            lines += ['  - id: area-%d' % d, '    title: Area %d' % d,
                      '    description: What area %d does.' % d,
                      '    capabilities: [%s]' % ', '.join(caps[d * per:min((d + 1) * per, 170)])]
        lines.append('technical: [%s]' % ', '.join(caps[170:]))
        return '\n'.join(lines) + '\n'

    def ask(self, domains):
        code, out = run(['domains', 'propose', 'docs', '--delegate', '--repo', self.repo])
        self.assertEqual(code, 0, out)
        project = sl.configure(self.repo)
        _req, ans = __import__('delegate').request_paths(project, 'domains', 'product.docs', 'yml')
        with open(ans, 'w', encoding='utf-8') as fh:
            fh.write(self.answer(domains))
        return run(['domains', 'propose', 'docs', '--collect', '--repo', self.repo])

    def test_domains_of_a_large_front_end(self):
        # review.summary.004
        before = self.specs_digest()
        code, out = self.ask(9)
        self.assertEqual(code, 0, out)
        path = os.path.join(self.repo, '.diloom', 'domains', 'docs.yml')
        with open(path, encoding='utf-8') as fh:
            data = sl.load_yaml(fh.read())
        self.assertLessEqual(len(data['domains']), 9)
        self.assertEqual(len(data['technical']), 10)
        self.assertEqual(data['unplaced'], [])
        self.assertEqual(self.specs_digest(), before)

    def test_more_than_nine_domains_are_refused(self):
        code, out = self.ask(10)
        self.assertEqual(code, 1, out)
        self.assertIn('10 domains: at most 9', out)
        self.assertFalse(os.path.exists(os.path.join(self.repo, '.diloom', 'domains', 'docs.yml')))

    def test_accepted_proposal_is_applied(self):
        code, out = self.ask(9)
        self.assertEqual(code, 0, out)
        code, out = run(['domains', 'accept', 'docs', '--repo', self.repo])
        self.assertEqual(code, 0, out)
        fm = sl.read_front_matter(os.path.join(self.repo, 'openspec', 'products', 'docs.md'))
        self.assertEqual(len(fm['domains']), 9)
        self.assertEqual(fm['domains'][0]['description'], 'What area 0 does.')
        spec = os.path.join(self.repo, 'openspec', 'specs', 'm', '%s', 'spec.md')
        self.assertEqual(sl.read_front_matter(spec % 'part-000')['domain'], 'area-0')
        self.assertIs(sl.read_front_matter(spec % 'part-175')['technical'], True)
        _graph, g = build_graph.build(self.repo)
        self.assertEqual([e for e in g.errors if 'domain' in e], [])


if __name__ == '__main__':
    unittest.main()
