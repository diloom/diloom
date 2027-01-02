"""TypeScript / JavaScript adapter, with the Next.js roles.

Parsing goes through tree-sitter (``pip install tree-sitter tree-sitter-typescript``).
Every symbol carries a behaviour fingerprint (syntax tree without comments), the
same rule as the Python and PHP adapters.

Kinds:

  route          Next.js route handler: GET/POST/... exported from app/**/route.ts,
                 or the default export of pages/api/**
  page           default export of app/**/page.tsx or pages/** (not api, not _app)
  server_action  function of a 'use server' file, or holding 'use server'
  middleware     middleware() of middleware.ts
  component      exported function or const returning JSX
  ui_action      handler defined inside a component (handleX, onX, submit...):
                 what a user click or form submit runs
  test           it()/test() calls of *.test.* / *.spec.* files
  function, method, class   everything else
"""
import os
import re

from spec_lib import Symbol

_PARSERS = {}
VERBS = {'GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'}
HANDLER_RE = re.compile(r'^(?:handle|on)[A-Z]\w*$|^(?:submit|save|create|update|delete|remove|'
                        r'send|upload|login|logout)\w*$')
FUNC_TYPES = ('function_declaration', 'generator_function_declaration')
TEST_CALL = re.compile(r'(?:it|test)(?:\.(?:only|concurrent|sequential|serial|fails|failing))*(?:\.(?:each|for)\b.*)?', re.S)
BLOCK_CALL = re.compile(r'(?:(?:test|it)\.)?(?:describe|suite|context)\b.*', re.S)
SET_UP_CALL = re.compile(r'(?:(?:test|it)\.)?(?:before|after)(?:Each|All)?')
TEST_FILE = re.compile(r'\.(?:test|spec)\.[cm]?[jt]sx?$')
VALUE_FUNCS = ('arrow_function', 'function_expression', 'function')


def parser(tsx):
    key = 'tsx' if tsx else 'ts'
    if key not in _PARSERS:
        import tree_sitter_typescript as tst
        from tree_sitter import Language, Parser
        lang = tst.language_tsx() if tsx else tst.language_typescript()
        _PARSERS[key] = Parser(Language(lang))
    return _PARSERS[key]


def _text(node, src):
    return src[node.start_byte:node.end_byte].decode('utf-8', errors='replace')


def _norm(node, src):
    out = []
    todo = [node]                   # no recursion, as in _walk; None closes the node opened last
    while todo:
        n = todo.pop()
        if n is None:
            out.append(')')
        elif n.type == 'comment':
            continue
        elif n.child_count == 0:
            out.append('%s:%s' % (n.type, _text(n, src)) if n.is_named else n.type)
        else:
            out.append('(' + n.type)
            todo += [None, *reversed(n.children)]
    return ' '.join(out)


def _walk(node):
    todo = [node]                   # no recursion: a string joined from a thousand parts nests as deep
    while todo:
        n = todo.pop()
        yield n
        todo += reversed(n.children)


def _calls(node, src):
    names = set()
    for n in _walk(node):
        if n.type == 'call_expression':
            fn = n.child_by_field_name('function')
            if fn is None:
                continue
            if fn.type == 'member_expression':
                prop = fn.child_by_field_name('property')
                if prop is not None:
                    names.add(_text(prop, src))
            else:
                names.add(_text(fn, src))
    return names


def _strings(node, src):
    out = set()
    for n in _walk(node):
        if n.type in ('string', 'template_string'):
            t = _text(n, src).strip('\'"`')
            if 2 < len(t) < 100 and '\n' not in t:
                out.add(t)
    return out


def _has_jsx(node):
    return any(n.type in ('jsx_element', 'jsx_self_closing_element', 'jsx_fragment')
               for n in _walk(node))


def _directive(node, src, word):
    """True when the body starts with the 'use server' / 'use client' directive."""
    body = node.child_by_field_name('body') if node.type != 'program' else node
    if body is None:
        return False
    for c in body.named_children:
        if c.type == 'expression_statement':
            return _text(c, src).strip(' ;\'"') == word
        if c.type != 'comment':
            return False
    return False


