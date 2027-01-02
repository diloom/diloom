"""Shared code for extract_specs.py and spec_drift.py.

Standard library only, on purpose: the drift job runs in a bare python image
and must start in seconds. Python sources go through ``ast``, XML through
``expat`` (it reports the line of every start and end tag, which
ElementTree does not and lxml would cost a dependency for), CSV through
``csv``.

The unit everything hangs on is the *symbol*: a field, a method, a view, an
ACL row... identified by a stable key ``<repo path>::<name>`` and carrying
the lines it spans. Specs anchor requirements on symbol keys, never on line
numbers, so a requirement survives the code moving around it; the drift
check maps a diff's hunks back to symbols to find the requirements touched.
"""
import ast
import csv
import functools
import glob
import io
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
import warnings
from dataclasses import asdict, dataclass, field
from datetime import datetime
from xml.parsers import expat

GENERIC_CALLS = {
    # ORM and unittest plumbing: calling them says nothing about which
    # business rule a test exercises.
    'create', 'write', 'unlink', 'search', 'search_count', 'browse', 'read',
    'ensure_one', 'filtered', 'mapped', 'sorted', 'exists', 'sudo', 'ref',
    'with_user', 'with_context', 'with_company', 'flush_recordset',
    'invalidate_recordset', 'get', 'append', 'update', 'setdefault', 'items',
    'keys', 'values', 'join', 'format', 'strip', 'split', 'assertEqual',
    'assertTrue', 'assertFalse', 'assertIn', 'assertNotIn', 'assertRaises',
    'assertAlmostEqual', 'assertGreater', 'assertLess', 'assertIsNone',
    'assertRaisesRegex', 'assertRecordValues', 'assertCountEqual',
    'setUpClass', 'setUp', 'super', 'len', 'int', 'float', 'str', 'list',
    'dict', 'set', 'bool', 'new', 'id', 'today', 'env', 'patch', 'object',
    'subTest', 'assertNotEqual', 'assertGreaterEqual', 'assertLessEqual',
    'assertIsNotNone', 'assertIs', 'execute', 'fetchone', 'fetchall',
    'action_post', 'action_confirm', 'commit', 'flush_all', 'invalidate_all',
}

ODOO_SPECIAL_METHODS = {'create', 'write', 'unlink', 'copy', 'default_get',
                        'name_get', '_compute_display_name'}


def relpath(path, start=os.curdir):
    """`path` from `start`, always with slashes: specs, units and git write paths this way, and Windows does not."""
    return os.path.relpath(path, start).replace(os.sep, '/')


@dataclass
class Symbol:
    key: str          # "<repo path>::<name>"
    path: str         # repo-relative path
    name: str         # qualified name inside the file
    kind: str
    start: int
    end: int
    info: dict = field(default_factory=dict)
    norm: str = ''    # behaviour fingerprint (see _normalise); not exported

    def export(self):
        data = asdict(self)
        data.pop('norm')
        return data


# ---------------------------------------------------------------------------
# Python
# ---------------------------------------------------------------------------

def _literal(node, limit=160):
    """Short source-like text of an AST node, for facts and prompts."""
    try:
        text = ast.unparse(node)
    except Exception:  # pragma: no cover - unparse handles every node in 3.9+
        text = node.__class__.__name__
    return text if len(text) <= limit else text[:limit] + '…'


def _strip_docstrings(node):
    """Copy of ``node`` without docstrings, so a comment or docstring edit
    leaves the fingerprint unchanged (comments never reach the AST)."""
    node = ast.parse(ast.unparse(node)).body[0] if not isinstance(
        node, ast.Module) else node
    for sub in ast.walk(node):
        body = getattr(sub, 'body', None)
        if (isinstance(body, list) and body
                and isinstance(body[0], ast.Expr)
                and isinstance(getattr(body[0], 'value', None), ast.Constant)
                and isinstance(body[0].value.value, str)):
            sub.body = body[1:] or [ast.Pass()]
    return node


def _normalise(node):
    """Behaviour fingerprint of a definition: its AST without docstrings,
    positions or comments. Two versions with the same fingerprint behave the
    same; the converse does not hold (a renamed local changes it)."""
    try:
        return ast.dump(_strip_docstrings(node), annotate_fields=False)
    except Exception:
        return _literal(node, 100000)


def _decorators(func):
    out = []
    for dec in func.decorator_list:
        name = _literal(dec.func if isinstance(dec, ast.Call) else dec)
        args = []
        if isinstance(dec, ast.Call):
            args = [_literal(a) for a in dec.args]
            args += ['%s=%s' % (k.arg, _literal(k.value)) for k in dec.keywords]
        out.append({'name': name, 'args': args})
    return out


def _raises(func):
    """Messages of the exceptions a function raises, for constraint facts."""
    out = []
    for sub in ast.walk(func):
        if isinstance(sub, ast.Raise) and sub.exc is not None:
            exc = sub.exc
            name = _literal(exc.func if isinstance(exc, ast.Call) else exc, 60)
            msg = ''
            if isinstance(exc, ast.Call) and exc.args:
                first = exc.args[0]
                if isinstance(first, ast.Call) and first.args:
                    first = first.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    msg = first.value
                else:
                    msg = _literal(first, 200)
            out.append({'exception': name, 'message': msg[:240]})
    return out


def _calls(node):
    names = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            func = sub.func
            if isinstance(func, ast.Attribute):
                names.add(func.attr)
            elif isinstance(func, ast.Name):
                names.add(func.id)
    return names


def _strings(node):
    out = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            if 2 < len(sub.value) < 80 and '\n' not in sub.value:
                out.add(sub.value)
    return out


def _attrs(node):
    return {sub.attr for sub in ast.walk(node) if isinstance(sub, ast.Attribute)}


def _class_model(cls):
    name, inherit = None, []
    for stmt in cls.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and \
                isinstance(stmt.targets[0], ast.Name):
            target = stmt.targets[0].id
            try:
                value = ast.literal_eval(stmt.value)
            except Exception:
                continue
            if target == '_name':
                name = value
            elif target == '_inherit':
                inherit = [value] if isinstance(value, str) else list(value)
    return name or (inherit[0] if inherit else None), inherit


def status_problem(req):
    """What is wrong with the status of a parsed requirement (for messages)."""
    if req.get('status_written'):
        return 'status **%s** is not one of %s' % (req['status_written'], ', '.join(STATUSES))
    return 'no status: write **%s** on its id line' % '**, **'.join(STATUSES)


def parse_error(index, key):
    """Why the file of anchor `key` could not be read (a syntax error), or ''.
    Its anchors are then unknown: say that once instead of each of them."""
    sym = index.get(key.split('::', 1)[0] + '::<syntax-error>')
    return ((sym.info or {}).get('error') or 'syntax error') if sym is not None else ''


_BARE_EXCEPT = re.compile(r'^([ \t]*except\*?[ \t]+)(?!\()([^:\n#]+?,[^:\n#]+?)[ \t]*:', re.M)


