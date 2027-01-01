#!/usr/bin/env python3
"""The tools a project plugs in, by role, none required.

    diloom connectors [--check] [--json]       which tool holds each role
    diloom ticket open --title T [--body-file F] [--label L]
    diloom ticket read REF
    diloom ticket close REF --note N            (answers: one JSON object)

Roles: the tracker (tickets of builds: GitHub, GitLab or Gitea issues, Jira
work items), the code host (change requests: GitHub, GitLab, Gitea,
Bitbucket) and the documentation (Confluence, see docs_publish.py). Each is
optional: git alone is enough for everything else. Settings come from the
`connectors:` key of openspec/config.yaml, then the environment, which wins;
tokens from the environment only (see the design notes of
cap.connectors.roles).
"""
import argparse
import base64
import datetime
import email.utils
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forge  # noqa: E402
import spec_lib as sl  # noqa: E402

TRACKERS = ('github', 'gitlab', 'gitea', 'jira', 'none')
CODE_HOSTS = ('github', 'gitlab', 'gitea', 'bitbucket', 'none')
DOCS = ('confluence', 'none')
LABELS = {'github': 'GitHub', 'gitlab': 'GitLab', 'gitea': 'Gitea', 'bitbucket': 'Bitbucket',
          'jira': 'Jira', 'confluence': 'Confluence', 'none': 'none'}
TIMEOUT = 30
MAX_WAIT = 60       # a tool asking to slow down is waited for one minute at most
# connectors.roles.009: where a token may go even when the address comes from a file of the repository
OFFICIAL = {'github': ('github.com', 'api.github.com'), 'gitlab': ('gitlab.com',), 'bitbucket': ('api.bitbucket.org',),
            'jira': ('.atlassian.net',), 'confluence': ('.atlassian.net',)}
ADDRESS = re.compile(r'(https?)://([A-Za-z0-9.-]+)(?::\d+)?(?:/[^\s\\@]*)?')    # no user, nothing two parsers read differently


class ConnectorError(Exception):
    """A tool missing, refusing or out of reach: `tool` names it."""

    def __init__(self, tool, message):
        super().__init__(message)
        self.tool = tool


# ---------------------------------------------------------------------------
# settings
# ---------------------------------------------------------------------------

def _config(spec_root):
    path = os.path.join(spec_root or '.', 'openspec', 'config.yaml')
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as fh:
        data = sl.load_yaml(fh.read()) or {}
    return data.get('connectors') or {}


def settings(repo='.', spec_root=None):
    """{role: {tool, url, project, user, token}} plus 'warnings'."""
    conf = _config(spec_root or repo)
    warnings = ['%s: a token belongs in the environment, not in config.yaml; ignored' % k
                for k in conf if str(k).endswith('token')]
    env = os.environ.get

    def pick(key, default=None):
        return env('DILOOM_' + key.upper()) or conf.get(key) or default

    host, path = forge.remote(repo)
    code_tool = pick('code_host') or forge.detect(repo)
    code_tool = code_tool if code_tool in CODE_HOSTS else 'none'
    code = {'tool': code_tool, 'url': pick('code_host_url'), 'project': pick('code_host_repo') or path,
            'token': env('DILOOM_CODE_HOST_TOKEN') or _forge_token(code_tool), 'host': host}
    tracker_tool = pick('tracker') or (code_tool if code_tool in ('github', 'gitlab', 'gitea') else 'none')
    tracker_tool = tracker_tool if tracker_tool in TRACKERS else 'none'
    same = tracker_tool == code_tool
    tracker = {'tool': tracker_tool, 'url': pick('tracker_url') or (code['url'] if same else None),
               'project': pick('tracker_project') or (code['project'] if same else None),
               'user': env('DILOOM_TRACKER_USER'),
               'token': env('DILOOM_TRACKER_TOKEN') or (code['token'] if same else None), 'host': host}
    docs_tool = pick('docs', 'none')
    docs = {'tool': docs_tool if docs_tool in DOCS else 'none', 'url': pick('docs_url'),
            'project': pick('docs_space'), 'parent': pick('docs_parent'),
            'user': env('DILOOM_DOCS_USER'), 'token': env('DILOOM_DOCS_TOKEN')}
    for role, s in (('tracker', tracker), ('code_host', code), ('docs', docs)):
        if env('DILOOM_%s_URL' % role.upper()):
            continue        # given by the person, not by the repository
        s['refused'] = refusal(role, s['tool'], s['url'], repo, host)
        if s['refused']:
            s['token'] = None
            warnings.append(s['refused'])
    return {'tracker': tracker, 'code_host': code, 'docs': docs, 'warnings': warnings}


def _address(url):
    """(scheme, host) of a plain http address, (None, None) of anything else."""
    found = ADDRESS.fullmatch(url or '')
    return (found.group(1), found.group(2).lower()) if found else (None, None)


def refusal(role, tool, url, repo, host):
    """Why no token goes to `url`, an address the repository gives; '' when one may.

    Whoever writes openspec/config.yaml would otherwise choose who receives the tokens of
    those who open the repository (connectors.roles.009)."""
    if not url or tool == 'none':
        return ''       # no address given: the one of the tool, or of the origin remote
    scheme, name = _address(url)
    chosen = {_address(os.environ.get('DILOOM_%s_URL' % r.upper()))[1] for r in ('tracker', 'code_host', 'docs')}
    if name and name in chosen:
        return ''
    official = any(name == h or (h[0] == '.' and name.endswith(h)) for h in OFFICIAL.get(tool, ())) if name else False
    origin = bool(name) and name == (host or '').lower()
    if (official or origin) and (scheme == 'https' or (origin and forge._origin_url(repo).startswith('http://'))):
        return ''
    return ('the repository asks to send your %s token to %s, which is neither %s nor the server of its origin remote '
            'over https: nothing was sent. If you trust this address, give it in your environment, as DILOOM_%s_URL' % (
                LABELS[tool], ascii(url), LABELS[tool], role.upper()))


