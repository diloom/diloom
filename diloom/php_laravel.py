"""PHP / Laravel adapter: the symbols of a PHP file, with their Laravel role.

Parsing goes through tree-sitter (``pip install tree-sitter tree-sitter-php``),
so no PHP runtime is needed. Every symbol carries a behaviour fingerprint:
its syntax tree without comments, so a comment or a reformat is not a
behaviour change -- the same rule as the Python adapter.

Laravel roles recognised (kind of the symbol):

  route, route_group   routes/*.php: Route::get(...)->middleware(...)->name(...)
  model_attr           Eloquent $fillable, $guarded, $casts, $hidden, $appends...
  relation, scope      Eloquent relations (hasMany...) and query scopes
  livewire_action      public methods of a Livewire component: callable from
                       the browser, so they are entry points like routes
  livewire_prop        public properties of a component: state the browser
                       can set unless #[Locked]
  action               public methods of a controller
  validation           rules() of a FormRequest or a component
  authorization        authorize() of a FormRequest, Policy methods, Gate::define
  job, command, middleware, listener   handle() of those classes
  test                 PHPUnit test methods and Pest it()/test() calls
  template             a Blade file (see parse_blade)
  method, function, field, constant, class   everything else
"""
import os
import re

from spec_lib import Symbol

_PARSER = None

LARAVEL_PROPS = {'fillable', 'guarded', 'casts', 'hidden', 'visible', 'appends',
                 'with', 'withCount', 'table', 'primaryKey', 'connection',
                 'dates', 'attributes', 'rules', 'listeners', 'queryString'}
RELATIONS = {'hasOne', 'hasMany', 'belongsTo', 'belongsToMany', 'morphTo',
             'morphOne', 'morphMany', 'morphToMany', 'morphedByMany',
             'hasOneThrough', 'hasManyThrough'}
ROUTE_MODIFIERS = {'middleware', 'withoutMiddleware', 'prefix', 'name', 'as',
                   'domain', 'controller', 'namespace', 'where', 'group',
                   'scopeBindings', 'whereIn', 'whereNumber'}
HTTP_VERBS = {'get', 'post', 'put', 'patch', 'delete', 'options', 'any',
              'match', 'resource', 'apiResource', 'view', 'redirect',
              'livewire'}


def parser():
    global _PARSER
    if _PARSER is None:
        import tree_sitter_php
        from tree_sitter import Language, Parser
        _PARSER = Parser(Language(tree_sitter_php.language_php()))
    return _PARSER


def _text(node, src):
    return src[node.start_byte:node.end_byte].decode('utf-8', errors='replace')


def _norm(node, src):
    """Behaviour fingerprint: node types and leaf texts, comments dropped."""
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


def _name(node, src):
    n = node.child_by_field_name('name')
    return _text(n, src) if n is not None else ''


def _doc(node, src):
    prev = node.prev_named_sibling
    if prev is not None and prev.type == 'comment':
        return _text(prev, src).strip('/* \n')[:600]
    return ''


def _walk(node):
    todo = [node]                   # no recursion: a string joined from a thousand parts nests as deep
    while todo:
        n = todo.pop()
        yield n
        todo += reversed(n.children)


def _calls(node, src):
    names = set()
    for n in _walk(node):
        if n.type in ('member_call_expression', 'nullsafe_member_call_expression',
                      'scoped_call_expression'):
            nm = n.child_by_field_name('name')
            if nm is not None:
                names.add(_text(nm, src))
        elif n.type == 'function_call_expression':
            fn = n.child_by_field_name('function')
            if fn is not None:
                names.add(_text(fn, src).split('\\')[-1])
    return names


def _strings(node, src):
    out = set()
    for n in _walk(node):
        if n.type in ('string', 'encapsed_string'):
            t = _text(n, src).strip('\'"')
            if 2 < len(t) < 80 and '\n' not in t:
                out.add(t)
    return out


def _raises(node, src):
    out = []
    for n in _walk(node):
        if n.type == 'throw_expression':
            out.append({'exception': _text(n, src)[:160], 'message': ''})
        elif n.type == 'function_call_expression':
            fn = n.child_by_field_name('function')
            if fn is not None and _text(fn, src) in ('abort', 'abort_if', 'abort_unless'):
                out.append({'exception': _text(fn, src), 'message': _text(n, src)[:200]})
    return out


def _attributes(node, src):
    return [_text(a, src) for a in node.children if a.type == 'attribute_list']


