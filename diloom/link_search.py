"""The code and the tests a requirement of OpenSpec could be linked to (`diloom link`).

OpenSpec keeps the changes it archived: openspec/changes/archive/<date>-<name>/specs/<capability>/spec.md says
which requirements a change added or reworded. What git holds between the first commit of that change and its
archive is what was written for them. The candidates of a requirement are the functions and the tests of its unit
closest to its words, what its change wrote weighing more: a change also describes rules the code already held.

Without a model, the candidates are only shown. The coding assistant (`--delegate`, then `--collect`) or a model
(`--run`) chooses among them, never outside them; what it chose is a proposal until someone accepts it.
"""
import collections
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import links  # noqa: E402
import spec_lib as sl  # noqa: E402

STEP = 'link'
MAX_CODE, MAX_TESTS, SHOWN, MAX_BODY = 12, 12, 3, 1500
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}-')
WORD_RE = re.compile(r'[A-Z]?[a-z]+|[A-Z]+(?![a-z])')
# Words any requirement or any function holds: they bring nothing together.
COMMON = set('the and for that with when then given shall system from into this not are its has have was were each '
             'any all one two test tests self return none true false def import requirement scenario'.split())

SYSTEM_LINK = """You link the requirements of a product to the code that applies them and to the tests that prove them.
For each requirement you get its text and candidates: functions and tests, those the change that brought the requirement
wrote and those closest to its words. Keep a function only when the rule would no longer hold if that function changed: the place
where the rule is decided, not every function on the way. Keep a test only when its assertions check the outcome the
requirement states; a test that merely calls the code proves nothing. One to three functions are usual. A
requirement may keep no function when none of the candidates applies it, and no test. Use only the keys given for
that requirement.
Answer in JSON: {"links": {"<requirement id>": {"code": ["<key>", ...], "tests": ["<key>", ...]}}}."""


# ---------------------------------------------------------------------------
# what a change wrote
# ---------------------------------------------------------------------------

def changes_of(openspec, key):
    """[(folder, {titles})] of the changes archived on a spec, the last one first."""
    out, base = [], os.path.join(openspec, 'changes', 'archive')
    for name in sorted(os.listdir(base), reverse=True) if os.path.isdir(base) else []:
        path = os.path.join(base, name, 'specs', *key.split('/'), 'spec.md')
        if os.path.exists(path):
            with open(path, encoding='utf-8') as fh:
                titles = {m.group(1) for m in map(sl.REQ_RE.match, fh.read().split('\n')) if m}
            out.append((name, titles))
    return out


def span(project, folder):
    """(revision before the change, revision of its archive or None: the files as they are), or None when git
    does not hold the code and the specs together."""
    repo = project.code_root
    tops = {sl.git(root, 'rev-parse', '--show-toplevel', check=False).strip()
            for root in (repo, project.spec_root)}
    if len(tops) != 1 or not all(tops) or not sl.git(repo, 'rev-parse', '--verify', '-q', 'HEAD', check=False):
        return None
    archived = project.openspec('changes', 'archive', folder)
    opened = project.openspec('changes', DATE_RE.sub('', folder))

    def commits(*paths):
        return sl.git(repo, 'log', '--format=%H', '--', *paths, check=False).split()
    ends, all_ = commits(archived), commits(archived, opened)
    head = ends[-1] if ends else None
    if head in all_:        # a later change of the same name is another change
        all_ = all_[all_.index(head):]
    if not all_:
        return 'HEAD', None
    before = sl.git(repo, 'rev-parse', '--verify', '-q', all_[-1] + '^', check=False).strip()
    return before or sl.git(repo, 'hash-object', '-t', 'tree', os.devnull).strip(), head


def written(project, folder):
    """(keys of the functions and tests a change added or modified, files of code it wrote that no unit holds)."""
    between = span(project, folder)
    if not between:
        return set(), set()
    base, head = between
    repo, touched = project.code_root, []
    diff = sl.git(repo, 'diff', '--no-color', '--no-ext-diff', '--relative', '-U0', '-M', base,
                  *([head] if head else []), '--', '.', check=False)
    for path, meta in sl.parse_diff(diff).items():
        source = _source(repo, head, path)
        if meta['status'] != 'D' and source:
            touched += sl.touched_symbols(sl.parse_source(path, source), meta['hunks'], 'new')
    if not head:
        for path in sl.git(repo, 'ls-files', '--others', '--exclude-standard', check=False).splitlines():
            source = _source(repo, None, path)
            touched += [s for s in sl.parse_source(path, source) if s.kind != 'class'] if source else []
    return ({s.key for s in touched if project.unit_of(s.path)},
            {s.path for s in touched if not project.unit_of(s.path) and s.kind in ('function', 'method', 'test')})


