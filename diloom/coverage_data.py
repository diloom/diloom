"""What the tests really ran, read from the file coverage.py leaves (`.coverage`, SQLite), without
coverage.py installed: the lines run in each file and, when they were recorded, the tests that ran
them (`dynamic_context = test_function`, or `pytest --cov-context=test`). It only adds facts: a
function not run in a recording may be run by tests the recording left out (review.work.007)."""
import ast
import collections
import datetime
import os
import re
import sqlite3
import warnings


def _bits(blob):
    return {8 * i + b for i, byte in enumerate(blob) for b in range(8) if byte >> b & 1}


class Recording:
    """One `.coverage` file."""

    def __init__(self, path):
        self.path, self.time = path, os.path.getmtime(path)
        with open(path, 'rb') as fh:
            if fh.read(15) != b'SQLite format 3':
                raise ValueError('not a coverage.py file')
        # immutable: nothing is written beside the file, not even a lock
        self.db = sqlite3.connect('file:%s?mode=ro&immutable=1' % path.replace('%', '%25').replace('?', '%3f').replace('#', '%23'), uri=True)
        self.files = {p.replace('\\', '/'): i for i, p in self.db.execute('select id, path from file')}
        self.contexts = dict(self.db.execute('select id, context from context'))
        self.arcs = self.db.execute("select value from meta where key = 'has_arcs'").fetchone() in (('1',), ('True',), (1,))
        self.held = {}

    @property
    def date(self):
        return datetime.date.fromtimestamp(self.time).isoformat()

    def _id(self, top, rel):
        full = os.path.join(os.path.realpath(top), rel).replace(os.sep, '/')
        if full in self.files:
            return self.files[full]
        # recorded elsewhere (a container, a server of tests): the only file that ends the same way
        ends = [i for p, i in self.files.items() if p == rel or p.endswith('/' + rel)]
        return ends[0] if len(ends) == 1 else None

    def lines(self, top, rel):
        """{line run: the contexts it ran in}; None when the file is not in the recording."""
        if rel not in self.held:
            file_id, out = self._id(top, rel), None
            if file_id is not None:
                out = collections.defaultdict(set)
                if self.arcs:
                    for ctx, a, b in self.db.execute('select context_id, fromno, tono from arc where file_id = ?', (file_id,)):
                        for n in (a, b):
                            if n > 0:
                                out[n].add(self.contexts.get(ctx, ''))
                else:
                    for ctx, blob in self.db.execute('select context_id, numbits from line_bits where file_id = ?', (file_id,)):
                        for n in _bits(blob):
                            out[n].add(self.contexts.get(ctx, ''))
            self.held[rel] = out or None
        return self.held[rel]


def open_recording(path):
    """The recording at a path; None when there is none or it cannot be read."""
    try:
        return Recording(path) if os.path.isfile(path) else None
    except (OSError, ValueError, sqlite3.Error):
        return None


class _Version:
    """A version of a Python file: where its functions are, and which lines say something."""

    def __init__(self, source):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', SyntaxWarning)
            tree = ast.parse(source)
        self.bodies, self.said, self.at_import = {}, {1}, []      # line 1: a file only of comments
        for node in ast.walk(tree):
            if hasattr(node, 'lineno'):
                self.said |= {node.lineno, node.end_lineno}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom, ast.Assign)):
                self.at_import.append({node.lineno} | {d.lineno for d in getattr(node, 'decorator_list', [])})
        self._walk(tree, '')

    def _walk(self, node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if not isinstance(child, ast.ClassDef):
                    first = child.body[0]
                    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and child.body[1:]:
                        first = child.body[1]
                    self.bodies[prefix + child.name] = range(max(first.lineno, child.lineno), child.end_lineno + 1)
                self._walk(child, prefix + child.name + '.')
            else:
                self._walk(child, prefix)

    def fits(self, lines):
        """Whether the lines run can be those of this version: each says something, and what runs when
        the file is loaded ran, when it was recorded at all."""
        ran = [bool(at & lines) for at in self.at_import]
        return lines <= self.said and (not any(ran) or sum(ran) >= 0.9 * len(ran))


def ran(recording, top, rel, name, versions):
    """The contexts in which a function ran; None when the recording cannot tell. `versions` are the
    sources the file may have been recorded at, the likeliest first."""
    lines = recording.lines(top, rel)
    if not lines:
        return None
    for source in versions:
        try:
            version = _Version(source) if source else None
        except (SyntaxError, ValueError):
            version = None
        if version and version.fits(set(lines)):
            if name not in version.bodies:
                return None
            body = version.bodies[name]
            return {c for n in body if n in lines for c in lines[n]}
    return None


def tests_of(context):
    """[(words of the path, name)], the likeliest first, of the test a context names:
    `tests/test_a.py::T::test_b[1]|call` of pytest-cov, `tests.test_a.T.test_b` of coverage.py; [] for
    what no test did."""
    said = context.split('|')[0]
    if '::' in said:
        path, _, name = said.partition('::')
        return [(re.sub(r'\.py$', '', path).split('/'), re.sub(r'\[.*\]$', '', name).replace('::', '.'))]
    parts = said.split('.')
    function, method = (parts[:-1], parts[-1]), (parts[:-2], '.'.join(parts[-2:]))
    if len(parts) < 2:
        return []
    return [function] if len(parts) == 2 else [method, function] if parts[-2][:1].isupper() else [function, method]