def _held(s):
    """Before any token is used: raises when the address of the tool was refused one."""
    if s.get('refused'):
        raise ConnectorError(LABELS[s['tool']], s['refused'])


def _forge_token(tool):
    names = {'github': forge.GitHub.token_names, 'gitlab': forge.GitLab.token_names,
             'gitea': forge.Gitea.token_names, 'bitbucket': forge.Bitbucket.token_names}.get(tool)
    return forge._token(*names) if names else None


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

def http(tool, method, url, headers, data=None):
    body = json.dumps(data).encode() if data is not None else None
    headers = dict(headers, Accept=headers.get('Accept', 'application/json'))
    if body is not None:
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    label = LABELS[tool]
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                text = resp.read()
            break
        except urllib.error.HTTPError as exc:
            detail = exc.read()[:300].decode('utf-8', 'replace')
            if exc.code == 429:     # connectors.roles.008: waited for once, at most a minute
                limit, reset = rate_limit(exc.headers)
                if attempt == 1:
                    pause = min(MAX_WAIT, max(0, reset - time.time())) if reset is not None else MAX_WAIT
                    print('%s asks to slow down: waiting %d s before asking again' % (label, round(pause)),
                          file=sys.stderr, flush=True)
                    time.sleep(pause)
                    continue
                raise ConnectorError(label, '%s answered 429, too many requests: %s, reset %s' % (
                    label, limit, _when(reset))) from None
            raise ConnectorError(label, '%s answered %s: %s' % (label, exc.code, detail)) from None
        except (urllib.error.URLError, OSError) as exc:
            raise ConnectorError(label, '%s did not answer: %s' % (label, getattr(exc, 'reason', exc))) from None
    return json.loads(text) if text.strip() else {}


def rate_limit(headers):
    """(the limit, as the tool names it, and the moment it resets as epoch seconds
    or None) from the answer of a 429: Retry-After first (seconds or a date), then
    the reset of the rate limit (epoch seconds, or a date as Jira gives it)."""
    get = (headers or {}).get
    count = get('RateLimit-Limit') or get('X-RateLimit-Limit')
    limit = 'its limit of %s requests' % count if count else 'its rate limit'
    now = time.time()
    after = (get('Retry-After') or '').strip()
    if after:
        if re.fullmatch(r'\d+(\.\d+)?', after):
            return limit, now + float(after)
        stamp = _date(after)
        if stamp is not None:
            return limit, stamp
    reset = (get('RateLimit-Reset') or get('X-RateLimit-Reset') or '').strip()
    if re.fullmatch(r'\d+(\.\d+)?', reset):
        value = float(reset)
        return limit, value if value > 1e9 else now + value     # epoch, or seconds left
    return limit, _date(reset) if reset else None


def _date(text):
    try:
        stamp = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError):
        try:
            stamp = datetime.datetime.fromisoformat(text.replace('Z', '+00:00'))
        except ValueError:
            return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=datetime.timezone.utc)
    return stamp.timestamp()


def _when(reset):
    if reset is None:
        return 'at a moment it did not give'
    at = datetime.datetime.fromtimestamp(reset).strftime('%H:%M:%S')
    return 'at %s (in %d s)' % (at, max(0, round(reset - time.time())))


def _basic(user, token):
    return 'Basic ' + base64.b64encode(('%s:%s' % (user or '', token or '')).encode()).decode()


def _state(value):
    value = str(value or '').lower()
    return 'merged' if value == 'merged' else 'open' if value in ('open', 'opened') else 'closed'


# ---------------------------------------------------------------------------
# code hosts: the change requests of a ticket
# ---------------------------------------------------------------------------

class NoCodeHost:
    tool = 'none'

    def __init__(self, s):
        self.s = s

    def check(self):
        return 'no code host'

    def closing(self, number):
        return []

    def open_change(self, branch, base, title, body):
        """{url} of a new change request of `branch` into `base` (agent.local.009)."""
        raise ConnectorError('none', 'this project has no code host: open the change request of %s yourself' % branch)

    def update_change(self, url, title, body):
        """The description of the change request at `url` written again (agent.local.032)."""
        raise ConnectorError('none', 'this project has no code host: update the change request %s yourself' % url)

    def description(self, url):
        """The description of the change request at `url`, as it is now (agent.local.033)."""
        raise ConnectorError('none', 'this project has no code host: read the change request %s yourself' % url)

    def comment_change(self, url, text):
        """`text` said on the change request at `url` (agent.local.041)."""
        raise ConnectorError('none', 'this project has no code host: comment the change request %s yourself' % url)

    def _change_number(self, url, pattern):
        number = self._number(url, pattern)
        if not number:
            raise ConnectorError(LABELS[self.tool], '%s is not a change request of %s' % (url, self.s.get('project')))
        return number

    def naming(self, key):
        return []

    def change(self, url):
        """{url, state} of the change request at `url`, one of this repository's; None otherwise."""
        return None

    def _number(self, url, pattern):
        found = re.search(r'/%s/%s/(\d+)' % (re.escape(self.s.get('project') or '\0'), pattern), url or '')
        return found and found.group(1)

    def other(self, url):
        """The host of the repository a change request at `url` belongs to, another of the same
        server (agent.local.039: the specs of a project in a repository of their own); None otherwise."""
        pattern = CHANGE_PATHS.get(self.tool)
        found = pattern and re.match(r'^https?://([^/]+)/(.+?)/%s/\d+' % re.escape(pattern), url or '')
        if not found or found.group(2) == self.s.get('project') or \
                (self.s.get('host') and found.group(1) != self.s['host']):
            return None
        return CODE_HOST_ADAPTERS[self.tool](dict(self.s, project=found.group(2)))


