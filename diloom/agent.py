#!/usr/bin/env python3
"""The local agent: the developer's own coding assistant builds a ticket of the
tracker in a worktree of its own; the developer reviews and decides.

    diloom agent queue [--json]                 tickets answered, then waiting for a build
    diloom agent run REF [--command C] [--minutes N] [--json]
    diloom agent status [--json]                runs of this repository
    diloom agent submit REF [--json]            push, open the change request
    diloom agent discard REF [--json]           drop the run, give the ticket back
    diloom agent watch [--interval M] [--once] [--json]
                                                listen: resume, build, one run at a time
                                                (--json: the runs on the output, the lines on the error)
    diloom agent review PRODUCT [--command C] [--minutes N] [--json]
                                                the assistant reviews the specs of a product; its
                                                proposals go to the product owner on a ticket
    diloom agent findings PRODUCT [--json]      what such a review starts from

The assistant runs with the developer's session (Claude Code by default:
`claude -p`), may edit, commit, run diloom and the project's test commands,
never push. See cap.agent.local and its design notes.
"""
import argparse
import ast
import datetime
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import connectors as cx  # noqa: E402
import spec_lib as sl  # noqa: E402

MINUTES = 30
OUT = '.diloom-agent'           # in the worktree: product.md, summary.md, question.md, proposals.md (never committed)
PROPOSALS = 3                   # at most, in a run (agent.local.025)
KINDS = {'rule': 'a missing rule', 'wording': 'a new wording', 'contradiction': 'a contradiction',
         'idea': 'an idea for the product'}
WORK = {     # the kind of work a ticket asks, `kind:` of its block, and how to go about it (agent.local.018)
    'build': ('to build new requirements',
              'Build them as the skill below says: the code, a test per scenario, the anchors of each requirement.'),
    'update': ('to bring the code in line with requirements that changed',
               'The code was built for an earlier wording of these requirements. First read what changed: the '
               'history of their spec (`git log -p` on it) and the drift of the branch (skill diloom-drift); every '
               'drift is the work to do. Then change the code and its tests until they say the requirements as they '
               'are now, and nothing they no longer say; keep the anchors true.'),
    'fix': ('to fix a defect against a requirement',
            'The code does not do what the requirement says. First write a test that shows the defect: it names the '
            'scenario or the case, and fails on the code as it is; run it and see it fail, and commit it. Then fix '
            'the code, the least that makes it pass without breaking the other tests, and commit the fix apart. '
            'Do not change the requirement: if it is what is wrong, ask.'),
    'tests': ('to write the tests of requirements already built',     # agent.local.067
              'Write a test per scenario of each requirement, named after it, checking it against the code as it is; '
              'then the anchors of each requirement (its tests, confirmed once a test states it). Change no code: '
              'only tests and anchors. A scenario the code does not meet is a defect, reported, not fixed: mark its '
              'test as expected to fail (`unittest.expectedFailure`, `pytest.mark.xfail` or the like of the project), '
              'say why in it, and name the defect in both reports, the requirement and the scenario with what the '
              'code does instead.'),
    'draft': ('a draft: a need described in its owner\'s words, or the rewording of a requirement',     # 068
              'Read the specs of the product first: the requirements the ticket names or rewords, their '
              'capability, its Purpose and its design, the rules beside them. Then write the draft in the form the '
              'ticket gives (for a rewording: the new title, statement and examples of the requirement), in the '
              'language of the specs. Change no code and no specs, commit nothing: diloom posts the draft on the '
              'ticket, signed, for the product owner.'),
}
ALLOWED = ['Read', 'Edit', 'Write', 'Glob', 'Grep', 'Bash(git add *)', 'Bash(git commit *)', 'Bash(git status *)',
           'Bash(git diff *)', 'Bash(git log *)', 'Bash(git show *)', 'Bash(diloom *)']
REVIEWING = ['Read', 'Glob', 'Grep', 'Write', 'Bash(git log *)', 'Bash(git show *)', 'Bash(git diff *)',
             'Bash(diloom *)']     # agent.local.026: a review reads, and writes its reports only
CLAUDE = ['claude', '-p', '--permission-mode', 'acceptEdits', '--output-format', 'stream-json', '--verbose',
          '--disallowedTools', 'Bash(git push *)']
SKILL = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'skills', 'diloom-build', 'SKILL.md')
OPEN_STATES = ('running', 'ready', 'question', 'failed')
TOKENS = {     # agent.local.052: the tokens of a run, and their names in the `usage` and `modelUsage` of Claude Code
    'input': ('input_tokens', 'inputTokens'), 'output': ('output_tokens', 'outputTokens'),
    'cache_read': ('cache_read_input_tokens', 'cacheReadInputTokens'),
    'cache_write': ('cache_creation_input_tokens', 'cacheCreationInputTokens')}


class AgentError(cx.ConnectorError):
    def __init__(self, message):
        super().__init__('agent', message)


# ---------------------------------------------------------------------------
# settings
# ---------------------------------------------------------------------------

def agent_config(spec_root):
    """The `agent:` key of openspec/config.yaml: base, tests, command, allow, minutes,
    submit (auto: a run ready is submitted at once), interval (of watch),
    release_notes (the file of the release notes, agent.local.056)."""
    path = os.path.join(spec_root, 'openspec', 'config.yaml')
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as fh:
        return (sl.load_yaml(fh.read()) or {}).get('agent') or {}


def _gh_token(host):
    """The developer's GitHub CLI token for `host`: only here, on the developer's machine,
    never in connectors.settings (an application must not pick its server's)."""
    gh = shutil.which('gh')
    if not gh:
        return ''
    res = subprocess.run([gh, 'auth', 'token', '--hostname', host], capture_output=True, text=True)
    return res.stdout.strip() if res.returncode == 0 else ''


def _glab_token(host):
    """The developer's GitLab CLI token for `host`, same rule as _gh_token."""
    glab = shutil.which('glab')
    if not glab:
        return ''
    res = subprocess.run([glab, 'config', 'get', 'token', '--host', host or 'gitlab.com'],
                         capture_output=True, text=True)
    return res.stdout.strip() if res.returncode == 0 else ''


def tools(repo, spec_root):
    s = cx.settings(repo, spec_root)
    for role in ('tracker', 'code_host'):
        if s[role].get('token') or s[role].get('refused'):
            continue
        url = s[role].get('url') or ''
        host = urllib.parse.urlparse(url).hostname if url else s[role].get('host')
        if s[role]['tool'] == 'github':
            s[role]['token'] = _gh_token('github.com' if host in (None, '', 'api.github.com') else host)
        elif s[role]['tool'] == 'gitlab':
            s[role]['token'] = _glab_token(host)
    return s


def _search_path():
    """The PATH of the assistant: the folder of this diloom first, then ~/.local/bin,
    so that `diloom ...` (allowed to it) runs even from an editor or a service."""
    dirs = []
    if os.path.basename(sys.argv[0] or '').startswith('diloom'):
        dirs.append(os.path.dirname(os.path.abspath(sys.argv[0])))
    found = shutil.which('diloom')
    if found:
        dirs.append(os.path.dirname(found))
    dirs.append(os.path.expanduser('~/.local/bin'))
    current = (os.environ.get('PATH') or '').split(os.pathsep)
    return os.pathsep.join(dict.fromkeys([d for d in dirs + current if d]))


def _claude():
    """Claude Code, even where ~/.local/bin is not on the PATH (an editor, a service)."""
    for path in (shutil.which('claude'), os.path.expanduser('~/.local/bin/claude'),
                 os.path.expanduser('~/.claude/local/claude')):
        if path and os.access(path, os.X_OK):
            return path
    return 'claude'


def submits_itself(spec_root, given=None):
    """agent.local.016: the run ready becomes its change request at once."""
    if given is not None:
        return given
    value = os.environ.get('DILOOM_AGENT_SUBMIT') or agent_config(spec_root).get('submit') or ''
    return str(value).strip().lower() in ('auto', 'true', 'yes', '1')


def command_of(spec_root, given=None, specs=None, review=False):
    """The assistant command, as a list: given, else agent.command of the
    config, else Claude Code in print mode with the tools allowed.
    agent.local.038: `specs`, the worktree of the specs apart, given to Claude
    Code too (--add-dir), with the git commands of a run there.
    agent.local.026: `review`, the tools of a review only (it commits nothing)."""
    conf = agent_config(spec_root)
    cmd = given or os.environ.get('DILOOM_AGENT_COMMAND') or conf.get('command')
    if cmd:
        return cmd if isinstance(cmd, list) else shlex.split(cmd)
    if review:
        return [_claude()] + CLAUDE[1:] + (['--add-dir', specs] if specs else []) + ['--allowedTools'] + REVIEWING
    tests = tests_command(spec_root)
    there = ['Bash(git -C %s %s *)' % (specs, a) for a in ('add', 'commit', 'status', 'diff', 'log', 'show')] \
        if specs else []
    return [_claude()] + CLAUDE[1:] + (['--add-dir', specs] if specs else []) + ['--allowedTools'] + ALLOWED + there \
        + (['Bash(%s *)' % tests, 'Bash(%s)' % tests] if tests else []) + list(conf.get('allow') or [])


# ---------------------------------------------------------------------------
# git
# ---------------------------------------------------------------------------

def git(cwd, *args, check=True):
    res = subprocess.run(['git', '-C', cwd] + list(args), capture_output=True, text=True)
    if check and res.returncode:
        raise AgentError('git %s failed: %s' % (args[0], (res.stderr or res.stdout).strip()[-400:]))
    return res.stdout.strip()


def _toplevel(repo):
    return git(repo, 'rev-parse', '--show-toplevel')


def default_base(repo, spec_root=None, key='base'):
    """(start point, branch name) of a run (agent.local.019): the base branch the
    project names (agent.base of the config, DILOOM_AGENT_BASE), else origin's
    default branch, else the current one. agent.local.038: `repo` the repository
    of the specs, `key` spec_base."""
    git(repo, 'fetch', '-q', 'origin', check=False)
    wanted = (os.environ.get('DILOOM_AGENT_BASE') if key == 'base' else None) or \
        (agent_config(spec_root).get(key) if spec_root else None)
    if wanted not in (None, ''):
        wanted = str(wanted).strip()
        if git(repo, 'rev-parse', '--verify', '--quiet', 'refs/remotes/origin/' + wanted, check=False):
            return 'origin/' + wanted, wanted
        if git(repo, 'rev-parse', '--verify', '--quiet', 'refs/heads/' + wanted, check=False):
            return wanted, wanted
        raise AgentError('the base branch %s of this project (agent.%s) is neither on origin nor here' % (wanted, key))
    head = git(repo, 'symbolic-ref', '--short', 'refs/remotes/origin/HEAD', check=False)
    if head:
        return head, head.split('/', 1)[1]
    current = git(repo, 'rev-parse', '--abbrev-ref', 'HEAD')
    if git(repo, 'rev-parse', '--verify', '--quiet', 'origin/' + current, check=False):
        return 'origin/' + current, current
    return current, current


def slug(text, size=40):
    return re.sub(r'[^a-z0-9]+', '-', (text or '').lower()).strip('-')[:size].strip('-') or 'build'


def _who(repo):
    return git(repo, 'config', 'user.name', check=False) or os.environ.get('USER') or 'the developer'


# ---------------------------------------------------------------------------
# runs
# ---------------------------------------------------------------------------

def runs_dir(spec_root):
    path = os.path.join(spec_root, '.diloom')
    os.makedirs(path, exist_ok=True)
    marker = os.path.join(path, '.gitignore')
    if not os.path.exists(marker):
        with open(marker, 'w', encoding='utf-8') as fh:
            fh.write('# diloom working files (requests and answers): never committed\n*\n')
    return os.path.join(path, 'agent')


def worktree_of(repo, ref):
    """Outside the checkout, so that no editor or language server reads it as a project."""
    top = _toplevel(repo)
    key = '%s-%s' % (os.path.basename(top), hashlib.sha1(top.encode()).hexdigest()[:8])
    root = os.environ.get('DILOOM_AGENT_WORKTREES') or os.path.join(os.path.expanduser('~'), '.diloom', 'worktrees')
    return os.path.join(root, key, slug(ref, 30))


def _path(spec_root, ref):
    return os.path.join(runs_dir(spec_root), slug(ref, 30))


def load(spec_root, ref):
    path = os.path.join(_path(spec_root, ref), 'run.json')
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as fh:
        run = json.load(fh)
    if run.get('state') == 'running' and not _alive(run.get('pid')):
        run.update(state='failed', reason='the run was interrupted')
        save(spec_root, run)
    return run


def save(spec_root, run):
    path = _path(spec_root, run['ref'])
    os.makedirs(path, exist_ok=True)
    tmp = os.path.join(path, 'run.json.tmp')
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(run, fh, indent=1)
    os.replace(tmp, os.path.join(path, 'run.json'))


def _alive(pid):
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError):
        return False


def all_runs(spec_root):
    root = runs_dir(spec_root)
    if not os.path.isdir(root):
        return []
    out = []
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name, 'run.json')
        if os.path.exists(path):
            with open(path, encoding='utf-8') as fh:
                out.append(load(spec_root, json.load(fh)['ref']))
    return [r for r in out if r]


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


# ---------------------------------------------------------------------------
# what the developer asks
# ---------------------------------------------------------------------------

