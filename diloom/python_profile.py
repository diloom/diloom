"""Profile python: a Python project built on no framework the other profiles know
(scripts, data pipelines, command-line tools) (cap.profiles.python).

Its code is read as every Python file is (`spec_lib.parse_python`: functions,
classes and their methods), with what makes the project start and what tests it:

    main            the main block of a module (`if __name__ == "__main__":`),
                    the symbol `<path>::__main__`: where an operator starts it
    console_script  a function a console script of the project names
                    (`[project.scripts]`, `[tool.poetry.scripts]`, the
                    `console_scripts` of setup.cfg or setup.py)
    test            pytest functions and unittest methods, with the project
                    functions they call (`refs`, resolved through the imports
                    of their module)

Also here: detection and the units proposed at init.
"""
import ast
import collections
import hashlib
import os
import re

import spec_lib as sl
from spec_lib import Symbol

# Folders no unit is made of: tests, documentation, data and deployment (profiles.python.002).
LEFT_OUT = {'tests', 'test', 'docs', 'doc', 'data', 'datasets', 'deploy', 'deployment', 'deployments',
            'infra', 'k8s', 'helm', 'terraform', 'ansible', 'docker'}
# Folders never read: environments, builds and caches.
SKIP_DIRS = {'node_modules', '.venv', 'venv', 'env', 'build', 'dist', 'site-packages', '__pycache__', '.git',
             '.tox', '.nox', '.mypy_cache', '.pytest_cache', '.eggs'}
# Modules of the root that set up the project rather than do its work.
SETUP_MODULES = {'setup.py', 'conftest.py', 'noxfile.py', 'fabfile.py', 'tasks.py', '__init__.py',
                 '__main__.py'}
SCRIPT_RE = re.compile(r'''^\s*["']?[\w.-]+["']?\s*=\s*["']?([\w.]+)\s*:\s*([\w.]+)''')


def _read(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as fh:
            return fh.read()
    except OSError:
        return ''


def _walk(root, depth=None):
    top = root.rstrip(os.sep).count(os.sep)
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith('.'))
        if depth is not None and dirpath.count(os.sep) - top >= depth:
            dirs[:] = []
        yield dirpath, dirs, files


def _snake(name):
    s = re.sub(r'(?<!^)(?=[A-Z])', '_', name).lower()
    return re.sub(r'[^a-z0-9_]', '_', s).strip('_')


def is_test(rel):
    """pytest and unittest modules: under a tests folder, test_*.py, *_test.py, conftest.py."""
    p = '/' + rel.replace(os.sep, '/')
    base = p.rsplit('/', 1)[-1]
    return ('/tests/' in p or '/test/' in p
            or bool(re.match(r'(?:test_\w*|\w+_test|conftest)\.py$', base)))


# ---------------------------------------------------------------------------
# detection and units (init)
# ---------------------------------------------------------------------------

def detect(code_root):
    """True when the code holds Python modules (profiles.python.001): asked once no
    other profile recognised its framework, so a plain Python project is not refused."""
    for dirpath, _dirs, files in _walk(code_root, depth=4):
        rel = os.path.relpath(dirpath, code_root).replace(os.sep, '/')
        if rel != '.' and rel.split('/')[0] in LEFT_OUT:
            continue
        if any(f.endswith('.py') for f in files):
            return True
    return False


def source_root(code_root):
    """`src` when the project keeps its code there, else the root."""
    src = os.path.join(code_root, 'src')
    if os.path.isdir(src) and any(f.endswith('.py') for _d, _ds, fs in _walk(src) for f in fs):
        return 'src'
    return ''


def _count(path):
    if os.path.isfile(path):
        return 1
    return sum(1 for _d, _ds, fs in _walk(path) for f in fs if f.endswith('.py'))