class GitHubHost(NoCodeHost):
    tool = 'github'

    def api(self):
        url = self.s.get('url')
        if url:
            return url.rstrip('/')
        host = self.s.get('host') or ''
        return 'https://api.github.com' if host in ('', 'github.com') else 'https://%s/api/v3' % host

    def headers(self):
        _held(self.s)
        if not self.s.get('token'):
            raise ConnectorError(LABELS[self.tool], 'no %s token' % LABELS[self.tool])
        return {'Authorization': 'Bearer ' + self.s['token'], 'Accept': 'application/vnd.github+json'}

    def call(self, method, path, data=None):
        return http(self.tool, method, self.api() + path, self.headers(), data)

    def check(self):
        return self.call('GET', '/repos/%s' % self.s['project']).get('full_name') and 'answers'

    def closing(self, number):
        owner, _sep, name = self.s['project'].partition('/')
        q = ('query($o:String!,$n:String!,$i:Int!){repository(owner:$o,name:$n){issue(number:$i){'
             'closedByPullRequestsReferences(first:10,includeClosedPrs:true){nodes{url state}}}}}')
        data = self.call('POST', '/graphql', {'query': q, 'variables': {'o': owner, 'n': name, 'i': int(number)}})
        issue = (((data or {}).get('data') or {}).get('repository') or {}).get('issue') or {}
        return [{'url': n['url'], 'state': _state(n['state'])}
                for n in (issue.get('closedByPullRequestsReferences') or {}).get('nodes') or []]

    def open_change(self, branch, base, title, body):
        out = self.call('POST', '/repos/%s/pulls' % self.s['project'],
                        {'title': title, 'head': branch, 'base': base, 'body': body})
        return {'url': out.get('html_url') or ''}

    def update_change(self, url, title, body):
        number = self._change_number(url, 'pulls' if self.tool == 'gitea' else 'pull')
        self.call('PATCH', '/repos/%s/pulls/%s' % (self.s['project'], number), {'body': body})

    def description(self, url):
        number = self._change_number(url, 'pulls' if self.tool == 'gitea' else 'pull')
        return self.call('GET', '/repos/%s/pulls/%s' % (self.s['project'], number)).get('body') or ''

    def comment_change(self, url, text):
        number = self._change_number(url, 'pulls' if self.tool == 'gitea' else 'pull')
        self.call('POST', '/repos/%s/issues/%s/comments' % (self.s['project'], number), {'body': text})

    def change(self, url):
        number = self._number(url, 'pull')
        if not number:
            return None
        pr = self.call('GET', '/repos/%s/pulls/%s' % (self.s['project'], number))
        return {'url': url, 'state': 'merged' if pr.get('merged_at') or pr.get('merged') else _state(pr.get('state'))}

    def naming(self, key):
        q = urllib.parse.quote('repo:%s is:pr %s' % (self.s['project'], key))
        found = self.call('GET', '/search/issues?q=%s&per_page=20' % q).get('items') or []
        out = []
        for item in found:
            pr = self.call('GET', '/repos/%s/pulls/%s' % (self.s['project'], item['number']))
            text = ' '.join([pr.get('title') or '', pr.get('body') or '', (pr.get('head') or {}).get('ref') or ''])
            if key in text:
                out.append({'url': pr['html_url'],
                            'state': 'merged' if pr.get('merged_at') else _state(pr.get('state'))})
        return out


class GiteaHost(GitHubHost):
    tool = 'gitea'

    def api(self):
        url = self.s.get('url')
        return url.rstrip('/') if url else 'https://%s/api/v1' % self.s.get('host')

    def headers(self):
        _held(self.s)
        if not self.s.get('token'):
            raise ConnectorError('Gitea', 'no Gitea token')
        return {'Authorization': 'token ' + self.s['token']}

    def _all(self):
        return self.call('GET', '/repos/%s/pulls?state=all&limit=50' % self.s['project']) or []

    def _of(self, pr):
        return {'url': pr['html_url'], 'state': 'merged' if pr.get('merged') else _state(pr.get('state'))}

    def change(self, url):
        number = self._number(url, 'pulls')
        return dict(self._of(self.call('GET', '/repos/%s/pulls/%s' % (self.s['project'], number))), url=url) \
            if number else None

    def closing(self, number):
        mark = re.compile(r'(?i)\b(close[sd]?|fix(e[sd])?|resolve[sd]?)\s+#%s\b' % int(number))
        return [self._of(p) for p in self._all() if mark.search(p.get('body') or '')]

    def naming(self, key):
        return [self._of(p) for p in self._all()
                if key in ' '.join([p.get('title') or '', p.get('body') or '', (p.get('head') or {}).get('ref') or ''])]