def queue(repo, spec_root):
    """agent.local.001, 015: the tickets of the runs whose question was answered
    (to resume), then the tickets waiting, with their kind of work (`build` when
    their block says none, a kind diloom does not know as it is written: the run
    refuses it) and the keys of their requirements."""
    s = tools(repo, spec_root)
    if s['tracker']['tool'] == 'none':
        raise cx.ConnectorError('none', 'this project has no tracker: no ticket waits for a build')
    t = cx.tracker(s)
    out, review = [], []
    for r in all_runs(spec_root):
        if r['state'] not in ('question', 'submitted'):
            continue
        try:        # a run that cannot be looked at now never hides the tickets waiting
            specs_url = (r.get('specs') or {}).get('change_url') or ''
            if r['state'] == 'submitted' and r.get('change_url') and not in_review(t, r['ref'], but=specs_url):
                if specs_open(r, spec_root):     # agent.local.040: archived when both are merged or closed
                    closed = code_closed(t, r)       # agent.local.043: the run says it too
                    if closed:
                        tell_code_closed(t, r, spec_root)
                    review.append({'ref': r['ref'], 'title': r['title'], 'url': r['url'], 'waiting': 'specs',
                                   'change_url': r['change_url'], 'specs_change_url': specs_url,
                                   'code_closed': closed})
                    continue
                close_delivered(t, r)
                archive_run(spec_root, r['ref'])     # merged or closed: nothing more to do here
                continue
            why = ('answer' if r['state'] == 'question' and answers(t, r['ref']) else
                   'changes' if r['state'] == 'submitted' and changes_asked(t, r['ref']) else '')
        except cx.ConnectorError:
            continue
        if why:
            out.append({'ref': r['ref'], 'title': r['title'], 'url': r['url'], 'resume': True, 'why': why,
                        'kind': r.get('kind') or '', 'requirements': [], 'product': ''})
    for ticket in t.waiting():
        block = cx.read_block(ticket['body'])
        out.append({'ref': ticket['ref'], 'title': ticket['title'], 'url': ticket['url'], 'resume': False, 'why': '',
                    'kind': block.get('kind') or 'build',
                    'requirements': block.get('requirements') or [], 'product': block.get('product') or ''})
    return {'tracker': s['tracker']['tool'], 'tickets': out, 'review': review}


def specs_open(run, spec_root):
    """agent.local.040: the change request of the specs of a run still open."""
    specs = run.get('specs') or {}
    if not specs.get('change_url'):
        return False
    found = specs_host(specs['repo'], spec_root).change(specs['change_url'])
    return bool(found) and found.get('state') == 'open'


CODE_CLOSED = ('The change request of the code of these specs, %s, was closed without being merged: '
               'do not merge these specs alone.')


def code_closed(t, run):
    """agent.local.041, 043: the change request of the code of a run closed without
    merge, asked of the code host at each listing (a closed one may be reopened)."""
    found = t.code.change(run['change_url'])
    return bool(found) and found.get('state') == 'closed'


def tell_code_closed(t, run, spec_root):
    """agent.local.041: the change request of the code closed without merge while the
    one of the specs is open (the caller asked `code_closed`), said on the specs' once
    (the run remembers it)."""
    specs = run.get('specs') or {}
    if specs.get('code_closed_told'):
        return False
    specs_host(specs['repo'], spec_root).comment_change(specs['change_url'], CODE_CLOSED % run['change_url'])
    specs['code_closed_told'] = True
    save(spec_root, dict(run, specs=specs))
    return True


def close_delivered(t, run):
    """agent.local.027: its change request merged and its ticket still open, the
    ticket closed (a forge closes it only on a merge into its default branch,
    and the base of the project may be another one). agent.local.040: the
    change request of the code, not the one of the specs."""
    ref = run['ref']
    specs_url = (run.get('specs') or {}).get('change_url')
    merged = [c for c in t.changes(ref) if c.get('state') == 'merged' and c.get('url') != specs_url]
    if not merged or not t.read(ref).get('open'):
        return False
    t.close(ref, 'Delivered: %s merged into %s.' % (merged[0].get('url') or run.get('change_url'),
                                                    run.get('base') or 'the base branch'))
    return True


def changes_asked(t, ref):
    """agent.local.024: the changes the product review asked since the last
    build, while its change request is open; [] otherwise."""
    found = []
    for e in t.read(ref).get('events') or []:
        if e['event'] == 'built' or (e['event'] == 'product-review' and e.get('verdict') != 'changes'):
            found = []
        elif e['event'] == 'product-review' and e['text']:
            found.append(e['text'])
    return found if found and in_review(t, ref) else []


def in_review(t, ref, but=''):
    """Its change request still open (with no code host to ask, assumed so);
    `but` a change request not counted (agent.local.040: the specs')."""
    if t.code.tool == 'none':
        return True
    return any(c.get('state') == 'open' and c.get('url') != but for c in t.changes(ref))


def answers(t, ref):
    """agent.local.014: what was said on the ticket after its last question,
    by Diloom Cockpit (signed answers) or by people; [] while nobody answered."""
    found = []
    for e in t.read(ref).get('events') or []:
        if e['event'] == 'question':
            found = []
        elif e['event'] in ('answer', 'comment') and e['text']:
            found.append(e['text'])
    return found


def kind_of(ticket):
    """agent.local.018: the kind of work the block of the ticket asks, `build` when it says none."""
    kind = cx.read_block(ticket.get('body')).get('kind') or 'build'
    if kind not in WORK:
        raise AgentError('ticket %s asks a kind of work diloom does not know (%s): one of %s'
                         % (ticket['ref'], kind, ', '.join(WORK)))
    return kind


def profile_of(spec_root):
    """The profile of the project, as the specs read it (odoo when its config names none)."""
    return sl.Project(spec_root, spec_root).profile


# #55: the command a profile runs its tests with when `agent.tests` names none
PROFILE_TESTS = {'python': 'python3 -m pytest'}


def tests_command(spec_root):
    """The command that runs the tests: `agent.tests` of the config, else the one of
    the profile, else none."""
    given = str(agent_config(spec_root).get('tests') or '').strip()
    return given or PROFILE_TESTS.get(profile_of(spec_root), '')


ODOO_VERSION = ('- This project is of the odoo profile: when your work changes the stored fields, the records loaded '
                'as data (the files of `data` in the manifest) or the access rules of a module, raise the version of '
                'that module in its `__manifest__.py`, and name in summary.md the modules that need an upgrade.')


def guides_rule(guides):
    """agent.local.058: the guides written by hand, for the assistant to keep up to date."""
    return ('- These guides are written by hand, the system does not render them: %s. When your work changes what '
            'one describes, update it in your commits and name it in both reports.'
            % ', '.join('`%s`' % g for g in guides))


def prompt(ticket, tracker, branch, base, exchange=None, tests='', profile='', specs=None, guides=()):
    with open(SKILL, encoding='utf-8') as fh:
        skill = re.sub(r'^---\n.*?\n---\n', '', fh.read(), flags=re.S).strip()
    kind = kind_of(ticket)
    return '\n'.join([
        'You are building ticket %s of %s on the developer\'s machine, in a worktree of your own (the current '
        'directory), on the branch %s started from %s.' % (ticket['ref'], cx.LABELS[tracker], branch, base),
        '',
        'Rules of this local run (they win over the skill below):',
        '- The ticket is already taken in the developer\'s name. Do not assign it, comment on it, push, nor open a '
        'change request: the developer reviews your commits and submits them.',
        '- Build only what the ticket asks, as the specs in openspec/ say it; never change what was validated.',
    ] + ([      # agent.local.038
        '- The specs of this project are in a repository of their own, in a second worktree of this run: %s, on '
        'the branch %s too, openspec/ in %s. They name the code of this worktree: run diloom with `--spec-root %s`. '
        'Change and commit the specs there (`git -C %s add|commit ...`), the code here.'
        % (specs['worktree'], specs['branch'], specs['root'], specs['root'], specs['worktree'])] if specs else []) + [
        '- Commit your work on the current branch, a `Diloom-Requirement: <key>` trailer per requirement built.',
        '- Run the tests you write and the tests of the code you change'
        + (', with this command (it may take a module, a file or a test after it): `%s`.' % tests if tests else '.'),
    ] + ([ODOO_VERSION] if profile == 'odoo' else []) + (     # agent.local.035
        [guides_rule(guides)] if guides else []) + [       # agent.local.058
        '- When done, write two reports, for two reviews:',
        '  - %s/product.md, for the product owner, who does not read code: requirement by requirement (its key '
        'and title), in plain language, what a user can now do and how to check it in the application, and '
        'anything you left out or decided. No file, class, function or command names.' % OUT,
        '  - %s/summary.md, for the developer who reviews the change request: what changed and where, how each '
        'requirement is tested, and what you could not run or check.' % OUT,
        '- If something is unclear, write your question to %s/question.md (the key, what is unclear, the options '
        'you see) and stop there.' % OUT,
        '- Apart from what the ticket asks, you may propose at most %d improvements to the product owner, who '
        'decides: a missing rule, a new wording, a contradiction between rules, or an idea for the product. Never '
        'build them, never put them in the specs nor in your commits: write them in %s/proposals.md, diloom posts '
        'them on the ticket. Each one:' % (PROPOSALS, OUT),
        '  `## <rule|wording|contradiction|idea>: <title>`, then the lines `- About: <capability or requirement '
        'key>`, `- Statement: <the rule or wording you propose>`, `- Why: <why it matters>`, `- Evidence: <what '
        'you found: the spec, the code, the case left open>`.',
        '',
        '## The kind of work: %s' % kind,
        '',
        'This ticket asks %s. %s' % WORK[kind],
        '',
        '## The ticket: %s' % ticket['title'],
        '',
        ticket['body'],
        '',
    ] + ([
        '## The changes asked by the product owner',
        '',
        'You built this ticket before: your work is committed on this branch and its change request is open, '
        'under review. The product owner reviewed what it does and asks for these changes before it is merged. '
        'Make them, commit them on this branch, and write both reports again, for the whole ticket.',
        '',
    ] + ['**Changes asked:** ' + c for c in exchange['changes']] + [''] if exchange and exchange.get('changes') else []) + ([
        '## Your question, and the answers',
        '',
        'You worked on this ticket before and stopped on a question; the work so far is committed on this branch. '
        'Go on from there with these answers.',
        '',
        '**Your question:** ' + exchange['question'],
        '',
    ] + ['**Answer:** ' + a for a in exchange['answers']] + [''] if exchange and exchange.get('answers') else []) + [
        '## How to build a requested ticket (the diloom-build skill)',
        '',
        skill,
    ])


def check_layout(repo, spec_root):
    """agent.local.012: the repository of the specs when they are apart from the
    code, None when they are inside it. Apart and in no repository, no run: the
    specs would have no worktree, and the run could change the developer's own
    copy of them, out of review."""
    top = os.path.realpath(_toplevel(repo))
    rel = os.path.relpath(os.path.realpath(spec_root), top)
    if rel != '..' and not rel.startswith('..' + os.sep):
        return None
    specs = git(spec_root, 'rev-parse', '--show-toplevel', check=False)
    if not specs:
        raise AgentError('the specs of this project (%s) are outside its code repository (%s) and in no git '
                         'repository: the specs must be in a repository for the agent to build them'
                         % (spec_root, top))
    return os.path.realpath(specs)


def _name_code(specs, code):
    """agent.local.038: the specs at `specs` read the code at `code`, by a file
    git ignores (.diloom/), never by their config, which is committed."""
    runs_dir(specs)
    with open(os.path.join(specs, '.diloom', 'code_root'), 'w', encoding='utf-8') as fh:
        fh.write(code + '\n')


def _specs_worktree(spec_root, specs_repo, ref, branch, code_work, start=None):
    """agent.local.038: the worktree of the specs repository for a run, on the
    branch of the same name as the code's, from agent.spec_base (else their
    default branch) or `start`; its specs naming the code worktree."""
    base = default_base(specs_repo, spec_root, 'spec_base')
    work = worktree_of(specs_repo, ref)
    if os.path.exists(work):
        git(specs_repo, 'worktree', 'remove', '--force', work, check=False)
        shutil.rmtree(work, ignore_errors=True)
    git(specs_repo, 'worktree', 'prune', check=False)
    if not start:
        git(specs_repo, 'branch', '-D', branch, check=False)
    os.makedirs(os.path.dirname(work), exist_ok=True)
    git(specs_repo, 'worktree', 'add', '-q', '-B' if start else '-b', branch, work, start or base[0])
    root = os.path.normpath(os.path.join(work, os.path.relpath(os.path.realpath(spec_root), specs_repo)))
    _name_code(root, code_work)
    return {'repo': specs_repo, 'worktree': work, 'root': root, 'branch': branch, 'base': base[1],
            'base_sha': git(work, 'rev-parse', 'HEAD'), 'run_sha': '', 'commits': [], 'files': [], 'change_url': ''}


def _drop_specs(record, branch_too):
    """agent.local.040: the worktree of the specs removed, and their branch."""
    specs = record.get('specs')
    if not specs:
        return
    if os.path.exists(specs['worktree']):
        git(specs['repo'], 'worktree', 'remove', '--force', specs['worktree'], check=False)
        shutil.rmtree(specs['worktree'], ignore_errors=True)
    git(specs['repo'], 'worktree', 'prune', check=False)
    if branch_too:
        git(specs['repo'], 'branch', '-D', specs['branch'], check=False)


def run(repo, spec_root, ref, command=None, minutes=None, log=None, auto=None):
    """agent.local.002 to 008: one run of the assistant on one ticket; with the
    automatic submission (016), its change request opened when it is ready."""
    record = _run(repo, spec_root, ref, command, minutes, log)
    if record['state'] != 'ready' or not submits_itself(spec_root, auto):
        return record
    try:
        return submit(repo, spec_root, record['ref'])
    except cx.ConnectorError as exc:
        record = load(spec_root, record['ref'])
        record['reason'] = 'ready, but not submitted: %s' % exc
        save(spec_root, record)
        return record