# Short class name -> short base name, for the whole code base: a component that
# extends a project base class (PbComponent extends Component) is still a component.
HIERARCHY = {}
_HIERARCHY_ROOT = None
_EXTENDS_RE = re.compile(r'^\s*(?:abstract\s+|final\s+|readonly\s+)*class\s+(\w+)\s+extends\s+\\?([\w\\]+)', re.M)
LIVEWIRE_ROOTS = {'Component', 'ModalComponent'}


def load_hierarchy(code_root):
    """Index `class X extends Y` over app/ once per code root (regex, no parse)."""
    global _HIERARCHY_ROOT
    if _HIERARCHY_ROOT == code_root or not code_root:
        return
    HIERARCHY.clear()
    for dirpath, _dirs, files in os.walk(os.path.join(code_root, 'app')):
        for name in files:
            if not name.endswith('.php'):
                continue
            try:
                with open(os.path.join(dirpath, name), encoding='utf-8', errors='replace') as fh:
                    text = fh.read()
            except OSError:
                continue
            for cls, base in _EXTENDS_RE.findall(text):
                HIERARCHY.setdefault(cls, base.rsplit('\\', 1)[-1])
    _HIERARCHY_ROOT = code_root


def hierarchy_digest():
    import hashlib
    return hashlib.sha1(json_dumps(sorted(HIERARCHY.items())).encode()).hexdigest()[:12]


def json_dumps(obj):
    import json
    return json.dumps(obj)


def _base_chain(base):
    """Short names of `base` and its ancestors known in the code base."""
    chain, seen = [], set()
    name = base.split()[-1].rsplit('\\', 1)[-1] if base.split() else ''
    while name and name not in seen:
        seen.add(name)
        chain.append(name)
        name = HIERARCHY.get(name, '')
    return chain


def _class_role(node, src, path, is_test):
    name = _name(node, src)
    base = ''
    impl = ''
    for c in node.children:
        if c.type == 'base_clause':
            base = _text(c, src)
        elif c.type == 'class_interface_clause':
            impl = _text(c, src)
    if is_test:
        return 'test_case', base, impl
    if path.startswith('database/migrations/') or re.search(r'\bMigration\b', base):
        return 'migration', base, impl
    if re.search(r'\b(Model|Authenticatable|Pivot)\b', base) or '/Models/' in '/' + path:
        return 'model', base, impl
    chain = _base_chain(base)
    if (re.search(r'\bComponent\b', base) and 'Livewire' in path + base) or (
            LIVEWIRE_ROOTS & set(chain[1:] + chain[:1]) and (
                '/Livewire/' in '/' + path or 'Livewire' in base)):
        return 'livewire', base, impl
    if re.search(r'\bFormRequest\b', base):
        return 'form_request', base, impl
    if name.endswith('Policy') or '/Policies/' in path:
        return 'policy', base, impl
    if name.endswith('Controller') or '/Http/Controllers/' in '/' + path:
        return 'controller', base, impl
    if '/Http/Middleware/' in '/' + path:
        return 'middleware', base, impl
    if re.search(r'\bCommand\b', base):
        return 'command', base, impl
    if 'ShouldQueue' in impl or '/Jobs/' in '/' + path:
        return 'job', base, impl
    if '/Listeners/' in '/' + path:
        return 'listener', base, impl
    return 'class', base, impl


def _method_kind(role, mname, visibility, body_calls, attrs, is_test):
    if is_test:
        if mname.startswith('test') or any('Test' in a for a in attrs):
            return 'test'
        return 'method'
    if role == 'model':
        if mname.startswith('scope') and len(mname) > 5:
            return 'scope'
        if body_calls & RELATIONS:
            return 'relation'
        return 'method'
    if role == 'livewire':
        if mname == 'rules':
            return 'validation'
        if re.match(r'(updated|updating)[A-Z]', mname):
            return 'livewire_hook'  # runs when the browser sets a property
        if visibility == 'public' and mname not in ('render', 'mount', 'boot', 'booted',
                                                    'hydrate', 'dehydrate'):
            return 'livewire_action'
        return 'method'
    if role == 'form_request':
        return {'rules': 'validation', 'authorize': 'authorization'}.get(mname, 'method')
    if role == 'policy':
        return 'authorization' if visibility == 'public' else 'method'
    if role == 'controller':
        return 'action' if visibility == 'public' and mname != '__construct' else 'method'
    if role in ('job', 'command', 'middleware', 'listener') and mname == 'handle':
        return role
    if role == 'migration' and mname in ('up', 'down'):
        return 'migration'
    return 'method'


