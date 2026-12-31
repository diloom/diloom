"""Forges as adapters: what differs between git hosts, and nothing else.

The spec tooling needs git only (text files, commits, branches, tags,
submodules). A forge adds optional services, each an adapter capability:

    review_comment   post (and update) the report on the open PR / MR
    find_review      tell whether the branch has an open PR / MR
    open_review      open a PR / MR from a pushed branch
    open_issue       open an issue ("to implement")
    line_links       link to a range of lines of a file

Adapters: GitHub, GitLab, Gitea / Forgejo (Codeberg...), Bitbucket Cloud and
`none`, the default: with no forge, or one diloom does not know, every
capability is missing and the callers degrade (the report stays in the CLI
output or the application, a link points at the file, a branch is pushed
instead of a PR opened). Nothing assumes a forge any more.

Which forge: SPEC_FORGE=github|gitlab|gitea|bitbucket|none first, then the CI
environment (GITEA_ACTIONS before GITHUB_ACTIONS, which Gitea Actions sets as
well; GITLAB_CI; BITBUCKET_BUILD_NUMBER), then the host of the ``origin``
remote. A self-hosted GitLab or Gitea whose host name does not say so is
named by SPEC_FORGE, or found by its CI variables.

Tokens: SPEC_FORGE_TOKEN for every forge, or the forge's own name below.
API base: SPEC_FORGE_API overrides what the CI or the remote gives.

GitLab: CI_API_V4_URL, CI_PROJECT_ID, CI_COMMIT_BRANCH, CI_MERGE_REQUEST_IID /
CI_MERGE_REQUEST_DIFF_BASE_SHA; token SPEC_DRIFT_GITLAB_TOKEN (scope api).
GitHub: GITHUB_API_URL, GITHUB_REPOSITORY, GITHUB_EVENT_PATH, GITHUB_HEAD_REF /
GITHUB_REF_NAME; token SPEC_DRIFT_GITHUB_TOKEN or GITHUB_TOKEN.
Gitea / Forgejo: the GITHUB_* variables of its Actions, GITHUB_SERVER_URL for
the API; token SPEC_DRIFT_GITEA_TOKEN, GITEA_TOKEN or GITHUB_TOKEN.
Bitbucket: BITBUCKET_REPO_FULL_NAME, BITBUCKET_PR_ID, BITBUCKET_BRANCH,
BITBUCKET_PR_DESTINATION_BRANCH; token SPEC_DRIFT_BITBUCKET_TOKEN (bearer).
"""
import json
import os
import re
import subprocess
import urllib.parse
import urllib.request

NAMES = ('github', 'gitlab', 'gitea', 'bitbucket', 'none')
CAPABILITIES = ('review_comment', 'find_review', 'open_review', 'open_issue', 'line_links')


def _origin_url(repo):
    res = subprocess.run(['git', '-C', repo, 'remote', 'get-url', 'origin'],
                         capture_output=True, text=True)
    return res.stdout.strip() if res.returncode == 0 else ''


def remote(repo='.'):
    """(host, 'owner/name') of the origin remote, from an https or ssh URL."""
    url = _origin_url(repo)
    m = (re.match(r'^[a-z+]+://(?:[^@/]+@)?([^/:]+)(?::\d+)?/(.+?)(?:\.git)?/?$', url)
         or re.match(r'^(?:[^@]+@)?([^:/]+):(.+?)(?:\.git)?/?$', url))
    return (m.group(1), m.group(2)) if m else ('', '')


def detect(repo='.'):
    forced = os.environ.get('SPEC_FORGE')
    if forced in NAMES:
        return forced
    if os.environ.get('GITEA_ACTIONS') or os.environ.get('FORGEJO_ACTIONS'):
        return 'gitea'
    if os.environ.get('GITHUB_ACTIONS'):
        return 'github'
    if os.environ.get('GITLAB_CI'):
        return 'gitlab'
    if os.environ.get('BITBUCKET_BUILD_NUMBER'):
        return 'bitbucket'
    host = remote(repo)[0].lower()
    for name, marks in (('github', ('github',)), ('gitlab', ('gitlab',)),
                        ('bitbucket', ('bitbucket',)),
                        ('gitea', ('gitea', 'forgejo', 'codeberg'))):
        if any(m in host for m in marks):
            return name
    return 'none'


