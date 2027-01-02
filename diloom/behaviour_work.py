"""What a developer has to look after in the work in progress: `diloom diff --work`.

The functions changed since the base, the requirements written on them (when the project has
specs), the tests that exercise them, the ones no test was found for, and the command that runs
those tests. Read from the code by names and routes, without a model: a test found calls the
function or asks for its route; "no test found" is a question, not a verdict (cap.review.work).
"""
import ast
import collections
import functools
import json
import os
import re
import shlex
import subprocess
import sys
import warnings

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import behaviour                # noqa: E402
import coverage_data            # noqa: E402
import languages                # noqa: E402
import spec_lib as sl           # noqa: E402

# What a script finds without an import: a component of the same name is another one.
GLOBALS = {'Error', 'Event', 'Map', 'Set', 'Date', 'Image', 'Option', 'Text', 'Request', 'Response', 'Notification', 'Symbol',
           'Selection', 'Range', 'Comment', 'Document', 'Location', 'History', 'Plugin', 'Proxy', 'Audio', 'File', 'Headers'}
CALLABLE = {'function', 'method', 'compute', 'onchange', 'constraint', 'route', 'console_script', 'component', 'hook',
            'action', 'server_action', 'page', 'middleware', 'job', 'authorization', 'scope', 'livewire_action'}
PASSING = CALLABLE | {'constant', 'variable'}       # a table of functions passes on to them
SUFFIXES = {'.py': 'python', '.php': 'laravel', '.ts': 'nextjs', '.tsx': 'nextjs', '.js': 'nextjs', '.jsx': 'nextjs',
            '.mjs': 'nextjs', '.cjs': 'nextjs', '.mts': 'nextjs', '.cts': 'nextjs'}
CODE = ['*' + ext for ext in behaviour.READ]
API = re.compile(r'^/api(?=/\w)')
SCRIPT = re.compile(r'\.[cm]?[jt]sx?$')
NAMED_TEST = re.compile(r'\.(?:test|spec)\.[cm]?[jt]sx?$')
# a fixture is given to a test, or to another fixture, by its name among the arguments
GIVEN = r'''\bdef\s+\w+\([^)]*\b%s\b|\busefixtures\([^)]*['"]%s['"]'''
SEVERAL_WORDS = re.compile(r'[a-z0-9]_\w|[a-z][A-Z]')
BUILDERS = {'__init__', '__new__', 'constructor', '__construct'}
READS = {'GET', 'HEAD', 'OPTIONS', 'ANY', 'PAGE'}
RESOURCES = {'index': ('GET', ''), 'create': ('GET', '/create'), 'store': ('POST', ''), 'show': ('GET', '/{id}'),
             'edit': ('GET', '/{id}/edit'), 'update': ('PUT', '/{id}'), 'destroy': ('DELETE', '/{id}')}
MIGRATION = re.compile(r'(^|/)(migrations|alembic)/')
TEST_DATA = re.compile(r'(^|/)(factories|seeders|seeds|fixtures)/')
APART = re.compile(r'(^|/)(scripts?|tools?|bin|examples?|docs?|benchmarks?|\.\w+)/')
VERBS = {'get', 'post', 'put', 'patch', 'delete', 'head', 'options'}
SPECIAL = sl.ODOO_SPECIAL_METHODS | {'search', 'read', 'browse'}
MAX_FUNCTIONS = 400             # beyond, a change is not read function by function
MAX_TEST_FILES = 400
MAX_CALLING_FILES = 40          # files of code read for the functions that call one
MAX_DEPTH = 5                   # calls gone up from a function to the one a test names
MAX_WAVE = 30
MAX_DIRECT = 30                 # tests kept for a function many call: `write` of a model
MAX_THROUGH = 12                # tests kept for a function none calls straight
MAX_RECORDED = 60               # tests kept for a function a recording says more ran
MAX_NAMED = 60                  # tests named one by one on a command line; beyond, their files


def _split(raw):
    return [p for p in raw.decode(errors='surrogateescape').split('\0') if p]


SKIP = behaviour.SKIP - {'tests', 'test', '__tests__', 'e2e'}      # `diloom diff` leaves the tests out


def _read_here(path):
    return (path.endswith(behaviour.READ) or bool(languages.of(path))) and not path.endswith(('.d.ts', '.d.mts', '.d.cts', '.min.js')) and not SKIP & set(path.split('/')[:-1])


def changed_files(top, base):
    """[(path at the base or None, path now or None)], files not yet added included."""
    out, rows = [], iter(_split(behaviour.git(top, 'diff', '--name-status', '-z', '-M', base)))
    for status in rows:
        old = next(rows)
        new = next(rows) if status[0] in 'RC' else old
        out.append((None if status[0] == 'A' else old, None if status[0] == 'D' else new))
    out += [(None, p) for p in _split(behaviour.git(top, 'ls-files', '-z', '-o', '--exclude-standard'))]
    return [(a, b) for a, b in out if _read_here(b or a)]


def _is_python_test(path):
    name = path.rsplit('/', 1)[-1]
    return path.endswith('.py') and (name.startswith('test_') or name.endswith('_test.py') or name == 'tests.py')


def _helps_tests(path):
    """Fixtures, fakes and helpers: no test is asked of them."""
    return path.endswith('conftest.py') or bool({'tests', '__tests__', 'e2e'} & set(path.split('/')[:-1]))


def _built(path, source):
    """Whether a script was written by a bundler: a few lines of thousands of characters."""
    return bool(SCRIPT.search(path)) and len(source) > 300 * (source.count('\n') + 1) and max(map(len, source.split('\n'))) > 5000


def _family(path):
    """The files that can call one another."""
    return 'script' if SCRIPT.search(path) or path.endswith('.vue') else os.path.splitext(path)[1]


class Reader:
    """The symbols of the files of a repository, each read as the application it belongs to."""

    def __init__(self, top, apps):
        self.top, self.apps, self.projects = top, sorted(apps, key=lambda a: -len(a[0])), {}
        self.parsed = {}
        self.unread = collections.OrderedDict()     # language without its parser here -> its files changed

    def of(self, path):
        """(profile, folder) of a file; the profile is the language where `languages` reads it."""
        if languages.of(path):
            return languages.of(path), ''
        ext = os.path.splitext(path)[1]
        for folder, profile in self.apps:
            if (not folder or path.startswith(folder + '/')) and (
                    profile == 'odoo' or ext in sl.PROFILE_FILES.get(profile, ())):
                return profile, folder
        return SUFFIXES.get(ext), ''

    def is_test(self, path):
        if languages.of(path):
            return languages.is_test(path)
        profile, folder = self.of(path)
        if not profile:
            return False
        rel = path[len(folder) + 1:] if folder else path
        if profile == 'odoo':
            return rel.endswith('.py') and ('/tests/' in rel or _is_python_test(rel))
        return self._project(profile, folder).tests_here(rel) or _is_python_test(rel)

    def _project(self, profile, folder):
        key = (profile, folder)
        if key not in self.projects:
            project = sl.Project(os.path.join(self.top, folder), read_config=False)
            project.profile = profile
            project.tests_here = project.is_test
            if profile != 'odoo':
                project.is_test = lambda rel: project.tests_here(rel) or _is_python_test(rel)
            self.projects[key] = project
        return self.projects[key]

    def symbols(self, path, source):
        """Those of a text of a file, read once: the changes, the tests and the callers ask for the same files."""
        key = (path, hash(source))
        if key not in self.parsed:
            self.parsed[key] = [] if _built(path, source or '') else self._symbols(path, source)
        return self.parsed[key]

    def _symbols(self, path, source):
        if languages.of(path):
            return languages.parse(path, source or '')
        profile, folder = self.of(path)
        if not profile or not source:
            return []
        sl.PROJECT = self._project(profile, folder)
        warnings.simplefilter('ignore', SyntaxWarning)      # those of the code read are not ours
        # not through the cache of parse_source: what is a test is decided here in its own way
        return sl._parse_source(path[len(folder) + 1:] if folder else path, source)