def parse_module(source):
    """`ast.parse`, also for a module written for a newer Python than the one
    running: `except A, B:` (Python 3.14, PEP 758) is read as `except (A, B):`,
    on the same line, so every line number is kept."""
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', SyntaxWarning)      # "\\s" in the code read is not diloom's to say
        warnings.simplefilter('ignore', DeprecationWarning)
        try:
            return ast.parse(source)
        except SyntaxError as exc:
            fixed = _BARE_EXCEPT.sub(r'\1(\2):', source)
            if fixed == source:
                raise
            try:
                return ast.parse(fixed)
            except SyntaxError:
                raise exc from None


def parse_python(path, source, is_test=False):
    try:
        tree = parse_module(source)
    except SyntaxError as exc:
        return [Symbol(path + '::<syntax-error>', path, '<syntax-error>',
                       'error', 1, len(source.splitlines()) or 1,
                       {'error': str(exc)})]
    symbols = []

    def start_of(node):
        decos = getattr(node, 'decorator_list', [])
        return min([node.lineno] + [d.lineno for d in decos])

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            kind = 'test' if is_test and node.name.startswith('test') else 'function'   # pytest
            decos = _decorators(node)
            route = _web_route(decos)
            info = {'doc': (ast.get_docstring(node) or '')[:600], 'decorators': decos}
            if route:
                kind = 'route'
                info.update(route, guards=_route_guards(node, {}, decos))
            symbols.append(Symbol(
                '%s::%s' % (path, node.name), path, node.name, kind,
                start_of(node), node.end_lineno, info, _normalise(node)))
            nested = _app_factory(path, node, start_of, {s.name for s in symbols})
            if nested:
                info['factory'] = True      # its body is the routes below: cited by signature
            symbols.extend(nested)
        elif isinstance(node, ast.ClassDef):
            symbols.extend(_parse_class(path, node, is_test, start_of))
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and \
                isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Constant) and \
                isinstance(node.value.value, str) and DDL_RE.search(node.value.value):
            # a schema kept as SQL text: its tables, keys and checks are declared rules
            name = node.targets[0].id
            symbols.append(Symbol('%s::%s' % (path, name), path, name, 'schema', node.lineno,
                                  node.end_lineno, {}, _normalise(node)))
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            # a module constant (DEFAULTS, MAX_DAYS...): where a parameter's
            # default lives, so a parameter can anchor to it
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if len(targets) == 1 and isinstance(targets[0], ast.Name) and \
                    targets[0].id.isupper() and node.value is not None:
                name = targets[0].id
                symbols.append(Symbol('%s::%s' % (path, name), path, name, 'constant', node.lineno,
                                      node.end_lineno, {}, _normalise(node)))
    return symbols


# Web routes declared by decorators (FastAPI, Flask, Starlette...): `@app.get("/x")`,
# `@router.post("/x")`, `@bp.route("/x", methods=["POST"])`.
WEB_VERBS = ('get', 'post', 'put', 'patch', 'delete', 'head', 'options', 'route', 'api_route', 'websocket')
DDL_RE = re.compile(r'\bCREATE\s+(?:UNIQUE\s+)?(?:TABLE|INDEX)\b', re.I)


def _web_route(decos):
    for d in decos:
        owner, _, verb = d['name'].rpartition('.')
        if owner and verb in WEB_VERBS and d['args'] and re.match(r'''^['"]/''', d['args'][0]):
            uri = d['args'][0][1:-1]
            methods = next((a.split('=', 1)[1] for a in d['args'] if a.startswith('methods=')), '')
            verbs = re.findall(r'[A-Za-z]+', methods) if methods else []
            v = verb if verb not in ('route', 'api_route') else (verbs[0] if verbs else 'get')
            return {'verb': v.lower(), 'uri': uri}
    return None


def _route_guards(func, aliases, decos):
    """Dependencies a route declares (FastAPI `Depends(...)`, directly or through an
    `X = Annotated[User, Depends(...)]` alias): the text of what they call."""
    out = []

    def from_text(text):
        for m in re.finditer(r'(?:Depends|Security)\(\s*([^()]*(?:\([^()]*\))?)', text):
            if m.group(1).strip():
                out.append(m.group(1).strip())
    args = func.args.args + func.args.kwonlyargs
    for a in args:
        if a.annotation is None:
            continue
        text = _literal(a.annotation, 400)
        from_text(text)
        for name in re.findall(r'\b([A-Z]\w*)\b', text):
            if name in aliases:
                from_text(aliases[name])
    for default in func.args.defaults + [d for d in func.args.kw_defaults if d is not None]:
        from_text(_literal(default, 400))
    for d in decos:
        for arg in d['args']:
            if arg.startswith('dependencies='):
                from_text(arg)
    return list(dict.fromkeys(out))


def _app_factory(path, func, start_of, taken):
    """Functions nested in an application factory (`def create_app(): ... @app.get(...)`):
    its routes and the helpers they share. Only when the function declares a route,
    so ordinary closures stay inside their function."""
    inner = [n for n in func.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if not any(_web_route(_decorators(n)) for n in inner):
        return []
    aliases = {}
    for n in func.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            aliases[n.targets[0].id] = _literal(n.value, 400)
    out = []
    for n in inner:
        decos = _decorators(n)
        route = _web_route(decos)
        info = {'doc': (ast.get_docstring(n) or '')[:600], 'decorators': decos, 'in_factory': func.name}
        if route:
            info.update(route, guards=_route_guards(n, aliases, decos))
        name = n.name if n.name not in taken else '%s.%s' % (func.name, n.name)
        taken.add(name)
        out.append(Symbol('%s::%s' % (path, name), path, name, 'route' if route else 'function',
                          start_of(n), n.end_lineno, info, _normalise(n)))
    return out


def _parse_class(path, cls, is_test, start_of):
    model, inherit = _class_model(cls)
    bases = [_literal(b) for b in cls.bases]
    out = [Symbol('%s::%s' % (path, cls.name), path, cls.name, 'class',
                  start_of(cls), cls.end_lineno,
                  {'model': model, 'inherit': inherit, 'bases': bases,
                   'doc': (ast.get_docstring(cls) or '')[:600]},
                  '')]
    computes = set()
    for stmt in cls.body:
        if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
            for kw in stmt.value.keywords:
                if kw.arg in ('compute', 'inverse', 'search') and \
                        isinstance(kw.value, ast.Constant):
                    computes.add(kw.value.value)
    for stmt in cls.body:
        qual = None
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and \
                isinstance(stmt.targets[0], ast.Name):
            target = stmt.targets[0].id
            value = stmt.value
            qual = '%s.%s' % (cls.name, target)
            if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) \
                    and _literal(value.func.value) == 'fields':
                info = {'model': model, 'type': value.func.attr,
                        'args': [_literal(a) for a in value.args]}
                for kw in value.keywords:
                    if kw.arg == 'help':
                        info['help'] = _literal(kw.value, 300)
                    else:
                        info[kw.arg] = _literal(kw.value)
                out.append(Symbol('%s::%s' % (path, qual), path, qual, 'field',
                                  stmt.lineno, stmt.end_lineno, info,
                                  _normalise(stmt)))
            elif target == '_sql_constraints' or (
                    isinstance(value, ast.Call)
                    and _literal(value.func).endswith('Constraint')):
                out.append(Symbol('%s::%s' % (path, qual), path, qual,
                                  'sql_constraint', stmt.lineno, stmt.end_lineno,
                                  {'model': model, 'value': _literal(value, 400)},
                                  _normalise(stmt)))
            elif target.startswith('_') and target not in ('_name', '_inherit',
                                                           '_description'):
                out.append(Symbol('%s::%s' % (path, qual), path, qual,
                                  'attribute', stmt.lineno, stmt.end_lineno,
                                  {'model': model, 'value': _literal(value, 200)},
                                  _normalise(stmt)))
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            qual = '%s.%s' % (cls.name, stmt.name)
            decos = _decorators(stmt)
            deco_names = {d['name'] for d in decos}
            if is_test and stmt.name.startswith('test'):
                kind = 'test'
            elif 'api.constrains' in deco_names:
                kind = 'constraint'
            elif 'api.onchange' in deco_names:
                kind = 'onchange'
            elif stmt.name in computes:
                kind = 'compute'
            elif any(n.endswith('route') for n in deco_names):
                kind = 'route'
            else:
                kind = 'method'
            info = {'model': model, 'decorators': decos,
                    'doc': (ast.get_docstring(stmt) or '')[:600],
                    'public': not stmt.name.startswith('_'),
                    'override': stmt.name in ODOO_SPECIAL_METHODS
                    or any('super' == c for c in _calls(stmt))}
            if kind in ('constraint', 'method', 'onchange', 'compute', 'route'):
                info['raises'] = _raises(stmt)
            if is_test:
                info['calls'] = sorted(_calls(stmt) - GENERIC_CALLS)
                info['attrs'] = sorted(_attrs(stmt))
                info['strings'] = sorted(_strings(stmt))[:40]
            out.append(Symbol('%s::%s' % (path, qual), path, qual, kind,
                              start_of(stmt), stmt.end_lineno, info,
                              _normalise(stmt)))
    return out