class GitLabHost(NoCodeHost):
    tool = 'gitlab'

    def api(self):
        url = self.s.get('url')
        root = url.rstrip('/') if url else 'https://%s' % (self.s.get('host') or 'gitlab.com')
        return root if root.endswith('/api/v4') else root + '/api/v4'

    def base(self):
        return '%s/projects/%s' % (self.api(), urllib.parse.quote(self.s['project'], safe=''))

    def headers(self):
        _held(self.s)
        if not self.s.get('token'):
            raise ConnectorError('GitLab', 'no GitLab token')
        return {'PRIVATE-TOKEN': self.s['token']}

    def call(self, method, path, data=None):
        return http(self.tool, method, self.base() + path, self.headers(), data)

    def check(self):
        return self.call('GET', '').get('id') and 'answers'

    def closing(self, number):
        return [{'url': m['web_url'], 'state': _state(m['state'])}
                for m in self.call('GET', '/issues/%s/closed_by' % number) or []]

    def open_change(self, branch, base, title, body):
        out = self.call('POST', '/merge_requests', {'source_branch': branch, 'target_branch': base, 'title': title,
                                                     'description': body, 'remove_source_branch': True})
        return {'url': out.get('web_url') or ''}

    def update_change(self, url, title, body):
        self.call('PUT', '/merge_requests/%s' % self._change_number(url, '-/merge_requests'), {'description': body})

    def description(self, url):
        return self.call('GET', '/merge_requests/%s' % self._change_number(url, '-/merge_requests')).get(
            'description') or ''

    def comment_change(self, url, text):
        self.call('POST', '/merge_requests/%s/notes' % self._change_number(url, '-/merge_requests'), {'body': text})

    def change(self, url):
        number = self._number(url, '-/merge_requests')
        return {'url': url, 'state': _state(self.call('GET', '/merge_requests/%s' % number).get('state'))} \
            if number else None

    def naming(self, key):
        found = self.call('GET', '/merge_requests?state=all&per_page=50&search=%s' % urllib.parse.quote(key)) or []
        return [{'url': m['web_url'], 'state': _state(m['state'])} for m in found
                if key in ' '.join([m.get('title') or '', m.get('description') or '', m.get('source_branch') or ''])]


class BitbucketHost(NoCodeHost):
    tool = 'bitbucket'

    def api(self):
        return (self.s.get('url') or 'https://api.bitbucket.org/2.0').rstrip('/')

    def headers(self):
        _held(self.s)
        if not self.s.get('token'):
            raise ConnectorError('Bitbucket', 'no Bitbucket token')
        return {'Authorization': 'Bearer ' + self.s['token']}

    def call(self, method, path, data=None):
        return http(self.tool, method, '%s/repositories/%s%s' % (self.api(), self.s['project'], path),
                    self.headers(), data)

    def open_change(self, branch, base, title, body):
        out = self.call('POST', '/pullrequests', {'title': title, 'description': body,
                                                  'source': {'branch': {'name': branch}},
                                                  'destination': {'branch': {'name': base}}})
        return {'url': ((out.get('links') or {}).get('html') or {}).get('href') or ''}

    def update_change(self, url, title, body):
        self.call('PUT', '/pullrequests/%s' % self._change_number(url, 'pull-requests'),
                  {'title': title, 'description': body})

    def description(self, url):
        return self.call('GET', '/pullrequests/%s' % self._change_number(url, 'pull-requests')).get('description') or ''

    def comment_change(self, url, text):
        self.call('POST', '/pullrequests/%s/comments' % self._change_number(url, 'pull-requests'),
                  {'content': {'raw': text}})

    def check(self):
        return self.call('GET', '').get('full_name') and 'answers'

    def naming(self, key):
        q = urllib.parse.quote('title ~ "%s" OR source.branch.name ~ "%s" OR description ~ "%s"' % (key, key, key))
        states = '&'.join('state=%s' % s for s in ('OPEN', 'MERGED', 'DECLINED', 'SUPERSEDED'))
        found = self.call('GET', '/pullrequests?q=%s&%s&pagelen=50' % (q, states)).get('values') or []
        return [{'url': ((p.get('links') or {}).get('html') or {}).get('href'), 'state': _state(p.get('state'))}
                for p in found]

    def closing(self, number):
        return self.naming('#%s' % number)

    def change(self, url):
        number = self._number(url, 'pull-requests')
        return {'url': url, 'state': _state(self.call('GET', '/pullrequests/%s' % number).get('state'))} \
            if number else None


CODE_HOST_ADAPTERS = {'github': GitHubHost, 'gitea': GiteaHost, 'gitlab': GitLabHost,
                      'bitbucket': BitbucketHost, 'none': NoCodeHost}
CHANGE_PATHS = {'github': 'pull', 'gitea': 'pulls', 'gitlab': '-/merge_requests', 'bitbucket': 'pull-requests'}


# ---------------------------------------------------------------------------
# trackers
# ---------------------------------------------------------------------------

class NoTracker:
    tool = 'none'

    def __init__(self, s, code):
        self.s, self.code = s, code

    def check(self):
        return 'no tracker'

    def _none(self):
        raise ConnectorError('none', 'this project has no tracker: no ticket can be opened')

    def open(self, title, body, labels=('diloom',)):
        self._none()

    def read(self, ref):
        self._none()

    def close(self, ref, note):
        self._none()

    # what the local agent needs (cap.agent.local)
    def waiting(self):
        """[{ref, title, url, body}] of the open diloom tickets nobody took, oldest first."""
        self._none()

    def fetch(self, ref):
        """{ref, title, url, body} of one ticket, its body as markdown."""
        self._none()

    def take(self, ref):
        """Assigned to the account of the token; its name."""
        self._none()

    def give_back(self, ref):
        self._none()

    def comment(self, ref, text):
        self._none()

    def changes(self, ref):
        """The change requests delivering the ticket (connectors.tickets.004 to 006)."""
        found = self.closing(ref) if isinstance(self, NoCodeHost) else []
        if self.code.tool not in ('none', self.tool):
            found += [c for c in self.code.naming(self.key(ref)) if c not in found]
        host = self if isinstance(self, NoCodeHost) and self.code.tool in ('none', self.tool) else self.code
        for url in announced(self.read(ref).get('events') or []):
            if url not in [c.get('url') for c in found]:
                other = host.other(url)
                found += [c for c in [host.change(url) or (other and other.change(url))] if c]
        return found

    def key(self, ref):
        return '#%s' % ref