def _norm(symbol, source):
    return symbol.norm or '\n'.join(source.split('\n')[symbol.start - 1:symbol.end])


def changed_code(top, base, reader):
    """(functions and other code changed, tests changed): a comment, a docstring or a function only
    moved in its file changes nothing."""
    code, tests = [], []
    for old, new in changed_files(top, base):
        language = languages.of(new or old)
        if language and not languages.ready(language):
            reader.unread.setdefault(language, []).append(new or old)
            continue
        before = sl.read_at(top, base, old) if old else None
        after = sl.read_at(top, None, new) if new else None
        a, b = reader.symbols(old, before) if before else [], reader.symbols(new, after) if after else []
        if languages.of(new or old):
            a, b = languages.by_name(a, b), languages.by_name(b, a)
        a, b = ({s.name: s for s in side} if isinstance(side, list) else side for side in (a, b))
        owners = {s.name: s.info for s in list(a.values()) + list(b.values()) if s.kind == 'class'}
        for name in list(b) + [n for n in a if n not in b]:
            was, now = a.get(name), b.get(name)
            s = now or was
            if s.kind == 'class' or was and now and _norm(was, before) == _norm(now, after):
                continue
            path = new if now else old
            row = {'name': name, 'kind': s.kind, 'file': path, 'line': s.start, 'key': '%s::%s' % (path, name),
                   'status': 'changed' if was and now else 'added' if now else 'removed', 'info': s.info,
                   'profile': reader.of(path)[0], 'owner': owners.get(name.rpartition('.')[0]) or {}}
            if s.kind == 'test' or reader.is_test(path) or _helps_tests(path):
                if now and s.kind == 'test':
                    tests.append(row)
            else:
                code.append(row)
    return code, tests


# ---------------------------------------------------------------------------
# the tests that exercise a function
# ---------------------------------------------------------------------------

def uris(row):
    """The paths a function is served at, as far as its own declaration says."""
    info = row['info'] if isinstance(row['info'], dict) else {}
    if info.get('uri'):
        return [info['uri']]
    out = []
    for deco in info.get('decorators') or []:
        if deco['name'].split('.')[-1] == 'route':
            for arg in deco['args']:
                if '=' not in arg.split("'")[0].split('"')[0]:
                    out += re.findall(r'''['"](/[^'"]*)['"]''', arg)
    return out


def uri_re(uri):
    """The path as a test writes it, whatever its parameters and the prefix of its router; None when
    nothing but parameters says it."""
    parts = re.split(r'\{[^}]*\}|<[^>]*>|\[[^\]]*\]|(?<=/):\w+', uri.rstrip('/'))
    if not re.search(r'\w', ''.join(parts)):
        return None
    return re.compile(r'''[^/'"`\s]+'''.join(re.escape(p) for p in parts) + r'''/?(?=['"`?#])''')


def _asks(text, pattern, verb):
    for m in pattern.finditer(text):
        call = re.search(r'''(?:\.|->|::)(\w+)\(\s*[fbr]?['"`][^'"`\n]*$''', text[max(0, m.start() - 200):m.start()])
        said = re.sub(r'Json$|_json$', '', call.group(1)).lower() if call else ''
        if not verb or said not in VERBS or said == verb.lower():
            return True
    return False


def searched(row):
    """The name a test writes: the class when what changed is how it is built."""
    owner, _, name = row['name'].rpartition('.')
    if row['file'].endswith('.php'):        # Laravel calls these: the code names their class, or the scope without its prefix
        if name == '__invoke' or name in ('handle', 'authorize') and row['kind'] in ('job', 'authorization', 'middleware'):
            return owner
        if row['kind'] == 'scope' and name.startswith('scope') and name[5:]:
            return name[5].lower() + name[6:]
    builders = BUILDERS if row.get('profile') not in languages.LANGUAGES else {'initialize', 'init', 'new'}
    return owner.split('.')[-1] if name in builders and owner else name


def _called_by_odoo(row):
    """Whether Odoo runs a method by itself when a record is made, changed or read."""
    decos = {d['name'].split('.')[-1] for d in (row['info'] or {}).get('decorators') or []}
    return bool(row['kind'] in ('compute', 'constraint') or searched(row) in SPECIAL or decos & {'depends', 'ondelete', 'constrains'})


def _names_model(row, source):
    """Whether a text names the Odoo model a method belongs to."""
    models = [row['owner'].get('model')] + list(row['owner'].get('inherit') or [])
    return any(m and re.search(r'''['"]%s['"]''' % re.escape(m), source) for m in models)


def _row(symbol, path, profile, owners):
    return {'name': symbol.name, 'kind': symbol.kind, 'file': path, 'line': symbol.start,
            'key': '%s::%s' % (path, symbol.name), 'info': symbol.info, 'profile': profile,
            'owner': owners.get(symbol.name.rpartition('.')[0]) or {}}