def _run(repo, spec_root, ref, command=None, minutes=None, log=None):
    ref = str(ref).lstrip('#')
    specs_repo = check_layout(repo, spec_root)
    previous = None
    for other in all_runs(spec_root):
        if other['state'] == 'running':
            raise AgentError('a run is in progress on %s: wait for it, or stop it' % other['ref'])
        if other['ref'] == ref and other['state'] in ('question', 'submitted'):
            previous = other
        elif other['ref'] == ref and other['state'] in OPEN_STATES:
            raise AgentError('%s already has a run (%s): submit or discard it first' % (ref, other['state']))
    s = tools(repo, spec_root)
    t = cx.tracker(s)
    if previous and previous['state'] == 'question':
        return resume(repo, spec_root, previous, t, s, command, minutes, log)
    if previous:
        said = changes_asked(t, ref)
        if said:
            return rework(repo, spec_root, previous, said, t, s, command, minutes, log)
        raise AgentError('%s was submitted (%s): no change asked by the product review since'
                         % (ref, previous.get('change_url') or previous['branch']))
    ticket = t.fetch(ref)
    kind = kind_of(ticket)     # an unknown kind is refused before the ticket is taken
    if kind == 'draft':
        return draft(repo, spec_root, ticket, t, s, command, minutes, log)
    start, base = default_base(repo, spec_root)
    branch = 'build/%s-%s' % (slug(ref, 30), slug(ticket['title']))
    work = worktree_of(repo, ref)
    if os.path.exists(work):
        git(repo, 'worktree', 'remove', '--force', work, check=False)
        shutil.rmtree(work, ignore_errors=True)
    git(repo, 'branch', '-D', branch, check=False)
    os.makedirs(os.path.dirname(work), exist_ok=True)
    git(repo, 'worktree', 'add', '-q', '-b', branch, work, start)
    _exclude(work)
    record = {'ref': ref, 'title': ticket['title'], 'url': ticket['url'], 'tracker': s['tracker']['tool'],
              'kind': kind,
              'state': 'running', 'branch': branch, 'base': base, 'base_sha': git(work, 'rev-parse', 'HEAD'),
              'worktree': work, 'taker': '', 'started': _now(), 'ended': '', 'pid': os.getpid(),
              'reason': '', 'commits': [], 'files': [], 'summary': '', 'question': '', 'change_url': ''}
    who = _who(repo)
    try:
        if specs_repo:      # agent.local.038: the specs apart, in a worktree of their own
            record['specs'] = _specs_worktree(spec_root, specs_repo, ref, branch, work)
        record['taker'] = t.take(ref)
        t.comment(ref, cx.signed('taken', 'Taken by the diloom agent of %s: it builds this ticket on their machine; '
                                          'its work is reviewed on the change request before it is merged.' % who))
    except cx.ConnectorError:
        git(repo, 'worktree', 'remove', '--force', work, check=False)
        git(repo, 'branch', '-D', branch, check=False)
        _drop_specs(record, branch_too=True)
        raise
    save(spec_root, record)
    return _assist(repo, spec_root, record, t, prompt(ticket, s['tracker']['tool'], branch, base,
                                                              tests=tests_command(spec_root),
                                                              profile=profile_of(spec_root),
                                                              specs=record.get('specs'),
                                                              guides=written_guides(work)), command, minutes, log)


def resume(repo, spec_root, record, t, s, command=None, minutes=None, log=None):
    """agent.local.014: the run waiting for an answer goes on, in its worktree."""
    ref = record['ref']
    said = answers(t, ref)
    if not said:
        raise AgentError('%s waits for an answer to its question on the ticket' % ref)
    for work in [record['worktree']] + ([record['specs']['worktree']] if record.get('specs') else []):
        if not os.path.isdir(work):
            raise AgentError('the worktree of %s is gone (%s): discard the run and build the ticket again'
                             % (ref, work))
    ticket = t.fetch(ref)
    exchange = {'question': record['question'], 'answers': said}
    os.makedirs(os.path.join(record['worktree'], OUT), exist_ok=True)
    question = os.path.join(record['worktree'], OUT, 'question.md')
    if os.path.exists(question):
        os.remove(question)
    t.comment(ref, cx.signed('taken', 'The diloom agent of %s resumes this ticket with the answer.' % _who(repo)))
    record.update(state='running', pid=os.getpid(), reason='', question='', ended='',
                  asked=record.get('asked', []) + [exchange])
    save(spec_root, record)
    text = prompt(ticket, s['tracker']['tool'], record['branch'], record['base'], exchange,
                  tests=tests_command(spec_root), profile=profile_of(spec_root),
                  specs=record.get('specs'), guides=written_guides(record['worktree']))
    return _assist(repo, spec_root, record, t, text, command, minutes, log)


def rework(repo, spec_root, record, said, t, s, command=None, minutes=None, log=None):
    """agent.local.024: a run submitted goes on with the changes the product
    review asked, on its branch, in a worktree made again."""
    ref, work, branch = record['ref'], record['worktree'], record['branch']
    git(repo, 'fetch', '-q', 'origin', branch, check=False)
    if os.path.exists(work):
        git(repo, 'worktree', 'remove', '--force', work, check=False)
        shutil.rmtree(work, ignore_errors=True)
    git(repo, 'worktree', 'prune', check=False)
    start = 'origin/' + branch if git(repo, 'rev-parse', '--verify', '--quiet', 'refs/remotes/origin/' + branch,
                                      check=False) else branch
    os.makedirs(os.path.dirname(work), exist_ok=True)
    git(repo, 'worktree', 'add', '-q', '-B', branch, work, start)
    _exclude(work)
    specs = record.get('specs')
    if specs:       # agent.local.038: the worktree of the specs made again too, on their branch
        sbranch = specs['branch']
        git(specs['repo'], 'fetch', '-q', 'origin', sbranch, check=False)
        sstart = next((r for r in ('refs/remotes/origin/' + sbranch, 'refs/heads/' + sbranch)
                       if git(specs['repo'], 'rev-parse', '--verify', '--quiet', r, check=False)), specs['base_sha'])
        made = _specs_worktree(spec_root, specs['repo'], ref, sbranch, work, start=sstart)
        specs.update(worktree=made['worktree'], root=made['root'])
    ticket = t.fetch(ref)
    exchange = {'changes': said}
    t.comment(ref, cx.signed('taken', 'The diloom agent of %s goes on with the changes the product review asked.'
                             % _who(repo)))
    record.update(state='running', pid=os.getpid(), reason='', ended='', summary='', product='',
                  asked=record.get('asked', []) + [exchange])
    save(spec_root, record)
    text = prompt(ticket, s['tracker']['tool'], branch, record['base'], exchange,
                  tests=tests_command(spec_root), profile=profile_of(spec_root),
                  specs=record.get('specs'), guides=written_guides(record['worktree']))
    return _assist(repo, spec_root, record, t, text, command, minutes, log)


def _exclude(work):
    """The reports of the assistant are never committed."""
    exclude = git(work, 'rev-parse', '--git-path', 'info/exclude')
    exclude = exclude if os.path.isabs(exclude) else os.path.join(work, exclude)
    os.makedirs(os.path.dirname(exclude), exist_ok=True)
    text = _read(exclude, strip=False)
    if OUT + '/' not in text.split('\n'):
        with open(exclude, 'a', encoding='utf-8') as fh:
            fh.write(('' if text.endswith('\n') or not text else '\n') + OUT + '/\n')
    os.makedirs(os.path.join(work, OUT), exist_ok=True)


def _assist(repo, spec_root, record, t, text, command, minutes, log):
    """The assistant at work in the worktree of the run, then the run finished."""
    ref, work, specs = record['ref'], record['worktree'], record.get('specs')
    rel = os.path.relpath(spec_root, _toplevel(repo))
    env = dict(os.environ, DILOOM_AGENT_REF=ref, PATH=_search_path(),
               DILOOM_SPEC_ROOT=specs['root'] if specs else os.path.join(work, rel))
    limit = float(minutes or agent_config(spec_root).get('minutes') or MINUTES) * 60
    log_path = log or os.path.join(_path(spec_root, ref), 'agent.log')
    cmd = command_of(spec_root, command, specs and specs['worktree'])
    record['run_sha'] = git(work, 'rev-parse', 'HEAD')
    if specs:
        specs['run_sha'] = git(specs['worktree'], 'rev-parse', 'HEAD')
    save(spec_root, record)
    code, timed_out = None, False
    with open(log_path, 'w', encoding='utf-8') as out:
        try:
            proc = subprocess.Popen(cmd, cwd=work, env=env, stdin=subprocess.PIPE, stdout=out, stderr=subprocess.STDOUT,
                                    text=True, start_new_session=True)
        except FileNotFoundError:
            record.update(state='failed', ended=_now(), reason='%s: command not found' % cmd[0], pid=None)
            _say_failed(t, record)
            save(spec_root, record)
            return record
        try:
            proc.stdin.write(text)
            proc.stdin.close()
        except BrokenPipeError:
            pass
        try:
            code = proc.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            timed_out = True
            _stop(proc)
        except KeyboardInterrupt:     # the developer stops watch: the assistant stops too
            _stop(proc)
            record.update(state='failed', ended=_now(), pid=None, reason='stopped by the developer')
            _say_failed(t, record)
            save(spec_root, record)
            raise
    return finish(spec_root, record, t, code, timed_out, limit, log_path)


def _stop(proc):
    for sig, wait in ((signal.SIGTERM, 10), (signal.SIGKILL, 5)):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            return
        try:
            proc.wait(timeout=wait)
            return
        except subprocess.TimeoutExpired:
            continue


def _read(path, strip=True):
    if not os.path.exists(path):
        return ''
    with open(path, encoding='utf-8') as fh:
        text = fh.read()
    return text.strip() if strip else text


def _new(work, since):
    """Commits in `work` since `since`."""
    return bool(since) and git(work, 'rev-list', '--count', since + '..HEAD', check=False) not in ('', '0')


def _collect(record):
    """The commits and files of the run; agent.local.038: those of the specs too,
    after the code's, marked `[specs]` and `specs:`."""
    work, specs = record['worktree'], record.get('specs')
    record['commits'] = [line for line in git(work, 'log', '--format=%h %s', record['base_sha'] + '..HEAD').splitlines()
                         if line]
    record['files'] = [f for f in git(work, 'diff', '--name-only', record['base_sha'] + '..HEAD').splitlines() if f]
    if specs:
        specs['commits'] = [line for line in git(specs['worktree'], 'log', '--format=%h [specs] %s',
                                                 specs['base_sha'] + '..HEAD').splitlines() if line]
        specs['files'] = [f for f in git(specs['worktree'], 'diff', '--name-only',
                                         specs['base_sha'] + '..HEAD').splitlines() if f]
        record['commits'] += specs['commits']
        record['files'] += ['specs:' + f for f in specs['files']]


def finish(spec_root, record, t, code, timed_out, limit, log_path):
    work, specs = record['worktree'], record.get('specs')
    _collect(record)
    record['summary'] = _read(os.path.join(work, OUT, 'summary.md'))
    record['product'] = _read(os.path.join(work, OUT, 'product.md'))
    record['question'] = _read(os.path.join(work, OUT, 'question.md'))
    record['report'] = summed(record.get('report'), report(log_path))
    post_proposals(t, record, proposals(_read(os.path.join(work, OUT, 'proposals.md'))))
    new = _new(work, record.get('run_sha')) or bool(specs and _new(specs['worktree'], specs.get('run_sha')))
    if new:
        sign_commits(work, record)
    record['ended'] = _now()
    record['pid'] = None
    if timed_out:
        record.update(state='failed', reason='the time limit of %d minutes was reached' % round(limit / 60))
    elif record['question']:
        record['state'] = 'question'
        try:
            t.comment(record['ref'], cx.signed('question', 'Question from the diloom agent of %s:\n\n%s'
                                               % (_who(work), record['question'])))
        except cx.ConnectorError as exc:
            record['reason'] = 'the question could not be posted on the ticket: %s' % exc
    elif record['commits'] and (record.get('asked') or [{}])[-1].get('changes') and not new:
        record.update(state='failed', reason='the assistant made no commit for the changes asked')
    elif record['commits']:
        record['state'] = 'ready'
    else:
        tail = _read(log_path).splitlines()[-5:]
        record.update(state='failed', reason=('the assistant ended with code %s' % code if code else
                                              'the assistant ended with no commit and no question')
                      + (': ' + ' / '.join(tail)[-400:] if tail and code else ''))
    if record['state'] == 'failed':
        _say_failed(t, record)
    save(spec_root, record)
    return record


def proposals(text):
    """agent.local.025: the proposals of the assistant (proposals.md), each
    {kind, title, about, statement, why, evidence}; those of no known kind, or
    without why or evidence, left out."""
    out, current, field = [], None, None
    for line in (text or '').splitlines():
        head = re.match(r'^##\s+(\w+)\s*:\s*(.+?)\s*$', line)
        item = re.match(r'^\s*[-*]\s*(About|Statement|Why|Evidence)\s*:\s*(.*)$', line, re.I)
        if head:
            current = {'kind': head.group(1).lower(), 'title': head.group(2), 'about': '', 'statement': '',
                       'why': '', 'evidence': ''}
            out.append(current)
            field = None
        elif current is not None and item:
            field = item.group(1).lower()
            current[field] = item.group(2).strip()
        elif current is not None and field and line.strip():
            current[field] = (current[field] + ' ' + line.strip()).strip()
    return [{k: v.replace('-->', '->') for k, v in p.items()} for p in out
            if p['kind'] in KINDS and p['why'] and p['evidence']]


