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
import forge  # noqa: E402
import spec_lib as sl  # noqa: E402

MARKER = '<!-- spec-drift-report -->'
# Verdicts, with the French ones earlier recorded answers may carry.
VERDICT_ALIASES = {'compliant': 'compliant', 'drift': 'drift',
                   'uncertain': 'uncertain', 'conforme': 'compliant',
                   'dérive': 'drift', 'incertain': 'uncertain'}

# Bumped whenever the judge prompt changes meaning: cached verdicts written
# under another version are ignored.
JUDGE_VERSION = 3

SYSTEM_JUDGE = """You review an Odoo repository for conformance.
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

SYSTEM_UNLINKED = """You review specifications on an Odoo repository.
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


def file_hunks_with_text(repo, base, head, path, old_path):
    """-U3 hunks of one file, as (new_start, new_len, text)."""
    paths = [old_path, path] if old_path != path else [path]
    raw = sl.git(repo, 'diff', '--no-color', '-U3', '-M', *sl.diff_args(base, head),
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


def analyse(repo, base, head, modules):
    diff = sl.git(repo, 'diff', '--no-color', '-U0', '-M', *sl.diff_args(base, head))
    files = sl.parse_diff(diff)
    changes, spec_files, other_files = [], [], []
    for path, meta in sorted(files.items()):
        if path.startswith('openspec/'):
            spec_files.append(path)
            continue
        if sl.module_of(path) not in modules:
            other_files.append(path)
            continue
        old_path = meta['old']
        base_src = sl.read_at(repo, base, old_path) if meta['status'] != 'A' else None
        head_src = sl.read_at(repo, head, path) if meta['status'] != 'D' else None
        base_syms = sl.parse_source(old_path, base_src) if base_src else []
        head_syms = sl.parse_source(path, head_src) if head_src else []
        if not base_syms and not head_syms:
            other_files.append(path)
            continue
        by_name_old = {s.name: s for s in base_syms}
        by_name_new = {s.name: s for s in head_syms}
        touched = {s.name for s in sl.touched_symbols(base_syms, meta['hunks'], 'old')}
        touched |= {s.name for s in sl.touched_symbols(head_syms, meta['hunks'], 'new')}
        for name in sorted(touched):
            # Cosmetic changes are kept too: reported, never judged.
            changes.append(Change('%s::%s' % (path, name), path,
                                  by_name_old.get(name), by_name_new.get(name),
                                  base_src, head_src))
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
        self.calls += 1
        try:
            return sl.ask_json(system, user, label='judge:%s' % name, task='judge')
        except sl.LLMUnavailable as exc:
            return {'verdict': 'uncertain', 'justification': str(exc)}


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
        if ch.new is not None:
            parts += ['### AFTER', '```', snippet(ch.head_src, ch.new), '```']
        else:
            parts += ['### BEFORE (removed)', '```', snippet(ch.base_src, ch.old), '```']
        hunks = [text for ns, nl, text in file_hunks.get(ch.path, [])
                 if ch.new is None or (ns <= ch.new.end and ch.new.start <= ns + nl)]
        if hunks and ch.old is not None and ch.new is not None:
            parts += ['### Diff', '```diff', '\n'.join(hunks)[:6000], '```']
        parts.append('')
    return '\n'.join(parts)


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
    def key(rid, text, changes):
        payload = [JUDGE_VERSION, rid, text] + sorted(
            [c.key, c.old.norm if c.old is not None else '',
             c.new.norm if c.new is not None else ''] for c in changes)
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
        hunks = [text for ns, nl, text in file_hunks.get(ch.path, [])
                 if ch.new is None or (ns <= ch.new.end and ch.new.start <= ns + nl)]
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
    return os.path.relpath(base_dir, repo)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

ICONS = {'compliant': '✅', 'drift': '❌', 'uncertain': '❔'}


def verdict_text(r):
    nature = ' (%s)' % r['nature'] if r['verdict'] == 'drift' and r['nature'] else ''
    return r['verdict'] + (' (tests)' if r['by_tests'] else '') + nature


def reason_text(r):
    return ' '.join(r['justification'].split()) + (' (%s)' % ', '.join(r['lines']) if r['lines'] else '')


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
    changes, spec_files, other_files = analyse(repo, base, head, modules)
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
    for path in {c.path for c in behavioural}:
        first = next(c for c in behavioural if c.path == path)
        old_path = first.old.path if first.old is not None else path
        file_hunks[path] = file_hunks_with_text(repo, base, head, path, old_path)

    # Requirements touched, through their code anchors or their tests.
    touched_reqs = {}
    unlinked = []
    test_changes = []
    for ch in behavioural:
        ids = links['code'].get(ch.key, []) + links['tests'].get(ch.key, [])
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

    spec_cache = {}

    def req_text(rid):
        meta = links['requirements'][rid]
        path = os.path.join(repo, meta['spec'])
        if path not in spec_cache:
            spec_cache[path] = {r['id']: r for r in sl.parse_spec(path)}
        return spec_cache[path].get(rid, {}).get('text', meta['title'])

    texts = {rid: req_text(rid) for rid in touched_reqs}
    decided = by_tests(args.tests, links, touched_reqs)
    cached, groups = {}, {}
    for rid, chs in sorted(touched_reqs.items()):
        if rid in decided:
            continue
        key = VerdictCache.key(rid, texts[rid], chs)
        hit = cache.get(key)
        if hit:
            cached[rid] = hit
            continue
        signature = tuple(sorted(c.key for c in chs))
        groups.setdefault(signature, {'changes': chs, 'reqs': [], 'keys': {}})
        groups[signature]['reqs'].append(rid)
        groups[signature]['keys'][rid] = key
    jobs = []
    for signature, group in sorted(groups.items()):
        name = 'grp-' + hashlib.sha1('|'.join(signature).encode()).hexdigest()[:10]
        group['name'] = name
        jobs.append(('grp', signature, name, SYSTEM_JUDGE,
                     group_prompt(group['reqs'], texts, group['changes'],
                                  file_hunks, intent)))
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

    per_req = dict(cached)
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
        })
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
                if rid.split('.')[0] in touched_modules and rid in touched_reqs]
    new_orphans = [c.key for c in behavioural if c.kind == 'test'
                   and c.status == 'added' and not links['tests'].get(c.key)]
    lost_anchors = [c.key for c in changes if c.status == 'removed'
                    and (links['code'].get(c.key) or links['tests'].get(c.key))]

    elapsed = time.time() - started
    out = [MARKER, '## Spec drift check', '',
           'Base `%s` → `%s` · %d changed symbol(s) in specified modules, '
           '%d without behavioural effect · %d requirement(s) touched · '
           '%d decided by tests · %d model call(s), %d cached verdict(s) · %.0f s' % (
               base[:10], head[:10], len(changes), len(cosmetic),
               len(touched_reqs), len(decided), judge.calls, cache.hits, elapsed), '']
    if drifts:
        todo = 'Fix the code, or accept the amendments proposed in `%s` (`openspec archive`).' % proposal \
            if proposal else 'Fix the code.'
        out += ['**%d drift(s)** — the code no longer meets the spec. %s' % (len(drifts), todo), '']
    if req_results:
        out += ['| | Requirement | Verdict | Justification |', '|---|---|---|---|']
        for r in req_results:
            out.append('| %s | `%s` %s | %s | %s |' % (
                ICONS[r['verdict']], r['id'], r['title'], verdict_text(r), reason_text(r).replace('|', '\\|')))
        out.append('')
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
            print('no model request needed (no behavioural change touches a requirement, or all cached)')
        return 0
    if args.collect:
        import delegate
        delegate.clear(sl.PROJECT, step)
    if sys.stdout.isatty():
        unclear = [r for r in req_results if r['verdict'] == 'uncertain']
        if drifts:
            headline = '%d drift(s) — the code no longer meets the spec. %s' % (len(drifts), todo.replace('`', ''))
        elif unclear:
            headline = 'No drift found, %d requirement(s) to check by hand.' % len(unclear)
        elif req_results:
            headline = 'No drift: the code still does what the %d requirement(s) say.' % len(req_results)
        else:
            headline = 'No requirement is written on the code this change touches.'
        sections = [
            ('Journeys affected', [view.title(j) for j in sorted(journeys, key=view.title)] if journeys else []),
            ('New behaviour without a requirement%s' % (', proposed in %s' % proposal if proposal else ''),
             ['%s — %s' % (a['symbol'], a['justification']) for a in added]),
            ('Changed code with no linked requirement', [c.key for c in rest]),
            ('Removed code that carried a requirement or a linked test',
             ['%s → %s' % (k, ', '.join(links['code'].get(k, []) + links['tests'].get(k, []))) for k in lost_anchors]),
            ('Touched requirements without a linked test', untested),
            ('New tests linked to no requirement', new_orphans)]
        footer = [deferred or ('' if judge.enabled else 'No model configured: verdicts are "uncertain".'),
                  '%d change(s) checked, %d model call(s), %.0f s. Full report: %s' % (
                      len(behavioural), judge.calls, elapsed, args.report)]
        print(terminal_text(headline, req_results, [s for s in sections if s[1]], [f for f in footer if f],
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