class Sources:
    """The code and the tests of the repository that may name some functions, read as they are asked."""

    def __init__(self, top, reader, served=None):
        self.top, self.reader, self.served = top, reader, served or Served(())
        self.defined, self.tests, self.code, self.spelled = {}, {}, {}, {}
        self.known = set()      # words already looked for in the tests
        self.helpers, self.aids = {}, collections.defaultdict(list)     # file of helpers -> them; test file -> those files
        self.typed = {}         # file -> {variable: the class it is declared of}
        self.taken = {}         # file -> [(module, names)] it imports
        self.sure = {}          # function -> those that call it, without a doubt
        self.said = {}          # word -> the files of code that write it
        self.words = {}         # file of code -> the words it writes
        self.globs = CODE + languages.globs()
        self.named = {}         # file of a language of `languages` -> how many functions of each name it defines
        self.modules, self.inherited, self.whole, self.addons, self.paths, self.heirs = None, {}, {}, set(), {}, None

    def _git_grep(self, *args):
        res = subprocess.run(['git', '-C', self.top, 'grep', '--untracked', '-I', *args], capture_output=True)
        return res.stdout if res.returncode in (0, 1) else b''

    def _naming(self, words, *how):
        """The files that write one of these words."""
        return _split(self._git_grep('-l', '-z', '-F', *how, *[a for w in words for a in ('-e', w)], '--', *self.globs)) if words else []

    def learn(self, rows):
        """Read the tests that may exercise these functions."""
        names = {searched(r) for r in rows} - self.known
        self._definitions(names)
        self._definitions_there(rows)
        words = set(names)
        for r in rows:
            for uri, _verb in self._asked_at(r):
                words |= set(sorted(re.findall(r'[\w-]{2,}', re.sub(r'[{<\[][^}>\]]*[}>\]]', '', uri)), key=len)[-1:])
            words |= {s['name'] for s in self.served.of(r) if s.get('name')}
            if searched(r) == 'main':
                words.add(os.path.basename(r['file']))
        words = sorted(w for w in words - self.known if w)
        self.known |= set(words) | names
        if not words:
            return
        for path in self._naming(words):
            if self._is_helper(path):
                self._helping(path, words)
            if path in self.tests or len(self.tests) >= MAX_TEST_FILES:
                continue
            inside = path.endswith('.rs')           # Rust writes tests in the file they test
            if self.reader.is_test(path) or inside:
                source = sl.read_at(self.top, None, path) or ''
                if inside and not languages.TEST_MARK.search(source):
                    continue
                self.tests[path] = (source, None)
                self._inheriting(path, source)

    def _is_helper(self, path):
        """A file of fixtures or functions that tests use, without a test of its own."""
        name = os.path.basename(path)
        return path.endswith('conftest.py') or bool((path.endswith('.py') or SCRIPT.search(path)) and _helps_tests(path)
                                                    and not _is_python_test(path) and not NAMED_TEST.search(name))

    def _helpers(self, path):
        """[(name, text, whether it is a fixture)] of a file of helpers; a fixture every test has is named ''."""
        if path not in self.helpers:
            source = sl.read_at(self.top, None, path) or ''
            if path.endswith('.py'):
                lines, out = source.split('\n'), []
                for s in self.reader.symbols(path, source):
                    if s.kind != 'class' and '.' not in s.name and isinstance(s.info, dict):
                        made = [d for d in s.info.get('decorators') or [] if d['name'].split('.')[-1] == 'fixture']
                        auto = any('autouse=True' in a.replace(' ', '') for d in made for a in d['args'])
                        out.append(('' if auto else s.name, '\n'.join(lines[s.start - 1:s.end]), bool(made)))
            else:
                import ts_next
                out = [(name, said, False) for name, said, _first, _last in ts_next.beside_tests(path, source)]
            self.helpers[path] = out
        return self.helpers[path]

    def _helping(self, path, words):
        """The tests that go through a helper of this file which writes one of these words."""
        found, text = set(), {}
        for _depth in range(3):
            looked = re.compile(r'(?<![\w])(?:%s)(?![\w])' % '|'.join(map(re.escape, set(words) | found)))
            text = {name for name, said, _made in self._helpers(path) if looked.search(said.split('\n', 1)[-1] if name in found else said)}
            if text <= found:
                break
            found |= text
        folder = os.path.dirname(path)
        names = sorted(n for n in found if len(n) > 2)
        users = self._naming(names, '-w') if names else []
        if '' in found:
            users = _split(behaviour.git(self.top, 'ls-files', '-z', '-c', '-o', '--exclude-standard', '--', folder or '.'))
        for user in users:
            if user != path and self.reader.is_test(user) and (not path.endswith('conftest.py') or not folder or user.startswith(folder + '/')):
                if user not in self.tests:
                    if len(self.tests) >= MAX_TEST_FILES:
                        break
                    self.tests[user] = (sl.read_at(self.top, None, user) or '', None)
                if path not in self.aids[user]:
                    self.aids[user].append(path)
                    self.tests[user] = self.tests[user][0], None
                    self.whole.pop(user, None)
                    for key in [k for k in self.spelled if k[1] == user]:
                        del self.spelled[key]

    def _inheriting(self, path, source):
        """The tests that inherit from the classes of a file (`tests/common.py`): what it writes, they do."""
        if self.heirs is None:      # {class: the files with a class that inherits from it}
            self.heirs = collections.defaultdict(list)
            for line in self._git_grep('-E', r'^class +[A-Za-z0-9_]+\(', '--', '*.py').decode(errors='replace').split('\n'):
                at, _, said = line.partition(':')
                for name in set(re.findall(r'\w+', said.partition('(')[2])):
                    self.heirs[name].append(at)
        for name in re.findall(r'^class (\w+)', source, re.M) if path.endswith('.py') else ():
            for other in self.heirs[name]:
                if other not in self.tests and self.reader.is_test(other) and len(self.tests) < MAX_TEST_FILES:
                    said = sl.read_at(self.top, None, other) or ''
                    self.tests[other] = (said, None)
                    self._inheriting(other, said)

    def _bases(self, path, names, depth=4):
        """[(name, text)] of the methods of the classes a test file imports to inherit from."""
        if path not in self.taken:
            self.taken[path] = [(module, set(re.findall(r'\w+', what))) for module, what in re.findall(
                r'^from\s+([\w.]+)\s+import\s+(\([^)]*\)|[^\n]*)', sl.read_at(self.top, None, path) or '', re.M)]
        out = []
        for module, what in self.taken[path]:
            taken = names & what
            at = self._module(path, module) if taken else None
            if not at or at == path:
                continue
            key = (at, frozenset(taken))
            if key not in self.inherited:
                self.inherited[key] = []
                said = sl.read_at(self.top, None, at) or ''
                lines, symbols = said.split('\n'), self.reader.symbols(at, said)
                above = {s.name: set(re.findall(r'\w+', ' '.join(s.info.get('bases') or []))) for s in symbols if s.kind == 'class'}
                wanted = set(taken)
                for _depth in range(depth):
                    wanted |= {b for c in wanted for b in above.get(c, ())}
                mine = [(s.name.split('.')[-1], '\n'.join(lines[s.start - 1:s.end])) for s in symbols
                        if s.kind not in ('test', 'class') and s.name.rpartition('.')[0] in wanted]
                self.inherited[key] = mine + (self._bases(at, wanted - set(above), depth - 1) if depth else [])
            out += self.inherited[key]
        return out

    def _module(self, path, module):
        """The file of the repository a module is imported from."""
        if self.modules is None:
            self.modules = collections.defaultdict(list)
            for p in _split(self._git_ls()):
                self.modules[os.path.basename(p)[:-3]].append(p)
        dots = len(module) - len(module.lstrip('.'))
        parts = module.lstrip('.').split('.')
        if dots:
            folder = path.split('/')[:-dots]
            whole = '/'.join(folder + parts) + '.py'
            return whole if whole in self.modules[parts[-1]] else None
        parts = parts[2:] if parts[:2] == ['odoo', 'addons'] else parts
        end = '/'.join(parts) + '.py'
        return next((p for p in self.modules[parts[-1]] if p == end or p.endswith('/' + end)), None)

    def _git_ls(self):
        return behaviour.git(self.top, 'ls-files', '-z', '-c', '-o', '--exclude-standard', '--', '*.py')

    def _definitions(self, names):
        """How many times each name is defined: a name defined once needs no other sign."""
        names = sorted(n for n in names if re.fullmatch(r'\w+', n) and n not in self.defined)
        if not names:
            return
        raw = self._git_grep('-h', '-o', '-w', '-E', '(def|function|class|const|type|interface|enum|trait) +(%s)' % '|'.join(names), '--', *CODE)     # no \\b on macOS
        count = collections.Counter(line.split()[-1] for line in raw.decode(errors='replace').split('\n') if line.split())
        self.defined.update({n: count[n] for n in names})

    # -- how a file calls a function ------------------------------------------------------------

    def call(self, row, path, source):
        """(what a call of this function looks like in a file, the name of its class when the text
        must say it too); None when the file likely speaks of another function of that name."""
        key = (row['key'], path)
        if key not in self.spelled:
            self.spelled[key] = self._call(row, path, source)
        return self.spelled[key]

    def _call(self, row, path, source):
        name = searched(row)
        esc, owner = re.escape(name), row['name'].rpartition('.')[0].split('.')[-1]
        if languages.of(path) or row['profile'] in languages.LANGUAGES:
            return self._call_there(row, path, source, name, owner) if languages.of(path) == row['profile'] else None
        if _family(path) != _family(row['file']) and row['profile'] != 'odoo':      # one asks the other by its route only
            return None
        dot = r'(?:->|::)' if row['file'].endswith('.php') else r'\.'
        mention = self._written(name) + r'(?<!==.[\'"]%s)' % esc       # a value it is compared with is no call
        if name not in source and name != 'main':
            return None
        if row['kind'] not in CALLABLE:
            return (re.compile(r'\b%s\b' % esc), '') if self._concerns(row, name, path, source) else None
        if row['profile'] == 'odoo' and row['name'] != name:       # a function of a module is known by its import
            return (re.compile(mention), '') if self._concerns(row, name, path, source) else None
        stem = _stem(row['file'])
        method = bool(owner) and searched(row) != owner
        here = path == row['file']
        known = self.defined.get(name) == 1 and name not in sl.GENERIC_CALLS and not (SCRIPT.search(row['file']) and name in GLOBALS)
        if name == 'main' and not method and not here:
            script = os.path.basename(row['file'])
            alias = '|'.join(map(re.escape, _aliases(source, stem)))
            return re.compile(r'(?<![\w-])%s|-m[\'", ]+[\w.]*\b%s\b|\b(?:%s)\.main\b' % (re.escape(script), re.escape(stem), alias)), ''
        if known:
            if SEVERAL_WORDS.search(name.strip('_')):      # said on purpose
                return re.compile(mention), ''
            if method and not SCRIPT.search(path):          # `for url in pages` is not `storage.url`
                return re.compile(dot + r'''%s\b(?!['"`])''' % esc), ''
            if path.endswith('.php') and row['kind'] == 'function':     # `Auth::guard()` is not `guard()`
                return re.compile(r'''(?<![\w'"/.>:$-])%s\s*\(''' % esc), ''
            return re.compile(dot + r'''%s\b(?!['"`])|(?<![\w'"/.-])%s\s*\(|[<@]%s\b|[(,=\[:]\s*%s\s*[,)\]}\n]'''
                              % (esc, esc, esc, esc)), ''
        if method:
            if here:
                return re.compile(dot + r'%s\b' % esc), owner
            return (re.compile(dot + r'%s\b' % esc), owner) if re.search(r'\b%s\b' % re.escape(owner), source) else None
        bare = r'''(?<![\w'"/.-])%s(?![\w'"]|\s*=[^=])''' % esc
        if here:
            return re.compile(bare), ''
        place = '(?:%s)' % '|'.join(re.escape(s) for s in {stem, os.path.basename(os.path.dirname(row['file']))} if s)
        if re.search(r'''from\s+[\w.]*%s\s+import\s+(?:\([^)]*|[^\n]*)\b%s\b|\b%s\b[^;'"]*\bfrom\s*['"][^'"]*(?<![\w-])%s(?:\.\w+)?['"]|\b%s\b[^;'"]*=[^;'"]*\b(?:import|require)\(\s*['"][^'"]*(?<![\w-])%s(?:\.\w+)?['"]|use function [\w\\]*%s\b'''
                     % (place, esc, esc, place, esc, place, esc), source):
            return re.compile(bare), ''
        alias = _aliases(source, stem)
        if any(re.search(r'\b%s\b' % re.escape(a), source) for a in alias):
            return re.compile(r'\b(?:%s)%s%s\b' % ('|'.join(map(re.escape, alias)), dot, esc)), ''
        return None

    def _call_there(self, row, path, source, name, owner):
        """The same in a language of `languages`, whose imports are not read: a name of several words defined
        once is this one; else its class is named, or it is in the same folder, or its module is named."""
        if name not in source:
            return None
        call = re.compile(r'(?<![\w$])%s(?![\w$])' % re.escape(name))
        if owner == name:           # how a class is built
            return call, ''
        if SEVERAL_WORDS.search(name.strip('_')) and self.defined.get((row['profile'], name)) == 1:
            return call, ''
        said = lambda word: bool(word) and re.search(r'\b%s\b' % re.escape(word), source)       # noqa: E731
        folder = os.path.dirname(row['file'])
        if owner:
            return (call, owner) if path == row['file'] or said(owner) else None
        if path == row['file'] or os.path.dirname(path) == folder:
            return call, ''
        for module in {os.path.basename(folder), _stem(row['file'])} - {''}:
            whole = r'\b%s(?:\.|::)%s(?![\w$])' % (re.escape(module), re.escape(name))
            if re.search(r'^\s*(?:pub\s+)?(?:import|use)\b[^\n]*' + whole, source, re.M):
                return call, ''
            if re.search(whole, source):
                return re.compile(whole), ''
        return None

    def _definitions_there(self, rows):
        """How many functions of their language have the names of these rows, out of its tests."""
        wanted = collections.defaultdict(set)
        for r in rows:
            if r['profile'] in languages.LANGUAGES and (r['profile'], searched(r)) not in self.defined:
                wanted[r['profile']].add(searched(r))
        for language, names in wanted.items():
            count = collections.Counter()
            for path in self._naming(sorted(names), '-w'):
                if languages.of(path) == language and not self.reader.is_test(path):
                    if path not in self.named:
                        found = languages.names(path, sl.read_at(self.top, None, path) or '')
                        self.named[path] = collections.Counter(found)
                    count.update({n: self.named[path][n] for n in names & set(self.named[path])})
            self.defined.update({(language, n): count[n] for n in names})

    @staticmethod
    def _written(name):
        """A name as a text writes it: one of several words may be quoted (`getattr(record, 'action_done')`)."""
        quotes = '' if SEVERAL_WORDS.search(name.strip('_')) else '\'"'
        return r'''(?<![\w/%s-])%s(?![\w%s])''' % (quotes, re.escape(name), quotes)

    def _concerns(self, row, name, path, source):
        """Whether a name written in this file is likely this one, by its addon, its model or its module."""
        once = self.defined.get(name) == 1 and name not in sl.GENERIC_CALLS
        if row['profile'] == 'odoo':
            same = path.split('/tests/')[0] == row['file'].rsplit('/', 2)[0] or \
                path.split('/')[0] == row['file'].split('/')[0]
            if name in SPECIAL or name in sl.GENERIC_CALLS:     # write, create: only with the name of the model
                return _names_model(row, source)
            return same or once or _names_model(row, source)
        signs = [s for s in (row['name'].rpartition('.')[0].split('.')[0], _stem(row['file'])) if s]
        return once or any(re.search(r'\b%s\b' % re.escape(s), source) for s in signs)

    # -- the tests ------------------------------------------------------------------------------

    def _read(self, path):
        source, tests = self.tests[path]
        if tests is not None:
            return source, tests
        lines, symbols = source.split('\n'), self.reader.symbols(path, source)
        body = lambda s: '\n'.join(lines[s.start - 1:s.end])       # noqa: E731
        helpers = [(s, body(s)) for s in symbols if s.kind not in ('test', 'class')]
        tests, above = [], {}
        for s in symbols:
            if s.kind == 'class' and path.endswith('.py'):
                names = set(re.findall(r'\w+', ' '.join(s.info.get('bases') or [])))
                above[s.name] = (names, self._bases(path, names))
        aids = [h[:2] if h[0] else ('beforeEach', h[1]) for p in self.aids.get(path, ()) for h in self._helpers(p)]
        fixtures = {h[0] for p in self.aids.get(path, ()) for h in self._helpers(p) if h[2] and h[0]}
        script, beside = bool(SCRIPT.search(path)), []
        if script:
            import ts_next
            beside = ts_next.beside_tests(path, source)
            if ts_next.TEST_FILE.search(path) and not any(s.kind == 'test' for s in symbols):       # its asserts run with the file
                name = os.path.basename(path)
                symbols = [sl.Symbol('%s::%s' % (path, name), path, name, 'test', 1, len(lines), {}, '')]
        for t in (s for s in symbols if s.kind == 'test'):
            owner, text, todo = '' if script else t.name.rpartition('.')[0], body(t), []
            todo += [(name or 'beforeEach', said) for name, said, first, last in beside if first <= t.start and t.end <= last]
            for s, said in helpers:
                if s.name.rpartition('.')[0] in ('', owner):
                    todo.append((s.name.split('.')[-1], said))
            todo += aids
            line, seen = [owner], set()
            while line:                 # the classes it inherits from, here or in another file
                names, said = above.get(line.pop(), ((), []))
                todo += said
                for n in set(names) & set(above) - seen:
                    seen.add(n)
                    line.append(n)
                    todo += [(s.name.split('.')[-1], text_) for s, text_ in helpers if s.name.rpartition('.')[0] == n]
            for _depth in range(3):     # what its helpers and its set-up do, the test does
                used = [h for h in todo if h[0] in ('setUp', 'setUpClass', 'setUpTestData', 'beforeEach')
                        or h[0] in text and re.search((GIVEN if h[0] in fixtures else r'\b%s\b').replace('%s', re.escape(h[0])), text)]
                if not used:
                    break
                todo = [h for h in todo if h not in used]
                text += '\n' + '\n'.join(said for _n, said in used)
            tests.append((t, text))
        self.tests[path] = source, tests
        return source, tests

    def _extended(self, row):
        """The paths of an Odoo route that extends one without writing them again."""
        if row['kind'] != 'route' or row['profile'] != 'odoo':
            return []
        if row['key'] not in self.paths:
            name, out = searched(row), []
            for path in self._naming(['def %s(' % name]):
                if path.endswith('.py') and path != row['file'] and not self.reader.is_test(path):
                    for s in self.reader.symbols(path, sl.read_at(self.top, None, path) or ''):
                        if s.kind == 'route' and s.name.split('.')[-1] == name:
                            out += uris({'info': s.info})
            self.paths[row['key']] = out
        return self.paths[row['key']]

    def _wide(self, path):
        """A test file with what its tests inherit from other files."""
        if path not in self.whole:
            source = self.tests[path][0]
            names = set(re.findall(r'\w+', ' '.join(re.findall(r'^class \w+\(([^)]*)\)', source, re.M)))) if path.endswith('.py') else set()
            self.whole[path] = '\n'.join([source] + [said for _n, said in self._bases(path, names)] if names else [source])
            for aid in self.aids.get(path, ()):
                self.whole[path] += '\n' + (sl.read_at(self.top, None, aid) or '')
        return self.whole[path]

    def _asked_at(self, row):
        """[(path, verb or None)] a function answers: as its own declaration says, and as its application serves it."""
        verb = row['info'].get('verb') if isinstance(row['info'], dict) else None
        out = [(u, verb) for u in uris(row) or self._extended(row)]
        for r in self.served.of(row):       # the client of the tests, or a helper, may write the /api of every path
            verbs = (r['verb'], 'PATCH') if r.get('name', '').endswith('.update') else (r['verb'],)
            out += [(API.sub('', r['path']), None if v in ('ANY', 'PAGE', 'MATCH') else v) for v in verbs]
        return out

    def of(self, row):
        """The tests that call a function, read or write a field, or ask for a route."""
        name, sure, likely = searched(row), [], []
        paths = [(p, verb) for uri, verb in self._asked_at(row) for p in [uri_re(uri)] if p]
        named = [n for n in {r.get('name') for r in self.served.of(row)} if n]
        by_name = re.compile(r'''\b(?:route|reverse|to_route)\(\s*['"](?:[\w.-]*[.:])?(?:%s)['"]''' % '|'.join(map(re.escape, named))) if named else None
        for path in list(self.tests):
            source = self._wide(path)
            call = self.call(row, path, source)
            if not call and not any(p.search(source) for p, _verb in paths) and not (by_name and by_name.search(source)) and not (row['kind'] == 'constraint' and _names_model(row, source)):
                continue
            for test, text in self._read(path)[1]:
                at = {'name': test.name, 'file': path, 'line': test.start}
                if any(_asks(text, p, verb) for p, verb in paths) or by_name and by_name.search(text):
                    sure.append(at)
                elif row['kind'] == 'constraint' and row['profile'] == 'odoo' and _names_model(row, text) and re.search(r'\.create\(|\bForm\(', text):
                    likely.append(at)           # a constraint runs when a record of its model is created
                elif call and (name in text or name == 'main') and call[0].search(text):
                    (sure if not call[1] or re.search(r'\b%s\b' % re.escape(call[1]), text) else likely).append(at)
        return sure or likely

    # -- the functions that go through another --------------------------------------------------

    def callers(self, rows):
        """{row key: the functions of the code that call it}."""
        words = sorted({searched(r) for r in rows} - set(self.said))
        self._definitions(words)
        self._definitions_there(rows)
        if words:
            self.said.update({w: set() for w in words})
            for path in self._naming(words, '-w'):
                if _read_here(path) and not self.reader.is_test(path) and not _helps_tests(path):
                    if path not in self.words:
                        self.words[path] = set(re.findall(r'\w+', sl.read_at(self.top, None, path) or ''))
                    for word in self.words[path].intersection(words):
                        self.said[word].add(path)
        out = {}
        for r in rows:
            name = searched(r)
            near = sorted(self.said[name], key=lambda p: (p != r['file'], os.path.dirname(p) != os.path.dirname(r['file']), p))
            found = [self._calling(r, name, path) for path in near[:MAX_CALLING_FILES]] if name not in SPECIAL else []
            self.sure[r['key']] = [c for sure, _likely in found for c in sure]
            out[r['key']] = self.sure[r['key']] or [c for _sure, likely in found for c in likely]
        return out

    def _calling(self, row, name, path):
        if path not in self.code:
            source = sl.read_at(self.top, None, path) or ''
            symbols, lines = self.reader.symbols(path, source), source.split('\n')
            owners = {s.name: s.info for s in symbols if s.kind == 'class'}
            profile = self.reader.of(path)[0]
            self.code[path] = source, [
                (_row(s, path, profile, owners), '\n'.join(lines[s.start - 1:s.end])) for s in symbols
                if s.kind in PASSING or s.kind == 'field' and profile == 'odoo']
        source, symbols = self.code[path]
        call = self.call(row, path, source)
        owner, here = row['name'].rpartition('.')[0], path == row['file']
        if not call and not here:
            return [], []
        alike = sum(1 for c, _body in symbols if c['name'].rpartition('.')[2] == name) if here else 2
        own = re.compile(r'(?:\bself|\bcls|\bthis|\bstatic|super\(\))(?:\.|->|::)%s\b' % re.escape(name))
        sure, likely = [], []
        for c, body in symbols:
            if c['key'] == row['key'] or name not in body:
                continue
            its = c['name'].rpartition('.')[0]
            if c['kind'] == 'field':        # what computes a field runs when the field is read
                if its == owner and re.search(r'''['"]%s['"]''' % re.escape(name), body):
                    sure.append(c)
                continue
            if searched(c) == name:
                body = body.split('\n', 1)[-1]
            if not call or not call[0].search(body):
                continue
            of = self._types(path, source, name, body) if call[1] else set()
            if of and call[1] not in of and not re.search(r'\b%s\b' % re.escape(call[1]), body):
                likely.append(c)            # called on something known to be of another class, an interface maybe
            elif call[1] in of or not call[1] or alike == 1 or re.search(r'\b%s\b' % re.escape(call[1]), body) or its == owner and own.search(body):
                sure.append(c)
            elif not own.search(body):      # a method of that name, of an object not named here
                likely.append(c)
        return sure, likely

    def _types(self, path, source, name, body):
        """The classes declared in a file for what a method is called on: `private Orders $orders`, `orders: Orders`."""
        if path not in self.typed:
            php = path.endswith('.php')
            self.typed[path] = {(b if php else a): (a if php else b) for a, b in re.findall(
                r'\b([A-Z]\w*)\s+\$(\w+)' if php else r'\b(\w+)\??\s*:\s*([A-Z]\w*)', source)}
        on = re.findall(r'(\w+)\??(?:\.|->)%s\b' % re.escape(name), body)
        return {self.typed[path][v] for v in on if v in self.typed[path]}

    def _nearest(self, row, tests, most=MAX_THROUGH):
        """Among many tests that may go through a function, those that speak of it: the words of its
        name, of its class and of its module, the rarest first."""
        if len(tests) <= most:
            return tests
        words = {w.lower() for part in (row['name'], _stem(row['file']))
                 for w in re.findall(r'[A-Z]?[a-z0-9]{3,}|[A-Z]{3,}', part)}
        texts = {}
        for path in {t['file'] for t in tests}:
            texts.update({(path, t.name): (t.name + ' ' + path + '\n' + text).lower() for t, text in self._read(path)[1]})
        spoken = [(t, {w for w in words if w in texts.get((t['file'], t['name']), '')}) for t in tests]
        often = collections.Counter(w for _t, said in spoken for w in said)
        addon = self._addon(row['file']) if row['profile'] == 'odoo' else None
        spoken.sort(key=lambda x: (addon is not None and self._addon(x[0]['file']) != addon, -sum(1 / often[w] for w in x[1])))
        return [t for t, _said in spoken[:most]]

    def exercised(self, rows):
        """{row key: (its tests, the function they reach it through or '')}: the tests that call it,
        else those of the functions that call it, nearest first."""
        self.learn(rows)
        out, waves, seen, changed = {}, {}, {}, {r['key']: r for r in rows}
        for r in rows:
            tests = self.of(r)
            if tests:
                out[r['key']] = self._nearest(r, tests, MAX_DIRECT), ''
            elif r['kind'] in CALLABLE:
                waves[r['key']], seen[r['key']] = [r], {r['key']}
        direct = {}
        for _depth in range(MAX_DEPTH):
            if not waves:
                break
            calling = self.callers(list({r['key']: r for w in waves.values() for r in w}.values()))
            for key in list(waves):
                nexts = collections.OrderedDict((c['key'], c) for r in waves[key] for c in calling[r['key']] if c['key'] not in seen[key])
                seen[key] |= set(nexts)
                waves[key] = list(nexts.values())[:MAX_WAVE]
                if not waves[key]:
                    del waves[key]
            asked = {c['key']: c for w in waves.values() for c in w if c['key'] not in direct}
            self.learn(list(asked.values()))
            direct.update({k: self.of(c) for k, c in asked.items()})
            for key in list(waves):
                hits = [c for c in waves[key] if direct[c['key']]]
                if hits:
                    tests = list({(t['file'], t['name']): t for c in hits for t in direct[c['key']]}.values())
                    out[key] = self._nearest(changed[key], tests), hits[0]['name']
                    del waves[key]
        for r in rows:
            if r['key'] not in out and r['kind'] in CALLABLE and r['profile'] == 'odoo' and _called_by_odoo(r):
                tests, how = self._about(r)
                if tests:
                    out[r['key']] = self._nearest(r, tests), how
        return out

    def route_of(self, row):
        """('answers' or 'used by', a route): the one a function answers, else the nearest that goes through it."""
        near, seen = [row], {row['key']}
        for depth in range(MAX_DEPTH + 1):
            found = [r for f in near for r in self.served.of(f)]
            if found:
                best = min(found, key=lambda r: (r['verb'] in READS, r['path'], r['verb']))
                return 'used by' if depth else 'answers', '%s %s' % ('the page' if best['verb'] == 'PAGE' else best['verb'], best['path'])
            near = list({c['key']: c for f in near for c in self.sure.get(f['key'], ()) if c['key'] not in seen}.values())[:MAX_WAVE]
            seen |= {c['key'] for c in near}
        return None

    def _about(self, row):
        """(tests, what they share with it): what Odoo calls by itself has no caller to follow. The tests
        of the addon named after its file or its class, else those that make records of its model."""
        addon = self._addon(row['file'])
        owner, stem = row['name'].rpartition('.')[0], _stem(row['file'])
        models = {m for m in [row['owner'].get('model')] + list(row['owner'].get('inherit') or []) if m}
        self.learn_in(addon)
        named, making = [], []
        squash = lambda s: re.sub(r'[\W_]', '', s).lower()       # noqa: E731
        wanted = {squash(w) for w in (stem, owner) if len(squash(w)) > 3}
        for path in [p for p in self.tests if self._addon(p) == addon]:
            file_says = squash(os.path.basename(path)[:-3]).removeprefix('test') in wanted
            for test, text in self._read(path)[1]:
                at = {'name': test.name, 'file': path, 'line': test.start}
                if file_says or squash(test.name.split('.')[0]).removeprefix('test') in wanted:
                    named.append(at)
                elif any(re.search(r'''['"]%s['"]''' % re.escape(m), text) for m in models) and re.search(r'\.create\(|\bForm\(', text):
                    making.append(at)
        return (named, 'likely: named after it') if named else (making, 'likely: records of its model')

    @staticmethod
    def _addon(path):
        """The folder of the addon a file belongs to."""
        parts = path.split('/')
        for i, part in enumerate(parts[:-1]):
            if part in ('models', 'controllers', 'tests', 'wizard', 'wizards', 'services', 'report', 'reports', 'tools', 'lib'):
                return '/'.join(parts[:i])
        return '/'.join(parts[:-1])

    def learn_in(self, addon):
        """Read the tests of an addon."""
        if addon in self.addons:
            return
        self.addons.add(addon)
        for path in _split(behaviour.git(self.top, 'ls-files', '-z', '-c', '-o', '--exclude-standard', '--', (addon or '.') + '/tests')):
            if path not in self.tests and self.reader.is_test(path) and len(self.tests) < MAX_TEST_FILES:
                self.tests[path] = (sl.read_at(self.top, None, path) or '', None)