def _route_name(args):
    """The name given by `->name('orders.index')`, or by `->name(` on a line, the name on the next one, then a comma."""
    return ' '.join(args.strip()[1:-1].split()).rstrip(',').strip(" '\"")


def _schedule_symbol(path, src, node, calls):
    """One `Schedule::call|command|job(...)->...;` statement of routes/console.php,
    keyed by its name, else by what it runs (line numbers would move)."""
    what = next(((nm, args) for nm, args, _n in calls if nm in ('call', 'command', 'job', 'exec')), ('', ''))
    name = next((_route_name(args) for nm, args, _n in calls if nm == 'name'), '')
    label = name or ' '.join(what[1].strip('()').split())[:80]
    key = 'schedule %s' % label
    return Symbol('%s::%s' % (path, key), path, key, 'schedule', node.start_point[0] + 1,
                  node.end_point[0] + 1, {'runs': what[0], 'target': what[1][:200], 'name': name},
                  _norm(node, src))


def _array_entry(text, key):
    """The value written for a key of an array (`'middleware' => ['auth', 'can:x']`), as text."""
    m = re.search(r"['\"]%s['\"]\s*=>\s*(\[[^\]]*\]|[\w\\]+\((?:[^()]|\([^()]*\))*\)|['\"][^'\"]*['\"])" % key, text)
    return m.group(1) if m else ''


def _prefix(text):
    """A prefix as written; `config('passport.path', 'oauth')`: its default."""
    m = re.match(r"\(?\s*(?:config|env)\(\s*['\"][^'\"]*['\"]\s*(?:,\s*(['\"][^'\"]*['\"]))?", text)
    return (m.group(1) or "'{prefix}'") if m else text


def _group_options(args):
    """The array of `Route::group(['middleware' => ..., 'prefix' => ...], function ...)`, as text."""
    head = re.split(r'\b(?:static\s+)?(?:function|fn)\b', args, maxsplit=1)[0]
    head = re.sub(r'(?m)(?:^|\s)//.*$', '', head)
    return head if re.match(r'\(\s*(?:\[|array\()', head) else ''


def _route_symbols(path, src, root):
    """Route::... statements of a routes file, middleware of enclosing groups
    inherited (approximation: group middleware listed on the group's chain)."""
    out = []

    def chain_calls(expr):
        """Calls of a fluent chain, innermost first: [(name, args_text, node)]."""
        calls = []
        n = expr
        while n is not None and n.type in ('member_call_expression', 'scoped_call_expression'):
            nm = n.child_by_field_name('name')
            args = n.child_by_field_name('arguments')
            calls.append((_text(nm, src) if nm is not None else '',
                          _text(args, src) if args is not None else '', n))
            n = n.child_by_field_name('object') or n.child_by_field_name('scope')
            if n is not None and n.type == 'name':
                break
        calls.reverse()
        return calls

    def visit(node, inherited):
        for child in node.named_children:
            expr = child.named_children[0] if child.type == 'expression_statement' and child.named_children else None
            if child.type in ('member_call_expression', 'scoped_call_expression') and node.type in ('array_element_initializer', 'arrow_function'):
                expr = child            # ->group(fn () => [Route::get(...), Route::post(...)])
            if expr is not None and _text(expr, src).lstrip().startswith('Schedule::'):
                out.append(_schedule_symbol(path, src, child, chain_calls(expr)))
                continue
            if expr is None or not re.match(r'[\\\w]*Route\b', _text(expr, src).lstrip()):
                visit(child, inherited) if child.child_count else None
                continue
            calls = chain_calls(expr)
            names = [c[0] for c in calls]
            middleware = list(inherited)
            for nm, args, _n in calls:
                if nm in ('middleware', 'withoutMiddleware'):
                    middleware.append(('-' if nm.startswith('without') else '') + args.strip('()'))
            options = next((_group_options(a) for nm, a, _n in calls if nm == 'group'), '')
            if _array_entry(options, 'middleware'):
                middleware.append(_array_entry(options, 'middleware'))
            # The first call of the chain decides: a verb (get, post...) or a
            # project macro (Route::localisee) is a route; a modifier followed
            # by ->group() is a group.
            first = names[0] if names else ''
            if 'group' in names and first in ROUTE_MODIFIERS:
                verb = None
            else:
                verb = first if first not in ROUTE_MODIFIERS else next(
                    (nm for nm in names if nm in HTTP_VERBS), None)
            route_name = next((_route_name(args) for nm, args, _n in calls if nm == 'name'), '')
            if 'group' in names and verb is None:
                key = 'group:%d' % child.start_point[0]
                out.append(Symbol('%s::%s' % (path, key), path, key, 'route_group',
                                  child.start_point[0] + 1, child.end_point[0] + 1,
                                  {'middleware': middleware,
                                   'prefix': _prefix(next((a for n2, a, _ in calls if n2 == 'prefix'), '')
                                                     or _array_entry(options, 'prefix')),
                                   # the file loaded there: ->group(base_path('routes/admin.php'))
                                   'loads': next((m.group(1) for nm, a, _n in calls if nm == 'group' and '{' not in a
                                                  for m in re.finditer(r"""['"]([^'"]+\.php)['"]""", a)), '')},
                                  _norm(child, src)))
                for nm, _args, n in calls:
                    if nm == 'group':
                        args_node = n.child_by_field_name('arguments')
                        if args_node is not None:
                            visit(args_node, middleware)
                continue
            if not verb:                # none, or a call whose name is computed
                continue
            verb_call = next(c for c in calls if c[0] == verb)
            if _array_entry(verb_call[1], 'middleware'):        # Route::get('/x', ['uses' => ..., 'middleware' => ...])
                middleware.append(_array_entry(verb_call[1], 'middleware'))
            uri = re.match(r"\(\s*['\"]([^'\"]*)", verb_call[1])
            key = '%s %s' % (verb.upper(), uri.group(1) if uri else '?')
            if route_name:
                key += ' (%s)' % route_name
            out.append(Symbol('%s::%s' % (path, key), path, key, 'route',
                              child.start_point[0] + 1, child.end_point[0] + 1,
                              {'verb': verb, 'uri': uri.group(1) if uri else '',
                               'action': verb_call[1][:200], 'name': route_name,
                               'middleware': middleware},
                              _norm(child, src)))

    visit(root, [])
    return out