class GitHubTracker(NoTracker, GitHubHost):
    tool = 'github'

    def __init__(self, s, code):
        NoTracker.__init__(self, s, code)

    def check(self):
        return GitHubHost.check(self)

    def open(self, title, body, labels=('diloom',)):
        out = self.call('POST', '/repos/%s/issues' % self.s['project'],
                        {'title': title, 'body': body, 'labels': list(labels)})
        return {'ref': str(out['number']), 'url': out['html_url']}

    def read(self, ref):
        issue = self.call('GET', '/repos/%s/issues/%s' % (self.s['project'], ref))
        comments = self.call('GET', '/repos/%s/issues/%s/comments?per_page=100' % (self.s['project'], ref)) or []
        assignees = issue.get('assignees') or []
        return dict(events([{'text': c.get('body') or '', 'at': c.get('created_at') or '',
                             'bot': (c.get('user') or {}).get('type') == 'Bot'} for c in comments]),
                    open=issue.get('state') == 'open', assignee=assignees[0]['login'] if assignees else '')

    def close(self, ref, note):
        self.call('POST', '/repos/%s/issues/%s/comments' % (self.s['project'], ref), {'body': note})
        self.call('PATCH', '/repos/%s/issues/%s' % (self.s['project'], ref), {'state': 'closed'})

    def _ticket(self, issue):
        return {'ref': str(issue['number']), 'title': issue.get('title') or '', 'url': issue.get('html_url') or '',
                'body': issue.get('body') or ''}

    def waiting(self):
        found = self.call('GET', '/repos/%s/issues?state=open&labels=diloom&assignee=none&sort=created&direction=asc'
                          '&per_page=50' % self.s['project']) or []
        return [self._ticket(i) for i in found if 'pull_request' not in i and not i.get('assignees')]

    def fetch(self, ref):
        return self._ticket(self.call('GET', '/repos/%s/issues/%s' % (self.s['project'], ref)))

    def take(self, ref):
        login = self.call('GET', '/user')['login']
        self.call('PATCH', '/repos/%s/issues/%s' % (self.s['project'], ref), {'assignees': [login]})
        return login

    def give_back(self, ref):
        self.call('PATCH', '/repos/%s/issues/%s' % (self.s['project'], ref), {'assignees': []})

    def comment(self, ref, text):
        self.call('POST', '/repos/%s/issues/%s/comments' % (self.s['project'], ref), {'body': text})


class GiteaTracker(GitHubTracker, GiteaHost):
    tool = 'gitea'

    def api(self):
        return GiteaHost.api(self)

    def headers(self):
        return GiteaHost.headers(self)

    def open(self, title, body, labels=('diloom',)):
        # Gitea takes label ids, not names: resolve them (an unknown name is created).
        known = {l['name']: l['id'] for l in self.call('GET', '/repos/%s/labels?limit=50' % self.s['project']) or []}
        ids = []
        for name in labels:
            if name not in known:
                known[name] = self.call('POST', '/repos/%s/labels' % self.s['project'],
                                        {'name': name, 'color': '#298779'})['id']
            ids.append(known[name])
        out = self.call('POST', '/repos/%s/issues' % self.s['project'], {'title': title, 'body': body, 'labels': ids})
        return {'ref': str(out['number']), 'url': out['html_url']}

    def waiting(self):
        # Gitea lists every issue with a "pull_request" key, null for plain issues.
        found = self.call('GET', '/repos/%s/issues?state=open&type=issues&labels=diloom&sort=created&direction=asc'
                          '&limit=50' % self.s['project']) or []
        return [self._ticket(i) for i in found if not i.get('pull_request') and not i.get('assignees')]


class GitLabTracker(NoTracker, GitLabHost):
    tool = 'gitlab'

    def __init__(self, s, code):
        NoTracker.__init__(self, s, code)

    def check(self):
        return GitLabHost.check(self)

    def open(self, title, body, labels=('diloom',)):
        out = self.call('POST', '/issues', {'title': title, 'description': body, 'labels': ','.join(labels)})
        return {'ref': str(out['iid']), 'url': out['web_url']}

    def read(self, ref):
        issue = self.call('GET', '/issues/%s' % ref)
        notes = self.call('GET', '/issues/%s/notes?sort=desc&order_by=created_at&per_page=50' % ref) or []
        assignees = issue.get('assignees') or []
        return dict(events([{'text': n.get('body') or '', 'at': n.get('created_at') or '',
                             'bot': bool(n.get('system') or (n.get('author') or {}).get('bot'))}
                            for n in reversed(notes)]),
                    open=issue.get('state') == 'opened', assignee=assignees[0]['username'] if assignees else '')

    def close(self, ref, note):
        self.call('POST', '/issues/%s/notes' % ref, {'body': note})
        self.call('PUT', '/issues/%s' % ref, {'state_event': 'close'})

    def _ticket(self, issue):
        return {'ref': str(issue['iid']), 'title': issue.get('title') or '', 'url': issue.get('web_url') or '',
                'body': issue.get('description') or ''}

    def waiting(self):
        found = self.call('GET', '/issues?state=opened&labels=diloom&assignee_id=None&order_by=created_at&sort=asc'
                          '&per_page=50') or []
        return [self._ticket(i) for i in found if not i.get('assignees')]

    def fetch(self, ref):
        return self._ticket(self.call('GET', '/issues/%s' % ref))

    def take(self, ref):
        me = http(self.tool, 'GET', self.api() + '/user', self.headers())
        self.call('PUT', '/issues/%s' % ref, {'assignee_ids': [me['id']]})
        return me.get('username') or ''

    def give_back(self, ref):
        self.call('PUT', '/issues/%s' % ref, {'assignee_ids': []})

    def comment(self, ref, text):
        self.call('POST', '/issues/%s/notes' % ref, {'body': text})


