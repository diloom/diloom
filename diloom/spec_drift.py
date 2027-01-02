#!/usr/bin/env python3
"""Detect code changes that leave a validated spec (openspec/specs/**).

Pipeline, for the diff between the merge base and HEAD:

1. map every hunk to the symbols it touches, on both sides of the diff
   (spec_lib.touched_symbols);
2. drop the changes that cannot alter behaviour: a symbol whose AST,
   docstrings removed, is identical on both sides (comments, docstrings,
   formatting). No model call is spent on them;
3. look the remaining symbols up in openspec/graph.json: each requirement
   anchored on a changed symbol is judged by the model (compliant / drift /
   uncertain), with the requirement text, the code before and after, and
   the MR's commit messages as the statement of intent;
4. changed symbols with no requirement are sent, per module, to one more
   call that says whether they add an observable behaviour and drafts the
   requirement to add;
   The model is also asked which of the other requirements the change may
   reach by a way no call shows (a value kept in the session, a setting, a
   hook of the framework): 8 at most, then judged like the others;
   Before the model, test results decide what they can (--tests): a
   requirement whose linked test fails has drifted; a confirmed requirement
   whose linked tests all ran and passed, none of them changed by the diff,
   is compliant. Neither costs a model call;
5. every intended drift (evolution) and every new behaviour becomes a delta
   in openspec/changes/<id>/specs/<module>/<capability>/spec.md (OpenSpec
   change layout); a violation is a code fix and stays in the report. The
   spec itself is never edited: a human accepts the change (`openspec
   archive <id>` merges it without a model) or fixes the code;
6. the Markdown report is written, posted on the MR when a token is
   available, and the exit code is 1 when a requirement drifted. A terminal
   shows it as text; redirected, the output is the Markdown.

Usage:
  tools/spec_drift.py [--base REV] [--head REV] [--report FILE] [--post]
                      [--dump-prompts DIR] [--answers DIR] [--no-llm]

Without --base the merge base is taken from CI_MERGE_REQUEST_DIFF_BASE_SHA,
then from the series in the branch name (19.0-foo → origin/19.0).
--dump-prompts writes each model request to DIR instead of (or as well as)
sending it; --answers reads the answers from DIR/<name>.json: both exist to
replay or evaluate the judge offline.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import sys
import textwrap
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drift_reach  # noqa: E402
import forge  # noqa: E402
import spec_lib as sl  # noqa: E402

MARKER = '<!-- spec-drift-report -->'
# Verdicts, with the French ones earlier recorded answers may carry.
VERDICT_ALIASES = {'compliant': 'compliant', 'drift': 'drift',
                   'uncertain': 'uncertain', 'conforme': 'compliant',
                   'dérive': 'drift', 'incertain': 'uncertain'}

# Bumped whenever the judge prompt changes meaning: cached verdicts written
# under another version are ignored.
JUDGE_VERSION = 5
MAX_PICKED = 8          # requirements the model may ask to read beyond those found by the code
MAX_RULES_TEXT = 150000 # characters of rules given for that choice; beyond, their titles alone
MAX_BESIDE = 8          # other parts of the same change given to read one with

SYSTEM_JUDGE = """You review a repository for conformance.
You are given one or more requirements of a validated specification, and a
change to the code that implements them: the code AFTER the change and the
diff that produced it (lines starting with - are the code BEFORE). For EACH
requirement, decide whether the code AFTER still satisfies it: its
normative sentence AND each of its scenarios.

- compliant: the requirement still holds (refactoring, renaming, a change
  to another aspect than the one described);
- drift: at least one scenario or the normative sentence becomes false
  with the code AFTER;
- uncertain: what is shown is not enough to decide.

Judge each requirement on its own; ignore style and code quality. Judge
what the change changes, not the code as a whole. In the diff, lines
starting with "+" are added, "-" removed, and lines starting with a space
are UNCHANGED context. A departure from a requirement that comes only from
unchanged lines, or that the BEFORE side (the "-" lines) already had in
exactly the same way, is pre-existing: answer "compliant" and write
"pre-existing gap" in the justification -- the change is not its cause.
For a drift, give its nature: "violation" if it looks like a regression or
a bug, "evolution" if it looks like an intended change (the MR's commit
messages state the intent). For an evolution, propose the full text of the
amended requirement, in the same Markdown format as the original
(### Requirement, unchanged id line, normative sentence, Code/Tests
anchors, scenarios), describing the code AFTER. For a violation, or when
compliant or uncertain, the amendment is null.

Answer in strict JSON, one entry per requirement id given:
{"verdicts": [{"id": "<requirement id>",
               "verdict": "compliant|drift|uncertain",
               "nature": "violation|evolution|null",
               "justification": "<1 to 3 sentences>",
               "lines": ["<path>:L<start>-L<end>", ...],
               "amendment": "<markdown or null>"}]}"""

SYSTEM_REACHED = SYSTEM_JUDGE + """

The requirements given here are NOT written on the code that changed: they are
written on code that goes through it. You are given the way from one to the
other, the code each requirement cites, and the change. Follow the effect of
the change along that way. Answer "drift" only when you can name a concrete
situation where the requirement held before and no longer holds after, and
say it in the justification. When the change does not alter what the cited
code relies on, or only could under an assumption the code shown does not
support, answer "compliant"."""

SYSTEM_PICK = """You review a repository for conformance.
You are given a change to its code and the list of the rules its specification
states elsewhere: rules no call from the changed code was found to lead to.
Name the rules this change could make false, by any way a search of calls does
not see: a value stored here and read there (session, cache, file, database
column, setting, event), a hook or a convention of the framework, a guard, a
default, a limit or a format that the code of the rule relies on.

Name a rule only when you can say by which value or mechanism the change
reaches it. Do not name a rule because it is on the same subject. Most changes
reach none: an empty list is a good answer. 8 rules at most, the likeliest
first.

Answer in strict JSON:
{"rules": [{"id": "<requirement id>",
            "how": "<the value or mechanism, in one sentence>"}]}"""

# A coding assistant answers once: it opens the code of the rules it names and judges them too.
SYSTEM_PICK_AND_JUDGE = SYSTEM_PICK.split('Answer in strict JSON')[0] + """For each rule you name, open the code that applies it, in the files of the
repository, and judge: "drift" only when you can name a concrete situation
where the rule held before and no longer holds after.

Answer in strict JSON:
{"rules": [{"id": "<requirement id>",
            "how": "<the value or mechanism, in one sentence>",
            "verdict": "compliant|drift|uncertain",
            "nature": "violation|evolution|null",
            "justification": "<1 to 3 sentences>",
            "lines": ["<path>:L<start>-L<end>", ...]}]}"""

SYSTEM_PICKED = SYSTEM_JUDGE + """