def _github_event():
    path = os.environ.get('GITHUB_EVENT_PATH')
    if not path or not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def current_branch(repo):
    return (os.environ.get('CI_COMMIT_BRANCH')
            or os.environ.get('CI_MERGE_REQUEST_SOURCE_BRANCH_NAME')
            or os.environ.get('GITHUB_HEAD_REF')
            or (os.environ.get('GITHUB_REF_NAME')
                if os.environ.get('GITHUB_EVENT_NAME') == 'push' else None)
            or os.environ.get('BITBUCKET_BRANCH')
            or subprocess.run(['git', '-C', repo, 'rev-parse', '--abbrev-ref',
                               'HEAD'], capture_output=True, text=True).stdout.strip())


def base_ref(repo):
    """The revision the branch is compared with (before merge-base).

    PR / MR pipelines name it; branch pipelines derive it from the series in
    the branch name (19.0-foo -> origin/19.0), like series-merge-guard.
    SPEC_DRIFT_TARGET overrides everything but an explicit --base.
    """
    if os.environ.get('SPEC_DRIFT_TARGET'):
        return os.environ['SPEC_DRIFT_TARGET']
    if os.environ.get('CI_MERGE_REQUEST_DIFF_BASE_SHA'):
        return os.environ['CI_MERGE_REQUEST_DIFF_BASE_SHA']
    pr = _github_event().get('pull_request')
    if pr:
        return pr['base']['sha']
    if os.environ.get('GITHUB_BASE_REF'):
        return 'origin/' + os.environ['GITHUB_BASE_REF']
    if os.environ.get('BITBUCKET_PR_DESTINATION_BRANCH'):
        return 'origin/' + os.environ['BITBUCKET_PR_DESTINATION_BRANCH']
    match = re.match(r'^(\d+\.0)-', current_branch(repo) or '')
    return 'origin/' + match.group(1) if match else 'origin/19.0'


def _call(method, url, headers, data=None, form=False):
    body = None
    if data is not None:
        body = (urllib.parse.urlencode(data) if form else json.dumps(data)).encode()
        if not form:
            headers = dict(headers, **{'Content-Type': 'application/json'})
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        text = resp.read()
    return json.loads(text) if text.strip() else {}


def _token(*names):
    for name in ('SPEC_FORGE_TOKEN',) + names:
        if os.environ.get(name):
            return os.environ[name]
    return None


# ---------------------------------------------------------------------------
# adapters
# ---------------------------------------------------------------------------

class Forge:
    """No forge: git only. Every capability is missing; each method says so
    in one line the caller can print, and changes nothing."""
    name = 'none'
    label = 'no forge'
    capabilities = frozenset()

    def __init__(self, repo='.'):
        self.repo = repo

    def can(self, capability):
        return capability in self.capabilities

    def line_anchor(self, start, end):
        return ''

    def find_review(self):
        """'!12' / '#4' for the open PR / MR of the branch, '' when there is
        none, None when it cannot be told (no token, no API, no forge)."""
        return None

    def post_report(self, report, marker):
        return '%s: report not posted' % self.label

    def open_review(self, branch, base, title, body=''):
        return '%s: branch %s pushed, no review opened' % (self.label, branch)

    def open_issue(self, title, body=''):
        return '%s: no issue opened' % self.label