def _source(repo, rev, path):
    """A file of the code root at a revision; the code root may be a folder of the repository."""
    return sl.read_at(repo, rev, './' + path if rev else path)


# ---------------------------------------------------------------------------
# the closest to the words of a requirement
# ---------------------------------------------------------------------------

def words(text):
    """The stems of a text or of the names of a code: cancelOrder, cancelled -> cancel, order."""
    out = set()
    for word in WORD_RE.findall(text):
        word = word.lower()
        if len(word) < 3 or word in COMMON:
            continue
        for end in ('ations', 'ation', 'ings', 'ing', 'led', 'ed', 'es', 's', 'e'):
            if word.endswith(end) and len(word) - len(end) >= 3:
                word = word[:-len(end)]
                break
        out.add(word[:-1] if len(word) > 4 and word[-1] == word[-2] else word)
    return out


def body(project, sym):
    try:
        with open(os.path.join(project.code_root, sym.path), encoding='utf-8', errors='replace') as fh:
            return '\n'.join(fh.read().split('\n')[sym.start - 1:sym.end])[:MAX_BODY]
    except OSError:
        return ''


class Search:
    """The symbols of a project, and what each requirement could be linked to."""

    def __init__(self, project):
        import prove
        self.project = project
        self.by_unit = {u: sl.module_symbols(project.code_root, u) for u in project.all_units()}
        symbols = [s for syms in self.by_unit.values() for s in syms]
        self.by_key = {s.key: s for s in symbols}
        self.by_code = prove.tests_of_code(project, symbols)
        self._written, self._words, self.strays = {}, {}, set()

    def written(self, folder):
        if folder not in self._written:
            keys, strays = written(self.project, folder)
            self._written[folder] = {k for k in keys if k in self.by_key}
            self.strays |= {p for p in strays if os.path.exists(os.path.join(self.project.code_root, p))}
        return self._written[folder]

    def is_test(self, sym):
        return sym.kind == 'test'

    def is_code(self, sym):
        return sym.kind not in ('test', 'class') and not self.project.is_test(sym.path)

    def ranked(self, said, keys):
        """[(score, key)]: a rare word weighs more, a word of the name more than one of the body."""
        for k in keys:
            if k not in self._words:
                sym = self.by_key[k]
                self._words[k] = (words(sym.name), words(body(self.project, sym)))
        seen = collections.Counter(w for k in keys for w in self._words[k][0] | self._words[k][1])
        out = []
        for k in keys:
            name, inside = self._words[k]
            score = sum((3 if w in name else 1) * math.log(1 + len(keys) / seen[w]) for w in said & (name | inside))
            out.append((round(score, 3), k))
        return sorted(out, key=lambda x: (-x[0], x[1]))

    def candidates(self, key, unit, req):
        """{'change', 'written', 'code', 'tests'} for a requirement as spec_lib.parse_spec gives it."""
        said = words(links.plain(req['text']))        # without its id: `shop.orders.002` is no word of the rule
        change = next((folder for folder, titles in changes_of(self.project.openspec(), key)
                       if req['title'] in titles and self.written(folder)), None)
        new = self.written(change) if change else set()

        def best(keys, near, most):
            """What the change wrote, or what calls the code found, counts double, even without a word shared."""
            scores = [(s * 2 + 0.1 if k in near else s, k) for s, k in self.ranked(said, keys | near)]
            return [k for s, k in sorted(scores, key=lambda x: (-x[0], x[1])) if s][:most]
        unit = self.by_unit.get(unit, [])
        code = best({s.key for s in unit if self.is_code(s)}, {k for k in new if self.is_code(self.by_key[k])}, MAX_CODE)
        # a test of a web application calls an address, not the function: the words find it
        calling = {t for k in code[:SHOWN] for t in self.by_code.get(k, []) if t in self.by_key}
        tests = best({s.key for s in unit if self.is_test(s)},
                     calling | {k for k in new if self.is_test(self.by_key[k])}, MAX_TESTS)
        return {'change': change, 'written': [k for k in code + tests if k in new], 'code': code, 'tests': tests}

    def unit_for(self, project, key, unit=None):
        """The unit of a new spec: as `links.unit_for`, else the only one its changes wrote code in."""
        known = links.unit_for(project, key, unit)
        if known:
            return known
        units = {project.unit_of(self.by_key[k].path) for folder, _t in changes_of(project.openspec(), key)
                 for k in self.written(folder) if self.is_code(self.by_key[k])}
        return units.pop() if len(units) == 1 else None


