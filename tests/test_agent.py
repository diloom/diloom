"""The local agent: a ticket of a (fake) GitHub built by a (fake) assistant in a
worktree of its own, reviewed, then submitted or discarded. The repositories
and worktrees are real; the assistant is a small script playing its part."""
import contextlib
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'diloom'))
import agent  # noqa: E402
import connectors as cx  # noqa: E402

BODY = ('Build requested from Odoo by Ann Owner for the product **Shop**.\n\n## shop.orders.004: Delivery\n\n'
        'The system SHALL show the delivery date.\n\n<!-- diloom\nrequest: 3\nproduct: product.shop\n'
        'requirements: [shop.orders.004]\n-->')


class FakeGitHub:
    """Issues, comments and pull requests of team/shop, in memory."""

    def __init__(self):
        self.issues = {}
        self.pulls = []
        self.spec_pulls = []    # of team/shop-specs, the repository of the specs apart (agent.local.039)
        self.calls = []
        self.linked = True      # False: the forge links no pull request to the issue (another base than its default)
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, out):
                data = json.dumps(out).encode()
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _do(self):
                n = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                path = self.path.split('?')[0]
                fake.calls.append((self.command, self.path, body))
                if not (self.headers.get('Authorization') or '').startswith('Bearer '):
                    return self._send(401, {'message': 'Bad credentials'})
                if path == '/user':
                    return self._send(200, {'login': 'robin'})
                if path == '/repos/team/shop/issues' and self.command == 'GET':
                    return self._send(200, [dict(i, number=int(k)) for k, i in sorted(fake.issues.items())
                                            if i['state'] == 'open'])
                if path == '/repos/team/shop/issues' and self.command == 'POST':    # agent.local.026
                    number = max([int(k) for k in fake.issues] + [0]) + 1
                    fake.add(number, body['title'])
                    fake.issues[str(number)].update(body=body['body'], labels=[{'name': n} for n in body['labels']])
                    return self._send(201, {'number': number, 'html_url': fake.issues[str(number)]['html_url']})
                if path in ('/repos/team/shop/pulls', '/repos/team/shop-specs/pulls') and self.command == 'POST':
                    pulls = fake.pulls if path.split('/')[3] == 'shop' else fake.spec_pulls
                    pulls.append(dict(body, state='OPEN'))
                    return self._send(201, {'html_url': 'https://gh/team/%s/pull/%d' % (path.split('/')[3], len(pulls))})
                if path == '/graphql':      # the pull requests closing an issue
                    number = body['variables']['i']
                    nodes = [{'url': 'https://gh/team/shop/pull/%d' % (i + 1), 'state': p['state']}
                             for i, p in enumerate(fake.pulls)
                             if fake.linked and 'Closes #%s' % number in (p.get('body') or '')]
                    return self._send(200, {'data': {'repository': {'issue': {
                        'closedByPullRequestsReferences': {'nodes': nodes}}}}})
                parts = path.split('/')
                pulls = fake.spec_pulls if len(parts) > 3 and parts[3] == 'shop-specs' else fake.pulls
                if len(parts) == 6 and parts[4] == 'pulls' and self.command == 'PATCH':
                    pulls[int(parts[5]) - 1].update(body)
                    return self._send(200, {'html_url': 'https://gh/team/%s/pull/%s' % (parts[3], parts[5])})
                if len(parts) == 6 and parts[4] == 'pulls' and self.command == 'GET':
                    p = pulls[int(parts[5]) - 1]
                    return self._send(200, {'html_url': 'https://gh/team/%s/pull/%s' % (parts[3], parts[5]),
                                            'state': 'closed' if p['state'] != 'OPEN' else 'open', 'body': p.get('body'),
                                            'merged_at': '2026-12-05' if p['state'] == 'MERGED' else None})
                if len(parts) == 7 and parts[4] == 'issues' and parts[6] == 'comments' and pulls is fake.spec_pulls:
                    pulls[int(parts[5]) - 1].setdefault('comments', []).append(body['body'])    # agent.local.041
                    return self._send(201, {})
                if len(parts) >= 6 and parts[4] == 'issues':
                    issue = fake.issues.get(parts[5])
                    if issue is None:
                        return self._send(404, {'message': 'Not Found'})
                    if len(parts) == 7 and parts[6] == 'comments':
                        if self.command == 'GET':
                            return self._send(200, [{'body': c, 'created_at': str(i), 'user': {'type': 'User'}}
                                                    for i, c in enumerate(issue['comments'])])
                        issue['comments'].append(body['body'])
                        return self._send(201, {})
                    if self.command == 'PATCH':
                        if 'assignees' in body:
                            issue['assignees'] = [{'login': a} for a in body['assignees']]
                        issue['state'] = body.get('state', issue['state'])
                    return self._send(200, dict(issue, number=int(parts[5])))
                return self._send(404, {'message': 'Not Found'})

            do_GET = do_POST = do_PATCH = do_PUT = _do

        self.server = HTTPServer(('127.0.0.1', 0), Handler)
        self.url = 'http://127.0.0.1:%d' % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def add(self, number, title, assignee=None):
        self.issues[str(number)] = {'title': title, 'body': BODY, 'state': 'open', 'labels': [{'name': 'diloom'}],
                                    'html_url': 'https://gh/team/shop/issues/%d' % number, 'comments': [],
                                    'assignees': [{'login': assignee}] if assignee else []}

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


PROPOSALS = '''\
## rule: A public holiday moves the delivery date
- About: shop.orders.004
- Statement: The system SHALL move a delivery date falling on a public holiday
  to the next working day.
- Why: nothing is said of public holidays; an order could promise a delivery on Christmas.
- Evidence: shop.orders.004 and its scenarios name working days only.

## idea: No evidence given
- Why: dropped, it says nothing found

## feature: Not a kind
- Why: dropped
- Evidence: none

## wording: Say "delivered on"
- Why: clearer
- Evidence: the confirmation page

## contradiction: Two dates
- Why: two rules
- Evidence: shop.orders.001

## idea: A fourth one
- Why: too many
- Evidence: the limit
'''

AGENT = 'PROPOSALS = %r\n' % PROPOSALS + textwrap.dedent('''\
    import os, subprocess, sys, time
    prompt = sys.stdin.read()
    mode = os.environ.get('FAKE_AGENT', 'build')
    open('prompt.txt', 'w').write(prompt) if mode == 'keep-prompt' else None
    if mode == 'slow':
        time.sleep(30)
    if mode == 'fail':
        print('something broke'); sys.exit(3)
    if mode == 'question':
        open('.diloom-agent/question.md', 'w').write('shop.orders.004: may a delivery fall on a Sunday?')
        import json
        print(json.dumps({'type': 'result', 'subtype': 'success', 'duration_ms': 60000, 'num_turns': 9,
                          'total_cost_usd': 0.5, 'modelUsage': {
                              'claude-opus-5-5': {'inputTokens': 100, 'outputTokens': 2000,
                                                  'cacheReadInputTokens': 30000, 'cacheCreationInputTokens': 4000},
                              'claude-haiku-5-5': {'inputTokens': 50, 'outputTokens': 200,
                                                   'cacheReadInputTokens': 0, 'cacheCreationInputTokens': 0}},
                          **json.loads(os.environ.get('FAKE_RESULT') or '{}')}))
        sys.exit(0)
    if mode == 'nothing':
        sys.exit(0)
    if mode in ('installer', 'installer-guide-forgotten'):     # agent.local.058: the installer changed
        open('install.sh', 'a').write('pip install --user diloom\\n')
        if mode == 'installer' and '`docs/installation.md`' in prompt:
            open('docs/installation.md', 'a').write('It installs diloom for the user only.\\n')
        subprocess.run(['git', 'add', '-A', '.'], check=True)
        subprocess.run(['git', 'commit', '-qm', 'Install for the user', '--trailer',
                        'Diloom-Requirement: shop.orders.004'], check=True)
        open('.diloom-agent/summary.md', 'w').write('The installer installs for the user; docs/installation.md '
                                                    'updated.')
        sys.exit(0)
    if mode == 'review':     # agent.local.026: a rule the findings say only the code knows, proposed
        open(os.environ['FAKE_PROMPT'], 'w').write(prompt)
        rule = next((line for line in prompt.splitlines() if '100 items' in line), '')
        if rule:
            open('.diloom-agent/proposals.md', 'w').write(
                '## rule: An order holds at most 100 items\\n- About: cap.shop.orders\\n'
                '- Statement: The system SHALL refuse an order of more than 100 items.\\n'
                '- Why: the code refuses it and no requirement says so: nobody validated it.\\n'
                '- Evidence: ' + rule.lstrip('- ') + '\\n')
        open('.diloom-agent/summary.md', 'w').write('Reviewed the specs of Shop.')
        sys.exit(0)
    if mode in ('odoo-field', 'odoo-version-forgotten'):
        open('prompt.txt', 'w').write(prompt)
        open('shop/models/order.py', 'a').write("    delivery_date = fields.Date('Delivery date')\\n")
        if mode == 'odoo-field' and 'raise the version of that module in its `__manifest__.py`' in prompt:
            text = open('shop/__manifest__.py').read()
            open('shop/__manifest__.py', 'w').write(text.replace("'19.0.1.0.0'", "'19.0.1.1.0'"))
        subprocess.run(['git', 'add', 'shop'], check=True)
        subprocess.run(['git', 'commit', '-qm', 'Delivery date', '--trailer', 'Diloom-Requirement: shop.orders.004'],
                       check=True)
        open('.diloom-agent/summary.md', 'w').write('shop.orders.004: a delivery date on the order.')
        sys.exit(0)
    if mode == 'tests':     # agent.local.067: the tests of what is built, as the prompt says, no code changed
        open('prompt.txt', 'w').write(prompt)
        told = 'Change no code' in prompt and 'mark its test as expected to fail' in prompt
        open('test_delivery.py', 'w').write(
            'import unittest\\nfrom shop.delivery import delivery_date\\n\\n\\n'
            'class TestDelivery(unittest.TestCase):\\n\\n'
            '    def test_an_order_placed(self):\\n'
            '        self.assertEqual(delivery_date({"date": "2026-12-07"}), "2026-12-07")\\n\\n'
            + ('    @unittest.expectedFailure     # defect: a delivery may fall on a Sunday\\n' if told else '')
            + '    def test_a_delivery_on_a_sunday(self):\\n'
            '        self.assertNotEqual(delivery_date({"date": "2026-12-06"}), "2026-12-06")\\n')
        if not told:
            open('shop/delivery.py', 'a').write('# moved off Sundays\\n')
        subprocess.run(['git', 'add', 'test_delivery.py', 'shop'], check=True)
        subprocess.run(['git', 'commit', '-qm', 'Tests of the delivery date', '--trailer',
                        'Diloom-Requirement: shop.orders.004'], check=True)
        open('.diloom-agent/summary.md', 'w').write(
            'shop.orders.004: test_an_order_placed passes; defect: test_a_delivery_on_a_sunday expected to fail, '
            'delivery_date keeps a Sunday.')
        open('.diloom-agent/product.md', 'w').write(
            'shop.orders.004 Delivery: defect, a delivery may still fall on a Sunday (scenario "a delivery on a '
            'Sunday"); it is not fixed by this ticket.')
        sys.exit(0)
    if mode == 'draft':     # agent.local.068: the rewording in the form of the ticket, from the specs read
        open(os.environ['FAKE_PROMPT'], 'w').write(prompt)
        rule = open(os.path.join(os.environ['DILOOM_SPEC_ROOT'], 'openspec', 'specs', 'contracts', 'spec.md')).read()
        open('.diloom-agent/draft.md', 'w').write(
            '**Title:** An ambiguous ISIN is reported\\n\\n'
            '**Statement:** When an ISIN matches several contracts, the system SHALL pick none of them and SHALL '
            'report the ISIN as ambiguous.\\n\\n'
            '**Examples:**\\n- GIVEN an ISIN matching two contracts WHEN it is read THEN no contract is picked and '
            'the ISIN is reported as ambiguous\\n\\n'
            'It rewords: ' + rule.splitlines()[0] + '\\n')
        open('.diloom-agent/summary.md', 'w').write('Read contracts.isin.003.')
        open('reworded.md', 'w').write('left in the worktree\\n')
        import json
        print(json.dumps({'type': 'result', 'subtype': 'success', 'duration_ms': 30000, 'num_turns': 4,
                          'total_cost_usd': 0.2}))
        sys.exit(0)
    import json
    print(json.dumps({'type': 'system', 'subtype': 'init', 'session_id': 'sess-42', 'model': 'claude-opus-5-5[1m]'}))
    print(json.dumps({'type': 'assistant', 'message': {'content': [
        {'type': 'tool_use', 'name': 'Read', 'input': {'file_path': 'README.md'}},
        {'type': 'tool_use', 'name': 'Write', 'input': {'file_path': 'shop/delivery.py'}},
        {'type': 'tool_use', 'name': 'Bash', 'input': {'command': 'git commit'}}]}}))
    os.makedirs('shop', exist_ok=True)
    open('shop/delivery.py', 'a').write('def delivery_date(order):\\n    return order.date\\n')
    open('test_delivery.py', 'w').write('def test_delivery():\\n    assert True\\n')
    if mode == 'no-scenario':
        os.makedirs('openspec/specs/shop/orders', exist_ok=True)
        open('openspec/specs/shop/orders/spec.md', 'w').write(
            '---\\nid: cap.shop.orders\\ntype: capability\\nmodule: shop\\ntitle: Orders\\n---\\n# Orders\\n\\n'
            '## Requirements\\n\\n### Requirement: Delivery\\n`shop.orders.004` \\u00b7 **confirmed** \\u00b7 delivery\\n\\n'
            'The system SHALL show the delivery date.\\n\\n- Code: `shop/delivery.py::delivery_date`\\n'
            '- Tests: `test_delivery.py::test_delivery`\\n')
        subprocess.run(['git', 'add', 'openspec'], check=True)
    subprocess.run(['git', 'add', 'shop/delivery.py', 'test_delivery.py'], check=True)
    subprocess.run(['git', 'commit', '-qm', 'Delivery date', '--trailer', 'Diloom-Requirement: shop.orders.004'], check=True)
    if mode == 'specs':     # the specs apart, in the second worktree of the run (agent.local.038)
        open('prompt.txt', 'w').write(prompt)
        specs = os.environ['DILOOM_SPEC_ROOT']
        open(os.path.join(specs, 'openspec', 'notes.md'), 'w').write('shop.orders.004 anchored\\n')
        subprocess.run(['git', '-C', specs, 'add', 'openspec/notes.md'], check=True)
        subprocess.run(['git', '-C', specs, 'commit', '-qm', 'Anchors of the delivery date'], check=True)
    open('.diloom-agent/summary.md', 'w').write('shop.orders.004: delivery_date, tested by test_delivery.')
    open('.diloom-agent/product.md', 'w').write('shop.orders.004 Delivery: an order now shows its delivery date; '
                                                'place an order and read it on the confirmation.')
    if mode == 'propose':
        open('.diloom-agent/proposals.md', 'w').write(PROPOSALS)
    usage = {'usage': {'input_tokens': 10, 'output_tokens': 1000, 'cache_read_input_tokens': 20000,
                       'cache_creation_input_tokens': 3000}} if os.environ.get('FAKE_USAGE') else {}
    print(json.dumps(dict({'type': 'result', 'subtype': 'success', 'duration_ms': 196000, 'num_turns': 39,
                           'total_cost_usd': 1.25}, **usage, **json.loads(os.environ.get('FAKE_RESULT') or '{}'))))
    ''')


def git(cwd, *args):
    return subprocess.run(['git', '-C', cwd] + list(args), check=True, capture_output=True, text=True).stdout.strip()