# ---------------------------------------------------------------------------
# XML (expat keeps line numbers)
# ---------------------------------------------------------------------------

class _Node:
    __slots__ = ('tag', 'attrs', 'children', 'text', 'start', 'end')

    def __init__(self, tag, attrs, start):
        self.tag, self.attrs, self.start = tag, attrs, start
        self.children, self.text, self.end = [], '', start

    def iter(self):
        yield self
        for child in self.children:
            yield from child.iter()

    def dump(self):
        """Canonical text, for the behaviour fingerprint."""
        inner = ''.join(c.dump() for c in self.children)
        attrs = ' '.join('%s=%r' % kv for kv in sorted(self.attrs.items()))
        return '<%s %s>%s%s</%s>' % (self.tag, attrs, ' '.join(
            self.text.split()), inner, self.tag)


def _xml_tree(source):
    parser = expat.ParserCreate()
    root = _Node('#root', {}, 1)
    stack = [root]

    def start(tag, attrs):
        node = _Node(tag, dict(attrs), parser.CurrentLineNumber)
        stack[-1].children.append(node)
        stack.append(node)

    def end(tag):
        node = stack.pop()
        node.end = parser.CurrentLineNumber

    def chars(data):
        stack[-1].text += data

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = chars
    parser.Parse(source.encode('utf-8') if isinstance(source, str) else source, True)
    return root


def _field_values(node):
    vals = {}
    for child in node.children:
        if child.tag == 'field' and 'name' in child.attrs:
            name = child.attrs['name']
            if 'ref' in child.attrs:
                vals[name] = 'ref(%s)' % child.attrs['ref']
            elif 'eval' in child.attrs:
                vals[name] = child.attrs['eval']
            elif child.children and name == 'arch':
                vals[name] = '<arch>'
            else:
                vals[name] = ' '.join(child.text.split())[:300]
    return vals


def _view_facts(node):
    facts = {'buttons': [], 'conditional_fields': []}
    for sub in node.iter():
        if sub.tag == 'button':
            facts['buttons'].append({k: v for k, v in sub.attrs.items()
                                     if k in ('name', 'type', 'string',
                                              'invisible', 'groups', 'confirm',
                                              'class')})
        elif sub.tag == 'field' and any(k in sub.attrs for k in (
                'invisible', 'readonly', 'required', 'groups')) and \
                sub.attrs.get('name') not in ('arch',):
            facts['conditional_fields'].append(
                {k: v for k, v in sub.attrs.items()
                 if k in ('name', 'invisible', 'readonly', 'required', 'groups')})
    return facts


XML_KIND = {
    'ir.ui.view': 'view', 'ir.rule': 'rule', 'ir.cron': 'cron',
    'ir.sequence': 'sequence', 'ir.config_parameter': 'param',
    'ir.actions.act_window': 'action', 'ir.actions.server': 'action',
    'ir.actions.client': 'action', 'ir.actions.report': 'action',
    'res.groups': 'group', 'mail.template': 'mail_template',
}


def parse_xml(path, source):
    try:
        root = _xml_tree(source)
    except expat.ExpatError as exc:
        return [Symbol(path + '::<xml-error>', path, '<xml-error>', 'error',
                       1, 1, {'error': str(exc)})]
    symbols = []
    seen = {}
    for node in root.iter():
        if node.tag not in ('record', 'template', 'menuitem', 'function',
                            'delete'):
            continue
        xmlid = node.attrs.get('id') or '%s:%d' % (node.tag, node.start)
        if xmlid in seen:
            continue
        seen[xmlid] = True
        model = node.attrs.get('model', '')
        if node.tag == 'record':
            kind = XML_KIND.get(model, 'data')
            info = {'model': model, 'fields': _field_values(node)}
            if kind == 'view':
                info.update(_view_facts(node))
        elif node.tag == 'template':
            kind, info = 'template', {'inherit_id': node.attrs.get('inherit_id', '')}
        elif node.tag == 'menuitem':
            kind, info = 'menu', dict(node.attrs)
        else:
            kind, info = 'xml_' + node.tag, dict(node.attrs)
        symbols.append(Symbol('%s::%s' % (path, xmlid), path, xmlid, kind,
                              node.start, node.end, info, node.dump()))
    return symbols


def parse_csv(path, source):
    symbols = []
    reader = csv.reader(io.StringIO(source))
    header = None
    for lineno, row in enumerate(reader, start=1):
        if not row:
            continue
        if header is None:
            header = row
            continue
        data = dict(zip(header, row))
        rid = data.get('id') or 'row%d' % lineno
        kind = 'acl' if path.endswith('ir.model.access.csv') else 'csv_row'
        symbols.append(Symbol('%s::%s' % (path, rid), path, rid, kind,
                              lineno, lineno, data, ','.join(row)))
    return symbols


@functools.lru_cache(maxsize=1)
def _readers_digest():
    """What reads a file decides its symbols: those kept by another version of this code are read again."""
    import hashlib
    here, digest = os.path.dirname(os.path.abspath(__file__)), hashlib.sha1()
    for name in sorted(os.listdir(here)):
        if name.endswith('.py'):
            with open(os.path.join(here, name), 'rb') as fh:
                digest.update(fh.read())
    return digest.hexdigest()


_SYMBOL_MEMO = {}