def waiting(project, search, ids=()):
    """[(item of links.state, requirement, candidates)] of the requirements to link or to check again."""
    out, specs = [], {}
    for item in links.state(project):
        if item['why'] not in ('unlinked', 'reworded') or (ids and item['id'] not in ids):
            continue
        path = os.path.join(project.spec_root, item['spec'])
        if path not in specs:
            specs[path] = {r['id']: r for r in sl.parse_spec(path)}
        req = specs[path][item['id']]
        found = search.candidates(links.where(path)[1], item['id'].split('.')[0], req)
        for name in ('code', 'tests'):      # what it is linked to today stays possible
            now = [project.anchor_key(item['id'].split('.')[0], k) for k in item[name]]
            found[name] = [k for k in now if k in search.by_key] + [k for k in found[name] if k not in now]
        out.append((item, req, found))
    return out


# ---------------------------------------------------------------------------
# chosen by the assistant or a model
# ---------------------------------------------------------------------------

def prompt(project, search, todo):
    out, shown = [SYSTEM_LINK, '', '## Requirements', ''], []
    for item, req, found in todo:
        out += ['### `%s`' % item['id'], links.plain(req['text']).replace('### Requirement: ', '', 1), '']
        for name, label in (('code', 'Functions'), ('tests', 'Tests')):
            out.append('%s: %s' % (label, ', '.join('`%s`' % k for k in found[name]) or 'none'))
            shown += [k for k in found[name] if k not in shown]
        out.append('')
    out += ['## Code', '']
    for k in shown:
        out += ['### `%s`' % k, '```', body(project, search.by_key[k]), '```', '']
    return '\n'.join(out)


def check_answer(todo, answer):
    """{id: (code, tests)} kept from an answer: only the candidates of each requirement, in their order."""
    got = answer.get('links') if isinstance(answer, dict) else None
    if not isinstance(got, dict):
        raise ValueError('no "links" object in the answer')
    out = {}
    for item, _req, found in todo:
        chosen = got.get(item['id'])
        if isinstance(chosen, dict):
            code, tests = ([k for k in found[n] if k in (chosen.get(n) or [])] for n in ('code', 'tests'))
            if code:
                out[item['id']] = (code, tests)
    return out


def keep(project, todo, answer):
    """Write what was chosen as proposals; [ids]."""
    import prove
    chosen = check_answer(todo, answer)
    for rid, (code, tests) in chosen.items():
        refs = [[prove.ref_of(project, rid.split('.')[0], k) for k in keys] for keys in (code, tests)]
        links.set_links(project, rid, *refs, reviewed=False)
    return list(chosen)


def choose(project, search, mode, ids=()):
    """--delegate, --collect or --run: exit code."""
    import delegate
    todo = waiting(project, search, ids)
    entry = delegate._load(project).get(STEP)
    if mode == 'collect':
        if not entry or not delegate.answered(project, entry['items'][0]):
            print('diloom link: no answer yet (see diloom next)')
            return 1
        try:
            answer = sl._extract_json(delegate.read_answer(project, entry['items'][0]))
            done = keep(project, todo, answer)
        except ValueError as exc:
            print('diloom link: %s refused: %s' % (entry['items'][0]['answer'], exc))
            return 1
        delegate.clear(project, STEP)
        os.remove(os.path.join(project.spec_root, entry['items'][0]['answer']))      # never read for another request
    else:
        todo = [t for t in todo if t[2]['code']]
        if not todo:
            print('nothing to choose from')
            return 0
        text = prompt(project, search, todo)
        if mode == 'delegate':
            item = delegate.write_request(project, STEP, 'links', text, 'json', 'link')
            stale = os.path.join(project.spec_root, item['answer'])
            if os.path.exists(stale):
                os.remove(stale)
            delegate.register(project, STEP, [item], 'diloom link --collect', 'code and tests of the requirements')
            print('request: %s -> answer %s, then: diloom link --collect' % (item['request'], item['answer']))
            return 0
        try:
            done = keep(project, todo, sl.ask_json('You link requirements to code. Answer in JSON only.', text,
                                                   label='link', task='link'))
        except (ValueError, sl.LLMUnavailable) as exc:
            print('diloom link: nothing proposed: %s' % exc)
            return 1
    print('%d of %d requirement%s linked, to accept' % (len(done), len(todo), '' if len(todo) == 1 else 's'))
    return 0


def told(item, found):
    """The lines `diloom link` adds under a requirement."""
    if item['why'] == 'reworded':
        more = [k for k in found['written'] if k not in item['code'] + item['tests']]
        return ['    the change %s also wrote: %s' % (found['change'], _some(more))] if more else []
    if not found['code']:
        return ['    nothing in the code looks like it']
    out = ['    could be%s:' % (' (the change %s, then the closest words)' % found['change'] if found['change'] else '')]
    return out + ['      %-6s%s' % (name, _some(found[name])) for name in ('code', 'tests') if found[name]]


def _some(keys):
    return ', '.join(keys[:SHOWN]) + (', and %d more' % (len(keys) - SHOWN) if len(keys) > SHOWN else '')


def as_json(todo):
    return json.loads(json.dumps({item['id']: found for item, _req, found in todo}))