def _first_string_argument(call, src):
    """Text of a call's first argument when it is a literal string, with
    escaped quotes restored ('it doesn\\'t' -> "it doesn't")."""
    args = call.child_by_field_name('arguments')
    if args is None:
        return ''
    for arg in args.named_children:
        node = arg.named_children[0] if arg.type == 'argument' and arg.named_children else arg
        if node.type in ('string', 'encapsed_string'):
            raw = _text(node, src)
            body = raw[1:-1] if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in '\'"' else raw
            # Backticks delimit anchors in the specs: a name may not hold one.
            return body.replace("\\'", "'").replace('\\"', '"').replace('`', "'")
        return ''
    return ''


def _pest_tests(path, src, root):
    out = []
    for n in _walk(root):
        if n.type == 'function_call_expression':
            fn = n.child_by_field_name('function')
            if fn is not None and _text(fn, src) in ('it', 'test'):
                name = _first_string_argument(n, src)
                if not name:
                    continue  # test() with no description: Pest's helper, not a test
                out.append(Symbol('%s::%s' % (path, name), path, name, 'test',
                                  n.start_point[0] + 1, n.end_point[0] + 1,
                                  {'calls': sorted(_calls(n, src)),
                                   'strings': sorted(_strings(n, src))[:40], 'doc': name},
                                  _norm(n, src)))
    return out


def route_symbols(path, source):
    """The routes of a file, wherever it is kept."""
    src = source.encode('utf-8') if isinstance(source, str) else source
    return _route_symbols(path, src, parser().parse(src).root_node)


def parse_php(path, source, is_test=False):
    src = source.encode('utf-8') if isinstance(source, str) else source
    tree = parser().parse(src)
    root = tree.root_node
    if path.startswith('routes/'):
        return _route_symbols(path, src, root)
    symbols = []
    for node in _walk(root):
        if node.type in ('class_declaration', 'trait_declaration', 'enum_declaration',
                         'interface_declaration'):
            symbols.extend(_class_symbols(path, src, node, is_test))
        elif node.type == 'anonymous_class' and path.startswith('database/migrations/'):
            symbols.extend(_class_symbols(path, src, node, is_test,
                                          name=path.rsplit('/', 1)[-1][:-4]))
        elif node.type == 'function_definition' and node.parent is not None and \
                node.parent.type == 'program':
            name = _name(node, src)
            symbols.append(Symbol('%s::%s' % (path, name), path, name, 'function',
                                  node.start_point[0] + 1, node.end_point[0] + 1,
                                  {'doc': _doc(node, src), 'raises': _raises(node, src)},
                                  _norm(node, src)))
    if is_test:
        symbols.extend(_pest_tests(path, src, root))
    return symbols