def route_of(path):
    """URL of a Next.js page or route file, '' when the file is neither."""
    p = path.replace(os.sep, '/')
    for prefix in ('src/app/', 'app/'):
        if p.startswith(prefix):
            stem = p[len(prefix):]
            m = re.match(r'(.*?)(?:^|/)(page|route)\.(?:t|j)sx?$', stem)
            if m:
                segs = [s for s in m.group(1).split('/') if s and not s.startswith('(')]
                return '/' + '/'.join(segs)
    for prefix in ('src/pages/', 'pages/'):
        if p.startswith(prefix):
            stem = re.sub(r'\.(?:t|j)sx?$', '', p[len(prefix):])
            stem = re.sub(r'(?:^|/)index$', '', stem)
            return '/' + stem
    return ''


def _file_role(path):
    base = os.path.basename(path)
    p = path.replace(os.sep, '/')
    if TEST_FILE.search(base):
        return 'test'
    if re.match(r'(?:src/)?middleware\.(t|j)s$', p):
        return 'middleware'
    if re.match(r'(?:src/)?app/.*(?:^|/)route\.(t|j)sx?$', p):
        return 'route_file'
    if re.match(r'(?:src/)?pages/api/', p):
        return 'api_file'
    if re.match(r'(?:src/)?app/.*(?:^|/)page\.(t|j)sx?$', p):
        return 'page_file'
    if re.match(r'(?:src/)?pages/', p) and not re.match(r'(?:src/)?pages/_', p):
        return 'page_file'
    return ''


def beside_tests(path, source):
    """[(name, text, first line, last line)] of what a test file declares beside its tests, and where it can be
    used: its functions, its components, its values; what is run before or after each test is named ''."""
    src = source.encode('utf-8')
    root = parser(path.endswith(('.tsx', '.jsx'))).parse(src).root_node
    out, todo = [], [root]
    while todo:
        block = todo.pop()
        at = (block.start_point[0] + 1, block.end_point[0] + 1)
        for n in block.named_children:
            if n.type == 'export_statement':
                n = n.child_by_field_name('declaration') or n
            if n.type in FUNC_TYPES + ('class_declaration',):
                name = n.child_by_field_name('name')
                if name is not None:
                    out.append((_text(name, src), _text(n, src), *at))
            elif n.type in ('lexical_declaration', 'variable_declaration'):
                for d in n.named_children:
                    name = d.child_by_field_name('name') if d.type == 'variable_declarator' else None
                    if name is not None and name.type == 'identifier':
                        out.append((_text(name, src), _text(d, src), *at))
            elif n.type == 'expression_statement' and n.named_children and n.named_children[0].type == 'call_expression':
                call = n.named_children[0]
                said, args = _text(call.child_by_field_name('function'), src), call.child_by_field_name('arguments')
                if SET_UP_CALL.fullmatch(said):
                    out.append(('', _text(args, src), *at))
                elif BLOCK_CALL.fullmatch(said) and args is not None:
                    todo += [b for a in args.named_children if a.type in VALUE_FUNCS
                             for b in [a.child_by_field_name('body')] if b is not None and b.type == 'statement_block']
    return out