class JiraTracker(NoTracker):
    tool = 'jira'

    def api(self):
        if not self.s.get('url'):
            raise ConnectorError('Jira', 'no Jira address (tracker_url)')
        return self.s['url'].rstrip('/') + '/rest/api/3'

    def headers(self):
        _held(self.s)
        if not (self.s.get('token') and self.s.get('user')):
            raise ConnectorError('Jira', 'no Jira account: DILOOM_TRACKER_USER and DILOOM_TRACKER_TOKEN')
        return {'Authorization': _basic(self.s['user'], self.s['token'])}

    def call(self, method, path, data=None):
        return http(self.tool, method, self.api() + path, self.headers(), data)

    def key(self, ref):
        return ref

    def check(self):
        return self.call('GET', '/project/%s' % self.s['project']).get('key') and 'answers'

    def open(self, title, body, labels=('diloom',)):
        out = self.call('POST', '/issue', {'fields': {
            'project': {'key': self.s['project']}, 'summary': title[:250], 'issuetype': {'name': 'Task'},
            'labels': list(labels), 'description': to_adf(body)}})
        return {'ref': out['key'], 'url': '%s/browse/%s' % (self.s['url'].rstrip('/'), out['key'])}

    def read(self, ref):
        issue = self.call('GET', '/issue/%s?fields=status,assignee,comment' % ref)
        fields = issue.get('fields') or {}
        category = (((fields.get('status') or {}).get('statusCategory')) or {}).get('key')
        comments = ((fields.get('comment') or {}).get('comments')) or []
        return dict(events([{'text': adf_markdown(c.get('body')), 'at': c.get('created') or '',
                             'bot': (c.get('author') or {}).get('accountType', 'atlassian') != 'atlassian'}
                            for c in comments]),
                    open=category != 'done', assignee=(fields.get('assignee') or {}).get('displayName') or '')

    def close(self, ref, note):
        self.call('POST', '/issue/%s/comment' % ref, {'body': to_adf(note)})
        moves = self.call('GET', '/issue/%s/transitions' % ref).get('transitions') or []
        done = [t for t in moves if (((t.get('to') or {}).get('statusCategory')) or {}).get('key') == 'done']
        if not done:
            raise ConnectorError('Jira', 'no transition of %s leads to a done status' % ref)
        self.call('POST', '/issue/%s/transitions' % ref, {'transition': {'id': done[0]['id']}})

    def _ticket(self, issue):
        fields = issue.get('fields') or {}
        return {'ref': issue['key'], 'title': fields.get('summary') or '',
                'url': '%s/browse/%s' % (self.s['url'].rstrip('/'), issue['key']),
                'body': adf_markdown(fields.get('description'))}

    def waiting(self):
        jql = ('project = "%s" AND labels = diloom AND statusCategory != Done AND assignee is EMPTY '
               'ORDER BY created ASC' % self.s['project'])
        found = self.call('GET', '/search/jql?jql=%s&fields=summary,description&maxResults=50' % urllib.parse.quote(jql))
        return [self._ticket(i) for i in found.get('issues') or []]

    def fetch(self, ref):
        return self._ticket(self.call('GET', '/issue/%s?fields=summary,description' % ref))

    def take(self, ref):
        me = self.call('GET', '/myself')
        self.call('PUT', '/issue/%s/assignee' % ref, {'accountId': me['accountId']})
        return me.get('displayName') or me['accountId']

    def give_back(self, ref):
        self.call('PUT', '/issue/%s/assignee' % ref, {'accountId': None})

    def comment(self, ref, text):
        self.call('POST', '/issue/%s/comment' % ref, {'body': to_adf(text)})


TRACKER_ADAPTERS = {'github': GitHubTracker, 'gitea': GiteaTracker, 'gitlab': GitLabTracker,
                    'jira': JiraTracker, 'none': NoTracker}


def code_host(s):
    return CODE_HOST_ADAPTERS[s['code_host']['tool']](s['code_host'])


def tracker(s):
    return TRACKER_ADAPTERS[s['tracker']['tool']](s['tracker'], code_host(s))


# ---------------------------------------------------------------------------
# Markdown <-> Atlassian Document Format (what tickets need, no more)
# ---------------------------------------------------------------------------

def _inline(text):
    """Text nodes, **bold** and `code` marked."""
    out = []
    for part in re.split(r'(\*\*[^*]+\*\*|`[^`]+`)', text):
        if not part:
            continue
        if part.startswith('**') and part.endswith('**'):
            out.append({'type': 'text', 'text': part[2:-2], 'marks': [{'type': 'strong'}]})
        elif part.startswith('`') and part.endswith('`') and len(part) > 1:
            out.append({'type': 'text', 'text': part[1:-1], 'marks': [{'type': 'code'}]})
        else:
            out.append({'type': 'text', 'text': part})
    return out