def _class_symbols(path, src, node, is_test, name=None):
    cname = name or _name(node, src)
    role, base, impl = _class_role(node, src, path, is_test)
    out = [Symbol('%s::%s' % (path, cname), path, cname, 'class',
                  node.start_point[0] + 1, node.end_point[0] + 1,
                  {'role': role, 'extends': base, 'implements': impl,
                   'doc': _doc(node, src), 'attributes': _attributes(node, src)}, '')]
    body = node.child_by_field_name('body')
    if body is None:
        return out
    for member in body.named_children:
        start = member.start_point[0] + 1
        if member.type == 'method_declaration':
            mname = _name(member, src)
            mods = _text(member, src).split('function', 1)[0]
            visibility = next((v for v in ('public', 'protected', 'private') if v in mods), 'public')
            calls = _calls(member, src)
            attrs = _attributes(member, src)
            kind = _method_kind(role, mname, visibility, calls, attrs, is_test)
            info = {'role': role, 'visibility': visibility, 'static': 'static' in mods,
                    'attributes': attrs, 'doc': _doc(member, src),
                    'raises': _raises(member, src), 'public': visibility == 'public'}
            if is_test:
                info['calls'] = sorted(calls)
                info['strings'] = sorted(_strings(member, src))[:40]
                info['attrs'] = []
            elif kind == 'relation':
                info['relation'] = sorted(calls & RELATIONS)
            out.append(Symbol('%s::%s.%s' % (path, cname, mname), path,
                              '%s.%s' % (cname, mname), kind, start,
                              member.end_point[0] + 1, info, _norm(member, src)))
        elif member.type == 'property_declaration':
            mods = _text(member, src).split('$', 1)[0]
            for el in (n for n in _walk(member) if n.type == 'property_element'):
                var = el.named_children[0] if el.named_children else el
                pname = _text(var, src).lstrip('$')
                if role == 'model' and pname in LARAVEL_PROPS:
                    kind = 'model_attr'
                elif role == 'livewire' and 'public' in mods:
                    kind = 'livewire_prop'
                else:
                    kind = 'field'
                out.append(Symbol('%s::%s.$%s' % (path, cname, pname), path,
                                  '%s.$%s' % (cname, pname), kind, start,
                                  member.end_point[0] + 1,
                                  {'role': role, 'value': _text(el, src)[:400],
                                   'modifiers': mods.strip(),
                                   'attributes': _attributes(member, src)},
                                  _norm(member, src)))
        elif member.type == 'const_declaration':
            for el in member.named_children:
                if el.type == 'const_element':
                    cn = _text(el, src).split('=', 1)[0].strip()
                    out.append(Symbol('%s::%s::%s' % (path, cname, cn), path,
                                      '%s::%s' % (cname, cn), 'constant', start,
                                      member.end_point[0] + 1,
                                      {'value': _text(el, src)[:200]}, _norm(member, src)))
    return out


BLADE_COMMENT = re.compile(r'\{\{--.*?--\}\}', re.S)


def parse_blade(path, source):
    """One symbol per Blade file, with what it wires to: Livewire actions
    (wire:click...), routes, permissions (@can), components."""
    text = BLADE_COMMENT.sub('', source)
    lines = source.count('\n') + 1
    info = {
        'wire_actions': sorted(set(re.findall(r'wire:(?:click|submit|change|keydown[\w.]*)(?:\.[\w.]+)?="([\w]+)', text))),
        'wire_models': sorted(set(re.findall(r'wire:model(?:\.[\w.]+)?="([\w.]+)"', text))),
        'routes': sorted(set(re.findall(r"route\(\s*'([\w.\-]+)'", text))),
        'can': sorted(set(re.findall(r"@can(?:any)?\(\s*'([\w.\- ]+)'", text))),
        'components': sorted(set(re.findall(r'<(?:livewire|x)[:\-]([\w.\-:]+)', text)))[:40],
        'unescaped': len(re.findall(r'\{!!', text)),
    }
    name = path.split('resources/views/', 1)[-1].replace('.blade.php', '')
    return [Symbol('%s::%s' % (path, name), path, name, 'template', 1, lines, info,
                   ' '.join(text.split()))]