def propose_units(code_root):
    """One unit per package and per module of the source folder (src/, else the root);
    tests, documentation, data and deployment folders make none (profiles.python.002).
    A test module named after a unit (test_<unit>.py, <unit>_test.py) joins it; the
    other tests stay with the first unit, as the fastapi profile keeps them."""
    units, sizes = collections.OrderedDict(), {}
    base = source_root(code_root)
    root = os.path.join(code_root, base)
    for name in sorted(os.listdir(root)):
        full = os.path.join(root, name)
        if name.startswith(('.', '_')) or name in LEFT_OUT or name in SKIP_DIRS:
            continue
        if os.path.isdir(full):
            if not _count(full) or not (base or os.path.exists(os.path.join(full, '__init__.py'))):
                continue                # a folder of the root is code only as a package
            unit = _snake(name)
        elif name.endswith('.py') and (base or name not in SETUP_MODULES):
            unit = _snake(name[:-3])
        else:
            continue
        if not unit:
            continue
        if unit in units:
            unit += '_module'
        rel = '/'.join(x for x in (base, name) if x)
        units[unit] = [rel]
        sizes[unit] = _count(full)
    tests = [t for t in ('tests', 'test') if os.path.isdir(os.path.join(code_root, t))]
    for t in tests:
        for dirpath, _dirs, files in _walk(os.path.join(code_root, t)):
            for f in sorted(files):
                unit = next((u for u in units if f in ('test_%s.py' % u, '%s_test.py' % u)
                             or f.startswith('test_%s_' % u) and f.endswith('.py')), None)
                if unit:
                    units[unit].append(os.path.relpath(os.path.join(dirpath, f), code_root).replace(os.sep, '/'))
    if tests and units:                 # the longest prefix wins: a test named after a unit stays there
        units[next(iter(units))] += tests
    return units, sizes


# ---------------------------------------------------------------------------
# console scripts and parsing
# ---------------------------------------------------------------------------

_SCRIPTS = {}


def console_scripts(code_root):
    """{(module, function): script}: the console scripts the project declares in
    pyproject.toml (`[project.scripts]`, `[tool.poetry.scripts]`), setup.cfg
    (`console_scripts =`) or setup.py (`'name = module:function'`)."""
    paths = [os.path.join(code_root, n) for n in ('pyproject.toml', 'setup.cfg', 'setup.py')]
    stamp = tuple(os.path.getmtime(p) if os.path.exists(p) else 0 for p in paths)
    memo = _SCRIPTS.get(code_root)
    if memo and memo[0] == stamp:
        return memo[1]
    out = {}

    def add(line):
        m = SCRIPT_RE.match(line)
        if m:
            out[(m.group(1), m.group(2))] = line.split('=', 1)[0].strip().strip('"\'')
    section = ''
    for line in _read(paths[0]).splitlines():
        if line.strip().startswith('['):
            section = line.strip()
        elif section in ('[project.scripts]', '[tool.poetry.scripts]'):
            add(line)
    inside = False
    for line in _read(paths[1]).splitlines():
        if re.match(r'\s*console_scripts\s*=', line):
            inside = True
            add(line.split('=', 1)[1])
        elif inside and line[:1] in (' ', '\t') and line.strip():
            add(line)
        else:
            inside = False
    for text in re.findall(r'''["']([\w.-]+\s*=\s*[\w.]+\s*:\s*[\w.]+)["']''', _read(paths[2])):
        add(text)
    _SCRIPTS[code_root] = (stamp, out)
    return out


def context(code_root):
    """What the parse of a module depends on beyond its text: the console scripts."""
    return hashlib.sha1(repr(sorted(console_scripts(code_root).items())).encode()).hexdigest()[:12]


def module_name(rel):
    """Dotted module of a file: src/pipeline/scoring.py -> pipeline.scoring."""
    parts = rel.replace(os.sep, '/')[:-3].split('/')
    if parts[-1] == '__init__':
        parts = parts[:-1]
    if parts and parts[0] == 'src':
        parts = parts[1:]
    return '.'.join(parts)


def _main_block(node):
    """`if __name__ == "__main__":`"""
    if not isinstance(node, ast.If) or not isinstance(node.test, ast.Compare):
        return False
    sides = [node.test.left] + list(node.test.comparators)
    return any(isinstance(s, ast.Name) and s.id == '__name__' for s in sides) and \
        any(isinstance(s, ast.Constant) and s.value == '__main__' for s in sides)


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        return '.'.join([node.id] + parts[::-1])
    return ''


def _refs(node):
    """Dotted names a test calls (`scoring.rank`, `rank`, `Ranker.fit`)."""
    out = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            name = _dotted(sub.func)
            if name and not name.startswith(('self.', 'cls.')):
                out.add(name)
    return sorted(out)