class Served:
    """The routes of the applications, by the function that answers them."""

    def __init__(self, routes):
        self.at, self.by_action = collections.defaultdict(list), collections.defaultdict(list)
        for r in routes:
            action = r.get('action')
            if action:                      # Laravel: the routes are written apart from the controllers
                said = re.search(r'''(\w+)::class\s*,\s*['"](\w+)|(\w+)@(\w+)''', action)
                name = re.search(r'(\w+)::class|(\w+Controller)\b', action)
                if 'RESOURCE' in r['verb']:
                    for method, (verb, end) in RESOURCES.items() if name else ():
                        self.by_action[(name.group(1) or name.group(2), method)].append(
                            dict(r, verb=verb, path=r['path'] + end, name='%s.%s' % (r['path'].strip('/').replace('/', '.'), method)))
                    continue
                if said:
                    self.by_action[(said.group(1) or said.group(3), said.group(2) or said.group(4))].append(r)
                elif name:
                    self.by_action[(name.group(1) or name.group(2), '__invoke')].append(r)
            elif r.get('handler'):
                self.at[(r['file'], r['handler'].split('.')[-1])].append(r)
            else:
                self.at[(r['file'], r['line'])].append(r)

    def of(self, row):
        owner, _, name = row['name'].rpartition('.')
        if row['file'].endswith('.php'):
            return self.by_action.get((owner, name), [])
        said = [r for r in self.at.get((row['file'], name), []) if '.' not in r['handler'] or r['handler'].rpartition('.')[0] == owner]
        return said or self.at.get((row['file'], row['line']), [])


