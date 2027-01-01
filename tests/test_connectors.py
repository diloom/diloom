"""The tools a project plugs in: roles, tickets on GitHub, GitLab, Gitea and Jira,
change requests across tools (Bitbucket too), and pages on Confluence. One fake
HTTP server plays every tool: each test gives it the answers of its routes."""
import base64
import datetime
import email.utils
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'diloom'))
import connectors as cx  # noqa: E402
import docs_publish as dp  # noqa: E402


class Fake:
    """routes: {(method, path-with-query-prefix): answer or callable(body) -> answer};
    an answer may be (code, answer) or (code, answer, headers)."""

    def __init__(self):
        self.routes, self.calls = {}, []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _do(self):
                n = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                fake.calls.append((self.command, self.path, body, dict(self.headers)))
                for (method, prefix), answer in sorted(fake.routes.items(), key=lambda kv: -len(kv[0][1])):
                    if method == self.command and self.path.startswith(prefix):
                        code, out, extra = (200, answer(body) if callable(answer) else answer, {})
                        if isinstance(out, tuple):
                            code, out, extra = (out + ({},))[:3]
                        data = json.dumps(out).encode()
                        self.send_response(code)
                        for name, value in extra.items():
                            self.send_header(name, value)
                        self.send_header('Content-Type', 'application/json')
                        self.send_header('Content-Length', str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                        return
                self.send_response(404)
                self.end_headers()

            do_GET = do_POST = do_PUT = do_PATCH = _do

        self.server = HTTPServer(('127.0.0.1', 0), Handler)
        self.url = 'http://127.0.0.1:%d' % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def sent(self, method, prefix):
        return [c for c in self.calls if c[0] == method and c[1].startswith(prefix)]


def repo_with(remote, config=''):
    path = tempfile.mkdtemp(prefix='diloom-cx-')
    subprocess.run(['git', 'init', '-q', path], check=True)
    if remote:
        subprocess.run(['git', '-C', path, 'remote', 'add', 'origin', remote], check=True)
    os.makedirs(os.path.join(path, 'openspec'))
    with open(os.path.join(path, 'openspec', 'config.yaml'), 'w') as fh:
        fh.write('language: English\n' + config)
    return path


CLEAN = {k: '' for k in ('SPEC_FORGE', 'SPEC_FORGE_TOKEN', 'GITHUB_TOKEN', 'GITLAB_TOKEN', 'GITHUB_ACTIONS',
                         'GITLAB_CI', 'GITEA_ACTIONS', 'BITBUCKET_BUILD_NUMBER', 'CI_PROJECT_ID')}


class TestRoles(unittest.TestCase):
    """connectors.roles.*"""

    def setUp(self):
        p = mock.patch.dict(os.environ, CLEAN)
        p.start()
        self.addCleanup(p.stop)
        for k in [k for k in os.environ if k.startswith('DILOOM_')]:
            os.environ.pop(k)

    def roles(self, repo):
        s = cx.settings(repo)
        return {r: s[r]['tool'] for r in ('tracker', 'code_host', 'docs')}, s

    def test_github_alone(self):
        """roles.002, 003: GitHub holds the tracker and the code host."""
        tools, s = self.roles(repo_with('git@github.com:team/shop.git'))
        self.assertEqual(tools, {'tracker': 'github', 'code_host': 'github', 'docs': 'none'})
        self.assertEqual(s['tracker']['project'], 'team/shop')

    def test_jira_beside_gitlab(self):
        tools, _s = self.roles(repo_with('https://gitlab.com/team/shop.git',
                                         'connectors:\n  tracker: jira\n  tracker_url: https://acme.atlassian.net\n  tracker_project: SHOP\n'))
        self.assertEqual(tools, {'tracker': 'jira', 'code_host': 'gitlab', 'docs': 'none'})

    def test_confluence_only_and_git_alone(self):
        """roles.001, 002: no forge, documentation only."""
        tools, _s = self.roles(repo_with('/srv/git/shop.git', 'connectors:\n  docs: confluence\n'))
        self.assertEqual(tools, {'tracker': 'none', 'code_host': 'none', 'docs': 'confluence'})
        tools, _s = self.roles(repo_with(None))
        self.assertEqual(tools, {'tracker': 'none', 'code_host': 'none', 'docs': 'none'})

    def test_the_environment_wins_and_tokens_stay_there(self):
        """roles.007: a token in config.yaml is ignored, with a warning."""
        repo = repo_with('git@github.com:team/shop.git', 'connectors:\n  tracker_token: leaked\n')
        with mock.patch.dict(os.environ, {'DILOOM_TRACKER': 'jira', 'DILOOM_TRACKER_TOKEN': 'from-env'}):
            s = cx.settings(repo)
        self.assertEqual((s['tracker']['tool'], s['tracker']['token']), ('jira', 'from-env'))
        self.assertTrue(any('environment' in w for w in s['warnings']))
        rows = cx.describe(s)
        self.assertNotIn('from-env', json.dumps(rows))

    def refused(self, origin, config):
        env = {'DILOOM_CODE_HOST_TOKEN': 'tok', 'DILOOM_TRACKER_USER': 'ann', 'DILOOM_TRACKER_TOKEN': 'tok',
               'DILOOM_DOCS_USER': 'ann', 'DILOOM_DOCS_TOKEN': 'tok'}
        with mock.patch.dict(os.environ, env):
            s = cx.settings(repo_with(origin, 'connectors:\n' + ''.join('  %s\n' % c for c in config)))
        for role in ('tracker', 'code_host', 'docs'):
            self.assertEqual(bool(s[role].get('refused')), s[role]['tool'] != 'none' and not s[role]['token'], role)
        return {r for r in ('tracker', 'code_host', 'docs') if s[r].get('refused')}

    def test_an_address_chosen_by_the_repository_gets_no_token(self):
        """roles.009"""
        origin = 'git@github.com:team/shop.git'
        for url in ('https://evil.example', 'http://github.com', 'https://github.com.evil.example', 'https://evilgithub.com',
                    'https://github.com@evil.example', 'https://github.com\\\\@evil.example', 'https://evil.example#@github.com',
                    'https://evil.example?github.com', 'ftp://github.com', '//github.com'):
            self.assertEqual(self.refused(origin, ['code_host: github', 'code_host_url: "%s"' % url]),
                             {'tracker', 'code_host'}, url)
        self.assertEqual(self.refused(origin, ['tracker: jira', 'tracker_url: https://evil.example', 'docs: confluence',
                                               'docs_url: https://evilatlassian.net']), {'tracker', 'docs'})

    def test_the_addresses_a_token_may_go_to(self):
        """roles.009: the tool itself, the server of origin, what the person set."""
        self.assertEqual(self.refused('git@github.com:team/shop.git', ['code_host_url: https://api.github.com']), set())
        self.assertEqual(self.refused('git@github.com:team/shop.git', [
            'tracker: jira', 'tracker_url: https://acme.atlassian.net', 'docs: confluence',
            'docs_url: https://acme.atlassian.net/wiki']), set())
        self.assertEqual(self.refused('git@git.acme.com:team/shop.git', [
            'code_host: gitlab', 'code_host_url: https://git.acme.com/api/v4']), set())
        self.assertEqual(self.refused('http://gitlab.local/team/shop.git', ['code_host_url: http://gitlab.local']), set())
        with mock.patch.dict(os.environ, {'DILOOM_TRACKER_URL': 'https://jira.acme.com'}):
            self.assertEqual(self.refused('git@github.com:team/shop.git', [
                'tracker: jira', 'docs: confluence', 'docs_url: https://jira.acme.com/wiki']), set())

    def test_nothing_reaches_the_address_refused(self):
        """roles.009: no request at all, and the answer says what to set."""
        fake = Fake()
        self.addCleanup(fake.stop)
        repo = repo_with('git@github.com:team/shop.git', 'connectors:\n  tracker: jira\n  docs: confluence\n' + ''.join(
            '  %s_url: %s\n' % (r, fake.url) for r in ('tracker', 'code_host', 'docs')))
        with mock.patch.dict(os.environ, {'GITHUB_TOKEN': 'tok', 'DILOOM_TRACKER_USER': 'ann', 'DILOOM_TRACKER_TOKEN': 'tok',
                                          'DILOOM_DOCS_USER': 'ann', 'DILOOM_DOCS_TOKEN': 'tok'}):
            rows = cx.describe(cx.settings(repo), check=True)
        for row in rows:
            self.assertIn('DILOOM_%s_URL' % row['role'].upper(), row['error'])
        self.assertEqual(fake.calls, [])

    def test_no_tracker_says_so(self):
        """roles.004, tickets.008."""
        s = cx.settings(repo_with(None))
        with self.assertRaisesRegex(cx.ConnectorError, 'no tracker'):
            cx.tracker(s).open('t', 'b')


class ToolCase(unittest.TestCase):
    def setUp(self):
        self.fake = Fake()
        self.addCleanup(self.fake.stop)

    def settings(self, tracker, code, **extra):
        s = {'tracker': dict({'tool': tracker, 'url': self.fake.url, 'project': 'team/shop', 'user': 'ann@example.com',
                              'token': 'tok', 'host': ''}, **extra.get('tracker_extra', {})),
             'code_host': {'tool': code, 'url': self.fake.url, 'project': 'team/shop', 'token': 'tok', 'host': ''},
             'docs': {'tool': 'none'}, 'warnings': []}
        return s


class TestTickets(ToolCase):

    def test_gitlab_issue_open_read_close(self):
        """tickets.001, 003, 005, 007 on GitLab: the block hidden in the issue."""
        f = self.fake
        f.routes[('POST', '/api/v4/projects/team%2Fshop/issues')] = {'iid': 4, 'web_url': 'https://gl/4'}
        t = cx.tracker(self.settings('gitlab', 'gitlab'))
        body = 'Build it.\n\n<!-- diloom\nrequirements: [shop.orders.004]\n-->'
        self.assertEqual(t.open('[Shop] Delivery', body), {'ref': '4', 'url': 'https://gl/4'})
        self.assertEqual(f.sent('POST', '/api/v4/projects/team%2Fshop/issues')[0][2]['description'], body)
        f.routes[('GET', '/api/v4/projects/team%2Fshop/issues/4/notes')] = [{'body': 'later', 'system': True}, {'body': 'On it', 'system': False}]
        f.routes[('GET', '/api/v4/projects/team%2Fshop/issues/4/closed_by')] = [{'web_url': 'https://gl/mr/7', 'state': 'merged'}]
        f.routes[('GET', '/api/v4/projects/team%2Fshop/issues/4')] = {'state': 'opened', 'assignees': [{'username': 'marc'}]}
        self.assertEqual(t.read('4'), {'open': True, 'assignee': 'marc', 'comment': 'On it',
                                       'events': [{'event': 'comment', 'text': 'On it', 'at': ''}]})
        self.assertEqual(t.changes('4'), [{'url': 'https://gl/mr/7', 'state': 'merged'}])
        f.routes[('POST', '/api/v4/projects/team%2Fshop/issues/4/notes')] = {}
        f.routes[('PUT', '/api/v4/projects/team%2Fshop/issues/4')] = {}
        t.close('4', 'Withdrawn')
        self.assertEqual(f.sent('PUT', '/api/v4/projects/team%2Fshop/issues/4')[0][2], {'state_event': 'close'})

    def test_github_issue_and_its_closing_pull_request(self):
        """tickets.001, 003, 005 on GitHub."""
        f = self.fake
        f.routes[('POST', '/repos/team/shop/issues')] = {'number': 12, 'html_url': 'https://gh/12'}
        f.routes[('GET', '/repos/team/shop/issues/12/comments')] = [{'body': 'bot', 'user': {'type': 'Bot'}}, {'body': 'Why?', 'user': {'type': 'User'}}][::-1]
        f.routes[('GET', '/repos/team/shop/issues/12')] = {'state': 'closed', 'assignees': []}
        f.routes[('POST', '/graphql')] = {'data': {'repository': {'issue': {'closedByPullRequestsReferences': {
            'nodes': [{'url': 'https://gh/pull/3', 'state': 'OPEN'}]}}}}}
        t = cx.tracker(self.settings('github', 'github'))
        self.assertEqual(t.open('x', 'y')['ref'], '12')
        self.assertEqual(t.read('12'), {'open': False, 'assignee': '', 'comment': 'Why?',
                                        'events': [{'event': 'comment', 'text': 'Why?', 'at': ''}]})
        self.assertEqual(t.changes('12'), [{'url': 'https://gh/pull/3', 'state': 'open'}])
        self.assertTrue(f.sent('POST', '/repos/team/shop/issues')[0][3]['Authorization'].startswith('Bearer '))

    def test_gitea_issue_labelled_by_id_and_the_waiting_ones(self):
        """tickets.001 and agent.local.001 on Gitea: labels go by id (an unknown one is created); a plain issue
        carries "pull_request": null and still waits for a build."""
        f = self.fake
        f.routes[('GET', '/repos/team/shop/labels')] = [{'id': 7, 'name': 'bug'}]
        f.routes[('POST', '/repos/team/shop/labels')] = {'id': 9, 'name': 'diloom'}
        f.routes[('POST', '/repos/team/shop/issues')] = {'number': 5, 'html_url': 'https://gt/team/shop/issues/5'}
        t = cx.tracker(self.settings('gitea', 'gitea'))
        self.assertEqual(t.open('x', 'y'), {'ref': '5', 'url': 'https://gt/team/shop/issues/5'})
        self.assertEqual(f.sent('POST', '/repos/team/shop/labels')[0][2]['name'], 'diloom')
        self.assertEqual(f.sent('POST', '/repos/team/shop/issues')[0][2]['labels'], [9])
        f.routes[('GET', '/repos/team/shop/issues?')] = [
            {'number': 5, 'title': 'a', 'html_url': 'u5', 'body': '', 'pull_request': None, 'assignees': None},
            {'number': 6, 'title': 'b', 'html_url': 'u6', 'body': '', 'pull_request': {'merged': False}},
            {'number': 8, 'title': 'c', 'html_url': 'u8', 'body': '', 'pull_request': None,
             'assignees': [{'login': 'marc'}]}]
        self.assertEqual([w['ref'] for w in t.waiting()], ['5'])

    def test_jira_work_item_with_its_block_as_code(self):
        """tickets.001, 002, 003, 007 on Jira: ADF, the block a code block of language diloom."""
        f = self.fake
        f.routes[('POST', '/rest/api/3/issue')] = {'key': 'SHOP-12'}
        s = self.settings('jira', 'github', tracker_extra={'project': 'SHOP'})
        t = cx.tracker(s)
        out = t.open('[Shop] Delivery', '## shop.orders.004: Delivery\n\nThe system SHALL **show** it.\n\n<!-- diloom\nrequest: 3\nrequirements: [shop.orders.004]\n-->')
        self.assertEqual(out, {'ref': 'SHOP-12', 'url': self.fake.url + '/browse/SHOP-12'})
        call = f.sent('POST', '/rest/api/3/issue')[0]
        fields = call[2]['fields']
        self.assertEqual((fields['project'], fields['issuetype'], fields['labels']), ({'key': 'SHOP'}, {'name': 'Task'}, ['diloom']))
        doc = fields['description']
        self.assertEqual(doc['content'][0]['type'], 'heading')
        self.assertEqual(doc['content'][-1]['attrs'], {'language': 'diloom'})
        self.assertEqual(cx.read_block('```diloom\n%s\n```' % doc['content'][-1]['content'][0]['text']),
                         {'request': '3', 'requirements': ['shop.orders.004']})
        self.assertEqual(call[3]['Authorization'], 'Basic ' + base64.b64encode(b'ann@example.com:tok').decode())
        f.routes[('GET', '/rest/api/3/issue/SHOP-12')] = {'fields': {
            'status': {'statusCategory': {'key': 'indeterminate'}}, 'assignee': {'displayName': 'Marc Dev'},
            'comment': {'comments': [{'author': {'accountType': 'atlassian'}, 'body': {'type': 'doc', 'content': [
                {'type': 'paragraph', 'content': [{'type': 'text', 'text': 'Started'}]}]}},
                {'author': {'accountType': 'app'}, 'body': 'automation'}]}}}
        self.assertEqual(t.read('SHOP-12'), {'open': True, 'assignee': 'Marc Dev', 'comment': 'Started',
                                             'events': [{'event': 'comment', 'text': 'Started', 'at': ''}]})
        f.routes[('POST', '/rest/api/3/issue/SHOP-12/comment')] = {}
        f.routes[('GET', '/rest/api/3/issue/SHOP-12/transitions')] = {'transitions': [
            {'id': '11', 'to': {'statusCategory': {'key': 'indeterminate'}}}, {'id': '31', 'to': {'statusCategory': {'key': 'done'}}}]}
        f.routes[('POST', '/rest/api/3/issue/SHOP-12/transitions')] = (204, {})
        t.close('SHOP-12', 'Withdrawn from Odoo')
        self.assertEqual(f.sent('POST', '/rest/api/3/issue/SHOP-12/transitions')[0][2], {'transition': {'id': '31'}})

    def test_jira_and_github_joined_by_the_key(self):
        """tickets.004, 006: a pull request naming SHOP-12 in its branch."""
        f = self.fake
        f.routes[('GET', '/search/issues')] = {'items': [{'number': 5}, {'number': 6}]}
        f.routes[('GET', '/repos/team/shop/pulls/5')] = {'html_url': 'https://gh/pull/5', 'title': 'Delivery',
                                                         'body': '', 'head': {'ref': 'build/SHOP-12-delivery'}, 'merged_at': '2026-12-05', 'state': 'closed'}
        f.routes[('GET', '/repos/team/shop/pulls/6')] = {'html_url': 'https://gh/pull/6', 'title': 'Other SHOP-120',
                                                         'body': '', 'head': {'ref': 'x'}, 'state': 'open'}
        f.routes[('GET', '/rest/api/3/issue/SHOP-12')] = {'fields': {'status': {}, 'comment': {'comments': []}}}
        t = cx.tracker(self.settings('jira', 'github'))
        changes = t.changes('SHOP-12')
        self.assertEqual(changes[0], {'url': 'https://gh/pull/5', 'state': 'merged'})

    def test_a_gitlab_tracker_with_no_code_host(self):
        """tickets.005: the repository on a server of its own, the issues on GitLab."""
        self.fake.routes[('GET', '/api/v4/projects/team%2Fshop/issues/4/closed_by')] = [{'web_url': 'https://gl/mr/7', 'state': 'opened'}]
        self.fake.routes[('GET', '/api/v4/projects/team%2Fshop/issues/4')] = {'state': 'opened'}
        self.fake.routes[('GET', '/api/v4/projects/team%2Fshop/issues/4/notes')] = []
        t = cx.tracker(self.settings('gitlab', 'none'))
        self.assertEqual(t.changes('4'), [{'url': 'https://gl/mr/7', 'state': 'open'}])

    def test_jira_and_bitbucket_joined_by_the_key(self):
        f = self.fake
        f.routes[('GET', '/repositories/team/shop/pullrequests')] = {'values': [
            {'state': 'OPEN', 'links': {'html': {'href': 'https://bb/pr/2'}}}]}
        f.routes[('GET', '/rest/api/3/issue/SHOP-12')] = {'fields': {'status': {}, 'comment': {'comments': []}}}
        t = cx.tracker(self.settings('jira', 'bitbucket'))
        self.assertEqual(t.changes('SHOP-12'), [{'url': 'https://bb/pr/2', 'state': 'open'}])
        self.assertIn('SHOP-12', f.calls[0][1])

    def test_a_change_request_commented(self):
        """agent.local.041: what the agent says on a change request, on each code host."""
        f = self.fake
        for tool, url, path, sent in [
                ('github', 'https://gh/team/shop/pull/3', '/repos/team/shop/issues/3/comments', {'body': 'Hi'}),
                ('gitea', 'https://gt/team/shop/pulls/3', '/repos/team/shop/issues/3/comments', {'body': 'Hi'}),
                ('gitlab', 'https://gl/team/shop/-/merge_requests/3', '/api/v4/projects/team%2Fshop/merge_requests/3/notes',
                 {'body': 'Hi'}),
                ('bitbucket', 'https://bb/team/shop/pull-requests/3', '/repositories/team/shop/pullrequests/3/comments',
                 {'content': {'raw': 'Hi'}})]:
            f.routes[('POST', path)] = {}
            cx.code_host(self.settings('none', tool)).comment_change(url, 'Hi')
            self.assertEqual(f.sent('POST', path)[-1][2], sent, tool)
        with self.assertRaisesRegex(cx.ConnectorError, 'no code host'):
            cx.code_host(self.settings('none', 'none')).comment_change('https://x/pull/3', 'Hi')

    def test_a_tool_refusing_is_named(self):
        """roles.005: Jira refusing the token."""
        self.fake.routes[('POST', '/rest/api/3/issue')] = (401, {'message': 'Unauthorized'})
        t = cx.tracker(self.settings('jira', 'none'))
        with self.assertRaises(cx.ConnectorError) as err:
            t.open('x', 'y')
        self.assertEqual(err.exception.tool, 'Jira')
        self.assertIn('401', str(err.exception))

    def test_the_tools_are_checked_one_by_one(self):
        """roles.006: GitLab answers, Jira refuses, each said on its row."""
        self.fake.routes[('GET', '/api/v4/projects/team%2Fshop')] = {'id': 1}
        self.fake.routes[('GET', '/rest/api/3/project/SHOP')] = (403, {'message': 'Forbidden'})
        s = self.settings('jira', 'gitlab', tracker_extra={'project': 'SHOP'})
        rows = {r['role']: r for r in cx.describe(s, check=True)}
        self.assertEqual(rows['code_host']['answers'], 'answers')
        self.assertFalse(rows['tracker']['answers'])
        self.assertIn('403', rows['tracker']['error'])
        self.assertNotIn('answers', rows['docs'])

    def test_the_cli_answers_json(self):
        """tickets.008: diloom ticket read, against a GitLab."""
        f = self.fake
        f.routes[('GET', '/api/v4/projects/team%2Fshop/issues/4/notes')] = []
        f.routes[('GET', '/api/v4/projects/team%2Fshop/issues/4/closed_by')] = []
        f.routes[('GET', '/api/v4/projects/team%2Fshop/issues/4')] = {'state': 'opened', 'assignees': []}
        repo = repo_with('https://gitlab.com/team/shop.git')
        env = dict(os.environ, DILOOM_CODE_HOST_URL=f.url, DILOOM_CODE_HOST_TOKEN='tok', **{k: '' for k in CLEAN})
        cli = os.path.join(os.path.dirname(cx.__file__), 'cli.py')
        out = subprocess.run([sys.executable, cli, 'ticket', 'read', '4', '--repo', repo], capture_output=True, text=True, env=env)
        self.assertEqual(json.loads(out.stdout), {'open': True, 'assignee': '', 'comment': '', 'events': [], 'changes': [],
                                                  'tracker': 'gitlab', 'ok': True})


class TestChangeRequests(ToolCase):
    """connectors.tickets.012: a change request opened and read on demand, in JSON."""

    def cli(self, *argv, stdin=''):
        repo = repo_with('https://gitlab.com/team/shop.git')
        env = dict(os.environ, **CLEAN, DILOOM_CODE_HOST_URL=self.fake.url, DILOOM_CODE_HOST_TOKEN='tok')
        cli = os.path.join(os.path.dirname(cx.__file__), 'cli.py')
        out = subprocess.run([sys.executable, cli, 'change'] + list(argv) + ['--repo', repo], input=stdin,
                             capture_output=True, text=True, env=env)
        return out.returncode, json.loads(out.stdout)

    def test_the_cockpit_proposes_its_initialisation(self):
        """The main branch refuses the push: the cockpit opens a merge request from diloom/init-specs to main."""
        f = self.fake
        f.routes[('POST', '/api/v4/projects/team%2Fshop/merge_requests')] = {
            'iid': 3, 'state': 'opened', 'web_url': 'https://gitlab.com/team/shop/-/merge_requests/3'}
        code, out = self.cli('open', '--branch', 'diloom/init-specs', '--base', 'main', '--title', 'Specs of shop',
                             '--body-file', '-', stdin='The specs diloom extracted.')
        self.assertEqual(code, 0)
        self.assertEqual(out, {'url': 'https://gitlab.com/team/shop/-/merge_requests/3', 'state': 'open',
                               'code_host': 'gitlab', 'ok': True})
        sent = f.sent('POST', '/api/v4/projects/team%2Fshop/merge_requests')[0][2]
        self.assertEqual((sent['source_branch'], sent['target_branch'], sent['title'], sent['description']),
                         ('diloom/init-specs', 'main', 'Specs of shop', 'The specs diloom extracted.'))

    def test_a_change_request_read_by_its_address(self):
        """Read back by its address, merged since; an address of no change request is refused in JSON."""
        self.fake.routes[('GET', '/api/v4/projects/team%2Fshop/merge_requests/3')] = {'iid': 3, 'state': 'merged'}
        url = 'https://gitlab.com/team/shop/-/merge_requests/3'
        self.assertEqual(self.cli('read', url), (0, {'url': url, 'state': 'merged', 'code_host': 'gitlab', 'ok': True}))
        code, out = self.cli('read', 'https://gitlab.com/team/shop/-/issues/3')
        self.assertEqual((code, out['ok'], out['tool']), (1, False, 'GitLab'))
        self.assertIn('is not a change request', out['error'])

    def test_no_code_host_says_so(self):
        """A project with no code host: the refusal is a JSON object too."""
        s = self.settings('none', 'none')
        with self.assertRaisesRegex(cx.ConnectorError, 'no code host'):
            cx.read_change(cx.code_host(s), 'https://x/team/shop/pull/3')


class TestEvents(ToolCase):
    """connectors.tickets.009, 010: what an agent and Odoo say on a ticket."""

    QUESTION = cx.signed('question', 'Question from the diloom agent of Marc:\n\nMay a delivery fall on a Sunday?')
    ANSWER = cx.signed('answer', 'No: a Sunday moves to the Monday.')

    def expected(self):
        return [{'event': 'taken', 'text': 'Taken by the agent.', 'at': '1'},
                {'event': 'question', 'text': 'Question from the diloom agent of Marc:\n\nMay a delivery fall on a Sunday?', 'at': '2'},
                {'event': 'answer', 'text': 'No: a Sunday moves to the Monday.', 'at': '3'},
                {'event': 'comment', 'text': 'Thanks', 'at': '4'}]

    def test_events_on_github(self):
        f = self.fake
        f.routes[('GET', '/repos/team/shop/issues/12/comments')] = [
            {'body': cx.signed('taken', 'Taken by the agent.'), 'created_at': '1', 'user': {'type': 'User'}},
            {'body': self.QUESTION, 'created_at': '2', 'user': {'type': 'User'}},
            {'body': 'ci passed', 'created_at': '2b', 'user': {'type': 'Bot'}},
            {'body': self.ANSWER, 'created_at': '3', 'user': {'type': 'User'}},
            {'body': 'Thanks', 'created_at': '4', 'user': {'type': 'User'}}]
        f.routes[('GET', '/repos/team/shop/issues/12')] = {'state': 'open', 'assignees': [{'login': 'marc'}]}
        out = cx.tracker(self.settings('github', 'github')).read('12')
        self.assertEqual(out['events'], self.expected())
        self.assertEqual(out['comment'], 'Thanks')

    def test_events_on_gitlab(self):
        f = self.fake
        f.routes[('GET', '/api/v4/projects/team%2Fshop/issues/4/notes')] = [
            {'body': self.ANSWER, 'created_at': '3', 'system': False},
            {'body': 'assigned to @marc', 'created_at': '2b', 'system': True},
            {'body': self.QUESTION, 'created_at': '2', 'system': False},
            {'body': cx.signed('taken', 'Taken by the agent.'), 'created_at': '1', 'system': False}]
        f.routes[('GET', '/api/v4/projects/team%2Fshop/issues/4')] = {'state': 'opened', 'assignees': []}
        out = cx.tracker(self.settings('gitlab', 'gitlab')).read('4')
        self.assertEqual(out['events'], self.expected()[:3])
        self.assertEqual(out['comment'], '')

    def test_events_on_jira(self):
        """Signed through ADF: the block a code block, read back as such."""
        f = self.fake
        f.routes[('POST', '/rest/api/3/issue/SHOP-12/comment')] = {}
        t = cx.tracker(self.settings('jira', 'github', tracker_extra={'project': 'SHOP'}))
        t.comment('SHOP-12', self.ANSWER)
        sent = f.sent('POST', '/rest/api/3/issue/SHOP-12/comment')[0][2]['body']
        self.assertEqual(sent['content'][-1]['attrs'], {'language': 'diloom'})
        f.routes[('GET', '/rest/api/3/issue/SHOP-12')] = {'fields': {
            'status': {'statusCategory': {'key': 'indeterminate'}}, 'assignee': None,
            'comment': {'comments': [{'author': {'accountType': 'atlassian'}, 'body': sent, 'created': '3'}]}}}
        out = t.read('SHOP-12')
        self.assertEqual(out['events'], [self.expected()[2]])
        self.assertEqual(out['comment'], '')

    def test_the_cli_comments_a_ticket(self):
        f = self.fake
        f.routes[('POST', '/api/v4/projects/team%2Fshop/issues/4/notes')] = {}
        repo = repo_with('https://gitlab.com/team/shop.git')
        env = dict(os.environ, DILOOM_CODE_HOST_URL=f.url, DILOOM_CODE_HOST_TOKEN='tok', **{k: '' for k in CLEAN})
        cli = os.path.join(os.path.dirname(cx.__file__), 'cli.py')
        out = subprocess.run([sys.executable, cli, 'ticket', 'comment', '4', '--event', 'answer', '--body-file', '-',
                              '--repo', repo], input='No: a Sunday moves to the Monday.', capture_output=True, text=True, env=env)
        self.assertEqual(json.loads(out.stdout), {'ok': True})
        self.assertEqual(f.sent('POST', '/api/v4/projects/team%2Fshop/issues/4/notes')[0][2]['body'], self.ANSWER)
        out = subprocess.run([sys.executable, cli, 'ticket', 'comment', '4', '--event', 'product-review', '--field',
                              'verdict=changes', '--body-file', '-', '--repo', repo], input='Show it in the list.',
                             capture_output=True, text=True, env=env)
        said = f.sent('POST', '/api/v4/projects/team%2Fshop/issues/4/notes')[-1][2]['body']
        self.assertEqual(cx.read_block(said), {'event': 'product-review', 'verdict': 'changes'})
        self.assertEqual(cx.events([{'text': said}])['events'],
                         [{'event': 'product-review', 'verdict': 'changes', 'text': 'Show it in the list.', 'at': ''}])
        out = subprocess.run([sys.executable, cli, 'ticket', 'comment', '4', '--event', 'nonsense', '--body-file', '-',
                              '--repo', repo], input='x', capture_output=True, text=True, env=env)
        self.assertFalse(json.loads(out.stdout)['ok'])


class TestRateLimit(ToolCase):
    """connectors.roles.008: a tool answering 429 is waited for once, a minute at most."""
    NOW = 1_800_000_000.0
    QUEUE = '/api/v4/projects/team%2Fshop/issues?state=opened'

    def setUp(self):
        super().setUp()
        clock, nap = mock.patch.object(cx.time, 'time', return_value=self.NOW), mock.patch.object(cx.time, 'sleep')
        clock.start()
        self.sleep = nap.start()
        self.addCleanup(clock.stop)
        self.addCleanup(nap.stop)

    def refusing(self, times, headers):
        """The queue answers 429 `times` times, then the tickets."""
        left = [times]

        def answer(_body):
            if left[0]:
                left[0] -= 1
                return 429, {'message': '429 Too Many Requests'}, headers
            return [{'iid': 4, 'title': 'Delivery', 'web_url': 'https://gl/4', 'description': '', 'assignees': []}]
        self.fake.routes[('GET', self.QUEUE)] = answer

    def waiting(self):
        with mock.patch('sys.stderr', new_callable=__import__('io').StringIO) as err:
            try:
                return cx.tracker(self.settings('gitlab', 'gitlab')).waiting(), err.getvalue()
            except cx.ConnectorError as exc:
                return exc, err.getvalue()

    def test_limit_of_the_minute_reached(self):
        """Scenario: limit of the minute reached."""
        self.refusing(1, {'RateLimit-Limit': '600', 'RateLimit-Reset': str(int(self.NOW) + 20)})
        tickets, said = self.waiting()
        self.assertIn('GitLab asks to slow down: waiting 20 s', said)
        self.sleep.assert_called_once_with(20)
        self.assertEqual(len(self.fake.sent('GET', self.QUEUE)), 2)
        self.assertEqual([t['ref'] for t in tickets], ['4'])

    def test_refused_again_names_the_limit_and_its_reset(self):
        self.refusing(2, {'RateLimit-Limit': '600', 'Retry-After': '20'})
        exc, said = self.waiting()
        self.assertIsInstance(exc, cx.ConnectorError)
        self.assertIn('waiting 20 s', said)
        self.assertRegex(str(exc), r'GitLab answered 429.*its limit of 600 requests, reset at \d\d:\d\d:\d\d \(in 20 s\)')
        self.assertEqual(len(self.fake.sent('GET', self.QUEUE)), 2)     # asked once more, not more

    def test_a_minute_at_most(self):
        self.refusing(1, {'Retry-After': '3600'})
        tickets, said = self.waiting()
        self.sleep.assert_called_once_with(60)
        self.assertIn('waiting 60 s', said)
        self.assertEqual(len(tickets), 1)

    def test_the_moment_as_a_date(self):
        """Jira and Confluence give the reset as a date."""
        at = datetime.datetime.fromtimestamp(self.NOW + 30, datetime.timezone.utc)
        self.assertEqual(cx.rate_limit({'X-RateLimit-Reset': at.isoformat().replace('+00:00', 'Z')}),
                         ('its rate limit', self.NOW + 30))
        self.assertEqual(cx.rate_limit({'Retry-After': email.utils.format_datetime(at, usegmt=True)})[1], self.NOW + 30)
        self.assertEqual(cx.rate_limit({}), ('its rate limit', None))


class TestDocs(ToolCase):
    GRAPH = {'nodes': [
        {'id': 'product.shop', 'type': 'product', 'title': 'Shop', 'vision': 'A small shop <b>.',
         'objectives': ['Orders stay within stock limits.'],
         'indicators': [{'title': 'Requirements validated', 'objective': 1, 'value': 50.0, 'target': '>= 80', 'met': False}]},
        {'id': 'cap.shop.orders', 'type': 'capability', 'title': 'Orders', 'description': 'Placing orders.'},
        {'id': 'shop.orders.001', 'type': 'requirement', 'title': 'Within stock', 'status': 'confirmed',
         'statement': 'The system SHALL refuse more than the stock.', 'validation': {'product.shop': 'validated'}},
        {'id': 'shop.orders.001#1', 'type': 'scenario', 'title': 'Too many',
         'steps': [{'keyword': 'GIVEN', 'text': '3 mugs'}, {'keyword': 'WHEN', 'text': '4 ordered'}, {'keyword': 'THEN', 'text': 'refused'}]},
        {'id': 'journey.place-an-order', 'type': 'journey', 'title': 'Place an order', 'product': 'product.shop',
         'goal': 'I order', 'played': {'result': 'passed', 'date': '2026-12-05T08:00:00Z'}}],
        'edges': [{'from': 'product.shop', 'to': 'cap.shop.orders', 'type': 'has_capability'},
                  {'from': 'cap.shop.orders', 'to': 'shop.orders.001', 'type': 'contains'},
                  {'from': 'shop.orders.001', 'to': 'shop.orders.001#1', 'type': 'has_scenario'}]}

    def setUp(self):
        super().setUp()
        self.pages = {}
        f = self.fake
        f.routes[('GET', '/wiki/api/v2/spaces')] = {'results': [{'id': '99'}]}

        def find(_body):
            title = __import__('urllib.parse').parse.unquote(f.calls[-1][1].split('title=')[1].split('&')[0])
            page = self.pages.get(title)
            return {'results': [page] if page else []}

        def create(body):
            page = {'id': str(len(self.pages) + 1), 'title': body['title'], 'version': {'number': 1}, 'body': body['body'],
                    'parentId': body.get('parentId')}
            self.pages[body['title']] = page
            return page

        def replace(body):
            page = self.pages[body['title']]
            page.update(version=body['version'], body=body['body'])
            return page

        f.routes[('GET', '/wiki/api/v2/pages?')] = find
        f.routes[('POST', '/wiki/api/v2/pages')] = create
        f.routes[('PUT', '/wiki/api/v2/pages/')] = replace
        self.s = {'docs': {'tool': 'confluence', 'url': f.url, 'project': 'SPECS', 'parent': 'Specs',
                           'user': 'ann@example.com', 'token': 'tok'}}

    def test_an_indicator_not_measured_and_a_zero(self):
        """docs.007: no value reads not measured, a zero reads 0."""
        graph = json.loads(json.dumps(self.GRAPH))
        graph['nodes'][0]['indicators'] = [
            {'title': 'Journeys passed', 'objective': 1, 'value': None, 'target': '>= 100', 'met': None},
            {'title': 'Suspects', 'objective': 1, 'value': 0.0, 'target': '= 0', 'met': True}]
        dp.publish(self.s, graph, 'abcdef1234567')
        text = self.pages['Shop']['body']['value']
        self.assertIn('Journeys passed: not measured, target &gt;= 100</em>', text)
        self.assertIn('Suspects: 0.0, target = 0 (met)', text)

    def test_a_page_per_product_and_capability_replaced_next_time(self):
        """docs.001 to 004: banner, contents, replaced rather than added."""
        done = dp.publish(self.s, self.GRAPH, 'abcdef1234567')
        self.assertEqual(done, [('Shop', 'created'), ('Shop: Orders', 'created')])
        shop, orders = self.pages['Shop'], self.pages['Shop: Orders']
        self.assertEqual(orders['parentId'], shop['id'])
        self.assertEqual(shop['parentId'], self.pages['Specs']['id'])
        text = shop['body']['value']
        for part in ('Generated by diloom from git at <code>abcdef1234</code>', 'A small shop &lt;b&gt;.',
                     'Requirements validated: 50.0, target &gt;= 80 (behind)', 'passed on 2026-12-05'):
            self.assertIn(part, text)
        text = orders['body']['value']
        for part in ('Within stock', 'validated for Shop', 'The system SHALL refuse more than the stock.', '<strong>GIVEN</strong> 3 mugs'):
            self.assertIn(part, text)
        done = dp.publish(self.s, self.GRAPH, 'bcdef')
        self.assertEqual(done, [('Shop', 'replaced'), ('Shop: Orders', 'replaced')])
        self.assertEqual(len(self.pages), 3)
        self.assertEqual(self.pages['Shop']['version']['number'], 2)

    def test_no_documentation_space(self):
        with self.assertRaisesRegex(cx.ConnectorError, 'no documentation space'):
            dp.publish({'docs': {'tool': 'none'}}, self.GRAPH, 'x')

    def test_a_page_imported_becomes_proposed_requirements(self):
        """docs.005, 006: import-page adds the rules through the editor, nothing else."""
        self.fake.routes[('GET', '/wiki/api/v2/pages/77')] = {'body': {'storage': {'value':
            '<p>Intro.</p><ul><li>When an order is placed, the system SHALL show its delivery date.</li></ul>'}}}
        repo = repo_with(None, 'connectors:\n  docs: confluence\n  docs_url: %s\n  docs_space: SPECS\n' % self.fake.url)
        import edit
        with mock.patch.dict(os.environ, {'DILOOM_DOCS_USER': 'ann@example.com', 'DILOOM_DOCS_TOKEN': 'tok',
                                          'DILOOM_DOCS_URL': self.fake.url}), \
                mock.patch.object(edit, 'main_add', return_value=0) as add, \
                mock.patch('sys.stdout', new_callable=__import__('io').StringIO) as out:
            code = dp.main(['import-page', '77', '--capability', 'cap.shop.orders', '--repo', repo])
        self.assertEqual(code, 0)
        args = add.call_args[0][0]
        self.assertEqual(args[:5], ['requirement', 'cap.shop.orders', '--title', 'The system SHALL show its delivery date',
                                    '--statement'])
        self.assertNotIn('--commit', args)
        self.assertEqual(json.loads(out.getvalue())['added'], ['When an order is placed, the system SHALL show its delivery date.'])
        self.assertFalse(self.fake.sent('PUT', '/wiki'))

    def test_the_rules_of_a_page(self):
        """docs.006: the sentences holding SHALL, one per item or paragraph."""
        page = ('<h1>Deliveries</h1><p>Context, no rule.</p><ul><li>When an order is placed, the system SHALL show '
                'its delivery date.</li><li>The system <strong>SHALL</strong> send it by mail.</li></ul>')
        self.assertEqual(dp.rules_of(page), ['When an order is placed, the system SHALL show its delivery date.',
                                             'The system SHALL send it by mail.'])


if __name__ == '__main__':
    unittest.main()