def _imports(tree, rel):
    """{local name: dotted target} of a module's imports, relative ones resolved."""
    out = {}
    package = module_name(rel).split('.')
    if not rel.endswith('__init__.py'):
        package = package[:-1]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.asname:
                    out[a.asname] = a.name
                else:
                    out[a.name.split('.')[0]] = a.name.split('.')[0]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ''
            if node.level:
                head = package[:len(package) - node.level + 1] if node.level > 1 else package
                base = '.'.join([p for p in head if p] + ([base] if base else []))
            for a in node.names:
                if a.name != '*':
                    out[a.asname or a.name] = '%s.%s' % (base, a.name) if base else a.name
    return out


def parse_python(path, source, is_test=False):
    """The symbols of `spec_lib.parse_python`, plus the main block of the module,
    the console scripts marked (profiles.python.003), and the calls of each test
    (profiles.python.004)."""
    symbols = sl.parse_python(path, source, is_test=is_test)
    if any(s.kind == 'error' for s in symbols):
        return symbols
    tree = sl.parse_module(source)
    for node in tree.body:
        if _main_block(node):
            symbols.append(Symbol('%s::__main__' % path, path, '__main__', 'main', node.lineno,
                                  node.end_lineno, {'doc': 'main block'}, sl._normalise(node)))
            break
    scripts = console_scripts(sl.PROJECT.code_root)
    if scripts:
        module = module_name(path)
        for s in symbols:
            script = scripts.get((module, s.name))
            if script and s.kind in ('function', 'method'):
                s.kind = 'console_script'
                s.info = dict(s.info, script=script)
    if is_test:
        imports = _imports(tree, path)
        nodes = {}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                nodes[node.name] = node
            elif isinstance(node, ast.ClassDef):
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        nodes['%s.%s' % (node.name, sub.name)] = sub
        for s in symbols:
            node = nodes.get(s.name)
            if s.kind == 'test' and node is not None:
                refs = _refs(node)
                # calls: the names alone, as the other profiles give them (the inventory's
                # candidate tests and the bundle's related tests read them)
                calls = sorted({r.split('.')[-1] for r in refs} - sl.GENERIC_CALLS)
                s.info = dict(s.info, refs=refs, calls=calls,
                              imports={k: v for k, v in imports.items()
                                       if k in {r.split('.')[0] for r in refs}})
    return symbols


# ---------------------------------------------------------------------------
# tests linked to the functions they exercise (profiles.python.004)
# ---------------------------------------------------------------------------

def exercises(project, symbols):
    """{test key: [function, class and method keys]}: what each test calls, its
    names resolved through the imports of its module (`import scoring` then
    `scoring.rank()`, `from scoring import rank`), else a name only one symbol of
    the project has."""
    code = [s for s in symbols if s.kind in ('function', 'method', 'class', 'console_script')
            and not project.is_test(s.path)]
    by_key = {s.key: s for s in code}
    modules = collections.defaultdict(set)      # dotted module (and each of its suffixes) -> paths
    for path in {s.path for s in code}:
        parts = module_name(path).split('.')
        for i in range(len(parts)):
            modules['.'.join(parts[i:])].add(path)
    names = collections.defaultdict(set)
    for s in code:
        names[s.name.split('.')[-1]].add(s.key)
    out = {}
    for t in symbols:
        if t.kind != 'test' or not isinstance(t.info, dict):
            continue
        imports, hits = t.info.get('imports') or {}, []
        for ref in t.info.get('refs') or []:
            head, _, rest = ref.partition('.')
            dotted = imports.get(head, head) + ('.' + rest if rest else '')
            parts, found = dotted.split('.'), None
            for i in range(len(parts) - 1, 0, -1):
                paths = modules.get('.'.join(parts[:i])) or set()
                keys = ['%s::%s' % (p, '.'.join(parts[i:])) for p in sorted(paths)]
                keys = [k for k in keys if k in by_key]
                if len(keys) == 1:
                    found = keys[0]
                    break
            if found is None:
                last = parts[-1]
                keys = names.get(last) or set()
                if len(keys) == 1 and last not in sl.GENERIC_CALLS:
                    found = next(iter(keys))
            if found and found not in hits:
                hits.append(found)
        out[t.key] = hits
    return out


def graph_exercises(project):
    """The `exercises` index of the graph: each pytest or unittest test of the
    project with the functions it exercises (profiles.python.004)."""
    symbols = []
    for unit in project.all_units():
        symbols += sl.module_symbols(project.code_root, unit)
    return dict(sorted(exercises(project, symbols).items()))