class Recorded:
    """What the tests ran when they last ran under coverage.py, for the functions changed since."""

    def __init__(self, top, base, sources, path=None):
        folders = sorted({''} | {folder for folder, _profile in sources.reader.apps}, key=len)
        paths = [os.path.abspath(path)] if path else [os.path.join(top, d, '.coverage') for d in folders]
        found = [r for r in map(coverage_data.open_recording, paths) if r]
        if path and not found:
            raise behaviour.Unreadable('%s: not a file written by coverage.py' % path)
        self.recording = max(found, key=lambda r: r.time) if found else None
        self.top, self.base, self.sources, self.by_stem, self.lines = top, base, sources, None, {}

    def of(self, row):
        """(tests that ran it, how many, whether a test ran it); None when the recording cannot tell."""
        if not self.recording or not row['file'].endswith('.py') or row['kind'] not in CALLABLE:
            return None
        rel = row['file']
        now, before = sl.read_at(self.top, None, rel), sl.read_at(self.top, self.base, rel)
        versions = [before, now]
        if os.path.getmtime(os.path.join(self.top, rel)) <= self.recording.time:
            versions.reverse()
        contexts = coverage_data.ran(self.recording, self.top, rel, row['name'], versions)
        if contexts is None:
            return None
        tests = {}
        for context in contexts:
            for t in self._test(context):
                tests[(t['file'], t['name'])] = t
        tests = [tests[k] for k in sorted(tests)]
        if len(tests) > MAX_RECORDED:
            for path in {t['file'] for t in tests}:
                self.sources.tests.setdefault(path, (sl.read_at(self.top, None, path) or '', None))
        return self.sources._nearest(row, tests, MAX_RECORDED), len(tests), bool(contexts)

    def _test(self, context):
        """The test a context names, where it is now; nothing when it is gone."""
        if context not in self.lines:
            if self.by_stem is None:
                self.by_stem = collections.defaultdict(list)
                for p in _split(behaviour.git(self.top, 'ls-files', '-z', '-c', '-o', '--exclude-standard', '--', '*.py')):
                    self.by_stem[os.path.basename(p)[:-3]].append(p)
            found = []
            for words, name in coverage_data.tests_of(context):
                for path in self.by_stem.get(words[-1], []) if not found else []:
                    parts = path[:-3].split('/')
                    n = min(len(parts), len(words))
                    line = parts[-n:] == words[-n:] and _line(self.top, {'file': path, 'name': name})
                    if line:
                        found = [{'name': name, 'file': path, 'line': line}]
                        break
            self.lines[context] = found
        return self.lines[context]