def post_proposals(t, record, found, why='apart from what this ticket asks'):
    """agent.local.025: each new proposal on the ticket, a signed `proposal`, for
    the product owner to decide; at most PROPOSALS in a run, never in its change
    request (the summaries and the commits carry what the ticket asked only).
    agent.local.026: `why`, what the agent was doing when it found them."""
    posted = record.setdefault('proposals', [])
    seen = {(p['kind'], p['title']) for p in posted}
    for p in [p for p in found if (p['kind'], p['title']) not in seen][:max(0, PROPOSALS - len(posted))]:
        text = '\n\n'.join(x for x in [
            'Proposal from the diloom agent of %s, %s (%s): **%s**'
            % (_who(record['worktree']), why, KINDS[p['kind']], p['title']),
            '> ' + p['statement'] if p['statement'] else '',
            'About: %s' % p['about'] if p['about'] else '',
            'Why: ' + p['why'], 'Evidence: ' + p['evidence'],
            'Nothing of it is built nor changed in the specs: the product owner decides.'] if x)
        try:
            t.comment(record['ref'], cx.signed('proposal', text, **p))
        except cx.ConnectorError as exc:
            record['reason'] = (record.get('reason') + ' ' if record.get('reason') else '') + \
                'a proposal could not be posted on the ticket: %s' % exc
            return
        posted.append(p)


def report(log_path):
    """agent.local.021: what the run did, from the stream of the assistant
    (Claude Code's stream-json): agent, model, session, time, turns, cost,
    files read and edited, commands. Empty values when the stream says nothing."""
    out = {'agent': '', 'model': '', 'session': '', 'seconds': 0, 'turns': 0, 'cost_usd': None,
           'tokens': dict.fromkeys(TOKENS, 0), 'read': [], 'edited': [], 'commands': 0}
    read, edited = set(), set()
    if not os.path.exists(log_path):
        return out
    with open(log_path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            if d.get('type') == 'system' and d.get('subtype') == 'init':
                out.update(agent='Claude Code', model=re.sub(r'\[.*\]$', '', d.get('model') or ''),
                           session=d.get('session_id') or '')
            elif d.get('type') == 'result':
                out.update(seconds=round((d.get('duration_ms') or 0) / 1000), turns=d.get('num_turns') or 0,
                           cost_usd=d.get('total_cost_usd'))
                for k, n in _tokens(d).items():
                    out['tokens'][k] += n
            message = d.get('message')
            for block in (message.get('content') or []) if isinstance(message, dict) else []:
                if not isinstance(block, dict) or block.get('type') != 'tool_use':
                    continue
                name, args = block.get('name'), block.get('input') or {}
                if name == 'Read' and args.get('file_path'):
                    read.add(args['file_path'])
                elif name in ('Edit', 'Write', 'MultiEdit', 'NotebookEdit') and args.get('file_path'):
                    edited.add(args['file_path'])
                elif name == 'Bash':
                    out['commands'] += 1
    out.update(read=sorted(read), edited=sorted(edited))
    return out


def _tokens(result):
    """agent.local.052: the tokens of a `result` message, summed over its models
    (`modelUsage`); its `usage` when it names no model."""
    models = [m for m in (result.get('modelUsage') or {}).values() if isinstance(m, dict)]
    if models:
        return {k: sum(int(m.get(names[1]) or 0) for m in models) for k, names in TOKENS.items()}
    usage = result.get('usage') if isinstance(result.get('usage'), dict) else {}
    return {k: int(usage.get(names[0]) or 0) for k, names in TOKENS.items()}


def summed(before, rep):
    """agent.local.052: the report of a session resumed, its cost and its tokens
    added to those of the sessions before it in the run. agent.local.053: its
    time and its turns too; the rest is its own."""
    if not before:
        return rep
    costs = [c for c in (before.get('cost_usd'), rep.get('cost_usd')) if c is not None]
    tokens = before.get('tokens') or {}
    return dict(rep, cost_usd=round(sum(costs), 6) if costs else None,
                tokens={k: int(tokens.get(k) or 0) + n for k, n in rep['tokens'].items()},
                seconds=int(before.get('seconds') or 0) + int(rep.get('seconds') or 0),
                turns=int(before.get('turns') or 0) + int(rep.get('turns') or 0))


def cost_fields(rep):
    """agent.local.054: the cost in USD and the tokens of a run, for the signed
    block of its comments: the total and its four parts; none of them when the
    assistant said nothing of them."""
    rep, out = rep or {}, {}
    tokens = rep.get('tokens') or {}
    if rep.get('cost_usd') is not None:
        out['cost_usd'] = rep['cost_usd']
    if any(tokens.get(k) for k in TOKENS):
        out['tokens'] = sum(int(tokens.get(k) or 0) for k in TOKENS)
        out.update({'tokens_' + k: int(tokens.get(k) or 0) for k in TOKENS})
    return out


def report_text(rep):
    """The report in one paragraph, for the ticket and the change request."""
    if not rep or not (rep.get('agent') or rep.get('turns')):
        return ''
    m, sec = divmod(int(rep.get('seconds') or 0), 60)
    tokens = rep.get('tokens') or {}
    bits = ['Built by %s%s' % (rep.get('agent') or 'the assistant',
                               ' (%s)' % rep['model'] if rep.get('model') else ''),
            'session %s' % rep['session'] if rep.get('session') else '',
            'in %d min %02d s' % (m, sec), '%d turns' % rep['turns'] if rep.get('turns') else '',
            'about %.2f USD of tokens' % rep['cost_usd'] if rep.get('cost_usd') is not None else '',
            '{:,} tokens ({:,} input, {:,} output, {:,} cache read, {:,} cache write)'.format(
                sum(tokens.get(k) or 0 for k in TOKENS), *(tokens.get(k) or 0 for k in TOKENS))
            if any(tokens.get(k) for k in TOKENS) else '',
            '%d files read, %d edited, %d commands run' % (len(rep.get('read') or []), len(rep.get('edited') or []),
                                                           rep.get('commands') or 0)]
    return ', '.join(b for b in bits if b) + '.'


def sign_commits(work, record):
    """agent.local.022: the commits of this run say they were made by the
    agent, with its model, its session and the ticket (trailers)."""
    rep = record.get('report') or {}
    trailers = ['Diloom-Agent: %s' % (rep.get('agent') or 'diloom agent'), 'Diloom-Ticket: %s' % record['ref']]
    if rep.get('model'):
        trailers.insert(1, 'Diloom-Model: %s' % rep['model'])
    if rep.get('session'):
        trailers.insert(-1, 'Diloom-Session: %s' % rep['session'])
    amend = 'git commit -q --amend --no-edit ' + ' '.join('--trailer %s' % shlex.quote(t) for t in trailers)
    specs = record.get('specs')
    for where, since in [(work, record.get('run_sha'))] + ([(specs['worktree'], specs.get('run_sha'))] if specs else []):
        if not _new(where, since):     # agent.local.038: the commits of the specs signed too
            continue
        res = subprocess.run(['git', '-C', where, 'rebase', '-q', '--autostash', '--exec', amend, since],
                             capture_output=True, text=True)
        if res.returncode:
            git(where, 'rebase', '--abort', check=False)
            record['reason'] = 'the commits could not be signed: %s' % (res.stderr or res.stdout).strip()[-200:]
            return
    _collect(record)


def _say_failed(t, record):
    """agent.local.013: the reason on the ticket; the run stays for the developer."""
    try:
        t.comment(record['ref'], cx.signed('failed', 'The diloom agent of %s could not build this ticket: %s. '
                                                     'Its work stays with them.' % (_who(record['worktree'])
                                                                                    if os.path.isdir(record['worktree'])
                                                                                    else 'the developer',
                                                                                    record['reason']),
                                           **cost_fields(record.get('report'))))     # agent.local.054
    except cx.ConnectorError as exc:
        record['reason'] += ' (not said on the ticket: %s)' % exc


def spec_errors(repo, spec_root, work, specs=None):
    """agent.local.030: the errors of `diloom check` on the specs of the run's
    worktree, in a process of its own (the checker configures a global project).
    agent.local.038: `specs`, the specs apart of the run, naming the code `work`."""
    rel = os.path.relpath(os.path.realpath(spec_root), os.path.realpath(_toplevel(repo)))
    specs = specs or os.path.join(work, rel)
    res = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'extract_specs.py'),
                          '--repo', work, '--spec-root', specs, 'check'], capture_output=True, text=True)
    errors = [line.strip()[len('ERROR '):] for line in res.stdout.splitlines() if line.strip().startswith('ERROR ')]
    if res.returncode and not errors:
        errors = ['the specs could not be checked: %s' % (res.stderr or res.stdout).strip()[-300:]]
    return errors


def base_errors(repo, spec_root, record):
    """agent.local.030: the errors of the specs of the base the run started
    from, checked in a worktree of their own, removed after. agent.local.046:
    the base merged into the run since (`base_in`), when it was."""
    if not record.get('base_sha'):
        return []
    work = tempfile.mkdtemp(prefix='diloom-base-')
    specs = record.get('specs')
    there = tempfile.mkdtemp(prefix='diloom-base-specs-') if specs else None
    try:
        git(repo, 'worktree', 'add', '-q', '--detach', work, record.get('base_in') or record['base_sha'])
        root = None
        if specs:       # agent.local.038: the specs apart at their own base, naming the code at its base
            git(specs['repo'], 'worktree', 'add', '-q', '--detach', there, specs.get('base_in') or specs['base_sha'])
            root = os.path.normpath(os.path.join(there, os.path.relpath(specs['root'], specs['worktree'])))
            _name_code(root, work)
        return spec_errors(repo, spec_root, work, root)
    finally:
        git(repo, 'worktree', 'remove', '--force', work, check=False)
        shutil.rmtree(work, ignore_errors=True)
        git(repo, 'worktree', 'prune', check=False)
        if specs:
            git(specs['repo'], 'worktree', 'remove', '--force', there, check=False)
            shutil.rmtree(there, ignore_errors=True)
            git(specs['repo'], 'worktree', 'prune', check=False)


def _refuse_errors(repo, spec_root, record, errors):
    """agent.local.030: not submitted; the run stays as it was, its reason and
    the ticket naming the errors, signed `not-submitted`, not failed (031)."""
    why = 'the specs of its branch have %d error(s) its base does not have: %s' % (len(errors), '; '.join(errors))
    record['reason'] = 'not submitted: ' + why
    try:
        cx.tracker(tools(repo, spec_root)).comment(record['ref'], cx.signed('not-submitted', (
            'The diloom agent of %s did not submit its work on this ticket: the specs of its branch have errors '
            'its base does not have. The run stays ready for the developer to fix them.\n\n%s') % (
            _who(record['worktree']), '\n'.join('- ' + e for e in errors)), **cost_fields(record.get('report'))))
    except cx.ConnectorError as exc:
        record['reason'] += ' (not said on the ticket: %s)' % exc
    save(spec_root, record)
    raise AgentError(why)


GRAPH, PLAYED = 'openspec/graph.json', 'openspec/journeys/_played.json'     # agent.local.046: what diloom generates
NARRATIVE = 'openspec/narrative.json'     # agent.local.047: the plain texts the views are rendered with
VIEWS = re.compile(r'(^|/)docs/(overview\.md$|overview/|guide/|product/|summary/)')     # agent.local.047: what render writes


def _base_ref(work, base):
    """agent.local.046: the base as it is now, fetched again: origin/<base>, else
    the local branch; '' when neither is there."""
    git(work, 'fetch', '-q', 'origin', base, check=False)
    for ref in ('refs/remotes/origin/' + base, 'refs/heads/' + base):
        if git(work, 'rev-parse', '--verify', '--quiet', ref, check=False):
            return ref
    return ''


def _played_of_both(work, path):
    """agent.local.046: the journeys played on either side of a merge, the latest
    run of each journey kept (the runner writes one entry per journey)."""
    both = {}
    for stage in (':2:', ':3:'):
        try:
            side = json.loads(git(work, 'show', stage + path, check=False) or '{}')
        except ValueError:
            continue
        for key, played in (side if isinstance(side, dict) else {}).items():
            if key not in both or str((played or {}).get('date', '')) > str((both[key] or {}).get('date', '')):
                both[key] = played
    with open(os.path.join(work, path), 'w', encoding='utf-8') as fh:
        fh.write(json.dumps(both, ensure_ascii=False, indent=1) + '\n')


def _narrative_of_both(work, path):
    """agent.local.047: the plain texts written on either side of a merge, each
    keyed by a hash of what it was written from: both kept, render drops the
    ones no page uses."""
    both = {}
    for stage in (':3:', ':2:'):
        try:
            side = json.loads(git(work, 'show', stage + path, check=False) or '{}')
        except ValueError:
            continue
        both.update(side if isinstance(side, dict) else {})
    with open(os.path.join(work, path), 'w', encoding='utf-8') as fh:
        fh.write(json.dumps(dict(sorted(both.items())), ensure_ascii=False, indent=1) + '\n')


def _render_views(work, root):
    """agent.local.047: the views of docs/ rendered again from the graph just
    rebuilt, when the project commits them; no model asked, the texts both
    sides wrote reused. Staged, pages gone included. agent.local.048: a project
    without capabilities rendered too, no page under docs/product/.
    agent.local.050: the error of a render that failed, nothing staged; '' when
    rendered."""
    if not os.path.exists(os.path.join(root, 'docs', 'overview.md')):
        return ''
    res = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'render_views.py'),
                          '--repo', work, '--spec-root', root, '--no-llm'], capture_output=True, text=True)
    if res.returncode:
        said = [line.strip() for line in (res.stderr or res.stdout).splitlines() if line.strip()]
        return (said[-1] if said else 'render stopped with code %d' % res.returncode)[-300:]
    for path in ('docs/overview.md', 'docs/overview', 'docs/guide', 'docs/product', 'docs/summary', NARRATIVE):
        git(_toplevel(root), 'add', '-A', '--', os.path.join(root, path), check=False)
    return ''