def to_adf(markdown):
    """Headings, paragraphs, list items; the diloom block as a code block of
    language diloom (connectors.tickets.002)."""
    content, para = [], []

    def flush():
        if para:
            content.append({'type': 'paragraph', 'content': _inline(' '.join(para))})
            para.clear()

    text = markdown or ''
    block = re.search(r'<!-- diloom\n(.*?)-->', text, re.S)
    if block:
        text = text[:block.start()] + text[block.end():]
    for line in text.splitlines():
        m = re.match(r'^(#{1,6})\s+(.*)$', line)
        if m:
            flush()
            content.append({'type': 'heading', 'attrs': {'level': len(m.group(1))}, 'content': _inline(m.group(2))})
        elif re.match(r'^\s*[-*]\s+', line):
            flush()
            item = {'type': 'listItem', 'content': [{'type': 'paragraph', 'content': _inline(re.sub(r'^\s*[-*]\s+', '', line))}]}
            if content and content[-1]['type'] == 'bulletList':
                content[-1]['content'].append(item)
            else:
                content.append({'type': 'bulletList', 'content': [item]})
        elif line.strip():
            para.append(line.strip())
        else:
            flush()
    flush()
    if block:
        content.append({'type': 'codeBlock', 'attrs': {'language': 'diloom'},
                        'content': [{'type': 'text', 'text': block.group(1).rstrip('\n')}]})
    return {'type': 'doc', 'version': 1, 'content': content or [{'type': 'paragraph', 'content': []}]}


def adf_markdown(node):
    """The markdown of an ADF document (a ticket body): headings, paragraphs,
    lists and code blocks, the diloom block back as a fenced block."""
    if not isinstance(node, dict):
        return str(node or '')
    kind = node.get('type')
    inner = lambda: ''.join(adf_markdown(c) for c in node.get('content') or [])  # noqa: E731
    if kind == 'text':
        text = node.get('text') or ''
        marks = {m.get('type') for m in node.get('marks') or []}
        return '**%s**' % text if 'strong' in marks else '`%s`' % text if 'code' in marks else text
    if kind == 'heading':
        return '#' * int((node.get('attrs') or {}).get('level') or 2) + ' ' + inner()
    if kind == 'codeBlock':
        return '```%s\n%s\n```' % ((node.get('attrs') or {}).get('language') or '', inner())
    if kind in ('bulletList', 'orderedList'):
        return '\n'.join('- ' + adf_markdown(item).strip() for item in node.get('content') or [])
    if kind == 'listItem':
        return ' '.join(adf_markdown(c) for c in node.get('content') or [])
    if kind == 'hardBreak':
        return '\n'
    if kind == 'doc':
        return '\n\n'.join(adf_markdown(c) for c in node.get('content') or []).strip()
    return inner()


def read_block(text):
    """{key: value} of the diloom block of a ticket, HTML comment or code block."""
    m = re.search(r'<!-- diloom\n(.*?)-->', text or '', re.S) or re.search(r'```diloom\n(.*?)```', text or '', re.S)
    if not m:
        return {}
    out = {}
    for line in m.group(1).splitlines():
        key, sep, value = line.partition(':')
        if sep:
            value = value.strip()
            out[key.strip()] = [v.strip() for v in value.strip('[]').split(',') if v.strip()] \
                if value.startswith('[') else value
    return out


BLOCK = re.compile(r'\s*(<!-- diloom\n.*?-->|```diloom\n.*?```)\s*', re.S)
EVENTS = ('taken', 'question', 'answer', 'failed', 'not-submitted', 'built', 'given-back', 'product-review', 'proposal',
          'draft')     # agent.local.068: the draft a ticket asks, posted by the agent


def signed(event, text, **fields):
    """A comment signed by diloom with the kind of event it is, and what a
    program needs besides (verdict: changes...) (connectors.tickets.009)."""
    if event not in EVENTS:
        raise ConnectorError('diloom', 'unknown event %r: one of %s' % (event, ', '.join(EVENTS)))
    extra = ''.join('%s: %s\n' % (k, str(v).replace('\n', ' ')) for k, v in sorted(fields.items()) if v not in (None, ''))
    return '%s\n\n<!-- diloom\nevent: %s\n%s-->' % ((text or '').strip(), event, extra)


def announced(found):
    """The change requests the signed `built` events name (connectors.tickets.011): a
    forge links a change request closing a ticket only when it targets its default
    branch, and the base of a project may be another one."""
    urls = []
    for e in found:
        if e['event'] == 'built':
            url = e.get('change') or (re.findall(r'Change request \(technical review\): (https?://\S+)', e['text'])
                                      or [''])[-1]
            for u in (url, e.get('specs_change')):     # agent.local.039: the specs in a repository of their own
                if u and u not in urls:
                    urls.append(u)
    return urls


def events(comments):
    """{events, comment} of the comments of a ticket, oldest first: the signed
    ones with their kind, those of people as `comment`; `comment` is the text
    of the last comment of a person, never a signed one."""
    out, last = [], ''
    for c in comments:
        text = c.get('text') or ''
        block = read_block(text)
        kind = block.get('event')
        if not kind and c.get('bot'):
            continue
        clean = BLOCK.sub('\n', text).strip() if kind else text.strip()
        out.append(dict({k: v for k, v in block.items() if k not in ('event', 'text', 'at')} if kind else {},
                        event=kind or 'comment', text=clean, at=c.get('at') or ''))
        if not kind:
            last = clean
    return {'events': out, 'comment': last}


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------