def _stem(path):
    """The name a module is imported by."""
    folder, _, stem = os.path.splitext(path)[0].rpartition('/')
    return folder.rpartition('/')[2] if stem in ('__init__', 'index', 'main', 'page', 'route') and folder else stem


def _aliases(source, stem):
    """A module, and the names it is imported under."""
    return [stem] + re.findall(r'(?:import\s+[\w.]*\b|import\s+(?:\w+,\s*)*)%s\s+as\s+(\w+)' % re.escape(stem), source)


# ---------------------------------------------------------------------------
# the requirements, and the command
# ---------------------------------------------------------------------------

def requirements(folder, top, spec_root, rows):
    """[(requirement node, its rows, its tests)] of the graph for the code changed; [] without specs."""
    for root in [spec_root] if spec_root else [folder, top]:
        if os.path.exists(os.path.join(root, 'openspec', 'graph.json')):
            break
    else:
        return []
    project = sl.Project(root)
    try:
        with open(project.openspec('graph.json'), encoding='utf-8') as fh:
            graph = json.load(fh)
    except (OSError, ValueError):
        return []
    index = graph.get('index') or {}
    within = sl.relpath(os.path.realpath(project.code_root), os.path.realpath(top))
    prefix = '' if within == '.' else within + '/'
    if prefix.startswith('../'):
        return []
    nodes = {n['id']: n for n in graph['nodes']}
    tests = collections.defaultdict(list)
    for key, ids in (index.get('tests') or {}).items():
        for rid in ids:
            tests[rid].append(key)
    found = collections.OrderedDict()
    for row in rows:
        key = row['key'][len(prefix):] if row['key'].startswith(prefix) else None
        path, _, name = (key or '').partition('::')
        keys = [key] + ['%s::%s' % (path, name.rsplit('.', i)[0]) for i in range(1, name.count('.') + 1)]
        for rid in {r: 1 for k in keys for r in (index.get('code') or {}).get(k, [])}:
            if rid in nodes:
                found.setdefault(rid, []).append(row)
    out = []
    for rid, those in found.items():
        node = dict(nodes[rid], root=project.spec_root)
        at = [{'name': k.partition('::')[2], 'file': prefix + k.partition('::')[0]} for k in tests[rid]]
        out.append((node, those, [dict(t, line=line) for t in at for line in [_line(top, t)] if line]))
    return out