class GitHub(Forge):
    name, label = 'github', 'GitHub'
    capabilities = frozenset(CAPABILITIES)
    token_names = ('SPEC_DRIFT_GITHUB_TOKEN', 'GITHUB_TOKEN')

    def line_anchor(self, start, end):
        return '#L%d' % start if start == end else '#L%d-L%d' % (start, end)

    def api(self):
        if os.environ.get('SPEC_FORGE_API'):
            return os.environ['SPEC_FORGE_API'].rstrip('/')
        if os.environ.get('GITHUB_API_URL'):
            return os.environ['GITHUB_API_URL'].rstrip('/')
        host = remote(self.repo)[0]
        return 'https://api.github.com' if host in ('', 'github.com') else 'https://%s/api/v3' % host

    def project(self):
        return os.environ.get('GITHUB_REPOSITORY') or remote(self.repo)[1]

    def headers(self):
        return {'Authorization': 'Bearer ' + _token(*self.token_names),
                'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28'}

    def ready(self):
        return bool(_token(*self.token_names) and self.project())

    def _pr_number(self):
        number = (_github_event().get('pull_request') or {}).get('number')
        if number:
            return number
        owner = self.project().split('/')[0]
        prs = _call('GET', '%s/repos/%s/pulls?state=open&head=%s' % (
            self.api(), self.project(), urllib.parse.quote('%s:%s' % (
                owner, current_branch(self.repo)))), self.headers())
        return prs[0]['number'] if prs else None

    def find_review(self):
        try:
            if (_github_event().get('pull_request') or {}).get('number'):
                return '#%s' % _github_event()['pull_request']['number']
            if not self.ready():
                return None
            number = self._pr_number()
            return '#%s' % number if number else ''
        except Exception:  # an API hiccup must not hide a drift: judge anyway
            return None

    def post_report(self, report, marker):
        if not self.ready():
            return 'no %s token: report not posted' % self.label
        number = self._pr_number()
        if not number:
            return 'no open PR for %s: report not posted' % current_branch(self.repo)
        comments = '%s/repos/%s/issues/%s/comments' % (self.api(), self.project(), number)
        for comment in _call('GET', comments + '?per_page=100', self.headers()):
            if marker in (comment.get('body') or ''):
                _call('PATCH', '%s/repos/%s/issues/comments/%s' % (
                    self.api(), self.project(), comment['id']), self.headers(), {'body': report})
                return 'comment updated on #%s' % number
        _call('POST', comments, self.headers(), {'body': report})
        return 'comment posted on #%s' % number

    def open_review(self, branch, base, title, body=''):
        if not self.ready():
            return 'no %s token: branch %s pushed, no PR opened' % (self.label, branch)
        pr = _call('POST', '%s/repos/%s/pulls' % (self.api(), self.project()), self.headers(),
                   {'title': title, 'head': branch, 'base': base, 'body': body})
        return 'PR #%s opened' % pr.get('number')

    def open_issue(self, title, body=''):
        if not self.ready():
            return 'no %s token: no issue opened' % self.label
        issue = _call('POST', '%s/repos/%s/issues' % (self.api(), self.project()),
                      self.headers(), {'title': title, 'body': body})
        return 'issue #%s opened' % issue.get('number')


class Gitea(GitHub):
    """Gitea and Forgejo: an API close to GitHub's, under /api/v1."""
    name, label = 'gitea', 'Gitea'
    token_names = ('SPEC_DRIFT_GITEA_TOKEN', 'GITEA_TOKEN', 'GITHUB_TOKEN')

    def api(self):
        if os.environ.get('SPEC_FORGE_API'):
            return os.environ['SPEC_FORGE_API'].rstrip('/')
        server = os.environ.get('GITHUB_SERVER_URL') or 'https://%s' % remote(self.repo)[0]
        return server.rstrip('/') + '/api/v1'

    def headers(self):
        return {'Authorization': 'token ' + _token(*self.token_names),
                'Accept': 'application/json'}

    def _pr_number(self):
        number = (_github_event().get('pull_request') or {}).get('number')
        if number:
            return number
        branch = current_branch(self.repo)
        prs = _call('GET', '%s/repos/%s/pulls?state=open&limit=50' % (
            self.api(), self.project()), self.headers())
        mine = [p for p in prs if (p.get('head') or {}).get('ref') == branch]
        return mine[0]['number'] if mine else None