The requirements given here are NOT written on the code that changed, and no
call was found between the two. For each, you are given a possible link,
which is a guess to check, the code it cites, and the change. Answer "drift"
only when the code shown supports the link and you can name a concrete
situation where the requirement held before and no longer holds after, and say
it in the justification. When the link is not supported by the code shown, or
the change does not alter what the cited code relies on, answer
"compliant"."""

SYSTEM_UNLINKED = """You review specifications on a repository.
You are shown changed symbols (methods, fields, access rights, views...) of
a module whose specification does NOT cover them. For each one, say
whether it adds or changes a behaviour observable by a user, an API client
or another module (a new rule, access right, route, default value, business
case). An internal helper, a log line, an optimisation or a renaming is
not.

For each observable behaviour, propose a requirement to ADD, in the spec's
Markdown format:

### Requirement: <title>
`<module>.<capability>.NEW` · **assumed** · <feature>

The system SHALL ...

- Code: `<path relative to the module>::<Class.symbol>`
- Tests: none

#### Scenario: <name>
- **GIVEN** ...
- **WHEN** ...
- **THEN** ...

Answer in strict JSON:
{"items": [{"symbol": "<key>", "observable": true|false,
            "justification": "<1 or 2 sentences>",
            "requirement": "<markdown or null>"}]}"""


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------

def current_branch(repo):
    return forge.current_branch(repo)


def resolve_base(repo, head, explicit=None):
    if explicit:
        return explicit
    return sl.git(repo, 'merge-base', forge.base_ref(repo), head).strip()


def all_outside(repo, base, head):
    """What to say when every changed file is outside the folder whose specs are read: no requirement was looked at."""
    folder = sl.folder_in_git(repo)
    top = sl.git(repo, 'rev-parse', '--show-toplevel', check=False).strip()
    names = sl.git(top, 'diff', '--name-only', *sl.diff_args(base, head), check=False).splitlines() if folder else []
    return ('The %d changed file(s) are all outside `%s`, the folder whose specs were read.' % (
        len(names), folder.rstrip('/'))) if names else ''


def file_hunks_with_text(repo, base, head, path, old_path):
    """-U3 hunks of one file, as (new_start, new_len, text)."""
    paths = [old_path, path] if old_path != path else [path]
    raw = sl.git(repo, 'diff', '--no-color', '--relative', '-U3', '-M', *sl.diff_args(base, head),
                 '--', *paths, check=False)
    hunks = []
    current = None
    for line in raw.splitlines():
        match = sl.HUNK_RE.match(line)
        if match:
            ns, nl = int(match.group(3)), int(match.group(4) or 1)
            current = [ns, nl, [line]]
            hunks.append(current)
        elif current is not None and not line.startswith(('diff --git', 'index ',
                                                          '--- ', '+++ ')):
            current[2].append(line)
    return [(ns, nl, '\n'.join(lines)) for ns, nl, lines in hunks]


def snippet(source, sym, context=0):
    if source is None or sym is None:
        return ''
    lines = source.splitlines()
    kept = (sym.info or {}).get('lines')
    if kept:                    # the body of a class without its methods, the top level of a file
        width = len(str(kept[-1]))
        return '\n'.join('%*d  %s' % (width, n, lines[n - 1]) for n in kept[:300])
    start = max(sym.start - 1 - context, 0)
    end = min(sym.end + context, len(lines))
    width = len(str(end))
    return '\n'.join('%*d  %s' % (width, i + 1, lines[i]) for i in range(start, end))


# ---------------------------------------------------------------------------
# Change analysis
# ---------------------------------------------------------------------------

class Change:
    """One changed symbol, with both sides."""

    def __init__(self, key, path, old, new, base_src, head_src):
        self.key, self.path = key, path
        self.old, self.new = old, new
        self.base_src, self.head_src = base_src, head_src
        self.said = ''          # what the two sides do not show by themselves

    @property
    def status(self):
        if self.old is None:
            return 'added'
        if self.new is None:
            return 'removed'
        return 'modified'

    @property
    def cosmetic(self):
        return (self.old is not None and self.new is not None
                and self.old.norm == self.new.norm)

    @property
    def kind(self):
        return (self.new or self.old).kind

    @property
    def module(self):
        return sl.module_of(self.path)


def _followed(path):
    """Whether the functions of a file out of the units are read too: what they change may reach a requirement."""
    return path.endswith(('.py', '.php') + drift_reach.SCRIPT) and not path.endswith(('.d.ts', '.min.js')) \
        and not sl.PROJECT.is_test(path) and not re.search(r'(^|/)(node_modules|vendor|dist|tests?|__tests__|e2e|migrations|alembic)/', path)


def analyse(repo, base, head, modules, outside=None):
    """(changes, spec files, other files) of the units; the changes of the other files of code go to `outside`."""
    diff = sl.git(repo, 'diff', '--no-color', '--relative', '-U0', '-M', *sl.diff_args(base, head))
    files = sl.parse_diff(diff)
    changes, spec_files, other_files = [], [], []
    for path, meta in sorted(files.items()):
        if path.startswith('openspec/'):
            spec_files.append(path)
            continue
        out = sl.module_of(path) not in modules
        if out:
            other_files.append(path)
            if outside is None or not _followed(path):
                continue
        old_path = meta['old']
        base_src = sl.read_at(repo, base, old_path) if meta['status'] != 'A' else None
        head_src = sl.read_at(repo, head, path) if meta['status'] != 'D' else None
        base_syms = sl.parse_source(old_path, base_src) if base_src else []
        head_syms = sl.parse_source(path, head_src) if head_src else []
        rest_old = drift_reach.beside(old_path, base_src, base_syms) if base_src else []
        rest_new = drift_reach.beside(path, head_src, head_syms) if head_src else []
        if not base_syms and not head_syms and not (rest_old and rest_new):
            if not out:
                other_files.append(path)
            continue
        into = outside if out else changes
        by_name_old = {s.name: s for s in base_syms}
        by_name_new = {s.name: s for s in head_syms}
        touched = {s.name for s in sl.touched_symbols(base_syms, meta['hunks'], 'old')}
        touched |= {s.name for s in sl.touched_symbols(head_syms, meta['hunks'], 'new')}
        moved = drift_reach.moved_routes(base_syms, head_syms, by_name_old, by_name_new)
        for name in sorted(touched - set(moved.values())):
            # Cosmetic changes are kept too: reported, never judged.
            ch = Change('%s::%s' % (path, name), path, by_name_old.get(name),
                        by_name_new.get(moved.get(name, name)), base_src, head_src)
            if name in moved:
                ch.said = 'The same route before and after: it answers at `%s /%s`. Guards around it before: %s; after: %s.' % (
                    ch.old.info['verb'].upper(), drift_reach.full_path(ch.new, head_syms).strip('/'),
                    ', '.join(ch.old.info['middleware']) or 'none', ', '.join(ch.new.info['middleware']) or 'none')
            into.append(ch)
        was, now = {s.name: s for s in rest_old}, {s.name: s for s in rest_new}
        for name in sorted(set(was) & set(now)):        # a class added or removed whole: its functions say it
            if was[name].norm != now[name].norm:
                into.append(Change(now[name].key, path, was[name], now[name], base_src, head_src))
    return changes, spec_files, other_files


# ---------------------------------------------------------------------------
# Model calls (live, dumped or replayed)
# ---------------------------------------------------------------------------

class Judge:
    def __init__(self, args):
        self.dump = args.dump_prompts
        self.answers = args.answers
        self.delegate = getattr(args, 'delegate', False)
        self.delegated = []
        self.enabled = not args.no_llm and (args.answers or sl.llm_available())
        self.calls = 0
        if self.dump:
            os.makedirs(self.dump, exist_ok=True)

    def ask(self, name, system, user):
        if self.delegate:
            import delegate
            self.delegated.append(delegate.write_request(
                sl.PROJECT, self.step, name, system + '\n\n---\n\n' + user, 'json', 'judge'))
            return {'verdict': 'uncertain', 'justification': 'delegated to the coding assistant'}
        if self.dump:
            with open(os.path.join(self.dump, name + '.md'), 'w',
                      encoding='utf-8') as fh:
                fh.write(system + '\n\n---\n\n' + sl.redact(user))
        if self.answers:
            path = os.path.join(self.answers, name + '.json')
            if not os.path.exists(path):
                return {'verdict': 'uncertain', 'justification':
                        'no recorded answer (%s)' % name}
            with open(path, encoding='utf-8') as fh:
                return sl._extract_json(fh.read())
        if not self.enabled:
            return {'verdict': 'uncertain',
                    'justification': 'no model configured (SPEC_LLM_API_KEY in CI, Claude Code login on a laptop)'}
        for _again in range(2):
            self.calls += 1
            try:
                return sl.ask_json(system, user, label='judge:%s' % name, task='judge')
            except sl.LLMUnavailable as exc:
                return {'verdict': 'uncertain', 'justification': str(exc)}
            except ValueError:          # JSON cut short, or a quote left open
                pass
        return {'verdict': 'uncertain', 'justification': 'the answer of the model could not be read'}


def group_hunks(ch, file_hunks):
    """The parts of the diff that touch a change."""
    return [text for ns, nl, text in file_hunks.get(ch.path, [])
            if ch.new is None or (ns <= ch.new.end and ch.new.start <= ns + nl)]


def group_prompt(req_ids, texts, changes, file_hunks, intent):
    """Requirements sharing the same changed symbols, judged in one call.

    Only the code AFTER and the diff are sent: the diff's - lines already
    carry the BEFORE side, so sending the old version too doubled the code
    for nothing. A removed symbol has no AFTER, its old body is sent.
    """
    parts = ['## Requirements to judge', '']
    for rid in req_ids:
        parts += [texts[rid], '']
    parts += ['## Stated intent (commit messages of the MR)', '',
              intent or '(none)', '']
    for ch in changes:
        parts.append('## Symbol `%s` — %s' % (ch.key, ch.status))
        if ch.said:
            parts.append(ch.said)
        if ch.new is not None:
            parts += ['### AFTER', '```', snippet(ch.head_src, ch.new), '```']
        else:
            parts += ['### BEFORE (removed)', '```', snippet(ch.base_src, ch.old), '```']
        hunks = group_hunks(ch, file_hunks)
        if hunks and ch.old is not None and ch.new is not None:
            parts += ['### Diff', '```diff', '\n'.join(hunks)[:6000], '```']
        parts.append('')
    return '\n'.join(parts)


def reached_prompt(req_ids, texts, ways, changes, cited, file_hunks, intent):
    """Requirements written on code that goes through the change: the same, with the way and the code they cite."""
    parts = [group_prompt(req_ids, texts, changes, file_hunks, intent), '## From the change to each requirement', '']
    parts += ['- %s: %s' % (rid, ' ← '.join('`%s`' % k for k in ways[rid])) for rid in req_ids]
    parts += ['', '## The code on the way, AFTER the change', '']
    size = 0
    for key in dict.fromkeys(k for rid in req_ids for k in reversed(ways[rid][1:])):
        text = cited.get(key, '')[:6000]
        if text and size + len(text) < 60000:
            parts += ['### `%s`' % key, '```', text, '```', '']
            size += len(text)
    return '\n'.join(parts)


def changed_code(changes, file_hunks, room=40000):
    parts = []
    for ch in changes:
        hunks = group_hunks(ch, file_hunks) if ch.old is not None and ch.new is not None else []
        code = '\n'.join(hunks) or snippet(ch.head_src, ch.new) or snippet(ch.base_src, ch.old)
        text = '\n'.join(['### `%s` — %s' % (ch.key, ch.status), '```diff' if hunks else '```', code[:6000], '```', ''])
        room -= len(text)
        if room < 0:
            break
        parts.append(text)
    return '\n'.join(parts)


def rule_lines(requirements, text_of, seen):
    """{requirement: its id, its title and its normative sentence in one line}, the title alone when they are too many."""
    lines = {}
    for rid, meta in sorted(requirements.items()):
        if rid in seen:
            continue
        body = text_of(rid).split('\n- Code:')[0].split('\n#### ')[0].split('\n')
        said = ' '.join(' '.join(line for line in body if line.strip() and not line.startswith(('### ', '`'))).split())
        lines[rid] = '- %s: %s. %s' % (rid, meta['title'], said[:300])
    if sum(map(len, lines.values())) > MAX_RULES_TEXT:
        lines = {rid: '- %s: %s' % (rid, requirements[rid]['title']) for rid in lines}
    return lines


def pick(judge, cache, changes, rules, file_hunks, intent):
    """([{id, how}] of the rules the model thinks the change may reach beyond those the calls lead to, why it could not say)."""
    if not changes or not rules or not (judge.enabled or judge.delegate):
        return [], ''
    key = VerdictCache.key('pick', '\n'.join(rules.values()), changes)
    answer = cache.data.get(key)        # not counted among the verdicts read again
    if answer is None:
        answer = judge.ask('pick', SYSTEM_PICK_AND_JUDGE if judge.delegate else SYSTEM_PICK, '\n'.join(
            ['## The change', '', 'Stated intent: ' + (intent or '(none)'), '', changed_code(changes, file_hunks),
             '## The rules', ''] + list(rules.values()))) or {}
        if not isinstance(answer.get('rules'), list):
            return [], '' if judge.delegate or judge.answers else answer.get('justification') or 'the answer of the model could not be read'
        cache.data[key] = answer
    found = {}
    for r in answer['rules']:
        if isinstance(r, dict) and r.get('id') in rules:
            found.setdefault(r['id'], dict(r, how=str(r.get('how') or '')))
    return list(found.values())[:MAX_PICKED], ''


def picked_prompt(req_ids, texts, links_of, code_of, cited, changes, file_hunks, intent):
    parts = ['## Requirements to judge', '']
    for rid in req_ids:
        parts += [texts[rid], '', 'Possible link, to check: ' + links_of[rid], '']
    parts += ['## Stated intent (commit messages of the MR)', '', intent or '(none)', '', '## The change', '',
              changed_code(changes, file_hunks), '## The code the requirements cite, AFTER the change', '']
    size = 0
    for key in dict.fromkeys(k for rid in req_ids for k in code_of[rid]):
        text = cited.get(key, '')[:6000]
        if text and size + len(text) < 60000:
            parts += ['### `%s`' % key, '```', text, '```', '']
            size += len(text)
    return '\n'.join(parts)


def read_with(group, changes, pieces, cited=()):
    """What a change is not to be read without: [the parts of the same diff that it names or that name it], {key: code}
    of the classes of its file that it is written on, left as they were. `pieces`: change -> the class bodies of its file."""
    words = lambda ch: set(re.findall(r'\w+', snippet(ch.head_src, ch.new) or snippet(ch.base_src, ch.old)))      # noqa: E731
    name = lambda ch: ch.key.rpartition('::')[2]       # noqa: E731
    keys = {c.key for c in group}
    said = set().union(*[words(c) for c in group], *[re.findall(r'\w+', text) for text in cited])
    own = {part for c in group for part in (name(c).split('.')[0], name(c).rpartition('.')[2])} - work_builders()
    others = [c for c in changes if c.key not in keys and (name(c).rpartition('.')[2] in said or own & words(c))]
    parents = {}
    for c in group:
        for parent in drift_reach.parents(c.head_src, name(c).split('.')[0]):
            for s in pieces(c):
                if s.name == parent and s.key not in keys:
                    parents[s.key] = snippet(c.head_src, s)
    return others[:MAX_BESIDE], parents


def work_builders():
    """Names every class has: they link nothing."""
    from behaviour_work import BUILDERS
    return BUILDERS


def beside_prompt(others, parents, file_hunks):
    parts = []
    for ch in others:
        hunks = group_hunks(ch, file_hunks) if ch.old is not None and ch.new is not None else []
        code = '\n'.join(hunks) or snippet(ch.head_src, ch.new) or snippet(ch.base_src, ch.old)
        parts += ['## Also in this change: `%s` — %s' % (ch.key, ch.status), '```diff' if hunks else '```', code[:3000], '```', '']
    for key, code in parents.items():
        parts += ['## Not changed, for reading: `%s`' % key, '```', code[:3000], '```', '']
    return '\n' + '\n'.join(parts) if parts else ''


def code_at(repo, head, keys):
    """{key: its code} at a revision."""
    out, files = {}, {}
    for key in keys:
        path, _, name = key.partition('::')
        if path not in files:
            source = sl.read_at(repo, head, path)
            files[path] = source, {s.name: s for s in sl.parse_source(path, source)} if source else {}
        source, symbols = files[path]
        out[key] = snippet(source, symbols.get(name))
    return out


class VerdictCache:
    """Verdicts already paid for, keyed by what they were judged on.

    The key is the requirement text and the behaviour fingerprints (AST
    without docstrings) of the changed symbols BEFORE and AFTER, plus the
    judge version. A branch pushed again, or rebased without touching these
    symbols, asks the model nothing. "uncertain" is never cached: it may
    only mean the model was unreachable.
    """

    def __init__(self, path):
        self.path = path
        self.data = {}
        self.hits = 0
        if path and os.path.exists(path):
            with open(path, encoding='utf-8') as fh:
                self.data = json.load(fh)

    @staticmethod
    def key(rid, text, changes, through=()):
        payload = [JUDGE_VERSION, rid, text] + sorted(
            [c.key, c.old.norm if c.old is not None else '',
             c.new.norm if c.new is not None else ''] for c in changes) + list(through)
        return hashlib.sha256(json.dumps(payload).encode()).hexdigest()

    def get(self, key):
        hit = self.data.get(key)
        if hit:
            self.hits += 1
        return hit

    def put(self, key, result):
        if result.get('verdict') in ('compliant', 'drift'):
            self.data[key] = result

    def save(self):
        if not self.path:
            return
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        with open(self.path, 'w', encoding='utf-8') as fh:
            json.dump(self.data, fh, ensure_ascii=False)


def unlinked_prompt(module, changes, file_hunks, intent):
    parts = ['## Module `%s`' % module, '',
             '## Stated intent (commit messages of the MR)', '',
             intent or '(none)', '']
    for ch in changes:
        parts.append('## `%s` — %s (%s)' % (ch.key, ch.status, ch.kind))
        if ch.new is not None:
            parts += ['```', snippet(ch.head_src, ch.new)[:4000], '```']
        else:
            parts += ['(removed)', '```', snippet(ch.base_src, ch.old)[:2000], '```']
        hunks = group_hunks(ch, file_hunks)
        if hunks:
            parts += ['```diff', '\n'.join(hunks)[:3000], '```']
        parts.append('')
    return '\n'.join(parts)


def by_tests(paths, links, touched_reqs):
    """Verdicts the test results settle, without a model.

    - a linked test failed: drift, a violation until the author changes the
      test and the spec together (then the test passes and the model judges);
    - the requirement is confirmed (a test states its rule), every linked test
      ran and passed, and the diff changed none of them: compliant.
    Anything else (no test, a test not run, a test changed or skipped) is
    left to the model."""
    if not paths or not touched_reqs:
        return {}
    import entries as en
    import test_results
    outcomes = test_results.match(test_results.read(paths, en.load_pack(sl.PROJECT.profile)),
                                  links['tests'].keys())
    tests_of = {}
    for key, rids in links['tests'].items():
        for rid in rids:
            tests_of.setdefault(rid, []).append(key)
    out = {}
    for rid, chs in touched_reqs.items():
        tests = sorted(tests_of.get(rid, []))
        failed = [t for t in tests if outcomes.get(t) == 'failed']
        if failed:
            out[rid] = {'verdict': 'drift', 'nature': 'violation', 'amendment': None,
                        'justification': 'linked test(s) fail: %s' % ', '.join(
                            '`%s`' % t.split('::')[-1] for t in failed)}
            continue
        changed_tests = {c.key for c in chs if c.kind == 'test'}
        status = (links['requirements'].get(rid) or {}).get('status')
        if tests and status == 'confirmed' and not changed_tests and \
                all(outcomes.get(t) == 'passed' for t in tests):
            out[rid] = {'verdict': 'compliant', 'amendment': None,
                        'justification': 'linked test(s) pass: %s' % ', '.join(
                            '`%s`' % t.split('::')[-1] for t in tests)}
    return out


def safe_name(text):
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', text)[:120]


# ---------------------------------------------------------------------------
# Amendments
# ---------------------------------------------------------------------------

def _capability_dir(links, rid):
    """`<module>/<capability>` of a requirement, as its spec sits under openspec/specs/."""
    spec = (links['requirements'].get(rid) or {}).get('spec') or ''
    parts = spec.replace('\\', '/').split('/')
    if 'specs' in parts and parts[-1] == 'spec.md':
        return '/'.join(parts[parts.index('specs') + 1:-1])
    return rid.split('.')[0]


def _number_new(markdown, module, taken):
    """Give a `<module>.<capability>.NEW` requirement the next free number of
    its capability; returns (capability dir, markdown)."""
    m = re.search(r'`(%s)\.(\w+)\.NEW`' % re.escape(module), markdown)
    cap = m.group(2) if m else 'unsorted'
    key = '%s/%s' % (module, cap)
    if key not in taken:
        taken[key] = 0
        path = sl.PROJECT.openspec('specs', module, cap, 'spec.md')
        if os.path.exists(path):
            with open(path, encoding='utf-8') as fh:
                nums = re.findall(r'`%s\.%s\.(\d+)`' % (re.escape(module), re.escape(cap)), fh.read())
            taken[key] = max([int(n) for n in nums] or [0])
    taken[key] += 1
    if m:
        markdown = markdown.replace(m.group(0), '`%s.%s.%03d`' % (module, cap, taken[key]))
    return key, markdown


def write_amendments(repo, change_id, branch, modified, added, root, links=None):
    """OpenSpec change folder for the spec changes the diff calls for:
    proposal.md and one delta per capability, specs/<module>/<capability>/spec.md
    (## MODIFIED / ## ADDED Requirements), in the layout `openspec archive`
    merges without a model. A violation is a code fix, not a spec change: it
    stays in the report. Returns the folder, or None when no delta is left."""
    import shutil
    import links as openspec_links
    links = links or {'requirements': {}}
    apart = openspec_links.load(sl.PROJECT.openspec())
    deltas = {}
    why = []
    for item in modified:
        if item.get('nature') != 'evolution' or not item.get('markdown'):
            continue
        cap = _capability_dir(links, item['id'])
        markdown = item['markdown']
        if cap in apart:        # a spec of OpenSpec takes no id nor anchor (links.py)
            markdown = openspec_links.plain(markdown)
        deltas.setdefault(cap, {'MODIFIED': [], 'ADDED': []})['MODIFIED'].append(markdown)
        why.append('- `%s` (evolution) — %s' % (item['id'], item['justification']))
    taken = {}
    for item in added:
        if not item.get('markdown'):
            continue
        cap, markdown = _number_new(item['markdown'], item['module'], taken)
        if apart:
            name = cap.split('/', 1)[1]
            cap = openspec_links.key_of(sl.PROJECT.openspec(), item['module'], name) or name.replace('_', '-')
            markdown = openspec_links.plain(markdown)
        deltas.setdefault(cap, {'MODIFIED': [], 'ADDED': []})['ADDED'].append(markdown)
        why.append('- new behaviour `%s` — %s' % (item['symbol'], item['justification']))
    base_dir = os.path.join(sl.PROJECT.spec_root, root, change_id)
    if os.path.isdir(os.path.join(base_dir, 'specs')):
        shutil.rmtree(os.path.join(base_dir, 'specs'))       # deltas of an earlier run
    if not deltas:
        if os.path.exists(os.path.join(base_dir, 'proposal.md')):
            os.remove(os.path.join(base_dir, 'proposal.md'))
            if os.path.exists(os.path.join(base_dir, '.gitignore')):
                os.remove(os.path.join(base_dir, '.gitignore'))
            if not os.listdir(base_dir):
                os.rmdir(base_dir)
        return None
    lines = ['# Spec amendments — `%s`' % change_id, '',
             'Proposed by `diloom drift` for branch `%s`: the code changed a '
             'specified behaviour on purpose, or added one. Review the deltas '
             'under `specs/`; accept them with `openspec archive %s` (merged '
             'into the specs, no model needed), or fix the code instead.' % (
                 branch, change_id), '',
             '## Why', ''] + why + ['', '## What Changes', '']
    for cap, delta in sorted(deltas.items()):
        lines.append('- `%s`: %d requirement(s) modified, %d added' % (
            cap, len(delta['MODIFIED']), len(delta['ADDED'])))
        spec_dir = os.path.join(base_dir, 'specs', *cap.split('/'))
        os.makedirs(spec_dir, exist_ok=True)
        body = []
        for section in ('MODIFIED', 'ADDED'):
            if delta[section]:
                body += ['## %s Requirements' % section, '']
                body += [md.strip() + '\n' for md in delta[section]]
        with open(os.path.join(spec_dir, 'spec.md'), 'w', encoding='utf-8') as fh:
            fh.write('\n'.join(body).rstrip() + '\n')
    with open(os.path.join(base_dir, 'proposal.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')
    # written again by each check: git leaves this folder out, not the changes people write with OpenSpec
    with open(os.path.join(base_dir, '.gitignore'), 'w', encoding='utf-8') as fh:
        fh.write('*\n')
    return sl.relpath(base_dir, repo)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

ICONS = {'compliant': '✅', 'drift': '❌', 'uncertain': '❔'}


def verdict_text(r):
    nature = ' (%s)' % r['nature'] if r['verdict'] == 'drift' and r['nature'] else ''
    return r['verdict'] + (' (tests)' if r['by_tests'] else '') + nature


def reached_text(held, unsettled, unread, said='written on code that goes through this change'):
    """One sentence on the requirements read because their code goes through the change."""
    total = held + len(unsettled)
    if not total and not unread:
        return ''
    return '%d requirement(s) %s%s%s.' % (
        total, said, ': %s' % ', '.join(t for t in (held and '%d still hold(s)' % held, unsettled and '%d not settled (%s)' % (
            len(unsettled), ', '.join(['`%s`' % rid for rid in unsettled[:8]] + ['...'] * (len(unsettled) > 8)))) if t) if total else '',
        '; %d more not read' % unread if unread else '')


def reason_text(r):
    through = '`%s` changed: ' % r['through'][0].partition('::')[2] if r.get('through') else 'no call leads to it: ' if r.get('link') else ''
    return through + ' '.join(r['justification'].split()) + (' (%s)' % ', '.join(r['lines']) if r['lines'] else '')


def terminal_text(headline, results, sections, footer, width=100, color=False):
    """The report for a terminal: what drifted first, with its reason, then what is unclear, then what holds."""
    paint = (lambda c, t: '\033[%sm%s\033[0m' % (c, t)) if color else (lambda c, t: t)

    def wrap(text, indent, hanging=None):
        return textwrap.wrap(text, max(width, 40), initial_indent=indent, break_long_words=False, break_on_hyphens=False,
                             subsequent_indent=indent if hanging is None else hanging)

    lines = []
    if headline:
        code = '1;31' if any(r['verdict'] == 'drift' for r in results) else '1'
        lines += [paint(code, line) for line in wrap(headline, '')] + ['']
    ids = max([len(r['id']) for r in results], default=0)
    titles = max([len(r['title']) for r in results], default=0)
    verdicts = max([len(verdict_text(r)) for r in results], default=0)
    aligned = 3 + ids + 2 + titles + 2 + verdicts <= width      # the icon takes two columns
    order = ['drift', 'uncertain', 'compliant']
    for r in sorted(results, key=lambda r: (order.index(r['verdict']), r['id'])):
        verdict = paint({'drift': '1;31', 'uncertain': '1;33', 'compliant': '32'}[r['verdict']], verdict_text(r))
        if aligned:
            lines.append('%s %s  %s  %s' % (ICONS[r['verdict']], r['id'].ljust(ids), r['title'].ljust(titles), verdict))
        else:
            lines.append('%s %s  %s' % (ICONS[r['verdict']], r['id'], verdict))
            lines += wrap(r['title'], '   ')
        if r['verdict'] != 'compliant' and reason_text(r):
            lines += wrap(reason_text(r), '   ')
    if results:
        lines.append('')
    for title, items in sections:
        lines.append(paint('1', title))
        for item in items[:10]:
            lines += wrap(item, '  ', '    ')
        if len(items) > 10:
            lines.append('  and %d more, in the report' % (len(items) - 10))
        lines.append('')
    return '\n'.join(lines + [paint('2', line) for text in footer for line in wrap(text, '')])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    parser.add_argument('--base')
    parser.add_argument('--head', default='HEAD')
    parser.add_argument('--staged', action='store_true',
                        help='judge the staged changes (git index) against HEAD, before a commit')
    parser.add_argument('--report', default='spec-drift-report.md')
    parser.add_argument('--json', help='machine-readable results')
    parser.add_argument('--changes-root', default='openspec/changes')
    parser.add_argument('--post', action='store_true')
    parser.add_argument('--no-llm', action='store_true')
    parser.add_argument('--dump-prompts')
    parser.add_argument('--answers')
    parser.add_argument('--delegate', action='store_true',
                        help='write the model requests for the coding assistant (see `diloom next`)')
    parser.add_argument('--collect', action='store_true',
                        help='read the answers the assistant wrote after --delegate')
    parser.add_argument('--workers', type=int, default=6)
    parser.add_argument('--cache', default=os.environ.get('SPEC_DRIFT_CACHE'),
                        help='verdict cache file, kept between pipelines')
    parser.add_argument('--tests', action='append',
                        default=[os.environ['SPEC_DRIFT_TESTS']] if os.environ.get('SPEC_DRIFT_TESTS') else [],
                        help='test results of a run on the code being checked: JUnit XML or a log '
                             'the pack reads (Odoo); repeatable, globs allowed (env SPEC_DRIFT_TESTS)')
    parser.add_argument('--require-mr', action='store_true',
                        help='call the model only when the branch has an open MR/PR')
    args = parser.parse_args(argv)
    repo = sl.configure(os.path.abspath(args.repo), args.spec_root).code_root
    started = time.time()

    links = sl.load_links(repo)
    if not links:
        print('openspec/graph.json missing: nothing to check')
        return 0
    if args.staged:
        head = sl.STAGED
        base = sl.git(repo, 'rev-parse', args.base or 'HEAD').strip()
        intent = os.environ.get('SPEC_DRIFT_INTENT', '(staged changes, not committed yet)')
    else:
        head = sl.git(repo, 'rev-parse', args.head).strip()
        base = sl.git(repo, 'rev-parse', resolve_base(repo, head, args.base)).strip()
        intent = sl.git(repo, 'log', '--no-merges', '--format=- %s%n%b',
                        '%s..%s' % (base, head), check=False).strip()[:4000]
    branch = current_branch(repo)

    modules = set(links['modules'])
    beyond = []                 # the changes of code out of the units
    changes, spec_files, other_files = analyse(repo, base, head, modules, beyond)
    beyond = [c for c in beyond if not c.cosmetic and c.kind != 'class']
    outside = '' if changes or spec_files or other_files else all_outside(repo, base, head)
    step = 'drift-staged' if args.staged else 'drift'
    if args.collect:
        import delegate
        args.answers = os.path.join(delegate.base(sl.PROJECT), 'answers', step)
    judge = Judge(args)
    judge.step = step
    deferred = ''
    if args.require_mr and judge.enabled and not args.answers:
        review = forge.find_review(repo)
        if review == '':
            judge.enabled = False
            deferred = ('No open merge request for this branch: the model is not '
                        'called, verdicts are deferred until one is opened.')
    cache = VerdictCache(args.cache)

    behavioural = [c for c in changes if not c.cosmetic and c.kind != 'class']
    cosmetic = [c for c in changes if c.cosmetic]
    file_hunks = {}
    for path in {c.path for c in behavioural + beyond}:
        first = next(c for c in behavioural + beyond if c.path == path)
        old_path = first.old.path if first.old is not None else path
        file_hunks[path] = file_hunks_with_text(repo, base, head, path, old_path)

    # Requirements touched, through their code anchors or their tests.
    touched_reqs = {}
    unlinked = []
    test_changes = []
    for ch in behavioural:
        ids = list(dict.fromkeys(drift_reach.cited_by(links['code'], ch.key) + links['tests'].get(ch.key, [])))
        if ch.kind == 'test':
            test_changes.append((ch, ids))
            for rid in ids:
                touched_reqs.setdefault(rid, []).append(ch)
            continue
        if ids:
            for rid in ids:
                touched_reqs.setdefault(rid, []).append(ch)
        else:
            unlinked.append(ch)

    direct = set(touched_reqs)
    moving = [c for c in behavioural if c.kind != 'test'] + beyond
    ways, unread = drift_reach.reached(repo, moving, links['code'], sl.PROJECT.profile, direct)
    by_key = {c.key: c for c in moving}
    for rid, way in ways.items():
        touched_reqs[rid] = [by_key[way[0]]]
    cited = code_at(repo, head, {k for way in ways.values() for k in way[1:]})
    spec_cache = {}

    def req_text(rid):
        meta = links['requirements'][rid]
        path = os.path.join(repo, meta['spec'])
        if path not in spec_cache:
            spec_cache[path] = {r['id']: r for r in sl.parse_spec(path)}
        return spec_cache[path].get(rid, {}).get('text', meta['title'])

    chosen, not_chosen = pick(judge, cache, moving, rule_lines(links['requirements'], req_text, touched_reqs), file_hunks, intent)
    picked = {r['id']: r['how'] for r in chosen}
    settled = {r['id']: r for r in chosen if args.collect and r.get('verdict') in VERDICT_ALIASES}
    code_of = {rid: [k for k, ids in links['code'].items() if rid in ids] for rid in picked}
    picked_code = code_at(repo, head, {k for keys in code_of.values() for k in keys})
    for rid in picked:
        touched_reqs[rid] = moving
    texts = {rid: req_text(rid) for rid in touched_reqs}
    bodies = {}

    def pieces(ch):
        if ch.path not in bodies:
            source = ch.head_src or ''
            bodies[ch.path] = drift_reach.beside(ch.path, source, sl.parse_source(ch.path, source)) if source else []
        return bodies[ch.path]

    decided = by_tests(args.tests, links, touched_reqs)
    cached, groups = {}, {}
    by_reach = sorted(ways, key=lambda rid: (ways[rid][0], len(ways[rid]), rid))
    for rid, chs in sorted(touched_reqs.items()):
        if rid in decided or rid in picked:
            continue
        on_the_way = [cited[k] for k in ways[rid][1:]] if rid in ways else []
        others, parents = read_with(chs, moving, pieces, on_the_way)
        key = VerdictCache.key(rid, texts[rid], chs, on_the_way + sorted((c.new or c.old).norm for c in others) + sorted(parents.values()))
        hit = cache.get(key)
        if hit:
            cached[rid] = hit
            continue
        signature = ('reached', by_reach.index(rid) // 10) if rid in ways else tuple(sorted(c.key for c in chs))
        groups.setdefault(signature, {'changes': chs, 'reqs': [], 'keys': {}})
        groups[signature]['changes'] = list({c.key: c for c in groups[signature]['changes'] + chs}.values())
        groups[signature].setdefault('others', {}).update({c.key: c for c in others})
        groups[signature].setdefault('parents', {}).update(parents)
        groups[signature]['reqs'].append(rid)
        groups[signature]['keys'][rid] = key
    jobs = []
    for signature, group in sorted(groups.items(), key=str):
        judged = {c.key for c in group['changes']}
        aside = beside_prompt([c for k, c in group['others'].items() if k not in judged], group['parents'], file_hunks)
        if signature[0] == 'reached':
            group['name'] = 'reached-%s' % hashlib.sha1('|'.join(group['reqs']).encode()).hexdigest()[:10]
            jobs.append(('grp', signature, group['name'], SYSTEM_REACHED, reached_prompt(
                group['reqs'], texts, ways, group['changes'], cited, file_hunks, intent) + aside))
            continue
        name = 'grp-' + hashlib.sha1('|'.join(signature).encode()).hexdigest()[:10]
        group['name'] = name
        jobs.append(('grp', signature, name, SYSTEM_JUDGE,
                     group_prompt(group['reqs'], texts, group['changes'], file_hunks, intent) + aside))
    keys = {rid: VerdictCache.key(rid, texts[rid], moving, [picked_code[k] for k in code_of[rid]])
            for rid in picked if rid not in decided and rid not in settled}
    cached.update({rid: hit for rid, hit in ((rid, cache.get(k)) for rid, k in keys.items()) if hit})
    reqs = [rid for rid in keys if rid not in cached]
    if reqs:
        groups[('picked',)] = {'changes': moving, 'reqs': reqs, 'name': 'picked', 'keys': keys}
        jobs.append(('grp', ('picked',), 'picked', SYSTEM_PICKED, picked_prompt(
            reqs, texts, picked, code_of, picked_code, moving, file_hunks, intent)))
    unlinked_by_module = {}
    for ch in unlinked:
        if ch.kind in ('field',) and ch.status == 'modified' and ch.new and \
                ch.new.info.get('type') == (ch.old.info.get('type') if ch.old else None) \
                and set(ch.new.info) <= {'model', 'type', 'args', 'help', 'string'}:
            continue  # label/help only on an unlinked field: not behaviour
        unlinked_by_module.setdefault(ch.module, []).append(ch)
    for module, chs in sorted(unlinked_by_module.items()):
        jobs.append(('new', module, 'new-' + safe_name(module), SYSTEM_UNLINKED,
                     unlinked_prompt(module, chs, file_hunks, intent)))

    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(judge.ask, name, system, prompt): (kind, key)
                   for kind, key, name, system, prompt in jobs}
        for fut in concurrent.futures.as_completed(futures):
            results[futures[fut]] = fut.result()

    per_req = dict(cached, **settled)
    per_req.update(decided)
    for signature, group in groups.items():
        answer = results.get(('grp', signature), {}) or {}
        found = {v.get('id'): v for v in answer.get('verdicts', []) if isinstance(v, dict)}
        for rid in group['reqs']:
            res = found.get(rid) or {'verdict': 'uncertain', 'justification':
                                     answer.get('justification', 'no verdict returned')}
            res = dict(res, verdict=VERDICT_ALIASES.get(res.get('verdict'), 'uncertain'))
            per_req[rid] = res
            cache.put(group['keys'][rid], res)
    cache.save()

    req_results = []
    for rid in sorted(touched_reqs):
        res = per_req.get(rid, {})
        verdict = VERDICT_ALIASES.get(res.get('verdict'), 'uncertain')
        req_results.append({
            'id': rid, 'module': rid.split('.')[0],
            'title': links['requirements'][rid]['title'],
            'verdict': verdict, 'nature': res.get('nature'),
            'justification': res.get('justification', ''),
            'lines': res.get('lines') or res.get('lignes') or [],
            'markdown': (res.get('amendment') or res.get('amendement'))
            if verdict == 'drift' else None,
            'symbols': [c.key for c in touched_reqs[rid]],
            'cached': rid in cached,
            'by_tests': rid in decided,
            **({'through': ways[rid]} if rid in ways else {'link': picked[rid]} if rid in picked else {}),
        })
    # the requirements written elsewhere: only what the change breaks is shown one by one
    far = [r for r in req_results if 'through' in r or 'link' in r]
    held = [r for r in far if r['verdict'] == 'compliant']
    shown = [r for r in req_results if r not in far or r['verdict'] == 'drift']
    elsewhere = ' '.join(text for text in (reached_text(
        sum(way in r for r in held), [r['id'] for r in far if way in r and r['verdict'] == 'uncertain'], more, said) for way, more, said in (
            ('through', unread, 'written on code that goes through this change'),
            ('link', 0, 'that no call leads to, read because the model saw a possible link'))) if text)
    if not_chosen:
        elsewhere = (elsewhere + ' The other requirements were not searched for a link: %s.' % not_chosen.rstrip('.')).strip()
    covered = {way[0].partition('::')[0] for way in ways.values()}
    uncovered = sorted({c.path for c in beyond} - covered)
    added = []
    for module, chs in sorted(unlinked_by_module.items()):
        res = results.get(('new', module), {})
        for item in res.get('items', []) or []:
            observable = item.get('observable', item.get('comportement'))
            markdown = item.get('requirement') or item.get('exigence')
            if observable and markdown:
                added.append({'module': module,
                              'symbol': item.get('symbol') or item.get('symbole', ''),
                              'justification': item.get('justification', ''),
                              'markdown': markdown})

    drifts = [r for r in req_results if r['verdict'] == 'drift']

    # Journeys these requirements sit on, in business wording.
    journeys_md, journeys = '', {}
    graph = sl.load_graph(repo)
    if graph and touched_reqs:
        import graph_query
        view = graph_query.GraphView(graph)
        journeys = view.journeys_of(list(touched_reqs))
        journeys_md = view.journeys_markdown(
            journeys, flagged={r['id'] for r in drifts})
    change_id = 'drift-' + safe_name(branch or head[:10]).lower().replace('.', '-')
    proposal = write_amendments(repo, change_id, branch, drifts, added,
                                args.changes_root, links)

    # Hygiene, limited to the modules this diff touches.
    touched_modules = {c.module for c in changes}
    untested = [rid for rid in links['untested_requirements']
                if rid.split('.')[0] in touched_modules and rid in direct]
    new_orphans = [c.key for c in behavioural if c.kind == 'test'
                   and c.status == 'added' and not links['tests'].get(c.key)]
    lost_anchors = [c.key for c in changes if c.status == 'removed'
                    and (links['code'].get(c.key) or links['tests'].get(c.key))]

    elapsed = time.time() - started
    out = [MARKER, '## Spec drift check', '',
           'Base `%s` → `%s` · %d changed symbol(s) in specified modules%s, '
           '%d without behavioural effect · %d requirement(s) touched · '
           '%d decided by tests · %d model call(s), %d cached verdict(s) · %.0f s' % (
               base[:10], head[:10], len(changes), ' and %d in other files' % len(beyond) if beyond else '', len(cosmetic),
               len(touched_reqs), len(decided), judge.calls, cache.hits, elapsed), '']
    if outside:
        out += [outside, '']
    if drifts:
        todo = 'Fix the code, or accept the amendments proposed in `%s` (`openspec archive`).' % proposal \
            if proposal else 'Fix the code.'
        out += ['**%d drift(s)** — the code no longer meets the spec. %s' % (len(drifts), todo), '']
    if shown:
        out += ['| | Requirement | Verdict | Justification |', '|---|---|---|---|']
        for r in shown:
            out.append('| %s | `%s` %s | %s | %s |' % (
                ICONS[r['verdict']], r['id'], r['title'], verdict_text(r), reason_text(r).replace('|', '\\|')))
        out.append('')
    if elsewhere:
        out += [elsewhere, '']
    if journeys_md:
        out += ['### User journeys affected (%d)' % len(journeys), '',
                journeys_md, '']
    if added:
        out += ['### New behaviour without a requirement (%d)' % len(added), '']
        out += ['- `%s` — %s' % (a['symbol'], a['justification']) for a in added]
        out += ['', 'Requirements proposed in `%s`.' % proposal, '']
    rest = [c for c in unlinked if c.module in unlinked_by_module and not any(
        a['symbol'] == c.key for a in added)]
    if rest:
        out += ['### Changed code with no linked requirement (%d)' % len(rest), '']
        out += ['- `%s` (%s, %s)' % (c.key, c.kind, c.status) for c in rest[:40]]
        out.append('')
    if uncovered:
        out += ['### Changed files no requirement is reached from (%d)' % len(uncovered), '']
        out += ['- `%s`' % p for p in uncovered[:40]]
        out.append('')
    if lost_anchors:
        out += ['### Removed anchors (%d)' % len(lost_anchors), '',
                'These symbols carried a requirement or a linked test:', '']
        out += ['- `%s` → %s' % (k, ', '.join(links['code'].get(k, [])
                                             + links['tests'].get(k, [])))
                for k in lost_anchors]
        out.append('')
    if untested or new_orphans:
        out += ['### Tests', '']
        out += ['- touched requirement without a test: `%s`' % rid for rid in untested]
        out += ['- new test linked to no requirement: `%s`' % k
                for k in new_orphans]
        out.append('')
    if cosmetic:
        out += ['<details><summary>%d change(s) without effect on the '
                'behaviour (docstrings, comments, formatting)'
                '</summary>' % len(cosmetic), '']
        out += ['- `%s`' % c.key for c in cosmetic]
        out += ['', '</details>', '']
    if spec_files:
        out += ['Spec files changed by the MR: ' + ', '.join(
            '`%s`' % p for p in spec_files), '']
    if deferred:
        out += ['_%s_' % deferred, '']
    elif not judge.enabled:
        out += ['_No model configured: verdicts are "uncertain"._', '']
    report = '\n'.join(out)
    with open(args.report, 'w', encoding='utf-8') as fh:
        fh.write(report + '\n')
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as fh:
            json.dump({'base': base, 'head': head, 'elapsed': elapsed,
                       'calls': judge.calls,
                       'changes': [{'key': c.key, 'status': c.status,
                                    'kind': c.kind, 'cosmetic': c.cosmetic}
                                   for c in changes],
                       'requirements': req_results, 'added': added,
                       'unlinked': [c.key for c in unlinked],
                       'lost_anchors': lost_anchors, 'proposal': proposal,
                       'journeys': journeys, 'cached': cache.hits,
                       'decided_by_tests': len(decided),
                       'groups': len(groups)},
                      fh, ensure_ascii=False, indent=1)
    if args.delegate:
        import delegate
        if judge.delegated:
            collect = 'diloom drift --collect%s%s%s%s' % (
                ' --staged' if args.staged else '', ' --base %s' % args.base if args.base else '',
                ''.join(' --tests %s' % t for t in args.tests if t != os.environ.get('SPEC_DRIFT_TESTS')),
                ' --report %s' % args.report)
            delegate.register(sl.PROJECT, step, judge.delegated, collect,
                              'drift verdicts for %d requirement group(s)' % len(judge.delegated))
            print('%d request(s) written for the coding assistant; see `diloom next`, then run: %s'
                  % (len(judge.delegated), collect))
        else:
            print(outside.replace('`', '') or 'no model request needed (no behavioural change touches a requirement, or all cached)')
        return 0
    if args.collect:
        import delegate
        delegate.clear(sl.PROJECT, step)
    if sys.stdout.isatty():
        unclear = [r for r in shown if r['verdict'] == 'uncertain']
        if drifts:
            headline = '%d drift(s) — the code no longer meets the spec. %s' % (len(drifts), todo.replace('`', ''))
        elif unclear:
            headline = 'No drift found, %d requirement(s) to check by hand.' % len(unclear)
        elif shown or held:
            headline = 'No drift: the code still does what the %d requirement(s) say.' % len(shown + held)
        elif outside:
            headline = outside.replace('`', '')
        else:
            headline = 'No requirement is written on the code this change touches.'
        sections = [
            ('Journeys affected', [view.title(j) for j in sorted(journeys, key=view.title)] if journeys else []),
            ('New behaviour without a requirement%s' % (', proposed in %s' % proposal if proposal else ''),
             ['%s — %s' % (a['symbol'], a['justification']) for a in added]),
            ('Changed code with no linked requirement', [c.key for c in rest]),
            ('Changed files no requirement is reached from', uncovered),
            ('Removed code that carried a requirement or a linked test',
             ['%s → %s' % (k, ', '.join(links['code'].get(k, []) + links['tests'].get(k, []))) for k in lost_anchors]),
            ('Touched requirements without a linked test', untested),
            ('New tests linked to no requirement', new_orphans)]
        footer = [elsewhere.replace('`', ''), deferred or ('' if judge.enabled else 'No model configured: verdicts are "uncertain".'),
                  '%d change(s) checked, %d model call(s), %.0f s. Full report: %s' % (
                      len(behavioural) + len(beyond), judge.calls, elapsed, args.report)]
        print(terminal_text(headline, shown, [s for s in sections if s[1]], [f for f in footer if f],
                            min(shutil.get_terminal_size().columns, 120), 'NO_COLOR' not in os.environ))
    else:
        print(report)
    if args.post:
        try:
            print(forge.post_report(report, MARKER, repo))
        except Exception as exc:  # a reporting failure must not hide drift
            print('could not post the report: %s' % exc)
    return 1 if drifts or lost_anchors else 0


if __name__ == '__main__':
    sys.exit(main())