def _line(top, test):
    """The line of a test named by a spec; 0 when it is not there any more."""
    source = sl.read_at(top, None, test['file'])
    if source is None:
        return 0
    m = re.search(r'\b(?:def|function)\s+%s\b' % re.escape(test['name'].split('.')[-1]), source)
    return source.count('\n', 0, m.start()) + 1 if m else 0 if test['file'].endswith(('.py', '.php')) else 1


def _has(top, folder, names, pattern):
    for name in names:
        path = os.path.join(top, folder, name)
        if os.path.exists(path):
            with open(path, encoding='utf-8', errors='replace') as fh:
                if re.search(pattern, fh.read()):
                    return True
    return False


def command(top, reader, tests):
    """{tests: what to name on a command line, command: the whole line, '' when diloom cannot tell}."""
    by = collections.OrderedDict()
    for t in tests:
        by.setdefault(reader.of(t['file']), []).append(t)
    lines, named = [], []
    for (profile, folder), those in by.items():
        rel = lambda p: p[len(folder) + 1:] if folder else p       # noqa: E731,B023
        files = list(collections.OrderedDict((rel(t['file']), 1) for t in those))
        many = len(those) > MAX_NAMED
        into = 'cd %s && ' % shlex.quote(folder) if folder else ''
        if profile in languages.LANGUAGES:       # named only: the command of their tools is not known here
            named.append(' '.join(shlex.quote(x) for x in (files if many else [t['name'] for t in those])))
            continue
        if profile == 'odoo':
            tags = ['/%s:%s' % (rel(t['file']).split('/')[0], t['name']) for t in those]
            if many:
                tags = ['/%s:%s' % (rel(t['file']).split('/')[0], t['name'].split('.')[0]) for t in those]
            named.append(','.join(collections.OrderedDict((t, 1) for t in tags)))
            continue
        if any(f.endswith('.py') for f in files):
            python = next((p for p in ('.venv/bin/python', 'venv/bin/python')
                           if os.path.exists(os.path.join(top, folder, p))), 'python')
            pytest = _has(top, folder, ('pyproject.toml', 'pytest.ini', 'setup.cfg', 'tox.ini', 'requirements.txt',
                                        'requirements-dev.txt', 'uv.lock', 'poetry.lock'), r'(?i)\bpytest\b') or \
                any(os.path.exists(os.path.join(top, folder, d, 'conftest.py')) for d in ('', 'tests', 'test'))
            # a folder of tests that is not a package is on the path when its tests are discovered
            loose = {d for d in (os.path.dirname(f) for f in files)
                     if d and not os.path.exists(os.path.join(top, folder, d, '__init__.py'))}
            dots = lambda f: (os.path.basename(f) if os.path.dirname(f) in loose else f)[:-3].replace('/', '.')    # noqa: E731,B023
            if pytest:
                args = files if many else ['%s::%s' % (rel(t['file']), t['name'].replace('.', '::')) for t in those]
                line = python + ' -m pytest'
            else:
                args = [dots(f) for f in files] if many else ['%s.%s' % (dots(rel(t['file'])), t['name']) for t in those]
                line = python + (' manage.py test' if os.path.exists(os.path.join(top, folder, 'manage.py')) else ' -m unittest')
                if loose:
                    line = 'PYTHONPATH=%s %s' % (shlex.quote(':'.join(sorted(loose))), line)
        elif any(f.endswith('.php') for f in files):
            args = files if many else ['--filter=/(%s)$/' % '|'.join(sorted({t['name'].split('.')[-1] for t in those}))]
            line = 'php artisan test'
            if many:
                args = ['--filter=/(%s)::/' % '|'.join(sorted({t['name'].split('.')[0] for t in those}))]
        else:
            tool = next((t for t in ('vitest', 'jest') if _has(top, folder, ('package.json',), r'"%s"' % t)), None)
            args, line = files, {'vitest': 'npx vitest run', 'jest': 'npx jest'}.get(tool)
        text = ' '.join(shlex.quote(a) for a in args)
        named.append(text)
        if line:
            lines.append('%s%s %s' % (into, line, text))
    lines = ['(%s)' % line for line in lines] if len(lines) > 1 else lines
    return {'tests': ' '.join(named), 'command': ' && '.join(lines)}


# ---------------------------------------------------------------------------
# what is shown
# ---------------------------------------------------------------------------

def _s(n, word):
    return '%d %s%s' % (n, word, '' if n == 1 else 's')


def read(folder, base, apps=None, spec_root=None, coverage=None, served=()):
    """{sections, run, headline} of the work in progress since a commit; `served`: its routes."""
    top = behaviour.git(folder, 'rev-parse', '--show-toplevel').decode().strip()
    held = sl.PROJECT
    try:
        reader = Reader(top, behaviour.applications(top) if apps is None else apps)
        code, own = changed_code(top, base, reader)
        reqs = requirements(folder, top, spec_root, code)
        shown = code[:MAX_FUNCTIONS]
        alive = [r for r in shown if r['status'] != 'removed']
        sources = Sources(top, reader, Served(served))
        recorded = Recorded(top, base, sources, coverage)
        ran = {r['key']: recorded.of(r) for r in alive}
        found = sources.exercised([r for r in alive if not (ran[r['key']] and ran[r['key']][0])])
        proved = collections.defaultdict(list)      # code key -> the tests of its requirements
        for _node, rows, tests in reqs:
            for r in rows:
                proved[r['key']] += tests
        run = collections.OrderedDict()
        for t in own:
            run[(t['file'], t['name'])] = {'name': t['name'], 'file': t['file'], 'line': t['line']}
        for r in shown:
            r['tests'] = []
            if r['status'] == 'removed':
                continue
            tests, through = found.get(r['key'], ([], ''))
            r['ran'] = ran[r['key']]
            if r['ran'] and r['ran'][0]:
                tests, through = r['ran'][0], ''
            those = proved[r['key']] + tests
            if through and not proved[r['key']]:
                r['through'] = through
            for t in those:
                key = (t['file'], t['name'])
                if key not in {(x['file'], x['name']) for x in r['tests']}:
                    r['tests'].append(t)
                    run.setdefault(key, t)
            if not r['tests'] and r['kind'] in CALLABLE:
                r['apart'] = no_test_asked(r, sl.read_at(top, None, r['file']) or '')
                r['route'] = None if r['apart'] or r['kind'] == 'page' else sources.route_of(r)
        return dict(_shown(top, shown, reqs, list(run.values()), recorded.recording, reader.unread), run=command(top, reader, list(run.values())),
                    left_out=len(code) - len(shown))
    finally:
        sl.PROJECT = held