def parse_ts(path, source, is_test=False):
    src = source.encode('utf-8') if isinstance(source, str) else source
    tree = parser(path.endswith(('.tsx', '.jsx'))).parse(src)
    root = tree.root_node
    role = 'test' if is_test else _file_role(path)
    use_server = _directive(root, src, 'use server')
    url = route_of(path)
    out = []

    def sym(name, kind, node, **info):
        info.setdefault('calls', sorted(_calls(node, src))[:80])
        info.setdefault('strings', sorted(_strings(node, src))[:40])
        out.append(Symbol('%s::%s' % (path, name), path, name, kind,
                          node.start_point[0] + 1, node.end_point[0] + 1, info, _norm(node, src)))

    def kind_for(name, node, exported, default, inner_of=None):
        if role == 'route_file' and exported and name in VERBS:
            return 'route'
        if role == 'api_file' and default:
            return 'route'
        if role == 'page_file' and default:
            return 'page'
        if role == 'middleware' and name == 'middleware':
            return 'middleware'
        if use_server or _directive(node, src, 'use server'):
            return 'server_action'
        if inner_of and HANDLER_RE.match(name):
            return 'ui_action'
        if exported and _has_jsx(node) and name[:1].isupper():
            return 'component'
        return 'function'

    def function_node(n):
        """The function a declaration or `const x = () => ...` holds, else None."""
        if n.type in FUNC_TYPES:
            return n
        if n.type in ('lexical_declaration', 'variable_declaration'):
            for d in n.named_children:
                if d.type == 'variable_declarator':
                    v = d.child_by_field_name('value')
                    if v is not None and v.type in VALUE_FUNCS:
                        return d
                    # useCallback(() => ...) and similar wrappers
                    if v is not None and v.type == 'call_expression':
                        args = v.child_by_field_name('arguments')
                        if args is not None and any(a.type in VALUE_FUNCS for a in args.named_children):
                            return d
        return None

    def name_of(fn):
        nm = fn.child_by_field_name('name')
        return _text(nm, src) if nm is not None else ''

    def inner_handlers(fn, owner):
        body = fn.child_by_field_name('body') or fn.child_by_field_name('value')
        if body is None:
            return
        for n in _walk(body):
            if n is fn:
                continue
            inner = function_node(n) if n.type in ('lexical_declaration', 'variable_declaration') \
                else (n if n.type in FUNC_TYPES else None)
            if inner is None:
                continue
            name = name_of(inner)
            if name:
                k = kind_for(name, inner, False, False, inner_of=owner)
                if k in ('ui_action', 'server_action'):
                    sym('%s.%s' % (owner, name), k, inner)

    def visit_top(n, exported=False, default=False):
        if n.type == 'export_statement':
            is_default = any(c.type == 'default' for c in n.children)
            decl = n.child_by_field_name('declaration')
            if decl is not None:
                visit_top(decl, True, is_default)
                return
            val = n.child_by_field_name('value')
            for c in n.named_children:
                if c.type in FUNC_TYPES + VALUE_FUNCS + ('class_declaration',):
                    visit_top(c, True, True)
                    return
            if val is not None and val.type == 'identifier':
                target = _text(val, src)
                local = [s for s in out if s.name == target]
                for s in local:
                    if role == 'page_file':
                        s.kind = 'page'
                    elif role == 'api_file':
                        s.kind = 'route'
                if not local and role in ('page_file', 'api_file'):
                    # `export default Imported;`: the page is the imported component.
                    sym('default', 'page' if role == 'page_file' else 'route', n,
                        exported=True, url=url, calls=[target])
            return
        fn = function_node(n)
        if fn is not None:
            name = name_of(fn) or ('default' if default else '')
            if not name:
                return
            k = kind_for(name, fn, exported, default)
            info = {'exported': exported}
            if k in ('route', 'page'):
                info.update({'verb': name if k == 'route' and name in VERBS else '', 'url': url})
            sym(name, k, fn, **info)
            if k in ('component', 'page'):
                inner_handlers(fn, name)
            return
        if n.type in ('lexical_declaration', 'variable_declaration'):
            # `export const api = { search: (p) => get('/x', p), ... }`: a client object's
            # methods are what screens call (api.search), each one symbol
            for d in n.named_children:
                v = d.child_by_field_name('value') if d.type == 'variable_declarator' else None
                if v is None or v.type != 'object':
                    continue
                owner = name_of(d)
                for pair in v.named_children:
                    if pair.type == 'pair':
                        key, val = pair.child_by_field_name('key'), pair.child_by_field_name('value')
                        if key is not None and val is not None and val.type in VALUE_FUNCS:
                            sym('%s.%s' % (owner, _text(key, src).strip('\'"')), 'function', pair,
                                exported=exported)
                    elif pair.type == 'method_definition':
                        sym('%s.%s' % (owner, name_of(pair)), 'function', pair, exported=exported)
            return
        if n.type in ('function', 'arrow_function', 'function_expression') and default:
            k = kind_for('default', n, True, True)
            sym('default', k, n, exported=True, url=url)
            return
        if n.type == 'class_declaration':
            cname = name_of(n)
            body = n.child_by_field_name('body')
            sym(cname, 'class', n, exported=exported)
            for m in (body.named_children if body is not None else []):
                if m.type == 'method_definition':
                    sym('%s.%s' % (cname, name_of(m)), 'method', m)

    if role == 'test':
        for n in _walk(root):
            if n.type == 'call_expression':
                fn = n.child_by_field_name('function')
                if fn is not None and TEST_CALL.fullmatch(_text(fn, src)):
                    args = n.child_by_field_name('arguments')
                    first = args.named_children[0] if args is not None and args.named_children else None
                    if first is not None and first.type in ('string', 'template_string'):
                        raw = _text(first, src)
                        title = (raw[1:-1] if len(raw) >= 2 else raw).replace('`', "'")
                        sym(title, 'test', n, doc=title)
        return out
    for n in root.named_children:
        visit_top(n)
    return out