def _merge_base(work, base):
    """agent.local.046: the base merged into the branch checked out in `work`,
    not committed yet; the files diloom generates taken from either side, to be
    rebuilt. Returns (the commit of the base merged, the other files in
    conflict); nothing to take in: ('', [])."""
    ref = _base_ref(work, base)
    if not ref or not subprocess.run(['git', '-C', work, 'merge-base', '--is-ancestor', ref, 'HEAD'],
                                     capture_output=True).returncode:
        return '', []
    if not _merging(work):      # vscode.builds.014: a merge the developer began from its line goes on
        git(work, 'merge', '-q', '--no-ff', '--no-commit', ref, check=False)
    conflicts = []
    for path in git(work, 'diff', '--name-only', '--diff-filter=U').splitlines():
        if path.endswith(PLAYED):
            _played_of_both(work, path)
        elif path.endswith(GRAPH):
            git(work, 'checkout', '--ours', '--', path)     # rebuilt from the sources once all is merged
        elif path.endswith(NARRATIVE):
            _narrative_of_both(work, path)
        elif VIEWS.search(path):
            # agent.local.047: rendered again once the graph is; a page gone on our side stays gone until then
            git(work, 'checkout', '--ours', '--', path, check=False)
            if not os.path.exists(os.path.join(work, path)):
                git(work, 'rm', '-q', '--cached', '--ignore-unmatch', '--', path, check=False)
                continue
        else:
            conflicts.append(path)
            continue
        git(work, 'add', '--', path)
    return git(work, 'rev-parse', ref), conflicts


def _taken_by_hand(work, base, of):
    """agent.local.049: the base the developer merged and committed in `work`
    themselves since the run started or last took it in (`base_in`), the
    generated files left as they resolved them; '' when none."""
    ref = _base_ref(work, base)
    if not ref or _merging(work) or subprocess.run(['git', '-C', work, 'merge-base', '--is-ancestor', ref, 'HEAD'],
                                                   capture_output=True).returncode:
        return ''
    held = git(work, 'rev-parse', ref)
    if held in (git(work, 'rev-parse', of.get('base_in') or of['base_sha'], check=False), ''):
        return ''
    return held


def _undo_rebuild(tree, root):
    """agent.local.050: the generated files staged for a commit not made put
    back as the branch holds them (a merge by hand has no merge to abort)."""
    for path in _generated(tree, root):
        git(tree, 'reset', '-q', '--', path, check=False)
        git(tree, 'checkout', '--', path, check=False)


def _generated(tree, root):
    """agent.local.049: the files diloom generates staged in `tree`, relative
    to its toplevel; what the developer staged besides is left out."""
    paths = [os.path.join(root, p) for p in (GRAPH, NARRATIVE, 'docs/overview.md', 'docs/overview', 'docs/guide',
                                             'docs/product', 'docs/summary')]
    return git(tree, 'diff', '--cached', '--name-only', '--', *paths, check=False).splitlines()


def _refuse_render(repo, spec_root, record, error):
    """agent.local.050: not submitted, the run left ready, its reason naming
    the error of the render. agent.local.051: the ticket told, naming it, as
    for a conflict (046) or the errors of the specs (030)."""
    why = 'the views could not be rendered again after taking in its base %s: %s' % (record['base'], error)
    record['reason'] = 'not submitted: ' + why
    try:
        cx.tracker(tools(repo, spec_root)).comment(record['ref'], cx.signed('not-submitted', (
            'The diloom agent of %s did not submit its work on this ticket: the views could not be rendered again '
            'after taking in its base %s. The run stays ready for the developer to fix them.\n\n- %s') % (
            _who(record['worktree']), record['base'], error), **cost_fields(record.get('report'))))
    except cx.ConnectorError as exc:
        record['reason'] += ' (not said on the ticket: %s)' % exc
    save(spec_root, record)
    raise AgentError(why)


def take_in_base(repo, spec_root, record):
    """agent.local.046: when its base moved since the run started, the base
    merged into the branch of the run (and into the one of its specs apart,
    when they changed), the graph rebuilt from both; a conflict on any other
    file aborts it all, the run left ready naming the files."""
    work, specs = record['worktree'], record.get('specs')
    trees = [(work, record['base'], 'the code', record)]
    if specs and os.path.isdir(specs['worktree']) and _new(specs['worktree'], specs['base_sha']):
        trees.append((specs['worktree'], specs['base'], 'the specs', specs))
    merged, conflicts, begun, by_hand = [], [], set(), set()
    for tree, base, what, of in trees:
        if _merging(tree):
            begun.add(tree)
        took, found = _merge_base(tree, base)
        if not took:    # agent.local.049: merged and committed by the developer, rebuilt all the same
            took = _taken_by_hand(tree, base, of)
            if took:
                by_hand.add(tree)
        if took:
            merged.append((tree, base, of, took))
        conflicts += ['%s%s' % (f, ' (%s)' % what if specs else '') for f in found]
    if conflicts:
        for tree, *_rest in merged:
            if tree not in begun and tree not in by_hand:   # vscode.builds.014: what was resolved so far is kept
                git(tree, 'merge', '--abort', check=False)
        _refuse_conflicts(repo, spec_root, record, conflicts)
    if not merged:
        return False
    rel = os.path.relpath(os.path.realpath(spec_root), os.path.realpath(_toplevel(repo)))
    root = specs['root'] if specs else os.path.normpath(os.path.join(work, rel))
    graph = os.path.join(root, 'openspec', 'graph.json')
    holder = os.path.realpath(_toplevel(root))
    tracked = _tracked(holder, graph)
    if (tracked or os.path.exists(graph) or _ignored(holder, graph)) \
            and any(os.path.realpath(m[0]) == holder for m in merged):
        # derived from the sources of both sides, never merged line by line
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'build_graph.py'),
                        '--repo', work, '--spec-root', root, '--quiet'], capture_output=True, text=True)
        if tracked:     # agent.local.055: a graph git ignores is rebuilt for the views, never staged
            git(holder, 'add', '--', graph)
        error = _render_views(work, root)
        if error:       # agent.local.050: never views left as one side wrote them
            for tree, *_rest in merged:
                if tree in by_hand:
                    _undo_rebuild(tree, root)
                elif tree not in begun:
                    git(tree, 'merge', '--abort', check=False)
            _refuse_render(repo, spec_root, record, error)
    for tree, base, of, took in merged:
        branch = git(tree, 'rev-parse', '--abbrev-ref', 'HEAD')
        if tree not in by_hand:
            git(tree, 'commit', '-q', '--no-edit', '-m', 'Merge %s into %s: generated files rebuilt' % (base, branch))
        elif _generated(tree, root):
            # agent.local.049: the merge was the developer's; the rebuild is a commit of its own
            git(tree, 'commit', '-q', '-m', 'Base %s merged into %s by hand: generated files rebuilt' % (base, branch),
                '--only', '--', *_generated(tree, root))
        of['base_in'] = took    # the base the branch holds now: its errors and its versions compare with it
    return True


def _tracked(tree, path):
    """agent.local.055: `path` tracked by git in `tree` (in its index)."""
    return not subprocess.run(['git', '-C', tree, 'ls-files', '--error-unmatch', '--', path],
                              capture_output=True).returncode


def _ignored(tree, path):
    """agent.local.055: `path` ignored by git in `tree` (.gitignore, info/exclude)."""
    return not subprocess.run(['git', '-C', tree, 'check-ignore', '-q', '--', path], capture_output=True).returncode


def _merging(work):
    """A merge in progress in `work`, not committed yet."""
    return bool(git(work, 'rev-parse', '-q', '--verify', 'MERGE_HEAD', check=False))


def merge_base(repo, spec_root, ref):
    """vscode.builds.014: the base merged in the worktree of a run held by it
    (and in the one of its specs apart), left uncommitted for the developer to
    resolve: the files diloom generates taken as for a submission, the others
    left in conflict and returned with their path on disk. The next submission
    concludes the merge, the generated files rebuilt (agent.local.046)."""
    ref = str(ref).lstrip('#')
    record = load(spec_root, ref)
    if not record or record['state'] != 'ready' or not os.path.isdir(record['worktree']):
        raise AgentError('%s has no ready run to merge its base into' % ref)
    specs = record.get('specs')
    trees = [(record['worktree'], record['base'], 'code')]
    if specs and os.path.isdir(specs['worktree']) and _new(specs['worktree'], specs['base_sha']):
        trees.append((specs['worktree'], specs['base'], 'specs'))
    conflicts = []
    for tree, base, of in trees:
        _took, found = _merge_base(tree, base)
        conflicts += [{'path': f, 'file': os.path.join(tree, f), 'of': of} for f in found]
    return {'ref': ref, 'state': record['state'], 'worktree': record['worktree'], 'conflicts': conflicts,
            'message': ('%d file(s) in conflict: resolve them, then submit the run again' % len(conflicts))
            if conflicts else 'the base merged without conflict: submit the run again'}


def _refuse_conflicts(repo, spec_root, record, files):
    """agent.local.046: not submitted, as for the errors of its specs (030, 031):
    the run stays ready, its reason and the ticket naming the files in conflict."""
    why = 'its base %s conflicts with it on %d file(s): %s' % (record['base'], len(files), ', '.join(files))
    record['reason'] = 'not submitted: ' + why
    record['held_by_base'] = files      # vscode.builds.013: its line says it waits for a merge of its base
    try:
        cx.tracker(tools(repo, spec_root)).comment(record['ref'], cx.signed('not-submitted', (
            'The diloom agent of %s did not submit its work on this ticket: its base %s changed the same lines. '
            'The run stays ready for the developer to merge it.\n\n%s') % (
            _who(record['worktree']), record['base'], '\n'.join('- ' + f for f in files)),
            **cost_fields(record.get('report'))))
    except cx.ConnectorError as exc:
        record['reason'] += ' (not said on the ticket: %s)' % exc
    save(spec_root, record)
    raise AgentError(why)


WRITTEN = ('<!-- written by diloom: replaced on each push, write your notes outside -->',
           '<!-- end of what diloom wrote -->')     # agent.local.033
WHERE_NOTES = ('> **Written by diloom:** this part is replaced on each push. '
               'Write your notes above or below it.')     # agent.local.034: visible, unlike the marks


def merge_description(current, body):
    """agent.local.033: the description of a change request, the part diloom
    wrote replaced by `body`, what a developer wrote around it kept. Without
    the marks (removed by hand, or opened before them), the whole description
    is kept, below the new part. agent.local.034: the part opens on a visible
    line that says where notes go."""
    new = '%s\n%s\n\n%s\n%s' % (WRITTEN[0], WHERE_NOTES, body, WRITTEN[1])
    current = current or ''
    start = current.find(WRITTEN[0])
    end = current.find(WRITTEN[1], start + 1) if start >= 0 else -1
    if end >= 0:
        return current[:start] + new + current[end + len(WRITTEN[1]):]
    return new + ('\n\n' + current.strip() if current.strip() else '')