class TestAgent(unittest.TestCase):

    def setUp(self):
        self.gh = FakeGitHub()
        self.addCleanup(self.gh.stop)
        self.tmp = tempfile.mkdtemp(prefix='diloom-agent-')
        src = os.path.join(self.tmp, 'src')
        os.makedirs(os.path.join(src, 'openspec'))
        with open(os.path.join(src, 'openspec', 'config.yaml'), 'w') as fh:
            fh.write('language: English\nconnectors:\n  code_host: github\n  code_host_url: %s\n'
                     '  code_host_repo: team/shop\n' % self.gh.url)
        with open(os.path.join(src, 'README.md'), 'w') as fh:
            fh.write('shop\n')
        env = {'GIT_AUTHOR_NAME': 'Dev', 'GIT_AUTHOR_EMAIL': 'dev@example.com',
               'GIT_COMMITTER_NAME': 'Dev', 'GIT_COMMITTER_EMAIL': 'dev@example.com'}
        p = mock.patch.dict(os.environ, dict(env, DILOOM_CODE_HOST_TOKEN='tok', DILOOM_CODE_HOST_URL=self.gh.url,
                                             DILOOM_AGENT_WORKTREES=os.path.join(self.tmp, 'worktrees'),
                                             FAKE_AGENT='build'))
        p.start()
        self.addCleanup(p.stop)
        for k in ('SPEC_FORGE', 'GITHUB_TOKEN', 'GITHUB_ACTIONS', 'GITLAB_CI', 'DILOOM_AGENT_COMMAND',
                  'DILOOM_AGENT_SUBMIT', 'DILOOM_AGENT_BASE'):     # set when the tests run in a run of the agent
            os.environ.pop(k, None)
        g = mock.patch.object(agent, '_gh_token', return_value='')
        g.start()
        self.addCleanup(g.stop)
        subprocess.run(['git', 'init', '-q', '-b', 'main', src], check=True)
        git(src, 'add', '-A')
        git(src, 'commit', '-qm', 'shop')
        self.bare = os.path.join(self.tmp, 'shop.git')
        subprocess.run(['git', 'clone', '-q', '--bare', src, self.bare], check=True)
        self.repo = os.path.join(self.tmp, 'dev')
        subprocess.run(['git', 'clone', '-q', self.bare, self.repo], check=True)
        git(self.repo, 'config', 'user.name', 'Robin Dev')
        git(self.repo, 'config', 'user.email', 'dev@example.com')
        self.script = os.path.join(self.tmp, 'fake_agent.py')
        with open(self.script, 'w') as fh:
            fh.write(AGENT)
        self.cmd = [sys.executable, self.script]

    def run_agent(self, ref='12', **kw):
        return agent.run(self.repo, self.repo, ref, kw.pop('command', self.cmd), **kw)

    def test_the_tickets_waiting(self):
        """agent.local.001: open, labelled diloom, taken by nobody; with their kind of work and requirements."""
        self.gh.add(12, '[Shop] Delivery')
        self.gh.add(13, '[Shop] Taken', assignee='marc')
        out = agent.queue(self.repo, self.repo)
        self.assertEqual(out['tickets'], [{'ref': '12', 'title': '[Shop] Delivery', 'url': 'https://gh/team/shop/issues/12',
                                           'kind': 'build', 'requirements': ['shop.orders.004'], 'product': 'product.shop',
                                           'resume': False, 'why': ''}])
        self.assertIn('labels=diloom&assignee=none', self.gh.calls[0][1])

    def test_the_kind_of_work_of_the_tickets_waiting(self):
        """agent.local.001: the kind its block asks, build when it says none, an unknown one as it is written."""
        self.gh.add(12, '[Shop] Delivery')
        self.gh.add(14, '[Shop] Wrong date')
        self.gh.issues['14']['body'] = BODY.replace('requirements:', 'kind: fix\nrequirements:')
        self.gh.add(15, '[Shop] Newer cockpit')
        self.gh.issues['15']['body'] = BODY.replace('requirements:', 'kind: rewrite\nrequirements:')
        out = agent.queue(self.repo, self.repo)
        self.assertEqual({t['ref']: t['kind'] for t in out['tickets']}, {'12': 'build', '14': 'fix', '15': 'rewrite'})

    def test_no_tracker_no_queue(self):
        with open(os.path.join(self.repo, 'openspec', 'config.yaml'), 'w') as fh:
            fh.write('language: English\n')
        with self.assertRaisesRegex(cx.ConnectorError, 'no tracker'):
            agent.queue(self.repo, self.repo)

    def test_a_run_built_ready_for_review(self):
        """agent.local.002 to 005, 011: taken, its own worktree, committed, nothing pushed."""
        self.gh.add(12, '[Shop] Delivery')
        with open(os.path.join(self.repo, 'README.md'), 'a') as fh:
            fh.write('work in progress\n')
        os.environ['FAKE_AGENT'] = 'keep-prompt'
        run = self.run_agent()
        self.assertEqual(run['state'], 'ready', run.get('reason'))
        issue = self.gh.issues['12']
        self.assertEqual(issue['assignees'], [{'login': 'robin'}])
        self.assertIn('Taken by the diloom agent of Robin Dev', issue['comments'][0])
        self.assertEqual(cx.read_block(issue['comments'][0]), {'event': 'taken'}, 'agent.local.013: signed')
        self.assertEqual(run['branch'], 'build/12-shop-delivery')
        self.assertNotEqual(os.path.realpath(run['worktree']), os.path.realpath(self.repo))
        self.assertEqual(git(self.repo, 'status', '--porcelain'), 'M README.md', 'the checkout untouched')
        self.assertEqual(git(self.repo, 'rev-parse', '--abbrev-ref', 'HEAD'), 'main')
        self.assertEqual([c.split(' ', 1)[1] for c in run['commits']], ['Delivery date'])
        self.assertEqual(sorted(run['files']), ['shop/delivery.py', 'test_delivery.py'])
        self.assertIn('tested by test_delivery', run['summary'])
        self.assertIn('read it on the confirmation', run['product'], 'agent.local.020: the report for the owner')
        rep = run['report']     # agent.local.021
        self.assertEqual((rep['agent'], rep['model'], rep['session'], rep['seconds'], rep['turns'], rep['cost_usd']),
                         ('Claude Code', 'claude-opus-5-5', 'sess-42', 196, 39, 1.25))
        self.assertEqual((rep['read'], rep['edited'], rep['commands']), (['README.md'], ['shop/delivery.py'], 1))
        self.assertEqual(agent.report_text(rep), 'Built by Claude Code (claude-opus-5-5), session sess-42, in 3 min 16 s, '
                         '39 turns, about 1.25 USD of tokens, 1 files read, 1 edited, 1 commands run.')
        message = git(run['worktree'], 'log', '-1', '--format=%B')     # agent.local.022
        for trailer in ('Diloom-Requirement: shop.orders.004', 'Diloom-Agent: Claude Code',
                        'Diloom-Model: claude-opus-5-5', 'Diloom-Session: sess-42', 'Diloom-Ticket: 12'):
            self.assertIn(trailer, message)
        self.assertEqual(len(run['commits']), 1)
        self.assertEqual(git(self.bare, 'branch', '--list', 'build/*'), '', 'nothing pushed')
        with open(os.path.join(run['worktree'], 'prompt.txt')) as fh:
            prompt = fh.read()
        for text in ('ticket 12 of GitHub', 'Do not assign it, comment on it, push', '<!-- diloom',
                     'How to build a requested ticket', '.diloom-agent/summary.md', '.diloom-agent/product.md',
                     'at most 3 improvements', '.diloom-agent/proposals.md'):
            self.assertIn(text, prompt)
        self.assertEqual(agent.all_runs(self.repo)[0]['state'], 'ready')
        self.assertIn('## The kind of work: build\n\nThis ticket asks to build new requirements.', prompt,
                      'agent.local.018: no kind in the block, a build')

    def test_a_defect(self):
        """agent.local.018: a ticket asking to fix a delivery date that falls on a Sunday; the assistant is told to
        write first a test failing on that defect, then the fix."""
        self.gh.add(12, '[Shop] Fix: a delivery on a Sunday')
        self.gh.issues['12']['body'] = BODY.replace('The system SHALL show the delivery date.',
                                                    'A delivery date falls on a Sunday; it must not.') \
            .replace('requirements:', 'kind: fix\nrequirements:')
        os.environ['FAKE_AGENT'] = 'keep-prompt'
        run = self.run_agent()
        self.assertEqual(run['state'], 'ready', run.get('reason'))
        with open(os.path.join(run['worktree'], 'prompt.txt')) as fh:
            prompt = fh.read()
        self.assertIn('## The kind of work: fix\n\nThis ticket asks to fix a defect against a requirement.', prompt)
        method = prompt[prompt.index('## The kind of work'):prompt.index('## The ticket')]
        self.assertLess(method.index('First write a test that shows the defect'), method.index('Then fix the code'))
        self.assertIn('fails on the code as it is', method)
        self.assertNotIn('bring the code in line', method)

    def test_the_kinds_of_work(self):
        """agent.local.018: an update is told to read what changed; a kind diloom does not know is refused before the
        ticket is taken."""
        ticket = {'ref': '12', 'title': 't', 'body': BODY.replace('requirements:', 'kind: update\nrequirements:')}
        text = agent.prompt(ticket, 'github', 'build/12', 'main')
        self.assertIn('This ticket asks to bring the code in line with requirements that changed.', text)
        self.assertIn('the history of their spec', text)
        self.gh.add(12, '[Shop] Delivery')
        self.gh.issues['12']['body'] = BODY.replace('requirements:', 'kind: rewrite\nrequirements:')
        with self.assertRaisesRegex(agent.AgentError, r'kind of work diloom does not know \(rewrite\): one of build, '
                                                      r'update, fix'):
            self.run_agent()
        self.assertEqual(self.gh.issues['12']['assignees'], [], 'not taken')
        self.assertEqual(self.gh.issues['12']['comments'], [])

    def test_a_scenario_the_code_does_not_meet(self):
        """agent.local.067: a ticket asking for the tests of a requirement whose second scenario the code does not
        meet; the assistant is told to change no code, the test of that scenario is marked as expected to fail, and
        the report names the defect."""
        os.makedirs(os.path.join(self.repo, 'shop'))
        with open(os.path.join(self.repo, 'shop', '__init__.py'), 'w') as fh:
            fh.write('')
        with open(os.path.join(self.repo, 'shop', 'delivery.py'), 'w') as fh:
            fh.write('def delivery_date(order):\n    return order["date"]\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'Delivery date')
        git(self.repo, 'push', '-q', 'origin', 'main')
        self.gh.add(12, '[Shop] Tests: Delivery')
        self.gh.issues['12']['body'] = BODY.replace(
            'The system SHALL show the delivery date.',
            'The system SHALL show the delivery date, never on a Sunday.\n\n**Scenario: an order placed**\n\n'
            '**Scenario: a delivery on a Sunday**').replace('requirements:', 'kind: tests\nrequirements:')
        os.environ['FAKE_AGENT'] = 'tests'
        run = self.run_agent()
        self.assertEqual(run['state'], 'ready', run.get('reason'))
        with open(os.path.join(run['worktree'], 'prompt.txt')) as fh:
            prompt = fh.read()
        method = prompt[prompt.index('## The kind of work'):prompt.index('## The ticket')]
        self.assertIn('## The kind of work: tests\n\nThis ticket asks to write the tests of requirements already built.',
                      method)
        self.assertIn('against the code as it is', method)
        self.assertIn('Change no code', method)
        self.assertIn('reported, not fixed', method)
        changed = git(run['worktree'], 'diff', '--name-only', 'origin/main', 'HEAD').split()
        self.assertEqual(changed, ['test_delivery.py'], 'no code changed')
        with open(os.path.join(run['worktree'], 'test_delivery.py')) as fh:
            tests = fh.read()
        self.assertIn('@unittest.expectedFailure     # defect: a delivery may fall on a Sunday\n'
                      '    def test_a_delivery_on_a_sunday', tests, 'the test of the second scenario expected to fail')
        out = subprocess.run([sys.executable, '-m', 'unittest', 'test_delivery'], cwd=run['worktree'],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn('expected failures=1', out.stderr)
        self.assertIn('defect', run['summary'])
        self.assertIn('defect, a delivery may still fall on a Sunday', run['product'], 'the report names the defect')

    def test_a_rewording_drafted_by_the_agent(self):
        """agent.local.068: a ticket of kind draft asking to reword "Ambiguous ISIN returns the first candidate"; the
        agent reads the specs, a signed comment on the ticket gives the new title, statement and examples in the form
        of the ticket, and no branch, commit or change request is made."""
        os.makedirs(os.path.join(self.repo, 'openspec', 'specs', 'contracts'))
        with open(os.path.join(self.repo, 'openspec', 'specs', 'contracts', 'spec.md'), 'w') as fh:
            fh.write('### Requirement: Ambiguous ISIN returns the first candidate\n`contracts.isin.003`\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'Contracts')
        git(self.repo, 'push', '-q', 'origin', 'main')
        self.gh.add(12, '[Shop] Reword: Ambiguous ISIN returns the first candidate')
        self.gh.issues['12']['body'] = (
            'Reword "Ambiguous ISIN returns the first candidate" as "an ambiguous ISIN must not pick a contract, it '
            'must be reported".\n\nGive its new **Title:**, **Statement:** and **Examples:**.\n\n'
            '<!-- diloom\nrequest: 4\nproduct: product.shop\nkind: draft\nrequirements: [contracts.isin.003]\n-->')
        branches = git(self.repo, 'branch', '--list')
        head = git(self.repo, 'rev-parse', 'HEAD')
        os.environ.update(FAKE_AGENT='draft', FAKE_PROMPT=os.path.join(self.tmp, 'prompt.txt'))
        run = self.run_agent(auto=True)
        self.assertEqual(run['state'], 'drafted', run.get('reason'))
        with open(os.environ['FAKE_PROMPT']) as fh:
            prompt = fh.read()
        self.assertIn('## The kind of work: draft\n\nThis ticket asks a draft', prompt)
        self.assertIn('Read the specs of the product first', prompt)
        self.assertIn('in the form the ticket gives', prompt)
        self.assertIn('Change no code and no specs, commit nothing', prompt)
        self.assertIn('Reword "Ambiguous ISIN returns the first candidate"', prompt, 'the ticket given')
        comments = self.gh.issues['12']['comments']
        self.assertEqual([cx.read_block(c)['event'] for c in comments], ['taken', 'draft'])
        said = comments[-1]
        self.assertIn('Draft from the diloom agent of Robin Dev', said)
        for part in ('**Title:** An ambiguous ISIN is reported', '**Statement:** When an ISIN matches several',
                     '**Examples:**\n- GIVEN an ISIN matching two contracts',
                     'It rewords: ### Requirement: Ambiguous ISIN returns the first candidate'):
            self.assertIn(part, said)
        self.assertEqual(cx.read_block(said)['cost_usd'], '0.2', 'signed with what it cost')
        self.assertEqual(git(self.repo, 'branch', '--list'), branches, 'no branch')
        self.assertEqual(git(self.repo, 'rev-parse', 'HEAD'), head, 'no commit')
        self.assertEqual(git(self.bare, 'branch', '--list', 'build/*'), '', 'nothing pushed')
        self.assertEqual(self.gh.pulls, [], 'no change request, even with the automatic submission')
        self.assertEqual((run['branch'], run['commits'], run['files'], run['worktree']), ('', [], [], ''))
        self.assertFalse(os.path.exists(agent.worktree_of(self.repo, '12')), 'nothing left of the run')
        self.assertEqual(git(self.repo, 'status', '--porcelain'), '', 'the checkout untouched')
        self.assertEqual(agent.all_runs(self.repo)[0]['state'], 'drafted')

    def test_a_ticket_asks_a_kind_of_work_diloom_does_not_know(self):
        """agent.local.028: a ticket whose block asks to rewrite is refused, naming build, update and fix; the ticket is
        not taken, no worktree nor run is left behind."""
        self.gh.add(12, '[Shop] Delivery')
        self.gh.issues['12']['body'] = BODY.replace('requirements:', 'kind: rewrite\nrequirements:')
        with self.assertRaises(agent.AgentError) as refused:
            self.run_agent()
        self.assertIn('ticket 12 asks a kind of work diloom does not know (rewrite)', str(refused.exception))
        self.assertTrue(str(refused.exception).endswith('one of build, update, fix, tests, draft'),
                        str(refused.exception))
        self.assertEqual(self.gh.issues['12']['assignees'], [], 'not taken')
        self.assertEqual(self.gh.issues['12']['comments'], [])
        self.assertFalse(os.path.exists(agent.worktree_of(self.repo, '12')))
        self.assertEqual(agent.all_runs(self.repo), [])

    def test_a_rule_nobody_wrote(self):
        """agent.local.025: the run proposes a rule for public holidays on the ticket; the change request holds only
        what the ticket asked."""
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_AGENT'] = 'propose'
        run = self.run_agent()
        self.assertEqual(run['state'], 'ready', run.get('reason'))
        said = [c for c in self.gh.issues['12']['comments'] if cx.read_block(c).get('event') == 'proposal']
        self.assertEqual([cx.read_block(c)['kind'] for c in said], ['rule', 'wording', 'contradiction'],
                         'at most three, each of a known kind with why and evidence')
        holiday = cx.read_block(said[0])
        self.assertEqual((holiday['title'], holiday['about']), ('A public holiday moves the delivery date',
                                                                'shop.orders.004'))
        self.assertIn('next working day', holiday['statement'])
        self.assertIn('Why: nothing is said of public holidays', said[0])
        self.assertIn('Evidence: shop.orders.004 and its scenarios', said[0])
        self.assertIn('a missing rule', said[0])
        self.assertIn('the product owner decides', said[0])
        self.assertEqual([p['title'] for p in run['proposals']][0], 'A public holiday moves the delivery date')
        self.assertEqual(sorted(run['files']), ['shop/delivery.py', 'test_delivery.py'], 'nothing of it built')
        agent.submit(self.repo, self.repo, '12')
        body = self.gh.pulls[0]['body']
        self.assertNotIn('holiday', body.lower(), 'the change request holds only what the ticket asked')
        self.assertIn('read it on the confirmation', body)
        self.assertNotIn('holiday', self.gh.issues['12']['comments'][-1].lower(), 'nor the built summary')
        record = dict(run, proposals=run['proposals'][:1])      # posted already: never twice
        before = len(self.gh.issues['12']['comments'])
        agent.post_proposals(cx.tracker(agent.tools(self.repo, self.repo)), record, agent.proposals(PROPOSALS))
        self.assertEqual(len(self.gh.issues['12']['comments']) - before, 2)
        self.assertEqual(len(record['proposals']), 3)

    def _shop_to_review(self, extra=''):
        """agent.local.026: the Odoo module `shop`, whose code refuses orders above 100 items, a product and specs
        that say nothing of it; `extra`, more requirements in the spec. On the base branch."""
        self._odoo_module()
        files = {
            'shop/models/order.py': (
                'from odoo import api, fields, models\nfrom odoo.exceptions import ValidationError\n\n\n'
                'class Order(models.Model):\n    _name = "shop.order"\n\n    quantity = fields.Integer()\n\n'
                '    def confirm(self):\n        return True\n\n'
                "    @api.constrains('quantity')\n    def _check_quantity(self):\n        for order in self:\n"
                '            if order.quantity > 100:\n'
                '                raise ValidationError("An order cannot hold more than 100 items.")\n'),
            'openspec/products/shop.md': (
                '---\nid: product.shop\ntype: product\ntitle: Shop\nstatus: draft\nmodules: [shop]\nindicators:\n'
                '  - id: validated\n    title: "Requirements validated"\n    objective: 1\n    measure: validated\n'
                '    target: ">= 90"\n---\n# Shop\n\n## Vision\n\nSell.\n\n## Objectives\n\n'
                '- The owner validates the rules of the shop.\n'),
            'openspec/specs/shop/orders/spec.md': (
                '---\nid: cap.shop.orders\ntype: capability\nmodule: shop\ntitle: Orders\n---\n# Orders\n\n'
                '## Purpose\n\nThe orders of the shop.\n\n## Requirements\n\n'
                '### Requirement: An order is confirmed\n`shop.orders.001` · **assumed** · orders\n\n'
                'The system SHALL confirm an order.\n\n- Code: `models/order.py::Order.confirm`\n\n'
                '#### Scenario: Confirmed\n- **GIVEN** an order\n- **WHEN** it is confirmed\n'
                '- **THEN** it is confirmed\n' + extra)}
        for path, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(self.repo, path)), exist_ok=True)
            with open(os.path.join(self.repo, path), 'w') as fh:
                fh.write(text)
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'the shop, its specs')
        git(self.repo, 'push', '-q', 'origin', 'main')

    def test_a_rule_only_the_code_knows(self):
        """agent.local.026: the code refuses orders above 100 items, which no requirement states; its agent
        reviews the specs, and the product owner receives a proposal of that rule, with the code as evidence."""
        self._shop_to_review()
        self.gh.add(12, '[Shop] Delivery')
        os.environ.update(FAKE_AGENT='review', FAKE_PROMPT=os.path.join(self.tmp, 'prompt.txt'))
        head = git(self.repo, 'rev-parse', 'HEAD')
        out = agent.review(self.repo, self.repo, 'shop', self.cmd)
        self.assertEqual(out['state'], 'done', out['reason'])
        unstated = out['findings']['unstated']
        self.assertEqual([f['anchor'] for f in unstated if f['kind'] == 'constraint'],
                         ['shop/models/order.py::Order._check_quantity'], 'the rule no requirement anchors')
        self.assertIn('100 items', unstated[[f['kind'] for f in unstated].index('constraint')]['text'])
        with open(os.environ['FAKE_PROMPT']) as fh:
            prompt = fh.read()
        self.assertIn('### Rules the code applies that no spec states', prompt)
        self.assertIn('`shop/models/order.py::Order._check_quantity` (constraint)', prompt)
        self.assertNotIn('Order.confirm`', prompt, 'a rule a requirement states is no finding')
        ticket = self.gh.issues[out['ticket']]
        self.assertEqual(cx.read_block(ticket['body']), {'kind': 'review', 'product': 'product.shop'})
        self.assertEqual(ticket['assignees'], [{'login': 'robin'}], 'taken: no agent builds it')
        said = [c for c in ticket['comments'] if cx.read_block(c).get('event') == 'proposal']
        self.assertEqual(len(said), 1)
        rule = cx.read_block(said[0])
        self.assertEqual((rule['kind'], rule['title']), ('rule', 'An order holds at most 100 items'))
        self.assertIn('shop/models/order.py::Order._check_quantity', rule['evidence'], 'the code as evidence')
        self.assertIn('more than 100 items', rule['evidence'])
        self.assertIn('reviewing the specs of Shop (a missing rule)', said[0])
        self.assertIn('the product owner decides', said[0])
        self.assertEqual(self.gh.issues['12']['comments'], [], 'no other ticket told')
        self.assertEqual([t['ref'] for t in agent.queue(self.repo, self.repo)['tickets']], ['12'])
        self.assertEqual(git(self.repo, 'rev-parse', 'HEAD'), head)
        self.assertEqual(git(self.repo, 'status', '--porcelain'), '', 'the checkout of the developer untouched')
        self.assertFalse(os.path.exists(agent.worktree_of(self.repo, 'review-shop')), 'its worktree removed')
        self.assertNotIn('review', git(self.repo, 'branch', '--list'))

    def test_what_a_review_starts_from(self):
        """agent.local.026: the contradictions, the requirements no test verifies, the drift and the objectives
        behind target; nothing proposed, no ticket; no tracker, no review."""
        self._shop_to_review(
            '\n### Requirement: An order is paid before delivery\n`shop.orders.002` · **contradictory** · '
            'orders\n\nThe system SHALL deliver an order once paid.\n\n- Code: `models/order.py::Order.confirm`\n'
            '- Contradiction: the code delivers before the payment, the docs after.\n'
            '- Suspect: models/order.py:10 confirms an order never paid.\n\n'
            '#### Scenario: Paid\n- **GIVEN** an order paid\n- **WHEN** it is delivered\n- **THEN** it is\n'
            '\n### Requirement: An order is cancelled\n`shop.orders.003` · **assumed** · orders\n\n'
            'The system SHALL cancel an order.\n\n- Code: `models/order.py::Order.cancel`\n\n'
            '#### Scenario: Cancelled\n- **GIVEN** an order\n- **WHEN** it is cancelled\n- **THEN** it is\n'
            '\n### Requirement: A gift wrap\n`shop.orders.004` · **proposed** · orders\n\n'
            'The system SHALL wrap a gift.\n\n'
            '#### Scenario: Wrapped\n- **GIVEN** a gift\n- **WHEN** it is ordered\n- **THEN** it is wrapped\n')
        found = agent.findings(self.repo, self.repo, 'product.shop')
        self.assertEqual([(f['id'], f['contradiction']) for f in found['contradictions']],
                         [('shop.orders.002', ['the code delivers before the payment, the docs after.'])])
        self.assertEqual([f['id'] for f in found['untested']], ['shop.orders.001', 'shop.orders.002',
                                                                'shop.orders.003'], 'built, no test; not the proposed')
        self.assertEqual([(f['id'], f['why']) for f in found['drift']],
                         [('shop.orders.002', ['the code may no longer meet it: models/order.py:10 confirms an order '
                                               'never paid.']),
                          ('shop.orders.003', ['its code anchors no longer resolve'])])
        self.assertEqual(found['behind'], [{'objective': 1, 'text': 'The owner validates the rules of the shop.',
                                            'indicator': 'Requirements validated', 'value': 0, 'target': '>= 90'}])
        text = '\n'.join(agent.findings_text(found))
        self.assertIn('- Objective 1, The owner validates the rules of the shop.: Requirements validated is 0, '
                      'target >= 90', text)
        with self.assertRaisesRegex(cx.ConnectorError, 'no product nowhere here: one of product.shop'):
            agent.findings(self.repo, self.repo, 'nowhere')
        os.environ.update(FAKE_AGENT='nothing')
        out = agent.review(self.repo, self.repo, 'shop', self.cmd)
        self.assertEqual((out['state'], out['proposals'], out['ticket']), ('done', [], ''))
        self.assertEqual(self.gh.issues, {}, 'nothing proposed, no ticket')
        with open(os.path.join(self.repo, 'openspec', 'config.yaml'), 'w') as fh:
            fh.write('profile: odoo\nlanguage: English\n')
        with self.assertRaisesRegex(cx.ConnectorError, 'no tracker'):
            agent.review(self.repo, self.repo, 'shop', self.cmd)

    def test_the_base_branch_of_the_project(self):
        """agent.local.019: built from the series the project names, the change request aimed at it."""
        git(self.repo, 'checkout', '-q', '-b', '19.0')
        with open(os.path.join(self.repo, 'SERIES'), 'w') as fh:
            fh.write('19.0\n')
        git(self.repo, 'add', 'SERIES')
        git(self.repo, 'commit', '-qm', 'the 19.0 series')
        git(self.repo, 'push', '-q', 'origin', '19.0')
        git(self.repo, 'checkout', '-q', 'main')
        with open(os.path.join(self.repo, 'openspec', 'config.yaml'), 'a') as fh:
            fh.write('agent:\n  base: 19.0\n')
        self.gh.add(12, '[Shop] Delivery')
        run = self.run_agent()
        self.assertEqual(run['state'], 'ready', run.get('reason'))
        self.assertEqual(run['base'], '19.0')
        self.assertTrue(os.path.exists(os.path.join(run['worktree'], 'SERIES')), 'started from the series')
        agent.submit(self.repo, self.repo, '12')
        self.assertEqual(self.gh.pulls[0]['base'], '19.0')
        with mock.patch.dict(os.environ, {'DILOOM_AGENT_BASE': '18.0'}):
            with self.assertRaisesRegex(cx.ConnectorError, 'base branch 18.0'):
                agent.default_base(self.repo, self.repo)
        self.assertEqual(agent.default_base(os.path.join(self.tmp, 'src')), ('main', 'main'), 'no origin: the current one')

    def test_the_tokens_of_the_developer_clis(self):
        """On the developer's machine only: gh for GitHub, glab for GitLab, never over a token given."""
        with open(os.path.join(self.repo, 'openspec', 'config.yaml'), 'w') as fh:
            fh.write('language: English\nconnectors:\n  code_host: gitlab\n  code_host_url: https://gitlab.example.com\n'
                     '  code_host_repo: team/shop\n')
        os.environ.pop('DILOOM_CODE_HOST_TOKEN')
        os.environ.pop('DILOOM_CODE_HOST_URL')
        git(self.repo, 'remote', 'set-url', 'origin', 'git@gitlab.example.com:team/shop.git')
        with mock.patch.object(agent, '_glab_token', return_value='glpat-dev') as glab:
            s = agent.tools(self.repo, self.repo)
        glab.assert_called_with('gitlab.example.com')
        self.assertEqual((s['code_host']['token'], s['tracker']['token']), ('glpat-dev', 'glpat-dev'))
        os.environ['DILOOM_CODE_HOST_TOKEN'] = 'given'
        with mock.patch.object(agent, '_glab_token', return_value='glpat-dev') as glab:
            self.assertEqual(agent.tools(self.repo, self.repo)['code_host']['token'], 'given')
        glab.assert_not_called()

    def test_no_token_of_a_cli_for_an_address_the_repository_chose(self):
        """connectors.roles.009: the token of gh stays here, and gh is asked for the one of the host called."""
        os.environ.pop('DILOOM_CODE_HOST_TOKEN')
        os.environ.pop('DILOOM_CODE_HOST_URL')
        git(self.repo, 'remote', 'set-url', 'origin', 'git@github.com:team/shop.git')
        with mock.patch.object(agent, '_gh_token', return_value='gho-dev') as gh:
            with self.assertRaisesRegex(cx.ConnectorError, 'nothing was sent'):
                agent.cx.tracker(agent.tools(self.repo, self.repo)).waiting()
            gh.assert_not_called()
            self.assertEqual(self.gh.calls, [])
            for address, asked in (('https://api.github.com', 'github.com'), ('https://github.example.com/api/v3', 'github.example.com')):
                os.environ['DILOOM_CODE_HOST_URL'] = address
                agent.tools(self.repo, self.repo)
                gh.assert_called_with(asked)

    def test_diloom_is_on_the_path_of_the_assistant(self):
        """Found on the first real run: launched off a terminal, the assistant could not run `diloom`."""
        with mock.patch.object(agent.sys, 'argv', ['/opt/tools/bin/diloom', 'agent', 'run']), \
                mock.patch.dict(os.environ, {'PATH': '/usr/bin:/bin'}), \
                mock.patch.object(agent.shutil, 'which', return_value=None):
            path = agent._search_path().split(os.pathsep)
        self.assertEqual(path[0], '/opt/tools/bin')
        self.assertIn(os.path.expanduser('~/.local/bin'), path)
        self.assertEqual(path[-2:], ['/usr/bin', '/bin'])

    def test_the_assistant_command_and_its_tools(self):
        """agent.local.004: Claude Code in print mode, the project's tests allowed, push refused."""
        with open(os.path.join(self.repo, 'openspec', 'config.yaml'), 'a') as fh:
            fh.write('agent:\n  allow: ["Bash(pytest *)"]\n  tests: .venv/bin/python -m unittest\n')
        with mock.patch.object(agent.shutil, 'which', return_value=None), \
                mock.patch.object(agent.os, 'access', side_effect=lambda p, m: p.endswith('.local/bin/claude')):
            cmd = agent.command_of(self.repo)
        self.assertEqual((os.path.basename(cmd[0]), cmd[1]), ('claude', '-p'))
        self.assertTrue(cmd[0].endswith('.local/bin/claude'), 'found off the PATH')
        self.assertEqual(cmd[cmd.index('--disallowedTools') + 1], 'Bash(git push *)')
        allowed = cmd[cmd.index('--allowedTools') + 1:]
        for tool in ('Edit', 'Bash(git commit *)', 'Bash(diloom *)', 'Bash(pytest *)', 'Bash(.venv/bin/python -m unittest *)'):
            self.assertIn(tool, allowed)
        self.assertFalse(any('push' in a for a in allowed))
        self.assertEqual(agent.command_of(self.repo, 'my-agent --fast'), ['my-agent', '--fast'])
        text = agent.prompt({'ref': '12', 'title': 't', 'body': 'b'}, 'github', 'build/12', 'main',
                            tests='.venv/bin/python -m unittest')
        self.assertIn('with this command (it may take a module, a file or a test after it): '
                      '`.venv/bin/python -m unittest`', text)

    def test_a_question_goes_to_the_ticket(self):
        """agent.local.006."""
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_AGENT'] = 'question'
        run = self.run_agent()
        self.assertEqual(run['state'], 'question')
        self.assertIn('may a delivery fall on a Sunday?', self.gh.issues['12']['comments'][-1])
        self.assertIn('Question from the diloom agent', self.gh.issues['12']['comments'][-1])
        self.assertEqual(cx.read_block(self.gh.issues['12']['comments'][-1]), {'event': 'question'})

    def test_an_answer_resumes_the_run(self):
        """agent.local.014, 015: refused before an answer; answered, it comes first and resumes on its branch."""
        self.gh.add(12, '[Shop] Delivery')
        self.gh.add(13, '[Shop] Other')
        os.environ['FAKE_AGENT'] = 'question'
        asked = self.run_agent('12')
        self.assertEqual([t['ref'] for t in agent.queue(self.repo, self.repo)['tickets']], ['13'])
        with self.assertRaisesRegex(cx.ConnectorError, 'waits for an answer'):
            self.run_agent('12')
        self.gh.issues['12']['comments'].append(cx.signed('answer', 'No: a Sunday moves to the Monday.'))
        tickets = agent.queue(self.repo, self.repo)['tickets']
        self.assertEqual([(t['ref'], t['resume'], t['kind']) for t in tickets], [('12', True, 'build'), ('13', False, 'build')])
        os.environ['FAKE_AGENT'] = 'keep-prompt'
        run = self.run_agent('12')
        self.assertEqual(run['state'], 'ready', run.get('reason'))
        self.assertEqual((run['branch'], run['worktree']), (asked['branch'], asked['worktree']))
        self.assertEqual(run['asked'][0]['answers'], ['No: a Sunday moves to the Monday.'])
        with open(os.path.join(run['worktree'], 'prompt.txt')) as fh:
            prompt = fh.read()
        self.assertIn('may a delivery fall on a Sunday?', prompt)
        self.assertIn('**Answer:** No: a Sunday moves to the Monday.', prompt)
        self.assertEqual(cx.read_block(self.gh.issues['12']['comments'][-1]), {'event': 'taken'})
        self.assertIn('resumes', self.gh.issues['12']['comments'][-1])

    def test_a_run_resumed_once(self):
        """agent.local.052: the tokens and the cost of both sessions, the total in the report text."""
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_AGENT'] = 'question'
        asked = self.run_agent('12')
        self.assertEqual(asked['report']['tokens'],
                         {'input': 150, 'output': 2200, 'cache_read': 30000, 'cache_write': 4000}, 'every model')
        self.gh.issues['12']['comments'].append(cx.signed('answer', 'No: a Sunday moves to the Monday.'))
        os.environ.update(FAKE_AGENT='build', FAKE_USAGE='1')
        run = self.run_agent('12')
        self.assertEqual(run['state'], 'ready', run.get('reason'))
        rep = run['report']
        self.assertEqual(rep['tokens'], {'input': 160, 'output': 3200, 'cache_read': 50000, 'cache_write': 7000})
        self.assertEqual(rep['cost_usd'], 1.75)
        self.assertIn('about 1.75 USD of tokens, 60,360 tokens (160 input, 3,200 output, 50,000 cache read, '
                      '7,000 cache write)', agent.report_text(rep))

    def test_a_run_resumed_once_time_and_turns(self):
        """agent.local.053: a run of 10 minutes and 20 turns resumed for 5 minutes and 8 turns; its report states
        15 minutes and 28 turns."""
        self.gh.add(12, '[Shop] Delivery')
        os.environ.update(FAKE_AGENT='question', FAKE_RESULT=json.dumps({'duration_ms': 600000, 'num_turns': 20}))
        asked = self.run_agent('12')
        self.assertEqual((asked['report']['seconds'], asked['report']['turns']), (600, 20))
        self.gh.issues['12']['comments'].append(cx.signed('answer', 'No: a Sunday moves to the Monday.'))
        os.environ.update(FAKE_AGENT='build', FAKE_RESULT=json.dumps({'duration_ms': 300000, 'num_turns': 8}))
        run = self.run_agent('12')
        self.assertEqual(run['state'], 'ready', run.get('reason'))
        self.assertEqual((run['report']['seconds'], run['report']['turns']), (900, 28))
        self.assertIn('in 15 min 00 s, 28 turns', agent.report_text(run['report']))

    def test_a_run_built_signs_its_cost(self):
        """agent.local.054: a run that cost 2.01 USD and 3.6 million tokens; its comment posted on the ticket, the
        signed block holds cost_usd 2.01 and the tokens of the run."""
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_RESULT'] = json.dumps({'total_cost_usd': 2.01, 'usage': {
            'input_tokens': 100000, 'output_tokens': 200000, 'cache_read_input_tokens': 3000000,
            'cache_creation_input_tokens': 300000}})
        self.run_agent()
        agent.submit(self.repo, self.repo, '12')
        built = cx.read_block(self.gh.issues['12']['comments'][-1])
        self.assertEqual(built, {'event': 'built', 'change': 'https://gh/team/shop/pull/1', 'cost_usd': '2.01',
                                 'tokens': '3600000', 'tokens_input': '100000', 'tokens_output': '200000',
                                 'tokens_cache_read': '3000000', 'tokens_cache_write': '300000'})
        self.gh.add(13, '[Shop] Other')     # failed and not submitted: signed the same way
        os.environ['FAKE_AGENT'] = 'question'
        os.environ['FAKE_RESULT'] = json.dumps({'total_cost_usd': 0.4, 'subtype': 'error'})
        failed = dict(self.run_agent('13'), state='failed', reason='the assistant stopped')
        agent._say_failed(cx.tracker(agent.tools(self.repo, self.repo)), failed)
        said = cx.read_block(self.gh.issues['13']['comments'][-1])
        self.assertEqual((said['event'], said['cost_usd'], said['tokens']), ('failed', '0.4', '36350'))
        with self.assertRaises(agent.AgentError):
            agent._refuse_errors(self.repo, self.repo, failed, ['shop.orders.004: no scenario'])
        said = cx.read_block(self.gh.issues['13']['comments'][-1])
        self.assertEqual((said['event'], said['cost_usd'], said['tokens']), ('not-submitted', '0.4', '36350'))

    def test_failing_or_too_long(self):
        """agent.local.007: the reason said, the worktree kept."""
        self.gh.add(12, '[Shop] Delivery')
        self.gh.add(13, '[Shop] Other')
        self.gh.add(14, '[Shop] Third')
        os.environ['FAKE_AGENT'] = 'slow'
        run = self.run_agent('12', minutes=0.02)
        self.assertEqual(run['state'], 'failed')
        self.assertIn('time limit', run['reason'])
        self.assertTrue(os.path.isdir(run['worktree']))
        os.environ['FAKE_AGENT'] = 'fail'
        run = self.run_agent('13')
        self.assertEqual(run['state'], 'failed')
        self.assertIn('code 3', run['reason'])
        self.assertIn('something broke', run['reason'])
        os.environ['FAKE_AGENT'] = 'nothing'
        self.assertIn('no commit and no question', self.run_agent('14')['reason'])
        said = self.gh.issues['13']['comments'][-1]
        self.assertEqual(cx.read_block(said), {'event': 'failed'}, 'agent.local.013')
        self.assertIn('code 3', said)

    def _specs_config(self, folder, extra=''):
        os.makedirs(os.path.join(folder, 'openspec'))
        with open(os.path.join(folder, 'openspec', 'config.yaml'), 'w') as fh:
            with open(os.path.join(self.repo, 'openspec', 'config.yaml')) as src:
                fh.write(src.read() + 'code_root: ../dev\n' + extra)

    def test_specs_in_a_plain_folder(self):
        """agent.local.012: specs apart from the code and in no repository: refused, saying why; nothing taken,
        no worktree."""
        self.gh.add(12, '[Shop] Delivery')
        specs = os.path.join(self.tmp, 'specs')
        self._specs_config(specs)
        with self.assertRaisesRegex(cx.ConnectorError, 'the specs must be in a repository for the agent to build them'):
            agent.run(self.repo, specs, '12', self.cmd)
        self.assertEqual(self.gh.issues['12']['assignees'], [])
        self.assertEqual(self.gh.issues['12']['comments'], [])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'worktrees')))
        self.assertIsNone(agent.check_layout(self.repo, os.path.join(self.repo, 'openspec', '..')), 'inside: accepted')

    def specs_apart(self):
        """The specs of shop in a repository of their own, team/shop-specs, naming the code with code_root; their
        base branch `next` (agent.spec_base)."""
        src = os.path.join(self.tmp, 'specs-src')
        self._specs_config(src, 'agent:\n  spec_base: next\n')
        subprocess.run(['git', 'init', '-q', '-b', 'main', src], check=True)
        git(src, 'add', '-A')
        git(src, 'commit', '-qm', 'specs of shop')
        git(src, 'branch', 'next')
        bare = os.path.join(self.tmp, 'specs.git')
        subprocess.run(['git', 'clone', '-q', '--bare', src, bare], check=True)
        specs = os.path.join(self.tmp, 'specs')
        subprocess.run(['git', 'clone', '-q', bare, specs], check=True)
        remote = cx.forge.remote
        p = mock.patch.object(cx.forge, 'remote', side_effect=lambda repo='.': (
            ('', 'team/shop-specs') if os.path.realpath(repo) == os.path.realpath(specs) else remote(repo)))
        p.start()
        self.addCleanup(p.stop)
        return specs, bare

    def test_a_specs_repository_of_its_own(self):
        """agent.local.038: two worktrees on branches of the same name, the specs' from agent.spec_base; the
        assistant may change both; diloom run in the specs worktree reads the code of the code worktree."""
        specs, _bare = self.specs_apart()
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_AGENT'] = 'specs'
        run = agent.run(self.repo, specs, '12', self.cmd)
        self.assertEqual(run['state'], 'ready', run.get('reason'))
        apart = run['specs']
        self.assertEqual((apart['branch'], apart['base']), (run['branch'], 'next'))
        for work, checkout in ((run['worktree'], self.repo), (apart['worktree'], specs)):
            self.assertNotEqual(os.path.realpath(work), os.path.realpath(checkout))
            self.assertEqual(git(work, 'rev-parse', '--abbrev-ref', 'HEAD'), 'build/12-shop-delivery')
            self.assertEqual((git(checkout, 'rev-parse', '--abbrev-ref', 'HEAD'), git(checkout, 'status', '--porcelain')),
                             ('main', ''), 'the checkouts of the developer untouched')
        self.assertEqual([c.split(' ', 1)[1] for c in run['commits']], ['Delivery date', '[specs] Anchors of the delivery date'])
        self.assertIn('specs:openspec/notes.md', run['files'])
        self.assertIn('Diloom-Ticket: 12', git(apart['worktree'], 'log', '-1', '--format=%B'), 'the specs commits signed')
        self.assertEqual(git(apart['worktree'], 'status', '--porcelain'), '', 'what names the code is not committed')
        with open(os.path.join(run['worktree'], 'prompt.txt')) as fh:
            prompt = fh.read()
        self.assertIn('in a second worktree of this run: %s' % apart['worktree'], prompt)
        cmd = agent.command_of(specs, None, apart['worktree'])
        self.assertEqual(cmd[cmd.index('--add-dir') + 1], apart['worktree'])
        self.assertIn('Bash(git -C %s commit *)' % apart['worktree'], cmd)
        self.assertFalse(any('push' in c for c in cmd[cmd.index('--allowedTools'):]))
        out = subprocess.run([sys.executable, os.path.join(os.path.dirname(agent.__file__), 'cli.py'), 'estimate',
                              '--json'], cwd=apart['root'], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(os.path.realpath(json.loads(out.stdout)['code_root']), os.path.realpath(run['worktree']))
        self.assertEqual(agent.spec_errors(self.repo, specs, run['worktree'], apart['root']), [],
                         'the specs of the run checked against the code of the run')

    def test_both_changed(self):
        """agent.local.039: the change request of the specs, then the one of the code closing the ticket, each naming
        the other; the ticket reads both. A run that did not change the specs opens only the code's."""
        specs, bare = self.specs_apart()
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_AGENT'] = 'specs'
        run = agent.run(self.repo, specs, '12', self.cmd)
        out = agent.submit(self.repo, specs, '12')
        self.assertEqual(out['state'], 'submitted', out.get('message'))
        code_url, specs_url = 'https://gh/team/shop/pull/1', 'https://gh/team/shop-specs/pull/1'
        self.assertEqual((out['change_url'], out['specs']['change_url']), (code_url, specs_url))
        self.assertIn(run['branch'], git(self.bare, 'branch', '--list', 'build/*'))
        self.assertIn(run['branch'], git(bare, 'branch', '--list', 'build/*'), 'both branches pushed')
        code, apart = self.gh.pulls[0], self.gh.spec_pulls[0]
        self.assertEqual((apart['head'], apart['base']), (run['branch'], 'next'))
        self.assertIn('Closes #12', code['body'])
        self.assertIn('Change request of the specs: %s' % specs_url, code['body'])
        self.assertIn(code_url, apart['body'], 'the specs change request links the code one back')
        self.assertNotIn('Closes #', apart['body'], 'it closes nothing in the specs repository')
        built = self.gh.issues['12']['comments'][-1]
        self.assertEqual(cx.read_block(built), {'event': 'built', 'change': code_url, 'specs_change': specs_url,
                                                  'cost_usd': '1.25'})
        t = cx.tracker(agent.tools(self.repo, specs))
        self.assertEqual([c['url'] for c in t.changes('12')], [code_url, specs_url], 'the ticket reads both')
        self.assertFalse(os.path.exists(run['worktree']) or os.path.exists(run['specs']['worktree']))
        self.gh.add(13, '[Shop] Other')
        os.environ['FAKE_AGENT'] = 'build'
        agent.run(self.repo, specs, '13', self.cmd)
        out = agent.submit(self.repo, specs, '13')
        self.assertEqual((len(self.gh.pulls), len(self.gh.spec_pulls), out['specs']['change_url']), (2, 1, ''),
                         'the specs not changed: only the change request of the code')
        self.assertNotIn('## The specs', self.gh.pulls[1]['body'])

    def test_one_merged_one_open(self):
        """agent.local.040: the code change request merged, the specs one open: not archived, shown waiting for
        its specs change request; both closed: archived. Discarded: both worktrees and both branches removed."""
        specs, _bare = self.specs_apart()
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_AGENT'] = 'specs'
        agent.run(self.repo, specs, '12', self.cmd)
        agent.submit(self.repo, specs, '12')
        self.gh.pulls[0]['state'] = 'MERGED'
        out = agent.queue(self.repo, specs)
        self.assertEqual(out['review'], [{'ref': '12', 'title': '[Shop] Delivery', 'url': 'https://gh/team/shop/issues/12',
                                          'waiting': 'specs', 'change_url': 'https://gh/team/shop/pull/1',
                                          'specs_change_url': 'https://gh/team/shop-specs/pull/1', 'code_closed': False}])
        self.assertEqual(agent.load(specs, '12')['state'], 'submitted', 'not archived')
        self.assertEqual(self.gh.issues['12']['state'], 'open')
        self.gh.spec_pulls[0]['state'] = 'MERGED'
        self.assertEqual(agent.queue(self.repo, specs)['review'], [])
        self.assertIsNone(agent.load(specs, '12'), 'both merged: archived')
        self.assertEqual(self.gh.issues['12']['state'], 'closed')
        self.gh.add(13, '[Shop] Other')
        run = agent.run(self.repo, specs, '13', self.cmd)
        agent.discard(self.repo, specs, '13')
        self.assertFalse(os.path.exists(run['worktree']) or os.path.exists(run['specs']['worktree']))
        self.assertEqual((git(self.repo, 'branch', '--list', run['branch']), git(specs, 'branch', '--list', run['branch'])),
                         ('', ''), 'both branches removed')

    def test_the_code_closed(self):
        """agent.local.041: the code change request closed without merge, the specs one open: the specs one
        reads it, once, and the run is not archived."""
        specs, _bare = self.specs_apart()
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_AGENT'] = 'specs'
        agent.run(self.repo, specs, '12', self.cmd)
        agent.submit(self.repo, specs, '12')
        self.gh.pulls[0]['state'] = 'CLOSED'
        out = agent.queue(self.repo, specs)
        self.assertEqual([r['waiting'] for r in out['review']], ['specs'])
        said = self.gh.spec_pulls[0]['comments']
        self.assertEqual(len(said), 1)
        self.assertIn('https://gh/team/shop/pull/1, was closed without being merged', said[0])
        self.assertEqual(agent.load(specs, '12')['state'], 'submitted', 'not archived')
        agent.queue(self.repo, specs)
        self.assertEqual(len(self.gh.spec_pulls[0]['comments']), 1, 'said once')
        self.assertEqual(self.gh.issues['12']['state'], 'open', 'not delivered')

    def test_the_code_closed_seen_by_the_developer(self):
        """agent.local.043: the code change request closed without merge, the specs one open: the run, in the
        queue, reads that its code was closed, not only that it waits for its specs."""
        specs, _bare = self.specs_apart()
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_AGENT'] = 'specs'
        agent.run(self.repo, specs, '12', self.cmd)
        agent.submit(self.repo, specs, '12')
        self.gh.pulls[0]['state'] = 'CLOSED'
        for _ in range(2):      # told once on the specs, read at every listing
            self.assertEqual([(r['waiting'], r['code_closed']) for r in agent.queue(self.repo, specs)['review']],
                             [('specs', True)])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(agent.main(['queue', '--repo', self.repo, '--spec-root', specs]), 0)
        self.assertIn('its code was closed without merge (https://gh/team/shop/pull/1), waiting for its specs change '
                      'request https://gh/team/shop-specs/pull/1', out.getvalue())

    def test_one_run_at_a_time(self):
        """agent.local.008."""
        self.gh.add(12, '[Shop] Delivery')
        self.gh.add(13, '[Shop] Other')
        agent.save(self.repo, {'ref': '12', 'state': 'running', 'pid': os.getpid(), 'branch': 'b', 'worktree': 'w'})
        with self.assertRaisesRegex(cx.ConnectorError, 'in progress on 12'):
            self.run_agent('13')
        agent.save(self.repo, {'ref': '12', 'state': 'ready', 'pid': None, 'branch': 'b', 'worktree': 'w'})
        with self.assertRaisesRegex(cx.ConnectorError, 'already has a run'):
            self.run_agent('12')

    def test_an_interrupted_run_is_failed(self):
        agent.save(self.repo, {'ref': '12', 'state': 'running', 'pid': 999999, 'branch': 'b', 'worktree': 'w'})
        self.assertEqual(agent.load(self.repo, '12')['reason'], 'the run was interrupted')

    def test_submitted_as_a_pull_request_closing_the_ticket(self):
        """agent.local.009: pushed, and the pull request says Closes #12."""
        self.gh.add(12, '[Shop] Delivery')
        run = self.run_agent()
        out = agent.submit(self.repo, self.repo, '12')
        self.assertEqual((out['state'], out['change_url']), ('submitted', 'https://gh/team/shop/pull/1'))
        pull = self.gh.pulls[0]
        self.assertEqual((pull['head'], pull['base'], pull['title']), (run['branch'], 'main', '[Shop] Delivery'))
        self.assertIn('Closes #12', pull['body'])
        self.assertIn('tested by test_delivery', pull['body'])
        body = pull['body']     # agent.local.020: the two reviews, then how it was built
        self.assertLess(body.index('## For the product owner'), body.index('read it on the confirmation'))
        self.assertLess(body.index('## For the technical review'), body.index('tested by test_delivery'))
        self.assertIn('## How it was built', body)
        self.assertIn(run['branch'], git(self.bare, 'branch', '--list', 'build/*'))
        self.assertFalse(os.path.exists(run['worktree']))
        built = self.gh.issues['12']['comments'][-1]
        self.assertEqual(cx.read_block(built), {'event': 'built', 'change': 'https://gh/team/shop/pull/1', 'cost_usd': '1.25'},
                         'agent.local.013, 054')
        self.assertIn('read it on the confirmation', built, 'the owner reads the product report')
        self.assertNotIn('tested by test_delivery', built, 'the technical one stays on the change request')
        self.assertIn('Built by Claude Code', built)
        self.assertIn('https://gh/team/shop/pull/1', built)

    def test_a_run_adds_a_requirement(self):
        """agent.local.056: a ticket asks for a new requirement; the agent builds it and submits: the change request
        carries one new entry under Unreleased that names the change in plain words."""
        os.makedirs(os.path.join(self.repo, 'openspec', 'specs', 'shop', 'orders'))
        with open(os.path.join(self.repo, 'openspec', 'specs', 'shop', 'orders', 'spec.md'), 'w') as fh:
            fh.write('---\nid: cap.shop.orders\ntype: capability\nmodule: shop\ntitle: Orders\n---\n# Orders\n\n'
                     '## Requirements\n\n### Requirement: An order is confirmed\n`shop.orders.001` · **confirmed** · orders\n\n'
                     'The system SHALL confirm an order.\n\n#### Scenario: an order placed\n'
                     '- **GIVEN** an order\n- **WHEN** it is placed\n- **THEN** it is confirmed\n\n'
                     '### Requirement: An order shows its delivery date\n'
                     '`shop.orders.004` · **proposed** · delivery\n\n'
                     'The system SHALL show the delivery date of an order.\n\n#### Scenario: an order placed\n'
                     '- **GIVEN** an order placed\n- **WHEN** it is confirmed\n- **THEN** its delivery date is shown\n')
        notes = '# Release notes\n\n## Unreleased\n\n- Carts are kept a week (#9)\n\n## 1.3.0 - 2026-11-30\n\n- Orders\n'
        with open(os.path.join(self.repo, 'CHANGELOG.md'), 'w') as fh:
            fh.write(notes)
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'Orders, release notes')
        git(self.repo, 'push', '-q', 'origin', 'main')
        self.gh.add(12, '[Shop] Delivery')
        run = self.run_agent()
        self.assertEqual(run['state'], 'ready', run.get('reason'))
        # meanwhile the base moves: a requirement validated there is merged in at the submission, not of the run
        with open(os.path.join(self.repo, 'validated.txt'), 'w') as fh:
            fh.write('shop.orders.001\n')
        git(self.repo, 'add', 'validated.txt')
        git(self.repo, 'commit', '-qm', 'shop.orders.001 validated', '--trailer', 'Diloom-Requirement: shop.orders.001')
        git(self.repo, 'push', '-q', 'origin', 'main')
        out = agent.submit(self.repo, self.repo, '12')
        self.assertEqual(out['state'], 'submitted', out.get('reason'))
        entry = '- An order shows its delivery date (#12)'
        diff = git(self.bare, 'diff', 'main', run['branch'], '--', 'CHANGELOG.md')
        self.assertEqual([line for line in diff.splitlines() if line.startswith(('+', '-'))
                          and not line.startswith(('+++', '---'))], ['+' + entry], 'one new entry')
        after = git(self.bare, 'show', '%s:CHANGELOG.md' % run['branch'])
        self.assertEqual(after, notes.replace('(#9)\n', '(#9)\n%s\n' % entry).strip(), 'under Unreleased')
        message = git(self.bare, 'log', '-1', '--format=%B', run['branch'], '--', 'CHANGELOG.md')
        self.assertIn('Diloom-Requirement: shop.orders.004', message)
        self.assertIn('## Release notes\n\nThe entry this change adds under Unreleased:\n\n' + entry,
                      self.gh.pulls[0]['body'], 'read by the product review with the rest')
        # submitted again (changes asked): never a second entry, and one reworded on review kept as written
        self.assertEqual(agent.with_entry(after + '\n', '- Delivery dates on orders (#12)', '#12').count('(#12)'), 1)
        reworded = after.replace(entry, '- Chaque commande affiche sa date de livraison (#12)') + '\n'
        self.assertEqual(agent.with_entry(reworded, entry, '#12'), reworded)
        # notes without Unreleased, or no notes at all: the section made
        self.assertEqual(agent.with_entry('# Notes\n\n## 1.3.0\n\n- Orders\n', entry, '#12'),
                         '# Notes\n\n## Unreleased\n\n%s\n\n## 1.3.0\n\n- Orders\n' % entry)
        self.assertEqual(agent.with_entry('', entry, '#12'), '# Release notes\n\n## Unreleased\n\n%s\n' % entry)

    def test_release_notes_name_each_requirement_once(self):
        """agent.local.056: the commits of a run name the same requirements one after the other; the entry
        says each title once."""
        base = git(self.repo, 'rev-parse', 'HEAD').strip()
        for name in ('Delivery date', 'Anchors', 'Release notes'):
            git(self.repo, 'commit', '-q', '--allow-empty', '-m', name,
                '--trailer', 'Diloom-Requirement: shop.orders.004', '--trailer', 'Diloom-Requirement: shop.orders.005')
        keys = agent.requirements_of_run({'worktree': self.repo, 'base_sha': base})
        self.assertEqual(keys, ['shop.orders.004', 'shop.orders.005'])

    def test_a_written_guide_describes_the_changed_capability(self):
        """agent.local.058: docs/installation.md describes the installer; a run changes how the installer works: the
        report names docs/installation.md and the change request updates it."""
        os.makedirs(os.path.join(self.repo, 'docs', 'product'))
        with open(os.path.join(self.repo, 'install.sh'), 'w') as fh:
            fh.write('#!/bin/sh\npip install diloom\n')
        with open(os.path.join(self.repo, 'docs', 'installation.md'), 'w') as fh:
            fh.write('# Installation\n\nRun `install.sh` from the top of the checkout.\n')
        with open(os.path.join(self.repo, 'docs', 'billing.md'), 'w') as fh:
            fh.write('# Billing\n\nInvoices are sent monthly.\n')
        with open(os.path.join(self.repo, 'docs', 'product', 'shop.orders.md'), 'w') as fh:
            fh.write('# Orders\n\nRendered: `install.sh`.\n')     # a page render writes: not a guide by hand
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'Installer and its guide')
        git(self.repo, 'push', '-q', 'origin', 'main')
        self.assertEqual(agent.written_guides(self.repo), ['docs/billing.md', 'docs/installation.md'])
        self.gh.add(12, '[Shop] Install for the user')
        with mock.patch.dict(os.environ, FAKE_AGENT='installer'):
            run = self.run_agent()
        self.assertEqual(run['state'], 'ready', run.get('reason'))
        out = agent.submit(self.repo, self.repo, '12')
        self.assertEqual(out['state'], 'submitted', out.get('reason'))
        body = self.gh.pulls[0]['body']
        self.assertIn('## Guides written by hand\n\nThis change touches what these guides, written by hand, '
                      'describe:\n\n- `docs/installation.md`: updated by this change\n', body, 'the report names it')
        self.assertNotIn('billing.md', body)
        self.assertNotIn('shop.orders.md', body)
        self.assertIn('It installs diloom for the user only.',
                      git(self.bare, 'show', '%s:docs/installation.md' % run['branch']), 'the change request updates it')
        self.assertEqual(agent.guides_text([('docs/installation.md', False)])[-1],
                         '- `docs/installation.md`: **not updated**: to update with this change')
        # named by a requirement of the run or its capability, never by a word that only contains it
        self.assertTrue(agent.describes('See cap.shop.orders.', [], ['shop.orders.004']))
        self.assertFalse(agent.describes('Run reinstall.sh or install.shell.', ['install.sh'], []))

    def test_a_written_guide_left_out_of_date(self):
        """agent.local.058: the run changes the installer without updating its guide: the change request flags it."""
        os.makedirs(os.path.join(self.repo, 'docs'))
        with open(os.path.join(self.repo, 'install.sh'), 'w') as fh:
            fh.write('#!/bin/sh\npip install diloom\n')
        with open(os.path.join(self.repo, 'docs', 'installation.md'), 'w') as fh:
            fh.write('# Installation\n\nRun `install.sh`.\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'Installer and its guide')
        git(self.repo, 'push', '-q', 'origin', 'main')
        self.gh.add(12, '[Shop] Install for the user')
        with mock.patch.dict(os.environ, FAKE_AGENT='installer-guide-forgotten'):
            run = self.run_agent()
        out = agent.submit(self.repo, self.repo, '12')
        self.assertEqual(out['state'], 'submitted', out.get('reason'))
        self.assertIn('- `docs/installation.md`: **not updated**: to update with this change',
                      self.gh.pulls[0]['body'])
        self.assertIn('docs/installation.md describes what this run changes and is not updated.', out['message'])
        self.assertEqual(git(self.bare, 'show', '%s:docs/installation.md' % run['branch']),
                         '# Installation\n\nRun `install.sh`.')

    def test_release_of_a_version(self):
        """agent.local.057: three entries under Unreleased; version 1.4.0 is released: the three entries are listed
        under 1.4.0 with its date and Unreleased is empty."""
        entries = '- Carts are kept a week (#9)\n- An order shows its delivery date (#12)\n- Invoices in PDF (#13)\n'
        with open(os.path.join(self.repo, 'CHANGELOG.md'), 'w') as fh:
            fh.write('# Release notes\n\n## Unreleased\n\n%s\n## 1.3.0 - 2026-11-30\n\n- Orders\n' % entries)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(agent.main(['release', '1.4.0', '--date', '2026-12-07', '--repo', self.repo]), 0)
        with open(os.path.join(self.repo, 'CHANGELOG.md')) as fh:
            self.assertEqual(fh.read(), '# Release notes\n\n## Unreleased\n\n## 1.4.0 - 2026-12-07\n\n%s\n'
                                        '## 1.3.0 - 2026-11-30\n\n- Orders\n' % entries)
        # released again: refused, the notes kept
        with self.assertRaises(agent.AgentError):
            agent.release(self.repo, self.repo, '1.4.0')
        # today by default; the notes without Unreleased, or no notes: Unreleased made, empty
        self.assertEqual(agent.release(self.repo, self.repo, '1.5.0')['date'], datetime.date.today().isoformat())
        self.assertEqual(agent.released('# Notes\n\n## 1.3.0\n\n- Orders\n', '1.4.0', '2026-12-07'),
                         '# Notes\n\n## Unreleased\n\n## 1.4.0 - 2026-12-07\n\n## 1.3.0\n\n- Orders\n')
        self.assertEqual(agent.released('', '1.4.0', '2026-12-07'),
                         '# Release notes\n\n## Unreleased\n\n## 1.4.0 - 2026-12-07\n')

    def test_submitted_at_once(self):
        """agent.local.016: agent.submit auto, the change request opened as soon as the run is ready."""
        with open(os.path.join(self.repo, 'openspec', 'config.yaml'), 'a') as fh:
            fh.write('agent:\n  submit: auto\n')
        self.gh.add(12, '[Shop] Delivery')
        run = self.run_agent()
        self.assertEqual((run['state'], run['change_url']), ('submitted', 'https://gh/team/shop/pull/1'))
        self.assertIn('Closes #12', self.gh.pulls[0]['body'])
        self.assertEqual(cx.read_block(self.gh.issues['12']['comments'][-1]), {'event': 'built', 'change': 'https://gh/team/shop/pull/1',
                                                                             'cost_usd': '1.25'})
        self.assertFalse(os.path.exists(run['worktree']))
        self.gh.add(13, '[Shop] Other')
        git(self.repo, 'remote', 'set-url', '--push', 'origin', os.path.join(self.tmp, 'nowhere.git'))
        run = self.run_agent('13')
        self.assertEqual(run['state'], 'ready', 'kept for the developer when the push fails')
        self.assertIn('not submitted', run['reason'])
        self.assertTrue(os.path.isdir(run['worktree']))
        self.gh.add(14, '[Shop] Third')
        self.assertEqual(self.run_agent('14', auto=False)['state'], 'ready', 'asked not to: left for review')

    def test_a_requirement_confirmed_without_a_scenario(self):
        """agent.local.030: submitted by hand or automatically, nothing pushed, no change request; the run stays
        ready, its reason naming the error, and the ticket is told."""
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_AGENT'] = 'no-scenario'
        run = self.run_agent()
        self.assertEqual(run['state'], 'ready', run.get('reason'))
        with self.assertRaisesRegex(agent.AgentError, 'shop.orders.004: no scenario'):
            agent.submit(self.repo, self.repo, '12')
        record = agent.load(self.repo, '12')
        self.assertEqual(record['state'], 'ready')
        self.assertIn('not submitted', record['reason'])
        self.assertIn('shop.orders.004: no scenario', record['reason'])
        self.assertEqual((git(self.bare, 'branch', '--list', 'build/*'), self.gh.pulls), ('', []), 'nothing pushed')
        self.assertTrue(os.path.isdir(record['worktree']))
        told = self.gh.issues['12']['comments'][-1]
        self.assertEqual(cx.read_block(told), {'event': 'not-submitted', 'cost_usd': '1.25'})
        self.assertIn('shop.orders.004: no scenario', told)
        with open(os.path.join(self.repo, 'openspec', 'config.yaml'), 'a') as fh:
            fh.write('agent:\n  submit: auto\n')
        self.gh.add(13, '[Shop] Other')
        run = self.run_agent('13')
        self.assertEqual(run['state'], 'ready')
        self.assertIn('not submitted', run['reason'])
        self.assertIn('shop.orders.004: no scenario', run['reason'])
        self.assertEqual((git(self.bare, 'branch', '--list', 'build/*'), self.gh.pulls), ('', []), 'nothing pushed')
        self.assertIn('shop.orders.004: no scenario', self.gh.issues['13']['comments'][-1])

    def test_an_error_already_on_the_base(self):
        """agent.local.030: an error the base has already does not stop the submission; it is named on the
        change request."""
        os.makedirs(os.path.join(self.repo, 'openspec', 'specs', 'shop', 'orders'))
        with open(os.path.join(self.repo, 'openspec', 'specs', 'shop', 'orders', 'spec.md'), 'w') as fh:
            fh.write('---\nid: cap.shop.orders\ntype: capability\nmodule: shop\ntitle: Orders\n---\n# Orders\n\n'
                     '## Requirements\n\n### Requirement: Cart\n`shop.orders.001` · **confirmed** · cart\n\n'
                     'The system SHALL keep a cart.\n\n- Code: `README.md`\n')
        git(self.repo, 'add', 'openspec')
        git(self.repo, 'commit', '-qm', 'Cart')
        git(self.repo, 'push', '-q', 'origin', 'main')
        self.gh.add(12, '[Shop] Delivery')
        run = self.run_agent()
        self.assertEqual(run['state'], 'ready', run.get('reason'))
        out = agent.submit(self.repo, self.repo, '12')
        self.assertEqual(out['state'], 'submitted')
        self.assertEqual(len(self.gh.pulls), 1)
        body = self.gh.pulls[0]['body']
        self.assertIn('## Errors of the specs already on the base', body)
        self.assertIn('shop.orders.001: no scenario', body)
        self.assertEqual([w for w in git(self.repo, 'worktree', 'list').splitlines() if 'diloom-base-' in w], [],
                         'the worktree of the base is removed')

    def _requirement(self, where, capability, key, journey):
        """agent.local.046: a capability of one requirement, its graph rebuilt and a journey played, committed."""
        folder = os.path.join(where, 'openspec', 'specs', 'shop', capability)
        os.makedirs(folder)
        with open(os.path.join(folder, 'spec.md'), 'w') as fh:
            fh.write('---\nid: cap.shop.%s\ntype: capability\nmodule: shop\ntitle: %s\n---\n# %s\n\n'
                     '## Requirements\n\n### Requirement: %s\n`%s` · **confirmed** · %s\n\n'
                     'The system SHALL keep the %s.\n\n- Code: `shop/cart.py::cart`\n\n#### Scenario: kept\n'
                     '- **GIVEN** a %s\n- **WHEN** it is kept\n- **THEN** it is there\n' % (
                         capability, capability, capability, capability, key, capability, capability, capability))
        os.makedirs(os.path.join(where, 'openspec', 'journeys'), exist_ok=True)
        with open(os.path.join(where, 'openspec', 'journeys', '_played.json'), 'w') as fh:
            json.dump({journey: {'journey': journey, 'result': 'passed', 'date': '2026-12-06T10:00:00Z'}}, fh)
        res = subprocess.run([sys.executable, os.path.join(os.path.dirname(agent.__file__), 'build_graph.py'),
                              '--repo', where, '--quiet'], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        git(where, 'add', 'openspec')
        git(where, '-c', 'user.name=Marc', '-c', 'user.email=marc@example.com', 'commit', '-qm', key)

    def _graph_ids(self, ref):
        return {n['id'] for n in json.loads(git(self.bare, 'show', '%s:openspec/graph.json' % ref))['nodes']}

    def test_the_graph_moved_on_the_base(self):
        """agent.local.046: the branch of a run and its base both changed openspec/graph.json (and the journeys
        played); once submitted, its change request merges without conflict, its graph rebuilt from both."""
        for path, text in (('openspec/roles.yml', '- id: role.user\n  title: User\n  description: d\n'),
                           ('openspec/products/shop.md', '---\nid: product.shop\ntype: product\ntitle: Shop\n'
                                                         'modules: [shop]\n---\n# Shop\n\n## Vision\n\nv\n'),
                           ('shop/cart.py', 'def cart():\n    return []\n')):
            os.makedirs(os.path.dirname(os.path.join(self.repo, path)), exist_ok=True)
            with open(os.path.join(self.repo, path), 'w') as fh:
                fh.write(text)
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'A product')
        git(self.repo, 'push', '-q', 'origin', 'main')
        self.gh.add(12, '[Shop] Delivery')
        run = self.run_agent()
        self._requirement(run['worktree'], 'orders', 'shop.orders.004', 'journey.order')
        other = os.path.join(self.tmp, 'other')
        subprocess.run(['git', 'clone', '-q', self.bare, other], check=True)
        self._requirement(other, 'payments', 'shop.payments.001', 'journey.pay')
        git(other, 'push', '-q', 'origin', 'main')
        out = agent.submit(self.repo, self.repo, '12')
        self.assertEqual(out['state'], 'submitted', out.get('reason'))
        branch = run['branch']
        main = git(self.bare, 'rev-parse', 'main')
        self.assertEqual(git(self.bare, 'merge-base', main, branch), main, 'the base is in the change request')
        ids = self._graph_ids(branch)
        self.assertTrue({'shop.orders.004', 'shop.payments.001'} <= ids, 'the graph rebuilt from both')
        played = json.loads(git(self.bare, 'show', '%s:openspec/journeys/_played.json' % branch))
        self.assertEqual(sorted(played), ['journey.order', 'journey.pay'], 'the journeys played on both sides')
        check = os.path.join(self.tmp, 'check')
        subprocess.run(['git', 'clone', '-q', '-b', branch, self.bare, check], check=True)
        res = subprocess.run([sys.executable, os.path.join(os.path.dirname(agent.__file__), 'build_graph.py'),
                              '--repo', check, '--check', '--quiet'], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn('generated files rebuilt', git(self.bare, 'log', '-1', '--format=%s', branch + '^'),
                      'then the entry of the release notes (agent.local.056)')

    def _render(self, where):
        """agent.local.047: the views of docs/ rendered from the graph, without a model, and committed."""
        res = subprocess.run([sys.executable, os.path.join(os.path.dirname(agent.__file__), 'render_views.py'),
                              '--repo', where, '--no-llm'], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        git(where, 'add', '-A', 'docs', 'openspec')
        git(where, '-c', 'user.name=Marc', '-c', 'user.email=marc@example.com', 'commit', '-qm', 'Views')

    def test_the_views_moved_on_the_base(self):
        """agent.local.047: a project that commits the views diloom renders, changed on both sides; once
        submitted, its change request merges without conflict, the views rebuilt from both."""
        for path, text in (('openspec/roles.yml', '- id: role.user\n  title: User\n  description: d\n'),
                           ('openspec/products/shop.md', '---\nid: product.shop\ntype: product\ntitle: Shop\n'
                                                         'modules: [shop]\n---\n# Shop\n\n## Vision\n\nv\n'),
                           ('shop/cart.py', 'def cart():\n    return []\n')):
            os.makedirs(os.path.dirname(os.path.join(self.repo, path)), exist_ok=True)
            with open(os.path.join(self.repo, path), 'w') as fh:
                fh.write(text)
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'A product')
        self._requirement(self.repo, 'cart', 'shop.cart.001', 'journey.cart')
        self._render(self.repo)
        git(self.repo, 'push', '-q', 'origin', 'main')
        self.gh.add(12, '[Shop] Delivery')
        run = self.run_agent()
        self._requirement(run['worktree'], 'orders', 'shop.orders.004', 'journey.order')
        self._render(run['worktree'])
        other = os.path.join(self.tmp, 'other')
        subprocess.run(['git', 'clone', '-q', self.bare, other], check=True)
        self._requirement(other, 'payments', 'shop.payments.001', 'journey.pay')
        self._render(other)
        git(other, 'push', '-q', 'origin', 'main')
        both = os.path.join(self.tmp, 'both')
        subprocess.run(['git', 'clone', '-q', '-b', 'main', self.bare, both], check=True)
        git(both, 'fetch', '-q', run['worktree'], 'HEAD')
        subprocess.run(['git', '-C', both, '-c', 'user.name=Marc', '-c', 'user.email=marc@example.com', 'merge',
                        '-q', '--no-edit', 'FETCH_HEAD'], capture_output=True)
        self.assertTrue([p for p in git(both, 'diff', '--name-only', '--diff-filter=U').splitlines()
                         if p.startswith('docs/')], 'the views changed on both sides conflict when merged by git')
        out = agent.submit(self.repo, self.repo, '12')
        self.assertEqual(out['state'], 'submitted', out.get('reason'))
        branch = run['branch']
        main = git(self.bare, 'rev-parse', 'main')
        self.assertEqual(git(self.bare, 'merge-base', main, branch), main, 'the base is in the change request')
        for page in ('docs/product/shop.orders.md', 'docs/product/shop.payments.md'):
            self.assertIn('# ', git(self.bare, 'show', '%s:%s' % (branch, page)), page)
        overview = git(self.bare, 'show', '%s:docs/overview/shop.md' % branch)
        self.assertNotIn('<<<<<<<', overview)
        check = os.path.join(self.tmp, 'check')
        subprocess.run(['git', 'clone', '-q', '-b', branch, self.bare, check], check=True)
        res = subprocess.run([sys.executable, os.path.join(os.path.dirname(agent.__file__), 'render_views.py'),
                              '--repo', check, '--no-llm'], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(git(check, 'status', '--porcelain'), '', 'the views committed are those of both sides')

    def _a_product(self):
        """agent.local.049: a product, its role and the code of its requirements, committed."""
        for path, text in (('openspec/roles.yml', '- id: role.user\n  title: User\n  description: d\n'),
                           ('openspec/products/shop.md', '---\nid: product.shop\ntype: product\ntitle: Shop\n'
                                                         'modules: [shop]\n---\n# Shop\n\n## Vision\n\nv\n'),
                           ('shop/cart.py', 'def cart():\n    return []\n')):
            os.makedirs(os.path.dirname(os.path.join(self.repo, path)), exist_ok=True)
            with open(os.path.join(self.repo, path), 'w') as fh:
                fh.write(text)
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'A product')

    def test_merged_by_hand(self):
        """agent.local.049: the developer merged the base of a run and committed the merge, the graph as their
        side had it; once submitted, the graph of the change request is rebuilt from the merged specs."""
        self._a_product()
        git(self.repo, 'push', '-q', 'origin', 'main')
        self.gh.add(12, '[Shop] Delivery')
        run = self.run_agent()
        work = run['worktree']
        self._requirement(work, 'orders', 'shop.orders.004', 'journey.order')
        other = os.path.join(self.tmp, 'other')
        subprocess.run(['git', 'clone', '-q', self.bare, other], check=True)
        self._requirement(other, 'payments', 'shop.payments.001', 'journey.pay')
        git(other, 'push', '-q', 'origin', 'main')
        git(work, 'fetch', '-q', 'origin', 'main')
        subprocess.run(['git', '-C', work, 'merge', '-q', '--no-edit', 'origin/main'], capture_output=True)
        for path in ('openspec/graph.json', 'openspec/journeys/_played.json'):
            git(work, 'checkout', '--ours', '--', path)
        git(work, 'add', '-A')
        git(work, 'commit', '-q', '--no-edit')
        self.assertNotIn('shop.payments.001', {n['id'] for n in json.loads(
            git(work, 'show', 'HEAD:openspec/graph.json'))['nodes']}, 'the graph as their side had it')
        out = agent.submit(self.repo, self.repo, '12')
        self.assertEqual(out['state'], 'submitted', out.get('reason'))
        branch = run['branch']
        main = git(self.bare, 'rev-parse', 'main')
        self.assertEqual(git(self.bare, 'merge-base', main, branch), main, 'the base is in the change request')
        self.assertTrue({'shop.orders.004', 'shop.payments.001'} <= self._graph_ids(branch),
                        'the graph rebuilt from the merged specs')
        check = os.path.join(self.tmp, 'check')
        subprocess.run(['git', 'clone', '-q', '-b', branch, self.bare, check], check=True)
        res = subprocess.run([sys.executable, os.path.join(os.path.dirname(agent.__file__), 'build_graph.py'),
                              '--repo', check, '--check', '--quiet'], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn('generated files rebuilt', git(self.bare, 'log', '-1', '--format=%s', branch + '^'),
                      'then the entry of the release notes (agent.local.056)')
        self.assertEqual(agent.load(self.repo, '12')['base_in'], main, 'the base it holds, kept')

    def test_rendering_fails(self):
        """agent.local.050: a run taking in its base, its views failing to render; once submitted, the run says
        the views could not be rendered again, with the error, and is not submitted."""
        self._a_product()
        self._requirement(self.repo, 'cart', 'shop.cart.001', 'journey.cart')
        self._render(self.repo)
        git(self.repo, 'push', '-q', 'origin', 'main')
        self.gh.add(12, '[Shop] Delivery')
        run = self.run_agent()
        work = run['worktree']
        with open(os.path.join(work, 'openspec', 'narrative.json'), 'w') as fh:
            fh.write('{"not json')      # what render reads the plain texts from, broken on the run's side
        git(work, 'commit', '-qam', 'Narrative')
        other = os.path.join(self.tmp, 'other')
        subprocess.run(['git', 'clone', '-q', self.bare, other], check=True)
        self._requirement(other, 'payments', 'shop.payments.001', 'journey.pay')
        git(other, 'push', '-q', 'origin', 'main')
        with self.assertRaisesRegex(agent.AgentError, 'views could not be rendered again'):
            agent.submit(self.repo, self.repo, '12')
        record = agent.load(self.repo, '12')
        self.assertEqual(record['state'], 'ready')
        self.assertIn('not submitted: the views could not be rendered again', record['reason'])
        self.assertIn('JSONDecodeError', record['reason'], 'the error named')
        self.assertEqual((git(self.bare, 'branch', '--list', 'build/*'), self.gh.pulls), ('', []), 'nothing pushed')
        self.assertTrue(subprocess.run(['git', '-C', work, 'rev-parse', '-q', '--verify', 'MERGE_HEAD'],
                                       capture_output=True).returncode, 'the merge undone')
        self.assertEqual(git(work, 'status', '--porcelain', '--untracked-files=no'), '')

    def test_views_that_fail_to_render(self):
        """agent.local.051: a run whose views fail to render after the base is merged; the developer submits it,
        the run stays ready and the ticket names the rendering error."""
        self._a_product()
        self._requirement(self.repo, 'cart', 'shop.cart.001', 'journey.cart')
        self._render(self.repo)
        git(self.repo, 'push', '-q', 'origin', 'main')
        self.gh.add(12, '[Shop] Delivery')
        run = self.run_agent()
        work = run['worktree']
        with open(os.path.join(work, 'openspec', 'narrative.json'), 'w') as fh:
            fh.write('{"not json')      # what render reads the plain texts from, broken on the run's side
        git(work, 'commit', '-qam', 'Narrative')
        other = os.path.join(self.tmp, 'other')
        subprocess.run(['git', 'clone', '-q', self.bare, other], check=True)
        self._requirement(other, 'payments', 'shop.payments.001', 'journey.pay')
        git(other, 'push', '-q', 'origin', 'main')
        with self.assertRaises(agent.AgentError):
            agent.submit(self.repo, self.repo, '12')
        record = agent.load(self.repo, '12')
        self.assertEqual(record['state'], 'ready')
        self.assertNotIn('not said on the ticket', record['reason'])
        told = self.gh.issues['12']['comments'][-1]
        self.assertEqual(cx.read_block(told), {'event': 'not-submitted', 'cost_usd': '1.25'})
        self.assertIn('views could not be rendered again', told)
        self.assertIn('JSONDecodeError', told, 'the rendering error named')

    def test_a_new_project(self):
        """agent.local.048: a project with a product and two roles and no capability yet; its views are
        rendered, written without any capability page, and no error stops them."""
        for path, text in (('openspec/roles.yml', '- id: role.buyer\n  title: Buyer\n  description: d\n'
                                                  '- id: role.seller\n  title: Seller\n  description: d\n'),
                           ('openspec/products/shop.md', '---\nid: product.shop\ntype: product\ntitle: Shop\n'
                                                         'modules: [shop]\n---\n# Shop\n\n## Vision\n\nv\n')):
            os.makedirs(os.path.dirname(os.path.join(self.repo, path)), exist_ok=True)
            with open(os.path.join(self.repo, path), 'w') as fh:
                fh.write(text)
        res = subprocess.run([sys.executable, os.path.join(os.path.dirname(agent.__file__), 'build_graph.py'),
                              '--repo', self.repo, '--quiet'], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self._render(self.repo)
        docs = os.path.join(self.repo, 'docs')
        self.assertTrue(os.path.exists(os.path.join(docs, 'overview', 'shop.md')))
        self.assertEqual(sorted(os.listdir(os.path.join(docs, 'guide'))), ['buyer.md', 'seller.md'])
        self.assertFalse(os.listdir(os.path.join(docs, 'product')) if os.path.isdir(os.path.join(docs, 'product'))
                         else [], 'no capability page')
        res = subprocess.run([sys.executable, os.path.join(os.path.dirname(agent.__file__), 'render_views.py'),
                              '--repo', self.repo, '--no-llm'], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(git(self.repo, 'status', '--porcelain'), '', 'rendered again, the same views')

    def test_resolving_the_conflict(self):
        """vscode.builds.014: a run held because shop/orders.py conflicts with its base; Merge the base on its
        line merges the base in its worktree, shop/orders.py left with its conflict; resolved, submitted again."""
        os.makedirs(os.path.join(self.repo, 'shop'))
        with open(os.path.join(self.repo, 'shop', 'orders.py'), 'w') as fh:
            fh.write('def orders():\n    return []\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'Orders')
        git(self.repo, 'push', '-q', 'origin', 'main')
        self.gh.add(12, '[Shop] Delivery')
        run = self.run_agent()
        orders = os.path.join(run['worktree'], 'shop', 'orders.py')

        def text():
            with open(orders) as fh:
                return fh.read()
        with open(orders, 'w') as fh:
            fh.write('def orders():\n    return ["of the run"]\n')
        git(run['worktree'], 'commit', '-qam', 'Orders of the run')
        other = os.path.join(self.tmp, 'other')
        subprocess.run(['git', 'clone', '-q', self.bare, other], check=True)
        with open(os.path.join(other, 'shop', 'orders.py'), 'w') as fh:
            fh.write('def orders():\n    return ["of the base"]\n')
        git(other, '-c', 'user.name=Marc', '-c', 'user.email=marc@example.com', 'commit', '-qam', 'Orders')
        git(other, 'push', '-q', 'origin', 'main')
        with self.assertRaisesRegex(agent.AgentError, 'shop/orders.py'):
            agent.submit(self.repo, self.repo, '12')
        out = agent.merge_base(self.repo, self.repo, '12')
        self.assertEqual(out['conflicts'], [{'path': 'shop/orders.py', 'file': orders, 'of': 'code'}])
        self.assertTrue(git(run['worktree'], 'rev-parse', '-q', '--verify', 'MERGE_HEAD'),
                        'the base merged in the worktree of the run, left for the developer')
        self.assertIn('<<<<<<<', text(), 'shop/orders.py with its conflict')
        self.assertEqual(agent.load(self.repo, '12')['state'], 'ready')
        with self.assertRaisesRegex(agent.AgentError, 'shop/orders.py'):
            agent.submit(self.repo, self.repo, '12')    # not resolved yet: refused, the merge kept
        self.assertIn('<<<<<<<', text(), 'what the developer is resolving is kept')
        with open(orders, 'w') as fh:
            fh.write('def orders():\n    return ["of the run", "of the base"]\n')
        git(run['worktree'], 'add', 'shop/orders.py')
        out = agent.submit(self.repo, self.repo, '12')
        self.assertEqual(out['state'], 'submitted', out.get('reason'))
        branch = run['branch']
        main = git(self.bare, 'rev-parse', 'main')
        self.assertEqual(git(self.bare, 'merge-base', main, branch), main, 'the base is in the change request')
        self.assertIn('of the base', git(self.bare, 'show', '%s:shop/orders.py' % branch))

    def test_a_project_ignoring_its_graph(self):
        """agent.local.055: a spec project whose .gitignore holds openspec/graph.json, and a run held by its base;
        the developer merges the base and submits the run: it is submitted and the graph is not added to the
        commit."""
        self._a_product()
        with open(os.path.join(self.repo, '.gitignore'), 'w') as fh:
            fh.write('openspec/graph.json\n')
        with open(os.path.join(self.repo, 'shop', 'orders.py'), 'w') as fh:
            fh.write('def orders():\n    return []\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'Orders, the graph ignored')
        git(self.repo, 'push', '-q', 'origin', 'main')
        self.gh.add(12, '[Shop] Delivery')
        run = self.run_agent()
        work = run['worktree']
        orders = os.path.join(work, 'shop', 'orders.py')
        with open(orders, 'w') as fh:
            fh.write('def orders():\n    return ["of the run"]\n')
        git(work, 'commit', '-qam', 'Orders of the run')
        res = subprocess.run([sys.executable, os.path.join(os.path.dirname(agent.__file__), 'build_graph.py'),
                              '--repo', work, '--quiet'], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertTrue(os.path.exists(os.path.join(work, 'openspec', 'graph.json')))
        other = os.path.join(self.tmp, 'other')
        subprocess.run(['git', 'clone', '-q', self.bare, other], check=True)
        with open(os.path.join(other, 'shop', 'orders.py'), 'w') as fh:
            fh.write('def orders():\n    return ["of the base"]\n')
        git(other, '-c', 'user.name=Marc', '-c', 'user.email=marc@example.com', 'commit', '-qam', 'Orders')
        git(other, 'push', '-q', 'origin', 'main')
        with self.assertRaisesRegex(agent.AgentError, 'shop/orders.py'):
            agent.submit(self.repo, self.repo, '12')     # held by its base
        agent.merge_base(self.repo, self.repo, '12')
        with open(orders, 'w') as fh:
            fh.write('def orders():\n    return ["of the run", "of the base"]\n')
        git(work, 'add', 'shop/orders.py')
        built = []
        real = subprocess.run

        def spy(cmd, *a, **kw):
            if any(str(c).endswith('build_graph.py') for c in cmd):
                built.append(cmd)
            return real(cmd, *a, **kw)
        with mock.patch.object(agent.subprocess, 'run', side_effect=spy):
            out = agent.submit(self.repo, self.repo, '12')
        self.assertEqual(out['state'], 'submitted', out.get('reason'))
        self.assertTrue(built, 'the graph rebuilt')
        branch = run['branch']
        self.assertEqual(git(self.bare, 'ls-tree', '-r', '--name-only', branch, 'openspec/graph.json'), '',
                         'the graph not added to the commit')
        self.assertIn('of the base', git(self.bare, 'show', '%s:shop/orders.py' % branch))

    def test_a_conflict_on_another_file(self):
        """agent.local.046: the base changed the same lines of another file; the run stays ready, not submitted,
        naming the file, nothing pushed, the ticket told."""
        self.gh.add(12, '[Shop] Delivery')
        run = self.run_agent()
        with open(os.path.join(run['worktree'], 'README.md'), 'w') as fh:
            fh.write('shop of the run\n')
        git(run['worktree'], 'commit', '-qam', 'README of the run')
        other = os.path.join(self.tmp, 'other')
        subprocess.run(['git', 'clone', '-q', self.bare, other], check=True)
        with open(os.path.join(other, 'README.md'), 'w') as fh:
            fh.write('shop of the base\n')
        git(other, '-c', 'user.name=Marc', '-c', 'user.email=marc@example.com', 'commit', '-qam', 'README')
        git(other, 'push', '-q', 'origin', 'main')
        with self.assertRaisesRegex(agent.AgentError, 'README.md'):
            agent.submit(self.repo, self.repo, '12')
        record = agent.load(self.repo, '12')
        self.assertEqual(record['state'], 'ready')
        self.assertIn('not submitted', record['reason'])
        self.assertIn('README.md', record['reason'])
        self.assertEqual(record['held_by_base'], ['README.md'], 'vscode.builds.013: the files its line names')
        self.assertEqual((git(self.bare, 'branch', '--list', 'build/*'), self.gh.pulls), ('', []), 'nothing pushed')
        self.assertEqual(git(record['worktree'], 'status', '--porcelain', '--untracked-files=no'), '',
                         'the merge undone')
        told = self.gh.issues['12']['comments'][-1]
        self.assertEqual(cx.read_block(told), {'event': 'not-submitted', 'cost_usd': '1.25'})
        self.assertIn('README.md', told)

    def test_a_reworked_run(self):
        """agent.local.032: the change request open and naming an error of the base, the run reworked and pushed
        again; its description, written again, still names the errors of the base."""
        os.makedirs(os.path.join(self.repo, 'openspec', 'specs', 'shop', 'orders'))
        with open(os.path.join(self.repo, 'openspec', 'specs', 'shop', 'orders', 'spec.md'), 'w') as fh:
            fh.write('---\nid: cap.shop.orders\ntype: capability\nmodule: shop\ntitle: Orders\n---\n# Orders\n\n'
                     '## Requirements\n\n### Requirement: Cart\n`shop.orders.001` · **confirmed** · cart\n\n'
                     'The system SHALL keep a cart.\n\n- Code: `README.md`\n')
        git(self.repo, 'add', 'openspec')
        git(self.repo, 'commit', '-qm', 'Cart')
        git(self.repo, 'push', '-q', 'origin', 'main')
        self.gh.add(12, '[Shop] Delivery')
        first = self.run_agent('12', auto=True)
        self.assertEqual(first['state'], 'submitted', first.get('reason'))
        self.assertIn('shop.orders.001: no scenario', self.gh.pulls[0]['body'])
        self.gh.issues['12']['comments'].append(cx.signed(
            'product-review', 'Product review by Ann: changes asked.\n\nShow the date in the order list too.',
            verdict='changes'))
        os.environ['FAKE_AGENT'] = 'keep-prompt'
        run = self.run_agent('12', auto=True)
        self.assertEqual(run['state'], 'submitted', run.get('reason'))
        self.assertEqual((len(self.gh.pulls), run['change_url']), (1, first['change_url']), 'the same change request')
        self.assertNotIn('not its description', run['message'])
        written = [c[2] for c in self.gh.calls if c[0] == 'PATCH' and c[1] == '/repos/team/shop/pulls/1']
        self.assertEqual(len(written), 1, 'the description written again on the new push')
        for body in (written[0]['body'], self.gh.pulls[0]['body']):
            self.assertIn('## Errors of the specs already on the base', body)
            self.assertIn('shop.orders.001: no scenario', body)
            self.assertIn('Closes #12', body)

    def test_a_reviewer_added_a_note(self):
        """agent.local.033: the description of the open change request completed by hand, the run reworked and
        pushed again; the note of the developer is still there, the parts written by diloom up to date."""
        self.gh.add(12, '[Shop] Delivery')
        first = self.run_agent('12', auto=True)
        self.assertEqual(first['state'], 'submitted', first.get('reason'))
        written = self.gh.pulls[0]['body']
        self.assertIn(agent.WRITTEN[0], written)
        note = 'Reviewer note: check the delivery date on a Sunday.'
        self.gh.pulls[0]['body'] = 'Seen by Bob.\n\n%s\n\n%s' % (written.replace('Closes #12', 'Closes #12 (old)'),
                                                              note)
        self.gh.issues['12']['comments'].append(cx.signed(
            'product-review', 'Product review by Ann: changes asked.\n\nShow the date in the order list too.',
            verdict='changes'))
        os.environ['FAKE_AGENT'] = 'keep-prompt'
        run = self.run_agent('12', auto=True)
        self.assertEqual(run['state'], 'submitted', run.get('reason'))
        self.assertNotIn('not its description', run['message'])
        body = self.gh.pulls[0]['body']
        self.assertTrue(body.startswith('Seen by Bob.\n\n' + agent.WRITTEN[0]), body)
        self.assertTrue(body.endswith(agent.WRITTEN[1] + '\n\n' + note), body)
        self.assertEqual(body.count(agent.WRITTEN[0]), 1, 'one part written by diloom')
        self.assertNotIn('(old)', body, 'the part written by diloom is up to date')
        self.assertIn('Closes #12', body)

    def test_merge_description(self):
        """agent.local.033: without the marks, what is there is kept below the part diloom writes."""
        begin, end = agent.WRITTEN
        line = agent.WHERE_NOTES
        self.assertEqual(agent.merge_description('', 'A'), '%s\n%s\n\nA\n%s' % (begin, line, end))
        self.assertEqual(agent.merge_description('My note', 'A'),
                         '%s\n%s\n\nA\n%s\n\nMy note' % (begin, line, end))
        self.assertEqual(agent.merge_description('x %s\nold\n%s y' % (begin, end), 'A'),
                         'x %s\n%s\n\nA\n%s y' % (begin, line, end))

    def test_a_reviewer_reads_the_change_request(self):
        """agent.local.034: the change request opened by the agent; its description shows, outside the hidden
        marks, a line saying the part of diloom is replaced on each push and notes go above or below it."""
        self.gh.add(12, '[Shop] Delivery')
        run = self.run_agent('12', auto=True)
        self.assertEqual(run['state'], 'submitted', run.get('reason'))
        body = self.gh.pulls[0]['body']
        visible = re.sub(r'<!--.*?-->', '', body, flags=re.S)
        self.assertIn(agent.WHERE_NOTES, visible.splitlines(), 'a line of its own, not hidden')
        self.assertIn('replaced on each push', agent.WHERE_NOTES)
        self.assertIn('above or below', agent.WHERE_NOTES)
        self.assertLess(body.index(agent.WRITTEN[0]), body.index(agent.WHERE_NOTES), 'inside the part of diloom')
        self.assertLess(body.index(agent.WHERE_NOTES), body.index(agent.WRITTEN[1]))
        os.environ['FAKE_AGENT'] = 'keep-prompt'
        self.gh.issues['12']['comments'].append(cx.signed(
            'product-review', 'Product review by Ann: changes asked.\n\nShow the date in the order list too.',
            verdict='changes'))
        self.assertEqual(self.run_agent('12', auto=True)['state'], 'submitted')
        self.assertEqual(self.gh.pulls[0]['body'].count(agent.WHERE_NOTES), 1, 'said once, on each push')

    def _odoo_module(self, profile='odoo'):
        """An Odoo module `shop` in the project, on the base branch."""
        path = os.path.join(self.repo, 'openspec', 'config.yaml')
        with open(path) as fh:
            text = fh.read()
        with open(path, 'w') as fh:
            fh.write('profile: %s\n%s' % (profile, text))
        os.makedirs(os.path.join(self.repo, 'shop', 'models'))
        with open(os.path.join(self.repo, 'shop', '__manifest__.py'), 'w') as fh:
            fh.write("{'name': 'Shop', 'version': '19.0.1.0.0', 'data': ['security/ir.model.access.csv']}\n")
        with open(os.path.join(self.repo, 'shop', 'models', 'order.py'), 'w') as fh:
            fh.write('from odoo import fields, models\n\n\nclass Order(models.Model):\n    _name = "shop.order"\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'shop module')
        git(self.repo, 'push', '-q', 'origin', 'main')

    def test_a_new_field(self):
        """agent.local.035: a project of the odoo profile, a build adding a stored field to a module; the manifest
        of the module has a higher version, and the technical report names the module to upgrade."""
        self._odoo_module()
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_AGENT'] = 'odoo-field'
        run = self.run_agent('12', auto=True)
        self.assertEqual(run['state'], 'submitted', run.get('reason'))
        before = git(self.bare, 'show', 'main:shop/__manifest__.py')
        after = git(self.bare, 'show', '%s:shop/__manifest__.py' % run['branch'])
        self.assertIn("'19.0.1.0.0'", before)
        self.assertIn("'19.0.1.1.0'", after, 'the manifest of the module has a higher version')
        body = self.gh.pulls[0]['body']
        technical = body[body.index('## For the technical review'):]
        self.assertIn('## Modules to upgrade\n\n- `shop`: 19.0.1.0.0 → 19.0.1.1.0', technical)

    def test_modules_to_upgrade(self):
        """agent.local.035: a stored field, a file of `data` or an access rule ask an upgrade; a computed field not
        stored, or a file the database does not load, do not; a version not raised is said so."""
        self._odoo_module()
        base = git(self.repo, 'rev-parse', 'HEAD')
        self.assertEqual(agent.upgrades(self.repo, base), [])
        with open(os.path.join(self.repo, 'shop', 'models', 'order.py'), 'a') as fh:
            fh.write("    total = fields.Float(compute='_total')\n")
        with open(os.path.join(self.repo, 'shop', 'README.md'), 'w') as fh:
            fh.write('shop\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'computed')
        self.assertEqual(agent.upgrades(self.repo, base), [], 'nothing stored in the database changed')
        os.makedirs(os.path.join(self.repo, 'shop', 'security'))
        with open(os.path.join(self.repo, 'shop', 'security', 'ir.model.access.csv'), 'w') as fh:
            fh.write('id,name,model_id:id,group_id:id,perm_read\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'access')
        found = agent.upgrades(self.repo, base)
        self.assertEqual(found, [('shop', '19.0.1.0.0', '19.0.1.0.0')])
        self.assertEqual(agent.upgrades_text(found), ['- `shop`: 19.0.1.0.0 → 19.0.1.0.0, **version not raised**'])

    def test_a_version_forgotten(self):
        """agent.local.036: a run adds a stored field to a module without raising its version; once submitted,
        the change request names the module under the modules to upgrade, flagged as its version not raised."""
        self._odoo_module()
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_AGENT'] = 'odoo-version-forgotten'
        run = self.run_agent('12', auto=True)
        self.assertEqual(run['state'], 'submitted', run.get('reason'))
        self.assertIn("'19.0.1.0.0'", git(self.bare, 'show', '%s:shop/__manifest__.py' % run['branch']))
        body = self.gh.pulls[0]['body']
        technical = body[body.index('## For the technical review'):]
        self.assertIn('## Modules to upgrade\n\n- `shop`: 19.0.1.0.0 → 19.0.1.0.0, **version not raised**',
                      technical)

    def test_two_branches_raise_the_same_module(self):
        """agent.local.037: a run raised shop to 19.0.1.1.0 while another change merged into the base raised it to
        19.0.1.1.0 too; once submitted, the change request flags shop as its version not raised, naming the base."""
        self._odoo_module()
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_AGENT'] = 'odoo-field'
        run = self.run_agent('12')
        self.assertIn("'19.0.1.1.0'", git(self.repo, 'show', '%s:shop/__manifest__.py' % run['branch']))
        other = os.path.join(self.tmp, 'other')
        subprocess.run(['git', 'clone', '-q', self.bare, other], check=True)
        path = os.path.join(other, 'shop', '__manifest__.py')
        with open(path) as fh:
            text = fh.read()
        with open(path, 'w') as fh:
            fh.write(text.replace("'19.0.1.0.0'", "'19.0.1.1.0'"))
        git(other, '-c', 'user.name=Marc', '-c', 'user.email=marc@example.com', 'commit', '-qam', 'Another change')
        git(other, 'push', '-q', 'origin', 'main')
        out = agent.submit(self.repo, self.repo, '12')
        self.assertEqual(out['state'], 'submitted', out.get('reason'))
        body = self.gh.pulls[0]['body']
        technical = body[body.index('## For the technical review'):]
        self.assertIn('## Modules to upgrade\n\n- `shop`: 19.0.1.0.0 → 19.0.1.1.0, **version not raised**: '
                      '19.0.1.1.0 on the base', technical)
        self.assertEqual(agent.upgrades_text([('shop', '19.0.1.0.0', '19.0.1.2.0')], {'shop': '19.0.1.1.0'}),
                         ['- `shop`: 19.0.1.0.0 → 19.0.1.2.0'], 'higher than on the base: not flagged')

    def test_the_version_asked_of_odoo_projects_only(self):
        """agent.local.035: the assistant is asked to raise the version of a module in an odoo project only."""
        self._odoo_module('fastapi')
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_AGENT'] = 'odoo-field'
        run = self.run_agent('12', auto=True)
        self.assertEqual(run['state'], 'submitted', run.get('reason'))
        self.assertNotIn(agent.ODOO_VERSION, agent.prompt(
            {'ref': '12', 'title': 'x', 'body': self.gh.issues['12']['body']}, 'github', 'b', 'main', profile='fastapi'))
        self.assertNotIn('Modules to upgrade', self.gh.pulls[0]['body'])
        self.assertIn("'19.0.1.0.0'", git(self.bare, 'show', '%s:shop/__manifest__.py' % run['branch']))

    def test_the_specs_of_the_branch_have_errors(self):
        """agent.local.031: the submission refused, the ticket carries a signed not-submitted event with the
        errors, and no failed event."""
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_AGENT'] = 'no-scenario'
        self.assertEqual(self.run_agent()['state'], 'ready')
        with self.assertRaises(agent.AgentError):
            agent.submit(self.repo, self.repo, '12')
        events = cx.tracker(agent.tools(self.repo, self.repo)).read('12')['events']
        said = [e for e in events if e['event'] == 'not-submitted']
        self.assertEqual(len(said), 1)
        self.assertIn('did not submit', said[0]['text'])
        self.assertIn('shop.orders.004: no scenario', said[0]['text'])
        self.assertNotIn('failed', [e['event'] for e in events])
        self.assertEqual(agent.load(self.repo, '12')['state'], 'ready')

    def test_held_then_submitted(self):
        """agent.local.042: held because its specs had an error, then fixed and submitted, the run has no
        reason left."""
        self.gh.add(12, '[Shop] Delivery')
        os.environ['FAKE_AGENT'] = 'no-scenario'
        run = self.run_agent()
        with self.assertRaises(agent.AgentError):
            agent.submit(self.repo, self.repo, '12')
        self.assertIn('not submitted', agent.load(self.repo, '12')['reason'])
        with open(os.path.join(run['worktree'], 'openspec', 'specs', 'shop', 'orders', 'spec.md'), 'w') as fh:
            fh.write('---\nid: cap.shop.orders\ntype: capability\nmodule: shop\ntitle: Orders\n---\n# Orders\n\n'
                     '## Purpose\n\nOrders.\n\n## Requirements\n\n### Requirement: Delivery\n'
                     '`shop.orders.004` · **proposed** · delivery\n\nThe system SHALL show the delivery date.\n\n'
                     '#### Scenario: delivered\n- **GIVEN** an order\n- **WHEN** it is shown\n'
                     '- **THEN** it reads its delivery date\n')
        git(run['worktree'], 'commit', '-qam', 'Delivery scenario')
        out = agent.submit(self.repo, self.repo, '12')
        self.assertEqual((out['state'], out['reason']), ('submitted', ''))
        self.assertEqual(agent.load(self.repo, '12')['reason'], '')

    def test_changes_asked_resume_the_run(self):
        """agent.local.024: the product review asks for changes; the run goes on on its branch, its pull request updated."""
        self.gh.add(12, '[Shop] Delivery')
        first = self.run_agent('12', auto=True)
        self.assertEqual(first['state'], 'submitted')
        self.assertEqual([t['ref'] for t in agent.queue(self.repo, self.repo)['tickets']], [], 'nothing asked yet')
        with self.assertRaisesRegex(cx.ConnectorError, 'no change asked'):
            self.run_agent('12')
        self.gh.issues['12']['comments'].append(cx.signed(
            'product-review', 'Product review by Ann: changes asked.\n\nShow the date in the order list too.',
            verdict='changes'))
        tickets = agent.queue(self.repo, self.repo)['tickets']
        self.assertEqual([(t['ref'], t['resume'], t['why']) for t in tickets], [('12', True, 'changes')])
        os.environ['FAKE_AGENT'] = 'keep-prompt'
        run = self.run_agent('12', auto=True)
        self.assertEqual(run['state'], 'submitted', run.get('reason'))
        self.assertEqual(len(self.gh.pulls), 1, 'the same pull request, updated by the push')
        self.assertEqual(run['change_url'], first['change_url'])
        self.assertIn('change request is updated', run['message'])
        pushed = git(self.bare, 'log', '--format=%s', run['branch'])
        self.assertEqual(pushed.splitlines()[:3], ['Delivery date', 'Release notes: the entry of #12', 'Delivery date'],
                         'a new commit on the same branch; agent.local.056: its entry of the release notes not again')
        self.assertEqual(git(self.bare, 'show', '%s:CHANGELOG.md' % run['branch']).count('(#12)'), 1)
        with open(os.path.join(agent._path(self.repo, '12'), 'agent.log')) as fh:
            self.assertTrue(fh.read())
        comments = self.gh.issues['12']['comments']
        self.assertIn('goes on with the changes', comments[-2])
        self.assertEqual(cx.read_block(comments[-1]), {'event': 'built', 'change': 'https://gh/team/shop/pull/1',
                                                       'cost_usd': '2.5'})
        self.assertEqual(agent.queue(self.repo, self.repo)['tickets'], [], 'built again: nothing asked since')
        accepted = cx.signed('product-review', 'Product review by Ann: accepted.', verdict='accepted')
        self.gh.issues['12']['comments'] += [cx.signed('product-review', 'More', verdict='changes'), accepted]
        self.assertEqual(agent.queue(self.repo, self.repo)['tickets'], [], 'accepted after: nothing to do')
        self.gh.pulls[0]['state'] = 'MERGED'
        agent.queue(self.repo, self.repo)
        self.assertIsNone(agent.load(self.repo, '12'), 'merged: the run archived')
        self.assertEqual(self.gh.issues['12']['state'], 'closed', 'merged into the base: the ticket closed')
        self.assertIn('Delivered: https://gh/team/shop/pull/1 merged into', self.gh.issues['12']['comments'][-1])

    def test_a_base_the_forge_does_not_link(self):
        """connectors.tickets.011, agent.local.027: the pull request targets a branch that is not the
        default one, so the forge links it to no issue; the one the agent announced on the ticket counts."""
        self.gh.linked = False
        self.gh.add(12, '[Shop] Delivery')
        self.run_agent('12', auto=True)
        self.assertEqual(agent.queue(self.repo, self.repo)['tickets'], [])
        self.assertEqual(agent.load(self.repo, '12')['state'], 'submitted', 'still in review: not archived')
        t = cx.tracker(agent.tools(self.repo, self.repo))
        self.assertEqual(t.changes('12'), [{'url': 'https://gh/team/shop/pull/1', 'state': 'open'}])
        self.gh.issues['12']['comments'].append(cx.signed('product-review', 'Also in the list.', verdict='changes'))
        self.assertEqual([x['why'] for x in agent.queue(self.repo, self.repo)['tickets']], ['changes'])
        self.gh.pulls[0]['state'] = 'MERGED'
        agent.queue(self.repo, self.repo)
        self.assertIsNone(agent.load(self.repo, '12'))
        self.assertEqual(self.gh.issues['12']['state'], 'closed', 'merged: the ticket closed')

    def test_closed_unmerged_leaves_the_ticket_open(self):
        """agent.local.027: a change request closed without merge closes nothing."""
        self.gh.add(12, '[Shop] Delivery')
        self.run_agent('12', auto=True)
        self.gh.pulls[0]['state'] = 'CLOSED'
        agent.queue(self.repo, self.repo)
        self.assertIsNone(agent.load(self.repo, '12'), 'closed: the run archived')
        self.assertEqual(self.gh.issues['12']['state'], 'open')

    def test_changes_asked_and_nothing_done(self):
        """agent.local.024: a rework with no new commit is a failure, said on the ticket."""
        self.gh.add(12, '[Shop] Delivery')
        self.run_agent('12', auto=True)
        self.gh.issues['12']['comments'].append(cx.signed('product-review', 'Show it in the list.', verdict='changes'))
        os.environ['FAKE_AGENT'] = 'nothing'
        run = self.run_agent('12', auto=True)
        self.assertEqual((run['state'], run['reason']), ('failed', 'the assistant made no commit for the changes asked'))
        self.assertEqual(cx.read_block(self.gh.issues['12']['comments'][-1]), {'event': 'failed', 'cost_usd': '1.25'})
        self.assertEqual(len(self.gh.pulls), 1)

    def test_watch(self):
        """agent.local.017: built one after the other, a question left until answered, then resumed."""
        self.gh.add(12, '[Shop] Delivery')
        self.gh.add(13, '[Shop] Other')
        said = []
        done = agent.watch(self.repo, self.repo, once=True, command=self.cmd, submit=True, say=said.append)
        self.assertEqual([(r['ref'], r['state']) for r in done], [('12', 'submitted'), ('13', 'submitted')])
        self.assertEqual(len(self.gh.pulls), 2)
        self.assertIn('submitted at once', said[0])
        os.environ['FAKE_AGENT'] = 'question'
        self.gh.add(14, '[Shop] Third')
        done = agent.watch(self.repo, self.repo, once=True, command=self.cmd, submit=True, say=said.append)
        self.assertEqual([(r['ref'], r['state']) for r in done], [('14', 'question')])
        self.assertEqual(agent.watch(self.repo, self.repo, once=True, command=self.cmd, say=said.append), [],
                         'nothing to do before the answer')
        self.gh.issues['14']['comments'].append(cx.signed('answer', 'No: a Sunday moves to the Monday.'))
        os.environ['FAKE_AGENT'] = 'build'
        done = agent.watch(self.repo, self.repo, once=True, command=self.cmd, submit=True, say=said.append)
        self.assertEqual([(r['ref'], r['state']) for r in done], [('14', 'submitted')])
        self.assertTrue(any('resumes 14' in line for line in said))
        agent.save(self.repo, {'ref': '99', 'state': 'running', 'pid': os.getpid(), 'branch': 'b', 'worktree': 'w'})
        self.gh.add(15, '[Shop] Fourth')
        self.assertIsNone(agent.next_ticket(self.repo, self.repo), 'one run at a time')

    def test_watch_stopped_stops_its_run(self):
        """agent.local.017: SIGTERM to watch stops the assistant, the run failed and said on the ticket."""
        import signal
        import time
        self.gh.add(12, '[Shop] Delivery')
        cli = os.path.join(os.path.dirname(agent.__file__), 'cli.py')
        proc = subprocess.Popen([sys.executable, cli, 'agent', 'watch', '--repo', self.repo, '--command',
                                 '%s %s' % (sys.executable, self.script)], env=dict(os.environ, FAKE_AGENT='slow'),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        deadline = time.time() + 20
        while time.time() < deadline and not (agent.load(self.repo, '12') or {}).get('state') == 'running':
            time.sleep(0.2)
        time.sleep(0.5)
        proc.send_signal(signal.SIGTERM)
        out, _ = proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 0, out)
        self.assertIn('stopped', out)
        run = agent.load(self.repo, '12')
        self.assertEqual((run['state'], run['reason']), ('failed', 'stopped by the developer'))
        self.assertEqual(cx.read_block(self.gh.issues['12']['comments'][-1]), {'event': 'failed'})

    def test_read_by_a_program(self):
        """agent.local.044: watch --once --json, the JSON alone on the output, the lines on the error."""
        self.gh.add(12, '[Shop] Delivery')
        self.gh.add(13, '[Shop] Other')
        cli = os.path.join(os.path.dirname(agent.__file__), 'cli.py')
        proc = subprocess.run([sys.executable, cli, 'agent', 'watch', '--once', '--json', '--submit', '--repo',
                               self.repo, '--command', '%s %s' % (sys.executable, self.script)],
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual([(r['ref'], r['state']) for r in out['runs']], [('12', 'submitted'), ('13', 'submitted')])
        self.assertIn('builds 12', proc.stderr)
        self.assertIn('builds 13', proc.stderr)
        self.assertIn('12 submitted', proc.stderr)

    def test_the_tracker_out_of_reach(self):
        """agent.local.045: watch --once --json stopped on the tracker, its failure said in JSON."""
        self.gh.stop()
        self.addCleanup(setattr, self.gh, 'stop', lambda: None)
        cli = os.path.join(os.path.dirname(agent.__file__), 'cli.py')
        proc = subprocess.run([sys.executable, cli, 'agent', 'watch', '--once', '--json', '--repo', self.repo,
                               '--command', '%s %s' % (sys.executable, self.script)],
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertIs(out['ok'], False)
        self.assertEqual(out['tool'], 'GitHub')
        self.assertTrue(out['error'])
        self.assertEqual(out['runs'], [])

    def test_watch_waits_between_two_looks(self):
        sleep = mock.Mock(side_effect=KeyboardInterrupt)
        with self.assertRaises(KeyboardInterrupt):
            agent.watch(self.repo, self.repo, interval=2, command=self.cmd, say=lambda line: None, sleep=sleep)
        sleep.assert_called_once_with(120)

    def test_submitted_with_no_code_host(self):
        """agent.local.009: pushed, the developer told to open it."""
        self.gh.add(12, '[Shop] Delivery')
        self.run_agent()
        with mock.patch.object(cx.GitHubHost, 'open_change', side_effect=cx.NoCodeHost({}).open_change):
            out = agent.submit(self.repo, self.repo, '12')
        self.assertIn('open the change request', out['message'])

    def test_a_jira_ticket_names_its_key(self):
        """agent.local.009: the title carries the key, no Closes."""
        self.gh.add(12, '[Shop] Delivery')
        self.run_agent()
        record = agent.load(self.repo, '12')
        record.update(ref='SHOP-12', tracker='jira')
        os.rename(agent._path(self.repo, '12'), agent._path(self.repo, 'SHOP-12'))
        agent.save(self.repo, record)
        agent.submit(self.repo, self.repo, 'SHOP-12')
        pull = self.gh.pulls[0]
        self.assertEqual(pull['title'], 'SHOP-12: [Shop] Delivery')
        self.assertNotIn('Closes', pull['body'])

    def test_discarded_gives_the_ticket_back(self):
        """agent.local.010."""
        self.gh.add(12, '[Shop] Delivery')
        run = self.run_agent()
        out = agent.discard(self.repo, self.repo, '12')
        self.assertEqual(out['state'], 'discarded')
        self.assertFalse(os.path.exists(run['worktree']))
        self.assertEqual(git(self.repo, 'branch', '--list', run['branch']), '')
        self.assertEqual(self.gh.issues['12']['assignees'], [])
        self.assertIn('discarded', self.gh.issues['12']['comments'][-1])
        self.assertEqual(agent.all_runs(self.repo), [])
        self.assertTrue(os.path.exists(os.path.join(out['archive'], 'agent.log')), 'agent.local.023: the log kept')
        self.assertTrue(os.path.exists(os.path.join(out['archive'], 'run.json')))

    def test_the_cli_answers_json(self):
        """agent.local.011."""
        self.gh.add(12, '[Shop] Delivery')
        self.run_agent()
        cli = os.path.join(os.path.dirname(agent.__file__), 'cli.py')
        out = subprocess.run([sys.executable, cli, 'agent', 'status', '--json', '--repo', self.repo],
                             capture_output=True, text=True)
        runs = json.loads(out.stdout)['runs']
        self.assertEqual([(r['ref'], r['state']) for r in runs], [('12', 'ready')])
        for key in ('branch', 'worktree', 'commits', 'files', 'summary', 'question', 'change_url'):
            self.assertIn(key, runs[0])


class TestTrackersForTheAgent(unittest.TestCase):
    """The tracker operations the agent adds, on GitLab and Jira."""

    def setUp(self):
        try:
            from test_connectors import Fake
        except ImportError:
            from tests.test_connectors import Fake
        self.fake = Fake()
        self.addCleanup(self.fake.stop)

    def s(self, tracker, project):
        return {'tracker': {'tool': tracker, 'url': self.fake.url, 'project': project, 'user': 'ann@acme.com',
                            'token': 'tok', 'host': ''},
                'code_host': {'tool': 'gitlab', 'url': self.fake.url, 'project': 'team/shop', 'token': 'tok', 'host': ''},
                'docs': {'tool': 'none'}, 'warnings': []}

    def test_gitlab(self):
        f = self.fake
        f.routes[('GET', '/api/v4/projects/team%2Fshop/issues?')] = [
            {'iid': 4, 'title': 'Delivery', 'web_url': 'https://gl/4', 'description': BODY, 'assignees': []}]
        f.routes[('GET', '/api/v4/user')] = {'id': 77, 'username': 'robin'}
        f.routes[('PUT', '/api/v4/projects/team%2Fshop/issues/4')] = {}
        f.routes[('POST', '/api/v4/projects/team%2Fshop/merge_requests')] = {'web_url': 'https://gl/mr/9'}
        t = cx.tracker(self.s('gitlab', 'team/shop'))
        self.assertEqual(t.waiting()[0]['ref'], '4')
        self.assertEqual(t.take('4'), 'robin')
        self.assertEqual(f.sent('PUT', '/api/v4/projects/team%2Fshop/issues/4')[0][2], {'assignee_ids': [77]})
        t.give_back('4')
        self.assertEqual(f.sent('PUT', '/api/v4/projects/team%2Fshop/issues/4')[1][2], {'assignee_ids': []})
        out = cx.code_host(self.s('gitlab', 'team/shop')).open_change('build/4-x', 'main', 'Delivery', 'Closes #4')
        self.assertEqual(out, {'url': 'https://gl/mr/9'})
        self.assertEqual(f.sent('POST', '/api/v4/projects/team%2Fshop/merge_requests')[0][2]['source_branch'], 'build/4-x')
        f.routes[('PUT', '/api/v4/projects/team%2Fshop/merge_requests/9')] = {}     # agent.local.032
        cx.code_host(self.s('gitlab', 'team/shop')).update_change(
            'https://gl/team/shop/-/merge_requests/9', 'Delivery', 'Closes #4 again')
        self.assertEqual(f.sent('PUT', '/api/v4/projects/team%2Fshop/merge_requests/9')[0][2],
                         {'description': 'Closes #4 again'})
        f.routes[('GET', '/api/v4/projects/team%2Fshop/merge_requests/9')] = {'description': 'By hand'}  # 033
        self.assertEqual(cx.code_host(self.s('gitlab', 'team/shop')).description(
            'https://gl/team/shop/-/merge_requests/9'), 'By hand')

    def test_jira(self):
        f = self.fake
        f.routes[('GET', '/rest/api/3/search/jql')] = {'issues': [{'key': 'SHOP-12', 'fields': {
            'summary': 'Delivery', 'description': cx.to_adf(BODY)}}]}
        f.routes[('GET', '/rest/api/3/myself')] = {'accountId': 'acc-1', 'displayName': 'Robin Dev'}
        f.routes[('PUT', '/rest/api/3/issue/SHOP-12/assignee')] = (204, {})
        f.routes[('POST', '/rest/api/3/issue/SHOP-12/comment')] = {}
        t = cx.tracker(self.s('jira', 'SHOP'))
        waiting = t.waiting()
        self.assertEqual(waiting[0]['ref'], 'SHOP-12')
        self.assertEqual(cx.read_block(waiting[0]['body'])['requirements'], ['shop.orders.004'])
        self.assertIn('assignee%20is%20EMPTY', f.sent('GET', '/rest/api/3/search/jql')[0][1])
        self.assertEqual(t.take('SHOP-12'), 'Robin Dev')
        self.assertEqual(f.sent('PUT', '/rest/api/3/issue/SHOP-12/assignee')[0][2], {'accountId': 'acc-1'})
        t.give_back('SHOP-12')
        self.assertEqual(f.sent('PUT', '/rest/api/3/issue/SHOP-12/assignee')[1][2], {'accountId': None})
        t.comment('SHOP-12', 'A question')
        self.assertEqual(f.sent('POST', '/rest/api/3/issue/SHOP-12/comment')[0][2]['body']['type'], 'doc')


if __name__ == '__main__':
    unittest.main()