class GitLab(Forge):
    name, label = 'gitlab', 'GitLab'
    capabilities = frozenset(CAPABILITIES)
    token_names = ('SPEC_DRIFT_GITLAB_TOKEN', 'GITLAB_TOKEN')

    def line_anchor(self, start, end):
        return '#L%d' % start if start == end else '#L%d-%d' % (start, end)

    def api(self):
        if os.environ.get('SPEC_FORGE_API'):
            return os.environ['SPEC_FORGE_API'].rstrip('/')
        if os.environ.get('CI_API_V4_URL'):
            return os.environ['CI_API_V4_URL'].rstrip('/')
        return 'https://%s/api/v4' % (remote(self.repo)[0] or 'gitlab.com')

    def project(self):
        return os.environ.get('CI_PROJECT_ID') or urllib.parse.quote(remote(self.repo)[1], safe='')

    def headers(self):
        return {'PRIVATE-TOKEN': _token(*self.token_names)}

    def ready(self):
        return bool(_token(*self.token_names) and self.project())

    def base(self):
        return '%s/projects/%s' % (self.api(), self.project())

    def _mr_iid(self):
        if os.environ.get('CI_MERGE_REQUEST_IID'):
            return os.environ['CI_MERGE_REQUEST_IID']
        branch = os.environ.get('CI_COMMIT_BRANCH') or current_branch(self.repo)
        mrs = _call('GET', '%s/merge_requests?state=opened&source_branch=%s' % (
            self.base(), urllib.parse.quote(branch)), self.headers())
        return mrs[0]['iid'] if mrs else None

    def find_review(self):
        try:
            if os.environ.get('CI_MERGE_REQUEST_IID'):
                return '!' + os.environ['CI_MERGE_REQUEST_IID']
            if not self.ready():
                return None
            iid = self._mr_iid()
            return '!%s' % iid if iid else ''
        except Exception:  # an API hiccup must not hide a drift: judge anyway
            return None

    def post_report(self, report, marker):
        if not self.ready():
            return 'no %s token: report not posted' % self.label
        iid = self._mr_iid()
        if not iid:
            return 'no open MR for %s: report not posted' % (
                os.environ.get('CI_COMMIT_BRANCH') or current_branch(self.repo))
        notes = '%s/merge_requests/%s/notes' % (self.base(), iid)
        for note in _call('GET', notes + '?per_page=100&sort=desc', self.headers()):
            if marker in (note.get('body') or ''):
                _call('PUT', '%s/%s' % (notes, note['id']), self.headers(),
                      {'body': report}, form=True)
                return 'comment updated on !%s' % iid
        _call('POST', notes, self.headers(), {'body': report}, form=True)
        return 'comment posted on !%s' % iid

    def open_review(self, branch, base, title, body=''):
        if not self.ready():
            return 'no %s token: branch %s pushed, no MR opened' % (self.label, branch)
        mr = _call('POST', '%s/merge_requests' % self.base(), self.headers(),
                   {'source_branch': branch, 'target_branch': base, 'title': title,
                    'description': body})
        return 'MR !%s opened' % mr.get('iid')

    def open_issue(self, title, body=''):
        if not self.ready():
            return 'no %s token: no issue opened' % self.label
        issue = _call('POST', '%s/issues' % self.base(), self.headers(),
                      {'title': title, 'description': body})
        return 'issue #%s opened' % issue.get('iid')