def _manifest(text):
    try:
        found = ast.literal_eval(text) if text else {}
    except (SyntaxError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _version_key(version):
    return tuple(int(n) if n.isdigit() else 0 for n in str(version or '').split('.'))


def upgrades(work, since, base_in=None):
    """agent.local.035: the Odoo modules whose database the commits since `since`
    change (a field added or removed in their Python, a file of their `data`, an
    access rule), with their version before and now: [(module, before, now)].
    agent.local.046: the base merged into the run since (`base_in`), the changes
    counted from it, so that those of the base are not the run's; the version
    before stays the one at `since`."""
    changed = {}
    counted = base_in or since
    for path in git(work, 'diff', '--name-only', counted + '..HEAD').splitlines():
        folder = os.path.dirname(path)
        while folder and not os.path.exists(os.path.join(work, folder, '__manifest__.py')):
            folder = os.path.dirname(folder)
        if folder:
            changed.setdefault(folder, []).append(path)
    found = []
    for module, paths in sorted(changed.items()):
        manifest = module + '/__manifest__.py'
        now = _manifest(_read(os.path.join(work, manifest)))
        before = _manifest(git(work, 'show', '%s:%s' % (since, manifest), check=False))
        data = {module + '/' + f for f in (now.get('data') or []) + (before.get('data') or [])}
        for path in paths:
            if path in data or path.startswith(module + '/security/'):
                break
            if path.endswith('.py') and path != manifest and any(
                    re.search(r'\bfields\.\w+\(', line) and not ('compute=' in line and 'store=True' not in line)
                    for line in git(work, 'diff', '-U0', counted + '..HEAD', '--', path).splitlines()
                    if line[:1] in ('+', '-') and line[:3] not in ('+++', '---')):
                break
        else:
            continue
        found.append((os.path.basename(module), before.get('version', ''), now.get('version', '')))
    return found


def versions_on_base(work, base):
    """agent.local.037: the versions of the Odoo modules on the base branch at the
    time of submission, fetched again: {module: version}; {} when not reachable."""
    git(work, 'fetch', '-q', 'origin', base, check=False)
    ref = 'refs/remotes/origin/' + base
    if not git(work, 'rev-parse', '--verify', '--quiet', ref, check=False):
        return {}
    return {os.path.basename(os.path.dirname(path)): _manifest(git(work, 'show', '%s:%s' % (ref, path),
                                                                   check=False)).get('version', '')
            for path in git(work, 'ls-tree', '-r', '--name-only', ref).splitlines()
            if os.path.basename(path) == '__manifest__.py' and os.path.dirname(path)}


def upgrades_text(found, on_base=None):
    """agent.local.035: the lines naming the modules to upgrade, for the technical review.
    agent.local.036: each with its version before and after, flagged when not higher than on the base.
    agent.local.037: when the base raised it since the run started, compared with its version there too, named."""
    lines = []
    for m, b, n in found:
        moved = (on_base or {}).get(m) or ''
        moved = moved if moved != b else ''
        raised = _version_key(n) > _version_key(b) and (not moved or _version_key(n) > _version_key(moved))
        lines.append('- `%s`: %s → %s%s' % (m, b or '?', n or '?', '' if raised else ', **version not raised**%s' % (
            ': %s on the base' % moved if moved else '')))
    return lines


RELEASE_NOTES = 'CHANGELOG.md'      # agent.local.056: the release notes of the product, `agent.release_notes` else
UNRELEASED = re.compile(r'^##\s+\[?unreleased\]?\s*$', re.I)


def requirements_of_run(record):
    """agent.local.056: the requirements the run adds or changes, as the trailers
    of its commits name them (those of its specs apart too), the first named first;
    never those of the base merged in at its submission (046), on the second
    parent of the merge: a requirement validated meanwhile is not of the run."""
    keys, specs = [], record.get('specs')
    for where, since in [(record['worktree'], record['base_sha'])] + (
            [(specs['worktree'], specs['base_sha'])] if specs and os.path.isdir(specs['worktree']) else []):
        said = git(where, 'log', '--reverse', '--first-parent',
                   '--format=%(trailers:key=Diloom-Requirement,valueonly)', since + '..HEAD', check=False)
        for k in said.split():
            if k not in keys:
                keys.append(k)
    return keys


def requirement_titles(root, keys):
    """agent.local.056: the titles of `keys` in the specs under `root`, the words
    the product owner validated; a key the specs do not hold left out."""
    found = {}
    for path in sl.find_specs(root, os.path.join('openspec', 'specs')):
        title = None
        for line in sl.spec_text(path).split('\n'):
            head, key = sl.REQ_RE.match(line), sl.ID_RE.search(line)
            if head:
                title = head.group(1)
            elif key and title:
                found.setdefault(key.group(1), title)
                title = None
    return [found[k] for k in keys if k in found]


def release_entry(record, titles):
    """agent.local.056: one entry, in plain words: the titles of the requirements
    of the run, else the title of its ticket; its ticket after it, to find it again."""
    words = '. '.join(t.rstrip('.') for t in titles) or re.sub(r'^\[[^\]]*\]\s*', '', record['title'])
    return '- %s (%s)' % (words, _ticket_tag(record))


def _ticket_tag(record):
    return record['ref'] if record['tracker'] == 'jira' else '#' + record['ref']


def with_entry(text, entry, tag):
    """agent.local.056: the release notes `text` with `entry` under Unreleased,
    that section made when missing; the entry of the same ticket kept as it is
    written (reworded on review, a run submitted again never writes it back over),
    never a second one."""
    lines = text.rstrip('\n').split('\n') if text.strip() else ['# Release notes']
    at = next((i for i, line in enumerate(lines) if UNRELEASED.match(line)), None)
    if at is None:
        at = next((i for i, line in enumerate(lines) if line.startswith('## ')), len(lines))
        lines[at:at] = ['## Unreleased'] + ([''] if at < len(lines) else [])
        if at and lines[at - 1].strip():
            lines.insert(at, '')
            at += 1
    end = next((i for i in range(at + 1, len(lines)) if lines[i].startswith(('# ', '## '))), len(lines))
    entries = [i for i in range(at + 1, end) if lines[i].startswith('- ')]
    mine = [i for i in entries if lines[i].endswith(' (%s)' % tag)]
    if mine:
        for i in reversed(mine[1:]):     # never two of the same ticket; the first, maybe reworded, kept
            del lines[i]
    elif entries:
        lines.insert(entries[-1] + 1, entry)
    else:
        lines[at + 1:at + 1] = ['', entry] + ([''] if at + 1 < len(lines) and lines[at + 1].strip() else [])
    return '\n'.join(lines) + '\n'


def released(text, version, date):
    """agent.local.057: the release notes `text` with the entries of Unreleased
    moved under `## <version> - <date>`, right after it, and Unreleased left
    empty; a version the notes hold already refused."""
    lines = text.rstrip('\n').split('\n') if text.strip() else ['# Release notes']
    if any(re.match(r'^##\s+\[?%s\]?(\s|$)' % re.escape(version), line) for line in lines):
        raise AgentError('version %s is already in the release notes' % version)
    at = next((i for i, line in enumerate(lines) if UNRELEASED.match(line)), None)
    if at is None:      # no Unreleased: made before the first version, as 056 does, nothing to move
        at = next((i for i, line in enumerate(lines) if line.startswith('## ')), len(lines))
        lines[at:at] = (['', '## Unreleased'] if at and lines[at - 1].strip() else ['## Unreleased']) + (
            [''] if at < len(lines) else [])
        at = next(i for i, line in enumerate(lines) if UNRELEASED.match(line))
    end = next((i for i in range(at + 1, len(lines)) if lines[i].startswith(('# ', '## '))), len(lines))
    body = '\n'.join(lines[at + 1:end]).strip('\n').split('\n')
    section = ['', '## %s - %s' % (version, date)] + ([''] + body if body != [''] else [])
    lines[at + 1:end] = section + ([''] if end < len(lines) else [])
    return '\n'.join(lines) + '\n'


def release(repo, spec_root, version, date=None):
    """agent.local.057: the release notes of the product, in the checkout of
    `repo`, with the entries of Unreleased under `version` and its date (today
    by default); written, left to the developer to commit with the release."""
    date = date or datetime.date.today().isoformat()
    path = os.path.join(_toplevel(repo), agent_config(spec_root).get('release_notes') or RELEASE_NOTES)
    before = _read(path, strip=False)
    after = released(before, version, date)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(after)
    return {'version': version, 'date': date, 'path': path, 'state': 'released',
            'message': 'release notes of %s written in %s' % (version, path)}


def write_release_notes(repo, spec_root, record):
    """agent.local.056: the entry of the run written under Unreleased in the
    release notes of the product and committed on its branch, after its base was
    merged in (the entries of other runs merged since already there); no commit
    when the notes hold it already. The entry, for the change request."""
    work, specs = record['worktree'], record.get('specs')
    rel = os.path.relpath(os.path.realpath(spec_root), os.path.realpath(_toplevel(repo)))
    root = specs['root'] if specs else os.path.normpath(os.path.join(work, rel))
    keys = requirements_of_run(record)
    entry = release_entry(record, requirement_titles(root, keys))
    path = agent_config(spec_root).get('release_notes') or RELEASE_NOTES
    before = _read(os.path.join(work, path), strip=False)
    after = with_entry(before, entry, _ticket_tag(record))
    if after == before:
        return entry
    os.makedirs(os.path.dirname(os.path.join(work, path)), exist_ok=True)
    with open(os.path.join(work, path), 'w', encoding='utf-8') as fh:
        fh.write(after)
    git(work, 'add', '--', path)
    git(work, 'commit', '-q', '-m', 'Release notes: the entry of %s' % _ticket_tag(record),
        *[a for k in keys for a in ('--trailer', 'Diloom-Requirement: ' + k)],
        '--trailer', 'Diloom-Ticket: %s' % record['ref'], '--only', '--', path)
    _collect(record)
    return entry


DOCS = re.compile(r'(^|/)docs/.+\.md$')      # agent.local.058: the guides, those render writes (VIEWS) apart


def written_guides(work):
    """agent.local.058: the guides written by hand: the Markdown files git tracks
    under a docs/ folder that render does not write."""
    return [p for p in git(work, 'ls-files', check=False).splitlines() if DOCS.search(p) and not VIEWS.search(p)]


def describes(text, files, keys):
    """agent.local.058: a guide describes what a run changes when it names one of
    its files (its path or its name), one of its requirements or their capability."""
    words = set(files) | {os.path.basename(f) for f in files} | set(keys)
    words |= {c for k in keys for c in (k.rsplit('.', 1)[0], 'cap.' + k.rsplit('.', 1)[0]) if '.' in k}
    return any(re.search(r'(?<![\w./-])%s(?![\w/-]|\.\w)' % re.escape(w), text) for w in words if w)


def guides_of_run(record):
    """agent.local.058: the guides written by hand that describe what the run
    changes, each with whether the run updates it: [(path, updated)]. The changes
    counted from the base merged in (046), so that those of the base are not the run's."""
    work = record['worktree']
    changed = [f for f in git(work, 'diff', '--name-only', (record.get('base_in') or record['base_sha']) + '..HEAD',
                              check=False).splitlines() if f]
    files = [f for f in changed if not DOCS.search(f) and not f.startswith('openspec/') and not VIEWS.search(f)]
    keys = requirements_of_run(record)
    return [(g, g in changed) for g in written_guides(work)
            if g in changed or describes(_read(os.path.join(work, g), strip=False), files, keys)]


def guides_text(found):
    """agent.local.058: the guides of the run, for the change request."""
    return ['This change touches what these guides, written by hand, describe:', ''] + [
        '- `%s`: %s' % (g, 'updated by this change' if updated else '**not updated**: to update with this change')
        for g, updated in found]


def submit(repo, spec_root, ref):
    """agent.local.009: the branch pushed, the change request opened; never
    while the specs of the branch have errors its base does not have (030)."""
    ref = str(ref).lstrip('#')
    record = load(spec_root, ref)
    if not record or record['state'] not in ('ready', 'question', 'failed') or not record['commits']:
        raise AgentError('%s has no run with commits to submit' % ref)
    work, specs = record['worktree'], record.get('specs')
    record.pop('held_by_base', None)            # vscode.builds.013: held again only if it still conflicts
    take_in_base(repo, spec_root, record)       # agent.local.046: the base moved, merged first
    entry = write_release_notes(repo, spec_root, record)     # agent.local.056: on the base merged, never in conflict
    errors =spec_errors(repo, spec_root, work, specs and specs['root'])
    known = base_errors(repo, spec_root, record) if errors else []
    if [e for e in errors if e not in known]:
        _refuse_errors(repo, spec_root, record, [e for e in errors if e not in known])
    s = tools(repo, spec_root)
    git(work, 'push', '-q', '-u', 'origin', record['branch'])
    message = ''
    specs_changed = bool(specs) and os.path.isdir(specs['worktree']) and _new(specs['worktree'], specs['base_sha'])
    if specs_changed:   # agent.local.039: the specs pushed, their change request opened first
        git(specs['worktree'], 'push', '-q', '-u', 'origin', specs['branch'])
        message = '' if specs.get('change_url') else _open_specs_change(spec_root, record, '')
    jira = record['tracker'] == 'jira'
    title = ('%s: %s' % (ref, record['title'])) if jira else record['title']
    product = record.get('product') or record['summary'] or 'Built by the diloom agent.'
    how = report_text(record.get('report'))
    lines = ['## For the product owner', '', product, '',
             '## Release notes', '', 'The entry this change adds under Unreleased:', '', entry, '',     # agent.local.056
             '## For the technical review', '', record['summary'] or 'No technical summary was written.', '']
    found = upgrades(work, record['base_sha'], record.get('base_in')) if profile_of(spec_root) == 'odoo' else []
    if found:       # agent.local.035: the modules whose database changed, to upgrade where it is deployed
        lines += ['## Modules to upgrade', ''] + upgrades_text(found, versions_on_base(work, record['base'])) + ['']
    guides = guides_of_run(record)
    if guides:      # agent.local.058: the guides written by hand the change touches, named for both reviews
        lines += ['## Guides written by hand', ''] + guides_text(guides) + ['']
    if how:
        lines += ['## How it was built', '', how, '']
    if errors:      # agent.local.030: all on the base already, named for the review
        lines += ['## Errors of the specs already on the base', ''] + ['- ' + e for e in errors] + ['']
    specs_url = (specs or {}).get('change_url') or ''
    if specs_changed:   # agent.local.039: the change request of the code names the one of the specs
        lines += ['## The specs', '', 'Change request of the specs: %s' % (
            specs_url or 'branch %s of the specs repository, to open by hand' % specs['branch']), '']
    if record['tracker'] in ('github', 'gitlab', 'gitea') and record['tracker'] == s['code_host']['tool']:
        lines.append('Closes #%s' % ref)
    else:
        lines.append('Ticket: %s' % (record['url'] or ref))
    body = '\n'.join(lines)
    said = ['%s describes what this run changes and is not updated.' % g for g, updated in guides if not updated]
    if record.get('change_url'):     # agent.local.024: its change request is open already, the push updates it
        said.append('pushed on %s: its change request is updated' % record['change_url'])
        try:        # agent.local.032: its description written again, the errors of the base named as when opened
            host = cx.code_host(s)      # agent.local.033: only the part diloom wrote, the notes by hand kept
            host.update_change(record['change_url'], title,
                               merge_description(host.description(record['change_url']), body))
        except cx.ConnectorError as exc:
            said[-1] += ', but not its description: %s' % exc
    else:
        try:
            record['change_url'] = cx.code_host(s).open_change(record['branch'], record['base'], title,
                                                               merge_description('', body))['url']
        except cx.ConnectorError as exc:
            if exc.tool != 'none':
                raise
            said.append(str(exc))
    if specs_url:       # agent.local.039: the change request of the specs names the one of the code back
        said.append(_open_specs_change(spec_root, record, record['change_url']))
    try:
        t = cx.tracker(s)
        t.comment(ref, cx.signed('built', '%s\n\n%sChange request (technical review): %s%s' % (
            product, how + '\n\n' if how else '', record['change_url'] or 'branch %s, to open by hand'
            % record['branch'], '\nChange request of the specs: %s' % specs_url if specs_url else ''),
            **dict({'change': record['change_url']} if record.get('change_url') else {},
                   **({'specs_change': specs_url} if specs_url else {}),
                   **cost_fields(record.get('report')))))     # agent.local.054
    except cx.ConnectorError as exc:
        said.append('The summary could not be posted on the ticket: %s' % exc)
    git(repo, 'worktree', 'remove', '--force', work, check=False)
    _drop_specs(record, branch_too=False)
    record.update(state='submitted', ended=_now(), reason='')     # agent.local.042: no longer held
    save(spec_root, record)
    return dict(record, message=' '.join(m for m in [message] + said if m))


def specs_host(specs_repo, spec_root):
    """agent.local.039: the code host of the repository of the specs: the tool
    and server of the code's, the project its origin names; none without one."""
    s = tools(specs_repo, spec_root)
    host, path = cx.forge.remote(specs_repo)
    code = dict(s['code_host'], project=path, host=host or s['code_host'].get('host'))
    return cx.CODE_HOST_ADAPTERS[code['tool'] if path else 'none'](code)


def _open_specs_change(spec_root, record, code_url):
    """agent.local.039: the change request of the specs opened (`code_url` empty:
    the code's not opened yet), or its description written again naming the
    code's; what went wrong, said, '' otherwise. It never closes the ticket: a
    forge would close the issue of the same number in the specs repository."""
    specs = record['specs']
    title = ('%s: %s' % (record['ref'], record['title']) if record['tracker'] == 'jira' else record['title']) \
        + ' (specs)'
    body = '\n'.join([
        '## For the product owner', '', record.get('product') or record['summary'] or 'Built by the diloom agent.', '',
        '## The code', '', 'The specs of a change of the code, reviewed and merged with it. Change request of the '
        'code, which closes the ticket: %s' % (code_url or 'opened next'), '',
        'Ticket: %s' % (record['url'] or record['ref'])])
    try:
        host = specs_host(specs['repo'], spec_root)
        if specs.get('change_url'):
            host.update_change(specs['change_url'], title, merge_description(host.description(specs['change_url']),
                                                                             body))
        else:
            specs['change_url'] = host.open_change(specs['branch'], specs['base'], title, merge_description('', body))['url']
    except cx.ConnectorError as exc:
        if exc.tool != 'none' and not specs.get('change_url'):
            raise
        return 'the specs: %s' % exc
    return ''


def discard(repo, spec_root, ref):
    """agent.local.010: worktree and branch removed, the ticket given back.
    agent.local.040: those of the specs apart too."""
    ref = str(ref).lstrip('#')
    record = load(spec_root, ref)
    if not record:
        raise AgentError('%s has no run' % ref)
    if record['state'] == 'running':
        raise AgentError('the run of %s is in progress' % ref)
    if os.path.exists(record['worktree']):
        git(repo, 'worktree', 'remove', '--force', record['worktree'], check=False)
    git(repo, 'worktree', 'prune', check=False)
    _drop_specs(record, branch_too=record['state'] != 'submitted')
    if record['state'] != 'submitted':
        git(repo, 'branch', '-D', record['branch'], check=False)
        t = cx.tracker(tools(repo, spec_root))
        t.give_back(ref)
        t.comment(ref, cx.signed('given-back', 'The work of the diloom agent of %s on this ticket was discarded: '
                                               'the ticket is free again.' % _who(repo)))
    archive = archive_run(spec_root, ref)
    return {'ref': ref, 'state': 'discarded', 'archive': archive}


def archive_run(spec_root, ref):
    """agent.local.023: the record and the log of a run kept, out of the runs."""
    src = _path(spec_root, ref)
    if not os.path.isdir(src):
        return ''
    dest = os.path.join(runs_dir(spec_root) + '-archive', '%s-%s' % (slug(ref, 30), _now().replace(':', '')))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.move(src, dest)
    return dest


# ---------------------------------------------------------------------------
# the draft a ticket asks (agent.local.068)
# ---------------------------------------------------------------------------

def draft_prompt(ticket, tracker, base, spec_root, specs=None):
    """agent.local.068: what the assistant drafting a ticket is told: read the
    specs, write the draft in the form of the ticket, change nothing."""
    return '\n'.join([
        'You are drafting ticket %s of %s on the developer\'s machine, in a worktree of your own (the current '
        'directory) at the base branch %s, on no branch; the specs of the product are in %s.'
        % (ticket['ref'], cx.LABELS[tracker], base, spec_root),
        '',
        'Rules of this draft:',
        '- Read the specs, and the code where they need it. Change no code and no specs, commit nothing, push '
        'nothing, open nothing, do not comment on the ticket: diloom posts your draft on it, signed.',
        '- Write the draft, and only it, in %s/draft.md: it is posted as you write it, for the product owner, who '
        'does not read code (no file, class, function or command names).' % OUT,
        '- If something of the ticket is unclear, say it at the end of the draft: what is unclear and the options '
        'you see.',
        '- Write %s/summary.md for the developer: the specs you read and what you decided.' % OUT,
        '- Apart from what the ticket asks, you may propose at most %d improvements to the product owner, in '
        '%s/proposals.md, each one:' % (PROPOSALS, OUT),
        '  `## <rule|wording|contradiction|idea>: <title>`, then the lines `- About: <capability or requirement '
        'key>`, `- Statement: <the rule or wording you propose>`, `- Why: <why it matters>`, `- Evidence: <what '
        'you found: the spec, the code, the case left open>`.',
    ] + (['- The specs are in a repository of their own, in a second worktree: %s.' % specs] if specs else []) + [
        '',
        '## The kind of work: draft',
        '',
        'This ticket asks %s. %s' % WORK['draft'],
        '',
        '## The ticket: %s' % ticket['title'],
        '',
        ticket['body'],
    ])


def draft(repo, spec_root, ticket, t, s, command=None, minutes=None, log=None):
    """agent.local.068: the assistant drafts what the ticket asks from the specs,
    in worktrees detached at the base branch and removed after: no branch, no
    commit, no change request. The draft is posted on the ticket, signed with
    the cost of the run; the run stays `drafted`."""
    ref = ticket['ref']
    trees, root, base = _review_trees(repo, spec_root, ref)
    work = trees[0][1]
    record = {'ref': ref, 'title': ticket['title'], 'url': ticket['url'], 'tracker': s['tracker']['tool'],
              'kind': 'draft', 'state': 'running', 'branch': '', 'base': base, 'worktree': work, 'taker': '',
              'started': _now(), 'ended': '', 'pid': os.getpid(), 'reason': '', 'commits': [], 'files': [],
              'summary': '', 'product': '', 'question': '', 'change_url': '', 'draft': ''}
    taken = False
    try:
        record['taker'] = t.take(ref)
        t.comment(ref, cx.signed('taken', 'Taken by the diloom agent of %s: it drafts what this ticket asks on their '
                                          'machine, changing no code and no specs.' % _who(repo)))
        taken = True
        save(spec_root, record)
        specs = trees[1][1] if len(trees) > 1 else None
        cmd = command_of(spec_root, command, specs, review=True)
        limit = float(minutes or agent_config(spec_root).get('minutes') or MINUTES) * 60
        log_path = log or os.path.join(_path(spec_root, ref), 'agent.log')
        env = dict(os.environ, DILOOM_AGENT_REF=ref, PATH=_search_path(), DILOOM_SPEC_ROOT=root)
        code, timed_out = None, False
        with open(log_path, 'w', encoding='utf-8') as out:
            try:
                proc = subprocess.Popen(cmd, cwd=work, env=env, stdin=subprocess.PIPE, stdout=out,
                                        stderr=subprocess.STDOUT, text=True, start_new_session=True)
            except FileNotFoundError:
                record.update(state='failed', ended=_now(), reason='%s: command not found' % cmd[0], pid=None)
                _say_failed(t, record)
                return record
            try:
                proc.stdin.write(draft_prompt(ticket, s['tracker']['tool'], base, root, specs))
                proc.stdin.close()
            except BrokenPipeError:
                pass
            try:
                code = proc.wait(timeout=limit)
            except subprocess.TimeoutExpired:
                timed_out = True
                _stop(proc)
            except KeyboardInterrupt:     # the developer stops watch: the assistant stops too
                _stop(proc)
                record.update(state='failed', ended=_now(), pid=None, reason='stopped by the developer')
                _say_failed(t, record)
                raise
        record.update(draft=_read(os.path.join(work, OUT, 'draft.md')),
                      summary=_read(os.path.join(work, OUT, 'summary.md')), report=report(log_path),
                      ended=_now(), pid=None)
        post_proposals(t, record, proposals(_read(os.path.join(work, OUT, 'proposals.md'))))
        if timed_out:
            record.update(state='failed', reason='the time limit of %d minutes was reached' % round(limit / 60))
        elif record['draft']:
            try:
                t.comment(ref, cx.signed('draft', 'Draft from the diloom agent of %s, for the product owner: no code '
                                                  'nor specs changed, no change request opened.\n\n%s'
                                         % (_who(repo), record['draft']), **cost_fields(record['report'])))
                record['state'] = 'drafted'
            except cx.ConnectorError as exc:
                record.update(state='failed', reason='the draft could not be posted on the ticket: %s' % exc)
        else:
            record.update(state='failed', reason='the assistant ended with code %s' % code if code else
                          'the assistant ended with no draft')
        if record['state'] == 'failed':
            _say_failed(t, record)
        return record
    finally:
        for top, tree in reversed(trees):
            git(top, 'worktree', 'remove', '--force', tree, check=False)
            shutil.rmtree(tree, ignore_errors=True)
        record['worktree'] = ''
        if taken:
            save(spec_root, record)


# ---------------------------------------------------------------------------
# the review of the specs of a product (agent.local.026)
# ---------------------------------------------------------------------------

FINDINGS = (    # what a review starts from, in the order the assistant reads it
    ('contradictions', 'Contradictions'),
    ('untested', 'Requirements no test verifies'),
    ('unstated', 'Rules the code applies that no spec states'),
    ('drift', 'Drift'),
    ('behind', 'Objectives behind target'))


def findings_of(repo, spec_root, product):
    """agent.local.026: what the specs of `product` leave open, from the graph
    built anew and the rules its code declares: the contradictions, the
    requirements built that no test verifies, the declared rules whose code no
    requirement anchors, the drift (anchors no longer resolving, an amendment
    pending, a suspect) and the indicators missing their target. Configures
    the project: run it in a process of its own (`findings`)."""
    project = sl.configure(repo, spec_root)
    import build_graph
    import declared
    graph, _g = build_graph.build(project.code_root, allow_obsolete=True)
    nodes = {n['id']: n for n in graph['nodes']}
    pid = product if product in nodes else 'product.' + product
    node = nodes.get(pid) or {}
    if node.get('type') != 'product':
        raise AgentError('no product %s here: one of %s' % (product, ', '.join(
            sorted(n['id'] for n in graph['nodes'] if n['type'] == 'product')) or 'none'))
    edges = graph['edges']
    caps = {e['to'] for e in edges if e['type'] == 'has_capability' and e['from'] == pid}
    reqs = sorted((nodes[e['to']] for e in edges if e['type'] == 'contains' and e['from'] in caps),
                  key=lambda r: r['id'])
    verified = {e['to'].split('#')[0] for e in edges if e['type'] == 'verifies'}
    anchored = {e['from'][len('artifact:'):] for e in edges if e['type'] == 'implements'}

    def short(r, **more):
        return dict({'id': r['id'], 'title': r['title'], 'source': r['source']}, **more)

    drift = []
    for r in reqs:
        why = {'obsolete': ['its code anchors no longer resolve'],
               'amendment pending': ['an amendment of it waits']}.get(r.get('conformance'), []) \
            + ['the code may no longer meet it: %s' % s for s in r.get('suspect') or []]
        if why:
            drift.append(short(r, why=why))
    unstated = []
    for unit in dict(project.products()).get(pid, []):
        for f in declared.build(project, unit):
            if not any(f['anchor'] == a or f['anchor'].startswith(a + '.') for a in anchored):
                unstated.append({'unit': unit, 'anchor': f['anchor'], 'kind': f['kind'], 'text': f['text']})
    objectives = node.get('objectives') or []
    return {'product': pid, 'title': node.get('title') or pid,
            'contradictions': [short(r, contradiction=r.get('contradiction') or []) for r in reqs
                               if r.get('status') == 'contradictory' or r.get('contradiction')],
            'untested': [short(r, status=r['status']) for r in reqs
                         if r.get('status') != sl.PROPOSED and r['id'] not in verified],
            'unstated': unstated, 'drift': drift,
            'behind': [{'objective': i['objective'], 'text': objectives[i['objective'] - 1]
                        if 0 < i['objective'] <= len(objectives) else '', 'indicator': i['title'],
                        'value': i.get('value'), 'target': i['target']}
                       for i in node.get('indicators') or [] if i.get('met') is False]}


def findings(repo, spec_root, product):
    """findings_of in a process of its own (it configures a global project)."""
    res = subprocess.run([sys.executable, os.path.abspath(__file__), 'findings', product, '--repo', repo,
                          '--spec-root', spec_root, '--json'], capture_output=True, text=True)
    try:
        out = json.loads(res.stdout)
    except ValueError:
        raise AgentError('the specs of %s could not be read: %s' % (product, (res.stderr or res.stdout).strip()[-400:]))
    if not out.pop('ok'):
        raise AgentError(out['error'])
    return out


def findings_text(found):
    """The findings as the assistant and the ticket read them, a section each."""
    out = []
    for key, head in FINDINGS:
        out += ['### %s' % head, '']
        for f in found[key]:
            if key == 'unstated':
                out.append('- `%s` (%s): %s' % (f['anchor'], f['kind'], f['text']))
            elif key == 'behind':
                out.append('- Objective %s, %s: %s is %s, target %s' % (
                    f['objective'], f['text'], f['indicator'], '-' if f['value'] is None else '%g' % f['value'],
                    f['target']))
            else:
                more = {'contradictions': f.get('contradiction'), 'untested': ['%s, no test' % f.get('status')],
                        'drift': f.get('why')}[key]
                out.append('- %s %s (%s): %s' % (f['id'], f['title'], f['source'], '; '.join(more or [])))
        out += (['- none'] if not found[key] else []) + ['']
    return out


def review_prompt(found, base, spec_root, specs=None):
    """agent.local.026: what the assistant reviewing the specs of a product is told."""
    return '\n'.join([
        'You are reviewing the specs of the product %s (%s) on the developer\'s machine, in a worktree of your own '
        '(the current directory) at the base branch %s; its specs are in %s.' % (found['title'], found['product'],
                                                                                 base, spec_root),
        '',
        'Rules of this review:',
        '- Read the specs, the tests and the code. Change nothing, commit nothing, push nothing, open nothing: '
        'diloom sends your proposals to the product owner.',
        '- The findings below are what diloom read from the specs, the tests and the code. Check each one against '
        'them: a finding may be wrong, or said already by another requirement.',
        '- Propose to the product owner, who decides, at most %d improvements, those that matter most: a missing '
        'rule (one the code applies that no requirement states, or one nobody wrote), a new wording, a contradiction '
        'between rules, or an idea for the product, an objective behind its target say. Write them in '
        '%s/proposals.md, each one:' % (PROPOSALS, OUT),
        '  `## <rule|wording|contradiction|idea>: <title>`, then the lines `- About: <capability or requirement '
        'key>`, `- Statement: <the rule or wording you propose>`, `- Why: <why it matters>`, `- Evidence: <what '
        'you found: the spec, the code (`path::Symbol`) for a rule only the code knows, the case left open>`.',
        '- Write %s/summary.md for the developer: what you reviewed, and the findings you set aside and why.' % OUT,
    ] + (['- The specs are in a repository of their own, in a second worktree: %s.' % specs] if specs else []) + [
        '',
        '## The findings',
        '',
    ] + findings_text(found))


def _review_trees(repo, spec_root, name):
    """agent.local.026: (code worktree, spec root, specs worktree or None, base) of a
    review, detached at the base branch, the specs apart naming the code worktree."""
    start, base = default_base(repo, spec_root)
    trees = []
    specs_repo = check_layout(repo, spec_root)
    for top, at in [(repo, start)] + ([(specs_repo, default_base(specs_repo, spec_root, 'spec_base')[0])]
                                      if specs_repo else []):
        work = worktree_of(top, name)
        if os.path.exists(work):
            git(top, 'worktree', 'remove', '--force', work, check=False)
            shutil.rmtree(work, ignore_errors=True)
        git(top, 'worktree', 'prune', check=False)
        os.makedirs(os.path.dirname(work), exist_ok=True)
        git(top, 'worktree', 'add', '-q', '--detach', work, at)
        trees.append((top, work))
    _exclude(trees[0][1])
    top, work = trees[-1]
    root = os.path.normpath(os.path.join(work, os.path.relpath(os.path.realpath(spec_root),
                                                               os.path.realpath(_toplevel(top)))))
    if specs_repo:
        _name_code(root, trees[0][1])
    return trees, root, base


def review(repo, spec_root, product, command=None, minutes=None, log=None):
    """agent.local.026: the assistant reviews the specs of a product from the
    findings diloom reads, at the base branch, in worktrees removed after; its
    proposals go to the product owner as those of a run (025), signed on a
    ticket opened for the review and taken in the developer's name, so that no
    agent builds it. Nothing proposed, no ticket."""
    for other in all_runs(spec_root):
        if other['state'] == 'running':
            raise AgentError('a run is in progress on %s: wait for it, or stop it' % other['ref'])
    s = tools(repo, spec_root)
    t = cx.tracker(s)
    if t.tool == 'none':
        raise AgentError('this project has no tracker: the proposals of a review could not reach the product owner')
    name = 'review-' + slug(product, 22)
    trees, root, base = _review_trees(repo, spec_root, name)
    work = trees[0][1]
    done = os.path.join(os.path.dirname(runs_dir(spec_root)), 'agent-reviews',
                        '%s-%s' % (slug(product, 30), _now().replace(':', '')))
    os.makedirs(done, exist_ok=True)
    record = {'product': product, 'base': base, 'started': _now(), 'ended': '', 'state': 'running', 'reason': '',
              'findings': {}, 'summary': '', 'ticket': '', 'url': '', 'proposals': [], 'worktree': work}
    try:
        found = record['findings'] = findings(work, root, product)
        specs = trees[1][1] if len(trees) > 1 else None
        cmd = command_of(spec_root, command, specs, review=True)
        limit = float(minutes or agent_config(spec_root).get('minutes') or MINUTES) * 60
        log_path = log or os.path.join(done, 'agent.log')
        env = dict(os.environ, PATH=_search_path(), DILOOM_SPEC_ROOT=root)
        code, timed_out = None, False
        with open(log_path, 'w', encoding='utf-8') as out:
            try:
                proc = subprocess.Popen(cmd, cwd=work, env=env, stdin=subprocess.PIPE, stdout=out,
                                        stderr=subprocess.STDOUT, text=True, start_new_session=True)
            except FileNotFoundError:
                raise AgentError('%s: command not found' % cmd[0])
            try:
                proc.stdin.write(review_prompt(found, base, root, specs))
                proc.stdin.close()
            except BrokenPipeError:
                pass
            try:
                code = proc.wait(timeout=limit)
            except subprocess.TimeoutExpired:
                timed_out = True
                _stop(proc)
        record.update(summary=_read(os.path.join(work, OUT, 'summary.md')), report=report(log_path), ended=_now(),
                      state='failed' if timed_out or code else 'done',
                      reason='the time limit of %d minutes was reached' % round(limit / 60) if timed_out else
                      'the assistant ended with code %s' % code if code else '')
        said = proposals(_read(os.path.join(work, OUT, 'proposals.md')))
        if said:    # posted whatever the end, as a run does (025)
            ticket = t.open('[%s] Review of the specs' % found['title'], '\n\n'.join([
                'The diloom agent of %s reviewed the specs of **%s** at %s. Its proposals follow, one comment each: '
                'nothing of them is built nor changed in the specs; the product owner decides.'
                % (_who(repo), found['title'], base),
                '\n'.join('- %s: %d' % (head, len(found[key])) for key, head in FINDINGS),
                '<!-- diloom\nkind: review\nproduct: %s\n-->' % found['product']]))
            record.update(ticket=ticket['ref'], url=ticket['url'], ref=ticket['ref'])
            t.take(ticket['ref'])
            post_proposals(t, record, said, why='reviewing the specs of %s' % found['title'])
    except cx.ConnectorError as exc:
        record.update(state='failed', ended=_now(), reason=str(exc))
        raise
    finally:
        for top, tree in reversed(trees):
            git(top, 'worktree', 'remove', '--force', tree, check=False)
            shutil.rmtree(tree, ignore_errors=True)
        record.pop('ref', None)
        record['worktree'] = ''
        with open(os.path.join(done, 'review.json'), 'w', encoding='utf-8') as fh:
            json.dump(record, fh, indent=1)
    return record


# ---------------------------------------------------------------------------
# listening (agent.local.017)
# ---------------------------------------------------------------------------

def next_ticket(repo, spec_root):
    """The ticket to work on now: an answered run first, then the oldest ticket
    waiting that has no run here; None while a run is in progress."""
    runs = all_runs(spec_root)
    if any(r['state'] == 'running' for r in runs):
        return None
    mine = {r['ref'] for r in runs if r['state'] in OPEN_STATES}
    for t in queue(repo, spec_root)['tickets']:
        if t['resume'] or t['ref'] not in mine:
            return t
    return None


def watch(repo, spec_root, interval=None, once=False, command=None, minutes=None, submit=None, say=print,
          sleep=time.sleep):
    """Resume the answered runs and build the tickets waiting, one run at a time,
    then wait `interval` minutes and look again; `once`: until nothing is left."""
    every = float(interval or agent_config(spec_root).get('interval') or 5)
    auto = submits_itself(spec_root, submit)
    say('%s diloom agent listening to the tickets of %s, every %g min; runs %s' % (
        _now(), os.path.basename(_toplevel(repo)), every,
        'submitted at once (review on the change request)' if auto else 'left for your review'))
    done = []
    while True:
        tried = set()
        while True:
            try:
                ticket = next_ticket(repo, spec_root)
            except cx.ConnectorError as exc:
                say('%s %s: %s' % (_now(), exc.tool, exc))
                if once:    # agent.local.045: stopped on it, the runs done so far carried along
                    exc.runs = done
                    raise
                break
            if not ticket or ticket['ref'] in tried:
                break
            tried.add(ticket['ref'])
            say('%s %s %s %s' % (_now(), 'resumes' if ticket['resume'] else 'builds', ticket['ref'], ticket['title']))
            try:
                record = run(repo, spec_root, ticket['ref'], command, minutes, auto=auto)
            except cx.ConnectorError as exc:
                say('%s %s not built: %s' % (_now(), ticket['ref'], exc))
                continue
            done.append(record)
            say('%s %s %s %s' % (_now(), record['ref'], record['state'], record.get('change_url') or record.get('reason')
                                 or record.get('question') or ''))
        if once:
            return done
        sleep(every * 60)


# ---------------------------------------------------------------------------
# command line
# ---------------------------------------------------------------------------

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == 'agent':
        argv = argv[1:]
    ap = argparse.ArgumentParser(prog='diloom agent')
    ap.add_argument('action', choices=('queue', 'run', 'status', 'submit', 'discard', 'watch', 'merge-base',
                                       'review', 'findings', 'release'))
    ap.add_argument('ref', nargs='?', help='the ticket; review, findings: the product; release: the version')
    ap.add_argument('--repo', default='.')
    ap.add_argument('--spec-root')
    ap.add_argument('--command', help='the assistant command (default: Claude Code in print mode)')
    ap.add_argument('--minutes', type=float, help='time limit of a run (default %d)' % MINUTES)
    ap.add_argument('--submit', action='store_true', default=None,
                    help='submit a run as soon as it is ready (default: agent.submit of the config)')
    ap.add_argument('--interval', type=float, help='watch: minutes between two looks (default 5)')
    ap.add_argument('--once', action='store_true', help='watch: work until nothing is left, then stop')
    ap.add_argument('--date', help='release: the date of the version (default today, YYYY-MM-DD)')
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args(argv)
    repo = os.path.abspath(args.repo)
    spec_root = os.path.abspath(args.spec_root or args.repo)
    if args.action in ('run', 'submit', 'discard', 'merge-base') and not args.ref:
        ap.error('a ticket reference is needed')
    if args.action in ('review', 'findings') and not args.ref:
        ap.error('a product is needed')
    if args.action == 'release' and not args.ref:
        ap.error('a version is needed')
    if args.action == 'watch':
        def stop(*_):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, stop)     # stopped as a service: the run in progress stops cleanly
        lines = sys.stderr if args.json else sys.stdout     # agent.local.044: the JSON alone on the output
        try:
            out = watch(repo, spec_root, args.interval, args.once, args.command, args.minutes, args.submit,
                        say=lambda line: print(line, file=lines, flush=True))
        except KeyboardInterrupt:
            print('%s stopped' % _now(), file=lines)
            return 0
        except cx.ConnectorError as exc:
            if args.json:   # agent.local.045: failed, said in JSON as the other commands do
                print(json.dumps({'ok': False, 'tool': exc.tool, 'error': str(exc),
                                  'runs': getattr(exc, 'runs', [])}))
            else:
                print('%s: %s' % (exc.tool, exc), file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps({'ok': True, 'runs': out}))
        return 0
    try:
        if args.action == 'queue':
            out = queue(repo, spec_root)
        elif args.action == 'status':
            out = {'runs': all_runs(spec_root)}
        elif args.action == 'run':
            out = run(repo, spec_root, args.ref, args.command, args.minutes, auto=args.submit)
        elif args.action == 'submit':
            out = submit(repo, spec_root, args.ref)
        elif args.action == 'merge-base':     # vscode.builds.014
            out = merge_base(repo, spec_root, args.ref)
        elif args.action == 'findings':       # agent.local.026
            out = findings_of(repo, spec_root, args.ref)
        elif args.action == 'release':        # agent.local.057
            out = release(repo, spec_root, args.ref, args.date)
        elif args.action == 'review':
            out = review(repo, spec_root, args.ref, args.command, args.minutes)
        else:
            out = discard(repo, spec_root, args.ref)
        out = dict(out, ok=True)
    except cx.ConnectorError as exc:
        out = {'ok': False, 'tool': exc.tool, 'error': str(exc)}
    if args.json:
        print(json.dumps(out))
    elif not out['ok']:
        print('%s: %s' % (out['tool'], out['error']), file=sys.stderr)
    elif args.action == 'queue':
        for t in out['tickets']:
            print('%-10s %-6s %s  %s' % (t['ref'], t['kind'], t['title'], ', '.join(t['requirements'])))
        if not out['tickets']:
            print('no ticket waits for a build')
        for r in out.get('review') or []:      # agent.local.040
            print('%-10s review %s  %swaiting for its specs change request %s' % (
                r['ref'], r['title'],
                'its code was closed without merge (%s), ' % r['change_url'] if r.get('code_closed') else '',  # 043
                r['specs_change_url']))
    elif args.action == 'status':
        for r in out['runs']:
            print('%-10s %-9s %s  %s' % (r['ref'], r['state'], r['branch'], r.get('reason') or r.get('change_url') or ''))
    elif args.action == 'findings':
        print('\n'.join(findings_text(out)).rstrip())
    elif args.action == 'review':
        print('%s %s: %d proposal(s) %s%s' % (out['product'], out['state'], len(out['proposals']),
                                              'on ' + out['url'] if out['url'] else 'for the product owner',
                                              ' (%s)' % out['reason'] if out['reason'] else ''))
    else:
        print('%s %s %s' % (out.get('ref') or out.get('version'), out['state'], out.get('change_url') or out.get('reason') or out.get('message') or ''))
    return 0 if out['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