@functools.lru_cache(maxsize=32)
def _functions(source):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        try:
            return [n for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        except (SyntaxError, ValueError, RecursionError):
            return []


def no_test_asked(row, source):
    """Why nobody would write a test for a function, or ''."""
    if MIGRATION.search(row['file']):
        return 'migration'
    if TEST_DATA.search(row['file']):
        return 'test data'
    if row['file'].endswith('.py'):
        name = row['name'].split('.')[-1]
        func = next((n for n in _functions(source) if n.name == name and row['line'] in (n.lineno, *[d.lineno for d in n.decorator_list])), None)
        if func is None:
            return ''
        body = [s for s in func.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
        if all(isinstance(s, ast.Pass) or isinstance(s, ast.Raise) and 'NotImplementedError' in ast.dump(s) for s in body):
            return 'only declared'
        if name == '__init__' and all(isinstance(s, ast.Assign) and isinstance(s.value, ast.Name) for s in body):
            return 'keeps its arguments'
    elif row['name'].endswith('.__construct'):
        text = '\n'.join(source.split('\n')[row['line'] - 1:])
        if re.match(r'[^{;]*\{\s*\}', text):
            return 'keeps its arguments'
    return ''


def _first(row):
    """Where a function without a test comes: what a route answers, what it goes through, the rest, the screens, the scripts."""
    if row['route']:
        how, label = row['route']
        return (0 if how == 'answers' else 1, label.split()[0] in READS)
    return (4 if APART.search(row['file']) else 3 if row['kind'] in ('component', 'hook', 'page') or row['file'].endswith(('x', '.vue')) else 2, False)


def _tested(row):
    """How many tests a function has, and how that is known."""
    if row['ran'] and row['ran'][0]:
        return '%s ran it' % _s(row['ran'][1], 'test')
    if not row['tests']:
        return 'run by the tests, which ones is not recorded'
    return _s(len(row['tests']), 'test')


def _way(row):
    """What the tests of a function reach it through."""
    way = row.get('through') or ''
    return way if way.startswith('likely: ') else way and 'through ' + (way.split(' (')[0] if ' ' in way else way.split('.')[-1])      # GET /orders (orders.index)


def _shown(top, code, reqs, tests, recording=None, unread=None):
    ref = lambda t: {'label': t['name'], 'file': t['file'], 'line': t['line']}      # noqa: E731
    line = lambda label, r, detail='', **more: dict(                                # noqa: E731
        {'label': label, 'detail': detail, 'was': '', 'file': r['file'], 'line': r['line'], 'gone': False, 'routes': []}, **more)
    out = []

    def add(kind, title, tone, entries, note=''):
        if entries:
            out.append({'kind': kind, 'title': title, 'tone': tone, 'count': len(entries), 'entries': entries, 'note': note})

    alive = [r for r in code if r['status'] != 'removed']
    # an Odoo route that extends another without its path: a test names neither, nothing can be said
    apart = {r['key'] for r in alive if r['kind'] == 'route' and r['profile'] == 'odoo' and not uris(r) and not r['tests']}
    calls = [r for r in alive if r['kind'] in CALLABLE and r['key'] not in apart]
    seen = lambda r: r['tests'] or r['ran'] and r['ran'][2]                         # noqa: E731
    aside = {r['key']: r['apart'] for r in calls if not seen(r) and r['apart']}
    calls = [r for r in calls if r['key'] not in aside]
    untested = sorted((r for r in calls if not seen(r)), key=_first)
    new = lambda r: 'new' if r['status'] == 'added' else ''                         # noqa: E731
    entries = []
    for node, rows, _tests in reqs:
        source, _, at = (node.get('source') or '').rpartition(':')
        spec = sl.relpath(os.path.join(os.path.realpath(node['root']), source), os.path.realpath(top))
        entries.append(line((node.get('title') or node['id']).replace('`', ''), {'file': spec, 'line': int(at) if at.isdigit() else 1},
                            ', '.join(r['name'].split('.')[-1] for r in rows[:3]) + (' and %d more' % (len(rows) - 3) if rows[3:] else ''),
                            requirement=node['id'], spec=node['root'],
                            routes=[dict(ref(r), gone=r['status'] == 'removed') for r in rows]))
    add('work-requirements', 'Requirements to keep true', 'warn', entries,
        'Written on the code you changed: still true, or to be reworded with it.')
    add('work-untested', 'No test found', 'warn', [
        line(r['name'], r, ', '.join(x for x in (r['route'] and ' '.join(r['route']), new(r), r['ran'] and 'not run on ' + recording.date) if x)) for r in untested],
        'No test was found that calls them or asks for their route. A test may reach them another way: a question, not a verdict.')
    add('work-tested', 'Functions with tests', '', [
        line(r['name'], r, ', '.join(x for x in (new(r), _tested(r), _way(r)) if x),
             routes=[ref(t) for t in r['tests']])
        for r in calls if seen(r)],
        'What the tests ran on %s (%s) counts.' % (recording.date, os.path.basename(recording.path)) if recording else '')
    add('work-other', 'Other code changed', '', [
        line(r['name'], r, ', '.join(x for x in (aside.get(r['key']) or ('route of another module' if r['key'] in apart else r['kind']), new(r)) if x))
        for r in alive if r['kind'] not in CALLABLE or r['key'] in apart or r['key'] in aside])
    add('work-removed', 'Code removed', '', [line(r['name'], r, gone=True) for r in code if r['status'] == 'removed'])
    add('work-unread', 'Files not read', '', [
        line('%s: %s' % (languages.LANGUAGES[name][0], _s(len(files), 'file')), {'file': files[0], 'line': 1}, languages.fix(name))
        for name, files in (unread or {}).items()],
        'diloom reads the functions of these languages with an optional parser, downloaded once by the command given.')
    add('work-tests', 'Tests to run', '', [line(t['name'], t, os.path.basename(t['file'])) for t in tests])
    said = ''
    if calls or reqs:
        said = '%s changed' % _s(len(calls), 'function')
        routed = sum(1 for r in untested if r['route'])
        said += ', %d with no test found' % len(untested) + (', %d of them behind a route' % routed if routed else '') if untested else ', each with a test' if calls else ''
        said += ('; %s to keep true' % _s(len(reqs), 'requirement') if reqs else '') + '.'
    return {'sections': out, 'headline': said}


def text(work, limit=12):
    """The sections for a terminal, after the ones of `diloom diff`."""
    out = ['', work['headline'] or 'No function changed.']
    for s in work['sections']:
        out += ['', '%s (%d)' % (s['title'], s['count'])]
        for e in s['entries'][:limit]:
            out.append('  %s%s  %s:%d' % (e['label'], '  (%s)' % e['detail'] if e['detail'] else '', e['file'], e['line']))
        if s['count'] > limit:
            out.append('  … and %d more (--all)' % (s['count'] - limit))
    if work['left_out']:
        out += ['', '%d more functions changed: too many to look for their tests.' % work['left_out']]
    if work['run']['command']:
        out += ['', 'Run them:', '  ' + work['run']['command']]
    elif work['run']['tests']:
        out += ['', 'Tests to name:', '  ' + work['run']['tests']]
    return '\n'.join(out) + '\n'