def _cache_context(path):
    """Project-wide facts a file's parse depends on (Laravel class hierarchy)."""
    if path.endswith('.php') and not path.endswith('.blade.php'):
        import php_laravel
        php_laravel.load_hierarchy(PROJECT.code_root)
        return php_laravel.hierarchy_digest()
    if path.endswith('.py') and PROJECT.profile == 'django':
        import django_profile           # the routes of the project, read from its URL configuration
        return 'django:' + django_profile.context(PROJECT.code_root)
    if path.endswith('.py') and PROJECT.profile == 'python':
        import python_profile           # the console scripts the project declares
        return 'python:' + python_profile.context(PROJECT.code_root)
    return ''


def parse_source(path, source):
    """Symbols of one file, cached by content (memory, then ~/.cache/diloom)."""
    import hashlib
    context = _cache_context(path)
    digest = hashlib.sha1(('%s\0%s\0%s\0%s' % (_readers_digest(), path, context, source))
                          .encode('utf-8', errors='replace')).hexdigest()
    if digest in _SYMBOL_MEMO:
        return list(_SYMBOL_MEMO[digest])
    root = os.environ.get('DILOOM_CACHE') or os.path.join(
        os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'), 'diloom', 'symbols')
    cache = os.path.join(root, digest[:2], digest + '.json')
    if os.path.exists(cache):
        try:
            with open(cache, encoding='utf-8') as fh:
                syms = [Symbol(**d) for d in json.load(fh)]
            _SYMBOL_MEMO[digest] = syms
            return list(syms)
        except (OSError, ValueError, TypeError):
            pass
    syms = _parse_source(path, source)
    _SYMBOL_MEMO[digest] = syms
    try:
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        tmp = cache + '.%d.tmp' % os.getpid()
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump([asdict(x) for x in syms], fh)
        os.replace(tmp, cache)
    except OSError:
        pass
    return list(syms)


def _parse_source(path, source):
    """Symbols of one file, whatever its type ([] for unknown types)."""
    is_test = PROJECT.is_test(path)
    if path.endswith('.py'):
        if PROJECT.profile == 'django':
            import django_profile
            return django_profile.parse_python(path, source, is_test=is_test)
        if PROJECT.profile == 'python':
            import python_profile       # main blocks, console scripts, what the tests call
            return python_profile.parse_python(path, source, is_test=is_test)
        return parse_python(path, source, is_test=is_test)
    if path.endswith('.xml'):
        return parse_xml(path, source)
    if path.endswith('.csv'):
        return parse_csv(path, source)
    if path.endswith('.blade.php'):
        from php_laravel import parse_blade
        return parse_blade(path, source)
    if path.endswith('.vue'):
        import vue
        return vue.parse_vue(path, source, is_test=is_test)
    if re.search(r'(?<!\.d)\.([cm]?[jt]s|[jt]sx)$', path):
        import ts_next
        return ts_next.parse_ts(path, source, is_test=is_test)
    if path.endswith('.php'):
        import php_laravel
        php_laravel.load_hierarchy(PROJECT.code_root)
        return php_laravel.parse_php(path, source, is_test=is_test)
    return []


# ---------------------------------------------------------------------------
# Repository access
# ---------------------------------------------------------------------------

def git(repo, *args, check=True):
    res = subprocess.run(['git', '-C', repo] + list(args), capture_output=True,
                         text=True)
    if check and res.returncode:
        raise RuntimeError('git %s: %s' % (' '.join(args), res.stderr.strip()))
    return res.stdout


def folder_in_git(root):
    """Where a folder is in its git repository: 'backend/', '' at the top or outside git. The paths of diloom are those
    of the folder, the ones git prints are those of the repository unless asked (`--relative`, `REV:./path`)."""
    return git(root, 'rev-parse', '--show-prefix', check=False).strip()


STAGED = ':staged'   # pseudo-revision: the git index (what `git commit` would record)


def diff_args(base, head):
    """git diff arguments between two revisions; head may be STAGED."""
    if head == STAGED:
        return ['--cached', base]
    return ['%s...%s' % (base, head)]


def read_at(repo, rev, path):
    """File content at a revision, None when absent. rev=None → worktree,
    rev=STAGED → the index. The path is the one in `repo`, which may be a folder of the git repository."""
    if rev == STAGED:
        res = subprocess.run(['git', '-C', repo, 'show', ':./%s' % path], capture_output=True)
        return None if res.returncode else res.stdout.decode('utf-8', errors='replace')
    if rev is None:
        full = os.path.join(repo, path)
        if not os.path.exists(full):
            return None
        with open(full, encoding='utf-8', errors='replace') as fh:
            return fh.read()
    res = subprocess.run(['git', '-C', repo, 'show', '%s:./%s' % (rev, path)],
                         capture_output=True)
    if res.returncode:
        return None
    return res.stdout.decode('utf-8', errors='replace')


SKIP_PARTS = ('/static/', '/i18n/', '/migrations/', '/upgrades/')


def odoo_js_kept(rel):
    """The JavaScript of an Odoo module that diloom reads: its own components and their tests
    (static/src, static/tests), never the libraries it ships nor minified files. A rule built only
    in the browser can then name the code that implements it."""
    path = '/' + rel
    return bool(re.search(r'/static/(src|tests)/', path)) and '/lib/' not in path and not path.endswith('.min.js')
LARAVEL_SKIP = ('vendor/', 'node_modules/', 'storage/', 'bootstrap/cache/',
                'public/', '.git/')
# Files each non-Odoo profile parses, and folders it never reads.
PROFILE_FILES = {'laravel': ('.php',), 'nextjs': ('.ts', '.tsx', '.js', '.jsx', '.mjs'),
                 'fastapi': ('.py', '.vue', '.ts', '.tsx', '.js', '.jsx', '.mjs'),
                 'django': ('.py', '.vue', '.ts', '.tsx', '.js', '.jsx', '.mjs'),
                 'python': ('.py',)}
PROFILE_SKIP = {'laravel': LARAVEL_SKIP,
                'nextjs': ('node_modules/', '.next/', 'dist/', 'build/', 'out/', 'coverage/',
                           'public/', '.git/'),
                'fastapi': ('node_modules/', 'dist/', 'build/', '.venv/', 'venv/', '.git/', 'public/'),
                'django': ('node_modules/', '.venv/', 'venv/', '.git/'),     # and django_profile.skipped
                'python': ('.venv/', 'venv/', 'build/', 'dist/', '.git/', '.tox/', '.nox/')}


def config_path(spec_root):
    """openspec/config.yaml, the name OpenSpec and its editor extensions look
    for, or config.yml (diloom's earlier name, which the OpenSpec CLI reads too)
    when only that one exists. diloom's keys sit next to OpenSpec's own."""
    base = os.path.join(spec_root, 'openspec')
    for name in ('config.yaml', 'config.yml'):
        if os.path.exists(os.path.join(base, name)):
            return os.path.join(base, name)
    return os.path.join(base, 'config.yaml')


class Project:
    """Where the code is, where the specs are, and how the code is cut.

    Read from <spec root>/openspec/config.yaml (or config.yml) when it exists:

        profile: odoo | laravel
        code_root: ../pb-www-laravel   # relative to the spec root; default: same
                                       # (<spec root>/.diloom/code_root, git-ignored, wins: a run of the agent)
        units:                         # unit -> path prefixes (longest wins)
          annonces: [app/Annonces, app/Livewire/Annonces, tests/Feature/Annonces]
        tests: [tests/]                # path prefixes holding tests

    Without the file: the Odoo profile, specs inside the code repository --
    the original behaviour. Odoo units are the top-level folders holding a
    __manifest__.py, plus the parts of a module too big for one pass, declared
    as `<module>__<part>` (written by `diloom split`); what no part claims stays
    in the module. Laravel units are declared.
    """

    def __init__(self, code_root='.', spec_root=None, read_config=True):
        self.code_root = os.path.abspath(code_root)
        self.spec_root = os.path.abspath(spec_root) if spec_root else self.code_root
        conf = {}
        path = self.config_path = config_path(self.spec_root)
        if read_config and os.path.exists(path):
            with open(path, encoding='utf-8') as fh:
                conf = load_yaml(fh.read()) or {}
            if conf.get('code_root'):
                self.code_root = os.path.abspath(os.path.join(
                    self.spec_root, os.path.expanduser(conf['code_root'])))
        local = os.path.join(self.spec_root, '.diloom', 'code_root')
        if read_config and os.path.exists(local):     # the specs of a run of the agent name its code (agent.local.038)
            with open(local, encoding='utf-8') as fh:
                self.code_root = os.path.abspath(fh.read().strip() or self.code_root)
        self.profile = conf.get('profile', 'odoo')
        self.units = {k: [p.rstrip('/') for p in v] for k, v in (conf.get('units') or {}).items()}
        self.tests = [p.rstrip('/') + '/' for p in conf.get('tests', [])]
        self.language = conf.get('language', 'English')

    # -- locations -------------------------------------------------------
    def openspec(self, *parts):
        return os.path.join(self.spec_root, 'openspec', *parts)

    # -- units -----------------------------------------------------------
    def is_unit(self, name):
        if self.profile == 'odoo':
            return name in self.units or os.path.exists(
                os.path.join(self.code_root, name, '__manifest__.py'))
        return name in self.units

    def all_units(self):
        """Every unit: Odoo addons and their declared parts, or the declared units."""
        if self.profile != 'odoo':
            return list(self.units)
        root = self.code_root
        addons = [d for d in os.listdir(root)
                  if os.path.exists(os.path.join(root, d, '__manifest__.py'))]
        return sorted(set(addons) | set(self.units))

    def products(self, compositions=True):
        """[(product id, its units)] from openspec/products/*.md (and the older
        openspec/product.md), in file order; the units a product's composition
        lists (openspec/composition*.yml) are added to its own."""
        paths = sorted(glob.glob(self.openspec('products', '*.md')))
        if os.path.exists(self.openspec('product.md')):
            paths.append(self.openspec('product.md'))
        out = []
        for path in paths:
            fm = read_front_matter(path)
            if fm.get('id'):
                units = fm.get('modules') or []
                out.append((fm['id'], [units] if isinstance(units, str) else list(units)))
        if compositions and (os.path.exists(self.openspec('composition.yml'))
                             or os.path.isdir(self.openspec('compositions'))):
            import composition
            extra = composition.units_of(self)
            out = [(pid, units + [u for u in extra.get(pid, []) if u not in units]) for pid, units in out]
        return out

    def products_of(self, unit):
        """Every product listing the unit (or, for a part of an Odoo addon, the
        addon) in its `modules:`: a unit may serve several products. With a
        single product, that one; else []: never guess."""
        products = self.products()
        names = {unit, self.module_dir(unit) or unit}
        found = [pid for pid, units in products if names & set(units)]
        if not found and len(products) == 1:
            found = [products[0][0]]
        return found

    def product_of(self, unit):
        """The first product of `products_of`, or None."""
        found = self.products_of(unit)
        return found[0] if found else None

    def module_dir(self, unit):
        """Odoo: the addon folder of a unit (itself, or the module a part
        was split from). Other profiles: ''."""
        if self.profile != 'odoo':
            return ''
        prefixes = self.units.get(unit)
        return prefixes[0].split('/', 1)[0] if prefixes else unit

    def unit_of(self, path):
        best, best_len = '', -1
        if self.profile == 'odoo':
            best = path.split('/', 1)[0] if '/' in path else ''
            if not self.units or not best:
                return best
        for unit, prefixes in self.units.items():
            for prefix in prefixes:
                if (path == prefix or path.startswith(prefix + '/')) and len(prefix) > best_len:
                    best, best_len = unit, len(prefix)
        if not best and self.profile == 'python' and self.units and self.is_test(path):
            best = self._test_unit(path)
        return best

    def _test_unit(self, path):
        """#56: a test module no unit claims joins the unit it is named after
        (test_<unit>.py, test_<unit>_*.py, <unit>_test.py), else the first unit, as
        the init places the tests it finds (profiles.python.002)."""
        name = path.rsplit('/', 1)[-1]
        for unit in self.units:
            if name in ('test_%s.py' % unit, '%s_test.py' % unit) or (
                    name.startswith('test_%s_' % unit) and name.endswith('.py')):
                return unit
        return next(iter(self.units))

    def _test_roots(self):
        """The folders of tests of a python project (#56): its `tests:`, else tests/ and test/."""
        return [t.rstrip('/') for t in self.tests] or ['tests', 'test']

    def unit_files(self, unit):
        out = []
        if self.profile == 'odoo':
            roots, keep = self.units.get(unit) or [unit], ('.py', '.xml', '.csv', '.js')
        else:
            roots, keep = self.units.get(unit, []), PROFILE_FILES.get(self.profile, ('.php',))
            if self.profile == 'python':      # #56: its test modules no unit claims
                roots = list(roots) + [t for t in self._test_roots() if t not in roots]
        for root in roots:
            base = os.path.join(self.code_root, root)
            if os.path.isfile(base):
                out.append(root)
                continue
            for dirpath, _dirs, files in os.walk(base):
                for name in files:
                    rel = relpath(os.path.join(dirpath, name), self.code_root)
                    if self.profile == 'odoo' and (not odoo_js_kept(rel) if name.endswith('.js')
                                                   else any(p in '/' + rel for p in SKIP_PARTS)):
                        continue
                    if self.profile != 'odoo' and (
                            rel.startswith(PROFILE_SKIP.get(self.profile, LARAVEL_SKIP))
                            or '/node_modules/' in rel or rel.endswith('.d.ts')):
                        continue
                    if self.profile == 'django':
                        import django_profile       # migrations, settings, static builds (profiles.django.002)
                        if django_profile.skipped(rel):
                            continue
                    if name.endswith(keep) and self.unit_of(rel) == unit:
                        out.append(rel)
        return sorted(set(out))

    def is_test(self, path):
        if self.profile == 'odoo':
            return '/tests/' in '/' + path
        # Colocated JS/TS tests are tests wherever they live.
        if re.search(r'\.(test|spec)\.[cm]?[jt]sx?$', path) or '/__tests__/' in '/' + path:
            return True
        if self.profile == 'django':
            import django_profile           # test modules of the apps, end-to-end tests of the front end
            if django_profile.is_test(path):
                return True
        if self.profile == 'python':
            import python_profile           # pytest and unittest modules (profiles.python.004)
            if python_profile.is_test(path):
                return True
        if self.tests:
            return path.startswith(tuple(self.tests))
        return path.startswith('tests/') or path.endswith('Test.php')

    def anchor_key(self, unit, ref):
        """Full symbol key of an anchor written in a spec of ``unit``.

        Odoo specs write anchors relative to their module ("models/x.py::A.b")
        or prefixed by another module; other profiles write paths relative
        to the code root.
        """
        if self.profile != 'odoo':
            return ref
        module = self.module_dir(unit)
        file_part = ref.split('::', 1)[0]
        head = file_part.split('/', 1)[0]
        if ref.startswith(module + '/') or ('/' in file_part and self.is_unit(head)):
            return ref
        return module + '/' + ref


# Default until a tool calls configure(): the original Odoo behaviour. The
# config file is not read here: at import time the YAML helpers below do not
# exist yet, and the current directory is not necessarily the project.
PROJECT = Project(read_config=False)


def configure(code_root='.', spec_root=None):
    """Set the project every tool works on; returns it."""
    global PROJECT
    PROJECT = Project(code_root, spec_root)
    return PROJECT


def module_files(repo, module):
    return PROJECT.unit_files(module)


def module_symbols(repo, module, rev=None):
    symbols = []
    for rel in module_files(repo, module):
        source = read_at(PROJECT.code_root, rev, rel)
        if source is not None:
            symbols.extend(parse_source(rel, source))
    return symbols


def module_of(path):
    return PROJECT.unit_of(path)


# ---------------------------------------------------------------------------
# Diffs
# ---------------------------------------------------------------------------

HUNK_RE = re.compile(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')


def parse_diff(diff_text):
    """{path: {'old': path, 'status': A|M|D|R, 'hunks': [(os, ol, ns, nl)]}}"""
    files = {}
    current = None
    old_path = None
    for line in diff_text.splitlines():
        if line.startswith('diff --git '):
            current, old_path = None, None
        elif line.startswith('--- '):
            old_path = None if line[4:] == '/dev/null' else line[6:]
        elif line.startswith('+++ '):
            new_path = None if line[4:] == '/dev/null' else line[6:]
            key = new_path or old_path
            status = 'A' if old_path is None else 'D' if new_path is None else (
                'R' if old_path != new_path else 'M')
            current = files.setdefault(key, {'old': old_path or key,
                                             'status': status, 'hunks': []})
        elif current is not None:
            match = HUNK_RE.match(line)
            if match:
                os_, ol, ns, nl = match.groups()
                current['hunks'].append((int(os_), int(ol if ol is not None else 1),
                                         int(ns), int(nl if nl is not None else 1)))
    return files


def _overlaps(sym, start, length):
    if length == 0:
        # Pure insertion/deletion point: belongs to the symbol around it.
        return sym.start <= start < sym.end
    return sym.start <= start + length - 1 and start <= sym.end


def touched_symbols(symbols, hunks, side):
    """Symbols of one file version intersecting the hunks of that side."""
    out = []
    for sym in symbols:
        if sym.kind == 'class':
            continue
        for os_, ol, ns, nl in hunks:
            start, length = (os_, ol) if side == 'old' else (ns, nl)
            if _overlaps(sym, start, length):
                out.append(sym)
                break
    return out


# ---------------------------------------------------------------------------
# Specs (OpenSpec layout)
# ---------------------------------------------------------------------------

REQ_RE = re.compile(r'^### Requirement:\s*(.+?)\s*$')
ID_RE = re.compile(r'`([a-z0-9_]+\.[a-z0-9_]+\.\d{3})`')
STATUS_RE = re.compile(r'\*\*(confirmed|assumed|contradictory|proposed)\*\*')
FEATURE_RE = re.compile(r'\*\*\s*·\s*(.+?)\s*$')
ANCHOR_LINE_RE = re.compile(r'^\s*- (Code|Tests)\s*:\s*(.*)$')
ANCHOR_RE = re.compile(r'`([^`]+?::[^`]+?)`')
ROLES_RE = re.compile(r'^- Roles\s*:\s*(.*)$')
# Parameters of the module the requirement depends on (openspec/specs/<module>/_parameters.yml)
PARAMS_RE = re.compile(r'^- Parameters\s*:\s*(.*)$')
PARAM_ID_RE = re.compile(r'`([a-z0-9_]+\.[a-z0-9_]+)`')
PLACEHOLDER_RE = re.compile(r'\{([a-z][a-z0-9_]*)\}')
# Backticks as documented; bare ids too, as `bundle --emit` wrote them before 0.7.1.
ROLE_ID_RE = re.compile(r'(?<![\w.])`?(role\.[a-z0-9_-]+)`?')
SCENARIO_RE = re.compile(r'^#### Scenario:\s*(.+?)\s*$')
STEP_RE = re.compile(r'^- \*\*(GIVEN|WHEN|THEN|AND)\*\*\s*(.+)$')
SUSPECT_RE = re.compile(r'^- Suspect\s*:\s*(.+)$')
# where the code writes the rule: `<symbol>` · `<fragment>` (stated.py)
STATED_RE = re.compile(r'^- Stated\s*:\s*`([^`]+?::[^`]+?)`\s*·\s*`([^`]+)`\s*$')
# Why a `contradictory` requirement is one: what the code, the tests or the
# docs each say. A Suspect line is a different claim (the code looks wrong).
CONTRADICTION_RE = re.compile(r'^- Contradiction\s*:\s*(.+)$')
# The ids a requirement had before it was moved into its capability (a capability
# folded into its feature, profiles.django.018): kept as replaced, never reused.
REPLACES_RE = re.compile(r'^- Replaces\s*:\s*(.+)$')

STATUSES = ('confirmed', 'assumed', 'contradictory', 'proposed')
# `proposed`: written before its code (by a product owner, or as specs to do); it
# may have no code anchor and no scenario yet. Once the code exists, it becomes
# assumed or confirmed like any other requirement.
PROPOSED = 'proposed'

# First path segments that mean "inside the spec's own module".
MODULE_DIRS = {'models', 'views', 'tests', 'security', 'data', 'controllers',
               'wizard', 'wizards', 'report', 'static', 'migrations',
               '__init__.py', 'hooks.py', '__manifest__.py'}


def split_front_matter(text):
    """(front matter text or '', body, number of lines taken by the
    front matter). The front matter is the YAML block between a first
    line '---' and the next '---'."""
    lines = text.split('\n')
    if lines and lines[0].strip() == '---':
        for i in range(1, len(lines)):
            if lines[i].strip() == '---':
                return '\n'.join(lines[1:i]), '\n'.join(lines[i + 1:]), i + 1
    return '', text, 0


def load_yaml(text):
    """YAML for the authored files only. Imported lazily: the drift check
    reads graph.json and never needs it."""
    import yaml
    return yaml.safe_load(text) if text.strip() else {}


def spec_rows(path):
    """[(line number in the file, line)] of a spec: the file as it is, or, for a spec of OpenSpec linked
    apart (links.py), with the front matter, ids and anchors diloom keeps for it."""
    with open(path, encoding='utf-8') as fh:
        text = fh.read()
    if os.path.basename(path) == 'spec.md':
        import links
        kept = links.entry(path)
        if kept and not (load_yaml(split_front_matter(text)[0]) or {}).get('id'):
            return links.rows(text, kept)
    return list(enumerate(text.split('\n'), start=1))


def spec_text(path):
    """The text of a spec in the layout of diloom (see spec_rows)."""
    return '\n'.join(line for _n, line in spec_rows(path))


def read_front_matter(path):
    fm, _body, _n = split_front_matter(spec_text(path))
    return load_yaml(fm) or {}


def spec_module(path):
    """Module of a spec: openspec/specs/<module>/<capability>/spec.md, or
    the older openspec/specs/<module>/spec.md."""
    if os.path.basename(path) == 'spec.md':
        import links
        kept = links.entry(path)
        if kept:
            return kept['unit']
    parts = os.path.normpath(path).split(os.sep)
    if 'specs' not in parts:
        return parts[-2]
    idx = len(parts) - 1 - parts[::-1].index('specs')
    return parts[idx + 1]


def parse_spec(path):
    """Requirements of one spec.md, with anchors, roles, scenarios and
    their raw text. Line numbers are those of the file (front matter
    included)."""
    rows = spec_rows(path)
    fm = split_front_matter('\n'.join(line for _n, line in rows))[0]
    module_line = re.search(r'^module:\s*"?([a-z0-9_]+)"?\s*$', fm, re.M)
    return parse_rows(rows, module_line.group(1) if module_line else spec_module(path), path)


def parse_rows(rows, module, path):
    """The requirements of a spec given as [(line number, line)]."""
    lines = [line for _n, line in rows]
    skip = split_front_matter('\n'.join(lines))[2]
    reqs = []
    current = None
    scenario = None

    def prefix(ref):
        return PROJECT.anchor_key(module, ref)

    for at, (lineno, line) in enumerate(rows):
        if at < skip:
            continue
        match = REQ_RE.match(line)
        if match or line.startswith('## '):
            if current:
                current['end'] = lineno - 1
                current['_span'][1] = at
                reqs.append(current)
                current = scenario = None
        if match:
            current = {'title': match.group(1), 'id': None, 'status': None,
                       'feature': '', 'code': [], 'tests': [], 'roles': [],
                       'scenarios': [], 'scenario_details': [], 'suspect': [],
                       'contradiction': [], 'parameters': [], 'replaces': [], 'stated': [],
                       'statement': '', 'start': lineno, 'end': lineno,
                       'module': module, 'spec': path, '_span': [at, at]}
            continue
        if current is None:
            continue
        if current['id'] is None:
            id_match = ID_RE.search(line)
            if id_match:
                current['id'] = id_match.group(1)
                status = STATUS_RE.search(line)
                current['status'] = status.group(1) if status else None
                current['id_line'] = lineno
                if not status:          # what was written instead, to say so
                    other = re.search(r'\*\*([^*]+)\*\*', line)
                    current['status_written'] = other.group(1) if other else ''
                feature = FEATURE_RE.search(line)
                current['feature'] = feature.group(1) if feature else ''
                continue
        sc = SCENARIO_RE.match(line)
        if sc:
            scenario = {'title': sc.group(1), 'steps': [], 'tests': [],
                        'line': lineno}
            current['scenarios'].append(sc.group(1))
            current['scenario_details'].append(scenario)
            continue
        stated = STATED_RE.match(line)
        if stated:
            current['stated'].append((prefix(stated.group(1)), stated.group(2)))
            continue
        anchor = ANCHOR_LINE_RE.match(line)
        if anchor:
            refs = [prefix(r) for r in ANCHOR_RE.findall(anchor.group(2))]
            if anchor.group(1) == 'Tests' and scenario is not None:
                scenario['tests'].extend(refs)
                current['tests'].extend(r for r in refs
                                        if r not in current['tests'])
            else:
                key = 'code' if anchor.group(1) == 'Code' else 'tests'
                current[key].extend(refs)
            continue
        params = PARAMS_RE.match(line)
        if params:
            current['parameters'].extend(PARAM_ID_RE.findall(params.group(1)))
            continue
        roles = ROLES_RE.match(line)
        if roles:
            found = ROLE_ID_RE.findall(roles.group(1))
            current['roles'].extend(found)
            if not found and roles.group(1).strip():
                current.setdefault('roles_unread', []).append(roles.group(1).strip())
            continue
        step = STEP_RE.match(line)
        if step and scenario is not None:
            scenario['steps'].append((step.group(1), step.group(2)))
            continue
        sus = SUSPECT_RE.match(line)
        if sus:
            current['suspect'].append(sus.group(1))
            continue
        contra = CONTRADICTION_RE.match(line)
        if contra:
            current['contradiction'].append(contra.group(1))
            continue
        former = REPLACES_RE.match(line)
        if former:
            current['replaces'].extend(ID_RE.findall(former.group(1)))
            continue
        if (not current['statement'] and line.strip()
                and not line.startswith(('-', '#', '`'))):
            current['statement'] = line.strip()
        elif (current['statement'] and line.strip() and not scenario
              and not line.startswith(('-', '#', '`'))
              and not current.get('_closed')):
            current['statement'] += ' ' + line.strip()
        elif current['statement'] and not line.strip():
            current['_closed'] = True
    if current:
        current['end'] = rows[-1][0]
        current['_span'][1] = len(rows)
        reqs.append(current)
    for req in reqs:
        req.pop('_closed', None)
        first, last = req.pop('_span')
        req['text'] = '\n'.join(lines[first:last]).strip()
    return reqs


def find_specs(repo, root=None):
    """Every spec.md under openspec/specs, at any depth."""
    base = PROJECT.openspec('specs') if root is None else os.path.join(repo, root)
    out = []
    for dirpath, _dirs, files in os.walk(base):
        if 'spec.md' in files:
            out.append(os.path.join(dirpath, 'spec.md'))
    return sorted(out)


def load_graph(repo):
    path = PROJECT.openspec('graph.json')
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def load_links(repo):
    """Code/test → requirement index, from graph.json (or the older
    links.json while a branch still carries one)."""
    graph = load_graph(repo)
    if graph:
        return graph['index']
    path = PROJECT.openspec('links.json')
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
# Model access (OpenAI-compatible chat completions, or an external command)
# ---------------------------------------------------------------------------

class LLMUnavailable(RuntimeError):
    pass


def _claude_binary():
    found = shutil.which('claude')
    if found:
        return found
    for cand in ('~/.local/bin/claude', '~/.claude/local/claude'):
        path = os.path.expanduser(cand)
        if os.access(path, os.X_OK):
            return path
    return ''


# Default model per task on the claude-code provider (the subscription):
# rewording rules for readers needs a small model, judging and extracting do not.
TASK_MODELS = {'narrative': 'haiku', 'judge': 'sonnet', 'extract': 'sonnet', 'verify': 'sonnet',
               'journeys': 'sonnet', 'roles': 'sonnet', 'link': 'sonnet'}


def llm_config(task=None):
    """Which model provider and model to use for a task.

    Model: SPEC_LLM_MODEL_<TASK> (NARRATIVE, JUDGE, EXTRACT, VERIFY, JOURNEYS, ROLES, LINK), else
    SPEC_LLM_MODEL, else the provider's default for the task.

    SPEC_LLM_PROVIDER = api | cmd | claude-code | auto (default):
    - cmd: SPEC_LLM_CMD, any command reading the prompt on stdin;
    - api: an OpenAI-compatible endpoint (SPEC_LLM_BASE_URL, SPEC_LLM_MODEL,
      key in SPEC_LLM_API_KEY) -- meant for CI;
    - claude-code: the local Claude Code CLI (`claude -p`), on the developer's
      own subscription -- meant for work on a laptop. Refused when CI is set,
      unless chosen explicitly.
    auto picks cmd, then api, then claude-code outside CI.
    """
    provider = os.environ.get('SPEC_LLM_PROVIDER', 'auto')
    cmd = os.environ.get('SPEC_LLM_CMD', '')
    key = os.environ.get('SPEC_LLM_API_KEY', '')
    claude = _claude_binary()
    if provider == 'auto':
        provider = ('cmd' if cmd else 'api' if key
                    else 'claude-code' if claude and not os.environ.get('CI') else '')
    model = (task and os.environ.get('SPEC_LLM_MODEL_%s' % task.upper())) or \
        os.environ.get('SPEC_LLM_MODEL', '')
    if provider == 'claude-code' and (not model or model.startswith('gpt')):
        model = TASK_MODELS.get(task or '', 'sonnet')
    return {
        'provider': provider, 'cmd': cmd, 'key': key, 'claude': claude,
        'base': os.environ.get('SPEC_LLM_BASE_URL', 'https://api.openai.com/v1'),
        'model': model or 'gpt-5-mini',
        'timeout': int(os.environ.get('SPEC_LLM_TIMEOUT', '600' if provider == 'claude-code' else '90')),
    }


def llm_available():
    conf = llm_config()
    return bool(conf['provider'] == 'cmd' and conf['cmd'] or conf['provider'] == 'api' and conf['key']
                or conf['provider'] == 'claude-code' and conf['claude'])


def _extract_json(text):
    text = text.strip()
    fence = re.search(r'```(?:json)?\s*(.*?)```', text, re.S)
    if fence:
        text = fence.group(1)
    start = min([i for i in (text.find('{'), text.find('[')) if i >= 0] or [0])
    # #59: the first complete value; a model may write a word after it
    return json.JSONDecoder().raw_decode(text[start:])[0]


def usage_log_path():
    return os.environ.get('SPEC_LLM_USAGE_LOG') or os.path.join(
        os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'), 'diloom', 'usage.jsonl')


def _log_usage(conf, label, usage, cost=None, seconds=None):
    """One line per model call: provider, model, label, token usage."""
    try:
        path = usage_log_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps({'at': datetime.now().isoformat(timespec='seconds'),
                                 'provider': conf['provider'], 'model': conf['model'],
                                 'label': label, 'usage': usage, 'cost_usd': cost,
                                 'seconds': seconds}) + '\n')
    except OSError:
        pass


def _ask_claude_code(conf, system, user, label):
    import tempfile
    import time
    args = [conf['claude'], '-p', '--output-format', 'json', '--model', conf['model'],
            '--tools', '', '--no-session-persistence', '--setting-sources', 'project',
            '--system-prompt', system]
    started = time.time()
    # A neutral working directory: no project CLAUDE.md, memory or settings.
    with tempfile.TemporaryDirectory(prefix='diloom-') as cwd:
        res = subprocess.run(args, input=user, capture_output=True, text=True,
                             timeout=conf['timeout'], cwd=cwd)
    if res.returncode:
        raise LLMUnavailable('claude -p failed (%d): %s' % (res.returncode, (res.stderr or res.stdout)[-500:]))
    try:
        payload = json.loads(res.stdout)
    except ValueError:
        raise LLMUnavailable('claude -p printed no JSON: %s' % res.stdout[-300:])
    if payload.get('is_error'):
        raise LLMUnavailable('claude -p error: %s' % str(payload.get('result'))[:300])
    _log_usage(conf, label, payload.get('usage'), payload.get('total_cost_usd'),
               round(time.time() - started, 1))
    return payload.get('result') or ''


def ask_text(system, user, label='', json_mode=False, task=None):
    """One model call returning the answer text, whatever the provider."""
    user = redact_for_model(user)  # code excerpts may carry hard-coded credentials
    conf = llm_config(task)
    if conf['provider'] == 'cmd' and conf['cmd']:
        # a command of the person, from their environment only
        # nosemgrep: subprocess-shell-true
        res = subprocess.run(conf['cmd'], shell=True, capture_output=True,
                             text=True, input=system + '\n\n' + user,
                             timeout=conf['timeout'] * 3)
        if res.returncode:
            raise LLMUnavailable('SPEC_LLM_CMD failed: %s' % res.stderr[-500:])
        return res.stdout
    if conf['provider'] == 'claude-code' and conf['claude']:
        return _ask_claude_code(conf, system, user, label)
    if conf['provider'] != 'api' or not conf['key']:
        raise LLMUnavailable('no model provider: set SPEC_LLM_API_KEY (CI), or install and log in '
                             'to Claude Code (laptop), or set SPEC_LLM_CMD')
    body = {'model': conf['model'],
            'messages': [{'role': 'system', 'content': system},
                         {'role': 'user', 'content': user}]}
    if json_mode:
        body['response_format'] = {'type': 'json_object'}
    req = urllib.request.Request(
        conf['base'].rstrip('/') + '/chat/completions', data=json.dumps(body).encode(),
        headers={'Authorization': 'Bearer ' + conf['key'],
                 'Content-Type': 'application/json'})
    last = None
    for _attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=conf['timeout']) as resp:
                payload = json.load(resp)
            _log_usage(conf, label, payload.get('usage'))
            return payload['choices'][0]['message']['content']
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as exc:
            last = exc
    raise LLMUnavailable('model call failed: %s' % last)


def ask_json(system, user, label='', task=None):
    """One model call returning parsed JSON (see ask_text for providers)."""
    return _extract_json(ask_text(system, user, label=label, json_mode=True, task=task))


# ---------------------------------------------------------------------------
# secrets
# ---------------------------------------------------------------------------

SECRET_RE = re.compile(
    r"""((?:pass|passwd|password|pwd|secret|token|api_?key|private_?key|client_?secret)"""
    r"""['"]?\s*(?:=>|=|:)\s*)(['"])([^'"\s]{4,})\2""", re.I)


MASKED = ("\n\nNote: a literal shown as '***' was masked before this was sent, as it may be a secret. The code holds another "
          "value there: '***' is no error and no change.")


def redact_for_model(text):
    """`redact`, with a line that says what the mask is: a model took it for the code."""
    out = redact(text)
    return out if out == text or out.endswith(MASKED) else out + MASKED


def redact(text):
    """Mask literal values assigned to secret-looking keys (password, token...).

    Facts files and prompts copy code excerpts; a hard-coded credential must not
    travel to a model provider or into a committed file. `env(...)` calls and
    variables are left alone: only quoted literals of 4+ characters are masked."""
    return SECRET_RE.sub(lambda m: m.group(1) + m.group(2) + '***' + m.group(2), text)