def _answer(fn):
    try:
        out = fn()
        out = dict(out or {}, ok=True)
    except ConnectorError as exc:
        out = {'ok': False, 'tool': exc.tool, 'error': str(exc)}
    print(json.dumps(out))
    return 0 if out['ok'] else 1


def describe(s, check=False):
    rows = []
    for role in ('tracker', 'code_host', 'docs'):
        r = s[role]
        row = {'role': role, 'tool': r['tool'], 'where': r.get('project') or '', 'url': r.get('url') or '',
               'token': bool(r.get('token'))}
        if check and r['tool'] != 'none':
            try:
                adapter = {'tracker': tracker, 'code_host': code_host}.get(role)
                if adapter:
                    row['answers'] = adapter(s).check()
                else:
                    import docs_publish
                    row['answers'] = docs_publish.Confluence(r).check()
            except ConnectorError as exc:
                row['answers'] = False
                row['error'] = str(exc)
        rows.append(row)
    return rows


def read_change(code, url):
    """{url, state} of the change request at `url`, of this repository or another of its server
    (connectors.tickets.012); refused when the code host knows none there."""
    if code.tool == 'none':
        code.description(url)       # refused: no code host
    other = code.other(url)
    found = code.change(url) or (other and other.change(url))
    if not found:
        raise ConnectorError(LABELS[code.tool], '%s is not a change request of %s' % (url, code.s.get('project') or
                                                                                     'this project'))
    return found


def change_main(ap, argv):
    """diloom change open|read: a change request opened and read on demand (connectors.tickets.012)."""
    ap.add_argument('action', choices=('open', 'read'))
    ap.add_argument('url', nargs='?', help='read: the address of the change request')
    ap.add_argument('--branch', help='open: the branch to propose')
    ap.add_argument('--base', help='open: the branch it goes into')
    ap.add_argument('--title')
    ap.add_argument('--body-file', help='open: the description, - for stdin')
    args = ap.parse_args(argv)
    code = code_host(settings(args.repo, args.spec_root))
    if args.action == 'read':
        if not args.url:
            ap.error('the address of a change request is needed')
        return _answer(lambda: dict(read_change(code, args.url), code_host=code.tool))
    if not (args.branch and args.base):
        ap.error('a change request needs --branch and --base')
    if args.body_file == '-':
        body = sys.stdin.read()
    elif args.body_file:
        with open(args.body_file, encoding='utf-8') as fh:
            body = fh.read()
    else:
        body = ''
    return _answer(lambda: dict(code.open_change(args.branch, args.base, args.title or args.branch, body),
                                state='open', code_host=code.tool))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    command = argv[0] if argv else 'connectors'
    ap = argparse.ArgumentParser(prog='diloom %s' % command)
    ap.add_argument('--repo', default='.')
    ap.add_argument('--spec-root')
    if command == 'connectors':
        ap.add_argument('--check', action='store_true')
        ap.add_argument('--json', action='store_true')
        args = ap.parse_args(argv[1:])
        s = settings(args.repo, args.spec_root)
        rows = describe(s, args.check)
        if args.json:
            print(json.dumps({'connectors': rows, 'warnings': s['warnings']}))
            return 0
        for w in s['warnings']:
            print('warn  ' + w)
        for row in rows:
            status = '' if row['tool'] == 'none' else ('  token set' if row['token'] else '  no token')
            if 'answers' in row:
                status += '  answers' if row['answers'] else '  ERROR %s' % row.get('error')
            print('%-10s %-11s %s%s' % (row['role'].replace('_', ' '), LABELS[row['tool']], row['where'], status))
        return 0
    if command == 'change':
        return change_main(ap, argv[1:])
    ap.add_argument('action', choices=('open', 'read', 'close', 'comment'))
    ap.add_argument('ref', nargs='?')
    ap.add_argument('--title')
    ap.add_argument('--body-file')
    ap.add_argument('--label', action='append')
    ap.add_argument('--note', default='')
    ap.add_argument('--event', help='comment: the kind of event it is signed with (%s)' % ', '.join(EVENTS))
    ap.add_argument('--field', action='append', default=[], metavar='KEY=VALUE',
                    help='comment: what a program reads besides the event (verdict=changes)')
    args = ap.parse_args(argv[1:])
    s = settings(args.repo, args.spec_root)
    t = tracker(s)
    if args.body_file == '-':
        body = sys.stdin.read()
    elif args.body_file:
        with open(args.body_file, encoding='utf-8') as fh:
            body = fh.read()
    else:
        body = ''
    if args.action == 'open':
        return _answer(lambda: t.open(args.title or 'diloom', body, tuple(args.label or ('diloom',))))
    if not args.ref:
        ap.error('a ticket reference is needed')
    if args.action == 'comment':
        if not body.strip():
            ap.error('a comment needs a body (--body-file)')
        fields = dict(f.split('=', 1) for f in args.field if '=' in f)
        return _answer(lambda: t.comment(args.ref, signed(args.event, body, **fields) if args.event else body) or {})
    if args.action == 'read':
        return _answer(lambda: dict(t.read(args.ref), changes=t.changes(args.ref), tracker=t.tool))
    return _answer(lambda: t.close(args.ref, args.note) or {})


if __name__ == '__main__':
    sys.exit(main())