class Bitbucket(Forge):
    name, label = 'bitbucket', 'Bitbucket'
    capabilities = frozenset(CAPABILITIES)
    token_names = ('SPEC_DRIFT_BITBUCKET_TOKEN', 'BITBUCKET_TOKEN')

    def line_anchor(self, start, end):
        return '#lines-%d' % start if start == end else '#lines-%d:%d' % (start, end)

    def api(self):
        return (os.environ.get('SPEC_FORGE_API') or 'https://api.bitbucket.org/2.0').rstrip('/')

    def project(self):
        return os.environ.get('BITBUCKET_REPO_FULL_NAME') or remote(self.repo)[1]

    def headers(self):
        return {'Authorization': 'Bearer ' + _token(*self.token_names),
                'Accept': 'application/json'}

    def ready(self):
        return bool(_token(*self.token_names) and self.project())

    def base(self):
        return '%s/repositories/%s' % (self.api(), self.project())

    def _pr_id(self):
        if os.environ.get('BITBUCKET_PR_ID'):
            return os.environ['BITBUCKET_PR_ID']
        branch = current_branch(self.repo)
        prs = _call('GET', '%s/pullrequests?state=OPEN&q=%s' % (
            self.base(), urllib.parse.quote('source.branch.name="%s"' % branch)), self.headers())
        values = prs.get('values') or []
        return values[0]['id'] if values else None

    def find_review(self):
        try:
            if os.environ.get('BITBUCKET_PR_ID'):
                return '#' + os.environ['BITBUCKET_PR_ID']
            if not self.ready():
                return None
            pid = self._pr_id()
            return '#%s' % pid if pid else ''
        except Exception:
            return None

    def post_report(self, report, marker):
        if not self.ready():
            return 'no %s token: report not posted' % self.label
        pid = self._pr_id()
        if not pid:
            return 'no open PR for %s: report not posted' % current_branch(self.repo)
        comments = '%s/pullrequests/%s/comments' % (self.base(), pid)
        for comment in (_call('GET', comments + '?pagelen=100', self.headers()).get('values') or []):
            if marker in ((comment.get('content') or {}).get('raw') or ''):
                _call('PUT', '%s/%s' % (comments, comment['id']), self.headers(),
                      {'content': {'raw': report}})
                return 'comment updated on #%s' % pid
        _call('POST', comments, self.headers(), {'content': {'raw': report}})
        return 'comment posted on #%s' % pid

    def open_review(self, branch, base, title, body=''):
        if not self.ready():
            return 'no %s token: branch %s pushed, no PR opened' % (self.label, branch)
        pr = _call('POST', '%s/pullrequests' % self.base(), self.headers(),
                   {'title': title, 'description': body,
                    'source': {'branch': {'name': branch}},
                    'destination': {'branch': {'name': base}}})
        return 'PR #%s opened' % pr.get('id')

    def open_issue(self, title, body=''):
        if not self.ready():
            return 'no %s token: no issue opened' % self.label
        issue = _call('POST', '%s/issues' % self.base(), self.headers(),
                      {'title': title, 'content': {'raw': body}})
        return 'issue #%s opened' % issue.get('id')


ADAPTERS = {'github': GitHub, 'gitlab': GitLab, 'gitea': Gitea, 'bitbucket': Bitbucket,
            'none': Forge}


def get(repo='.', name=None):
    """The adapter of the forge `repo` lives on (or the one named)."""
    return ADAPTERS[name or detect(repo)](repo)


# ---------------------------------------------------------------------------
# the functions the tools call (stable names)
# ---------------------------------------------------------------------------

def line_anchor(forge, start, end):
    """``#L12-34`` on GitLab, ``#L12-L34`` on GitHub and Gitea,
    ``#lines-12:34`` on Bitbucket, '' with no forge (a link to the file)."""
    return ADAPTERS.get(forge, Forge)('.').line_anchor(start, end)


def find_review(repo='.'):
    return get(repo).find_review()


def post_report(report, marker, repo='.'):
    return get(repo).post_report(report, marker)


def open_review(branch, base, title, body='', repo='.'):
    return get(repo).open_review(branch, base, title, body)


def open_issue(title, body='', repo='.'):
    return get(repo).open_issue(title, body)
