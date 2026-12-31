"""What the routes of a FastAPI application answer, as their code declares it: the fields of the
response model with their types, the status of a success, the errors the handler raises.

Read from the syntax tree, never run. A route that declares no model (`dict`, `Any`, a `Response`)
says nothing of its fields, and nothing is said of them.
"""
import ast
import collections
import http
import re

LISTS = {'list', 'List', 'Sequence', 'Iterable', 'set', 'Set', 'frozenset', 'FrozenSet', 'tuple', 'Tuple', 'conlist',
         'Collection', 'AsyncIterable', 'AsyncIterator', 'Iterator', 'Generator', 'AsyncGenerator', 'deque'}
DICTS = {'dict', 'Dict', 'Mapping', 'MutableMapping', 'defaultdict', 'OrderedDict'}
SAME = {'EmailStr': 'str', 'HttpUrl': 'str', 'AnyUrl': 'str', 'AnyHttpUrl': 'str', 'constr': 'str', 'StrictStr': 'str',
        'conint': 'int', 'PositiveInt': 'int', 'NonNegativeInt': 'int', 'StrictInt': 'int', 'confloat': 'float',
        'PositiveFloat': 'float', 'NonNegativeFloat': 'float', 'StrictFloat': 'float', 'StrictBool': 'bool',
        'UUID4': 'UUID', 'UUID1': 'UUID', 'AwareDatetime': 'datetime', 'NaiveDatetime': 'datetime',
        'Text': 'str', 'FilePath': 'str', 'Path': 'str', 'Dict': 'dict'}
KNOWN_BASES = {'BaseModel', 'SQLModel', 'Generic', 'object', 'TypedDict', 'NamedTuple', 'ABC', 'Protocol', 'GenericModel'}
OPEN = {'dict', 'Any', 'object'}        # says nothing of what is inside
DEEP = 40


class Type:
    """What an annotation says: a label, whether it may be null, what a list or a dictionary holds, a model."""

    def __init__(self, label, null=False, item=None, model=None):
        self.label, self.null, self.item, self.model = label, null, item, model


class Model:
    """The fields of a model, {name: Type}; `unknown`: the classes it extends that are not of the repository."""

    def __init__(self, name):
        self.name, self.fields, self.unknown = name, collections.OrderedDict(), set()


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return '.'.join([node.id] + parts[::-1]) if isinstance(node, ast.Name) else ''


def _last(node):
    return _dotted(node).split('.')[-1]


def _args(node):
    return node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]


def _text(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def status(node):
    """404, status.HTTP_404_NOT_FOUND or HTTPStatus.NOT_FOUND; None for what is computed."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, int) and not isinstance(node.value, bool) else None
    name = _dotted(node)
    if name.endswith('.value'):
        name = name[:-6]
    said = re.search(r'\bHTTP_(\d{3})_', name)
    if said:
        return int(said.group(1))
    if 'HTTPStatus.' in name:
        found = getattr(http.HTTPStatus, name.split('.')[-1], None)
        return int(found) if found is not None else None
    return None


class Answers:
    """Reads the responses of the routes `behaviour.PythonWeb` found."""

    def __init__(self, web):
        self.web = web
        self.names, self.functions = {}, {}     # file -> {name: class or value}, file -> {name: function}
        self.places = collections.defaultdict(list)
        self.raised, self.found, self.starred, self.models = {}, {}, {}, {}
        for rel, tree in web.trees.items():
            here, funcs = {}, {}
            todo = list(tree.body)
            while todo:
                n = todo.pop(0)
                if isinstance(n, ast.ClassDef):
                    if not isinstance(here.get(n.name), ast.ClassDef):      # User = ForwardRef("User") came first
                        here[n.name] = n
                    self.places[n.name].append(rel)
                elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    funcs.setdefault(n.name, n)
                elif isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                    here.setdefault(n.targets[0].id, n.value)
                elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.value is not None:
                    here.setdefault(n.target.id, n.value)
                elif type(n).__name__ == 'TypeAlias':
                    here.setdefault(n.name.id, n.value)
                elif isinstance(n, (ast.If, ast.Try)):      # TYPE_CHECKING, a fallback import
                    todo += n.body + n.orelse
            self.names[rel], self.functions[rel] = here, funcs

    # -- names -----------------------------------------------------------------

    def find(self, rel, dotted, table):
        """(file, node) of a name as a file sees it, through its imports; None when it is not of the repository."""
        key = (rel, dotted, table is self.names)
        if key not in self.found:
            self.found[key] = self.follow(rel, dotted, table)
        return self.found[key]

    def follow(self, rel, dotted, table, depth=0):
        if not dotted or depth > 6:
            return None
        if dotted in table.get(rel, {}):
            return rel, table[rel][dotted]
        head, _, rest = dotted.partition('.')
        full = self.web.imports.get(rel, {}).get(head)
        if full:
            full += '.' + rest if rest else ''
            module, _, name = full.rpartition('.')
            file = self.web.module(module, rel) if module else None
            return self.follow(file, name, table, depth + 1) if file and file != rel else None
        for module in self.stars(rel) if not rest else ():
            file = self.web.module(module, rel)
            found = self.follow(file, dotted, table, depth + 1) if file and file != rel else None
            if found:
                return found
        return None

    def stars(self, rel):
        """The modules a file imports everything from."""
        if rel not in self.starred:
            package, out = rel.split('/')[:-1], []
            for n in self.web.trees[rel].body:
                if isinstance(n, ast.ImportFrom) and any(a.name == '*' for a in n.names):
                    base = package[:len(package) - n.level + 1] if n.level else []
                    out.append('.'.join(base + ([n.module] if n.module else [])))
            self.starred[rel] = out
        return self.starred[rel]

    # -- models ----------------------------------------------------------------

    def members(self, rel, cls, env, seen=()):
        """({field: (annotation, default null, file, env, model)}, bases not read) of a model and of what it extends."""
        out, unknown = collections.OrderedDict(), set()
        for base in reversed(cls.bases):
            name = _last(base.value if isinstance(base, ast.Subscript) else base)
            if name in KNOWN_BASES:
                continue
            found = self.find(rel, _dotted(base.value if isinstance(base, ast.Subscript) else base), self.names)
            if not found or not isinstance(found[1], ast.ClassDef) or found[1] in seen:
                unknown.add(name)
                continue
            args = [(rel, a, env) for a in _args(base)] if isinstance(base, ast.Subscript) else []
            more, missing = self.members(found[0], found[1], self.bind(found[0], found[1], args), seen + (cls,))
            out.update(more)
            unknown |= missing
        for n in cls.body:
            if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
                name = n.target.id
                kind = _last(n.annotation.value) if isinstance(n.annotation, ast.Subscript) else _last(n.annotation)
                calls = [n.value] + (_args(n.annotation)[1:] if kind == 'Annotated' else [])
                calls = [c for c in calls if isinstance(c, ast.Call)]
                if name.startswith('_') and name != '__root__' or name == 'model_config' or kind == 'ClassVar' \
                        or any(_last(c.func) in ('PrivateAttr', 'Relationship', 'relationship') for c in calls):
                    continue
                kw = {k.arg: k.value for c in calls if _last(c.func) == 'Field' for k in c.keywords}
                if isinstance(kw.get('exclude'), ast.Constant) and kw['exclude'].value is True:
                    out.pop(name, None)
                    continue
                null = isinstance(n.value, ast.Constant) and n.value.value is None or any(
                    isinstance(d, ast.Constant) and d.value is None
                    for c in calls if _last(c.func) == 'Field' for d in c.args[:1] + [kw.get('default')])
                shown = _text(kw.get('serialization_alias')) or _text(kw.get('alias')) or name
                out[name] = (n.annotation, null, rel, env, cls.name, shown)
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
                    _last(d.func if isinstance(d, ast.Call) else d) == 'computed_field' for d in n.decorator_list):
                out[n.name] = (n.returns, False, rel, env, cls.name, n.name)
        return out, unknown

    @staticmethod
    def bind(rel, cls, args):
        """{type parameter: what it stands for} of a generic model."""
        params = [p.name for p in getattr(cls, 'type_params', [])] or [
            _dotted(a) for b in cls.bases if isinstance(b, ast.Subscript) and _last(b.value) in ('Generic', 'Protocol')
            for a in _args(b)]
        return dict(zip(params, args))

    def read(self, node, rel, env, null=False, depth=0):
        """The Type of an annotation of the file `rel`; `env`: what the type parameters stand for."""
        if node is None or depth > DEEP:
            return Type('Any', null)
        again = lambda n, r=rel, e=env, o=null: self.read(n, r, e, o, depth + 1)     # noqa: E731
        if _text(node) is not None:             # "User", written before the class
            try:
                return again(ast.parse(node.value, mode='eval').body)
            except SyntaxError:
                return Type('Any', null)
        if isinstance(node, ast.Constant) and node.value is None:
            return Type('null', True)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return self.union(self.sides(node), again, null)
        inner = _args(node) if isinstance(node, ast.Subscript) else []
        name = _dotted(node.value if isinstance(node, ast.Subscript) else node.func if isinstance(node, ast.Call) else node)
        last = name.split('.')[-1]
        if name in env:
            where, what, scope = env[name]
            return again(what, where, scope)
        if last == 'Optional' and inner:
            return self.union(inner + [ast.Constant(None)], again, null)
        if last == 'Union' and inner:
            return self.union(inner, again, null)
        if last in ('Annotated', 'Required', 'NotRequired', 'Final', 'SerializeAsAny', 'Awaitable', 'Coroutine') and inner:
            return again(inner[0] if last != 'Coroutine' else inner[-1])
        if last == 'Literal':
            return Type('one of ' + ', '.join(sorted(ast.unparse(i).strip('\'"') for i in inner)), null)
        found = self.find(rel, name, self.names)
        if not found and last in LISTS:
            return Type('list', null, again(inner[0], o=False) if inner else None)
        if not found and last in DICTS:
            return Type('dict', null, again(inner[1], o=False) if len(inner) == 2 else None)
        if not found:
            return Type(SAME.get(last, last) or 'Any', null)
        where, what = found
        if not isinstance(what, ast.ClassDef):          # Users = list[User]; a NewType, a call: its name
            if isinstance(what, ast.Call) and _last(what.func) == 'NewType' and len(what.args) == 2:
                return again(what.args[1], where, {})
            return again(what, where, {}) if isinstance(what, (ast.Subscript, ast.BinOp, ast.Name, ast.Attribute)) \
                else Type(SAME.get(_last(what.func), last) if isinstance(what, ast.Call) else last, null)
        bases = [_last(b.value if isinstance(b, ast.Subscript) else b) for b in what.bases]
        if any(b.endswith('Enum') or b == 'IntFlag' for b in bases):
            values = [n.value for n in what.body if isinstance(n, ast.Assign)]
            if all(isinstance(v, ast.Constant) for v in values) and values:
                return Type('one of ' + ', '.join(sorted(str(v.value) for v in values)), null)
            return Type('one of the values of ' + what.name, null)
        root = [b for b in what.bases if isinstance(b, ast.Subscript) and _last(b.value) == 'RootModel']
        if root:
            return again(_args(root[0])[0], where, {})
        scalar = [b for b in bases if b in ('str', 'int', 'float', 'bool', 'ConstrainedStr', 'ConstrainedInt')]
        if scalar:
            return Type(scalar[0].replace('ConstrainedStr', 'str').replace('ConstrainedInt', 'int'), null)
        key = (where, what.lineno, what.name, tuple(ast.dump(a) for a in inner),
               tuple(sorted((k, v[0], ast.dump(v[1])) for k, v in env.items())) if inner else ())
        if key not in self.models:
            model = self.models[key] = Model(what.name)
            fields, model.unknown = self.members(where, what, self.bind(where, what, [(rel, a, env) for a in inner]))
            for note, empty, file, scope, _model, shown in fields.values():
                model.fields[shown] = self.read(note, file, scope, empty, depth + 1)
        return Type('object', null, model=self.models[key])

    def sides(self, node):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return self.sides(node.left) + self.sides(node.right)
        return [node]

    @staticmethod
    def union(nodes, again, null):
        real = [n for n in nodes if not (isinstance(n, ast.Constant) and n.value is None)]
        null = null or len(real) < len(nodes)
        parts = [again(n, o=False) for n in real]
        null = null or any(p.null for p in parts)
        if len(parts) == 1:
            return Type(parts[0].label, null, parts[0].item, parts[0].model)
        return Type(' or '.join(sorted({p.model.name if p.model else p.label for p in parts})), null)

    # -- a route ---------------------------------------------------------------

    def of(self, rel, func, call):
        """{'shape', 'success', 'errors'} of a handler under one decorator; None outside FastAPI."""
        if not any(str(m).split('.')[0] == 'fastapi' for m in self.web.imports.get(rel, {}).values()):
            return None
        kw = {k.arg: k.value for k in call.keywords}
        said = kw.get('response_model', func.returns)
        code = status(kw['status_code']) if 'status_code' in kw else 200
        errors, reach, others = self.errors(rel, func)
        if isinstance(kw.get('responses'), ast.Dict):
            errors |= {c for c in (status(k) for k in kw['responses'].keys if k is not None) if c and c >= 400}
        shape = None
        if said is not None and not (isinstance(said, ast.Constant) and said.value is None):
            shape = self.read(said, rel, {})
            if any(part.endswith('Response') for part in shape.label.split(' or ')) or shape.label in OPEN - {'object'} \
                    or 'response_class' in kw and 'response_model' not in kw:
                shape = None                    # a Response made by hand, or anything
        if shape:
            shape = self.cut(shape, kw)
        return {'shape': shape, 'success': code, 'errors': sorted(errors), 'reach': reach | errors, 'others': others}

    def cut(self, shape, kw):
        """Without the fields the route leaves out (`response_model_exclude={"password"}`)."""
        if shape.item:
            return Type(shape.label, shape.null, self.cut(shape.item, kw))
        for name in ('response_model_include', 'response_model_exclude'):
            named = {_text(e) for e in getattr(kw.get(name), 'elts', [])} - {None}
            if named and shape.model:
                model = Model(shape.model.name)
                model.unknown = shape.model.unknown
                model.fields.update((k, v) for k, v in shape.model.fields.items()
                                    if (k in named) != name.endswith('exclude'))
                shape = Type(shape.label, shape.null, model=model)
        return shape

    def written(self, rel, func):
        """(statuses from 400 up a function writes, functions of the repository it calls, other calls)."""
        key = (rel, func.name, func.lineno)
        if key in self.raised:
            return self.raised[key]
        codes, calls, others = set(), [], set()
        for n in (n for stmt in func.body for n in ast.walk(stmt)):
            code = None
            if isinstance(n, ast.Call):
                name = _last(n.func)
                if name.endswith(('HTTPException', 'Response')):
                    first = n.args[0] if n.args and name.endswith('HTTPException') else None
                    code = status(next((k.value for k in n.keywords if k.arg == 'status_code'), first))
                else:
                    found = self.find(rel, _dotted(n.func), self.functions)
                    if found:
                        calls.append(found)
                    else:
                        others.add(name or getattr(n.func, 'attr', ''))
            elif isinstance(n, ast.Assign) and any(getattr(t, 'attr', '') == 'status_code' for t in n.targets):
                code = status(n.value)
            if code and code >= 400:
                codes.add(code)
        self.raised[key] = codes, calls, others
        return self.raised[key]

    def errors(self, rel, func):
        """(statuses a handler or a function it calls writes, those of all that is called from there, the calls
        that could not be followed: a method, a library, which may answer others)."""
        near, far, others, seen, todo = set(), set(), set(), set(), [(rel, func, 0)]
        while todo:
            file, node, depth = todo.pop(0)
            if (file, node.lineno) in seen:
                continue
            seen.add((file, node.lineno))
            mine, calls, more = self.written(file, node)
            far |= mine
            near |= mine if depth < 2 else set()
            others |= more
            todo += [(f, n, depth + 1) for f, n in calls]
        return near, far, others


# ---------------------------------------------------------------------------
# the comparison
# ---------------------------------------------------------------------------

def differences(old, new):
    """[(kind, what, detail)] between two answers; kind: `changed`, which a client may trip on, or `added`."""
    out = []
    if old['success'] and new['success'] and old['success'] != new['success']:
        out.append(('changed', 'success', '%s → %s' % (old['success'], new['success'])))
    out += [('changed', 'error', 'may now answer %d' % c) for c in new['errors'] if c not in old['reach']]
    if not new['others'] - old['others']:       # else what it now calls may answer it
        out += [('changed', 'error', 'no longer answers %d' % c) for c in old['errors'] if c not in new['reach']]
    a, b = old['shape'], new['shape']
    if a and b:
        _types(a, b, 'the response', out, set())
    elif a and (a.model or a.item and a.item.model):
        out.append(('changed', 'the response', 'its fields are no longer declared'))
    return out


def _values(was, now):
    """What an enumeration gains and loses, rather than its two lists; None for other types."""
    if not (was.startswith('one of ') and now.startswith('one of ')) or 'one of the values' in was + now:
        return None
    old, new = (label[len('one of '):].split(', ') for label in (was, now))
    more, less = [v for v in new if v not in old], [v for v in old if v not in new]
    return ', '.join((['may now be %s' % ' or '.join(more)] if more else [])
                     + (['is never %s any more' % ' nor '.join(less)] if less else []))


def _types(a, b, where, out, seen):
    """Adds to `out` what differs between two types, the models they hold included, each pair once."""
    if a.label != b.label:
        if a.label not in OPEN - {'object'}:    # it said nothing, it now says something
            out.append(('changed', where, 'its fields are no longer declared' if a.model and b.label in OPEN
                        else _values(a.label, b.label) or '%s → %s' % tuple(
                            t.model.name if t.model else t.label for t in (a, b))))
        return
    if b.null and not a.null:
        out.append(('changed', where, 'may now be null'))
    elif a.null and not b.null:
        out.append(('added', where, 'is never null any more'))
    if a.item and b.item:
        _types(a.item, b.item, where + ('[]' if a.label == 'list' else '{}'), out, seen)
    if not (a.model and b.model) or (id(a.model), id(b.model)) in seen:
        return
    seen.add((id(a.model), id(b.model)))
    old, new = a.model, b.model
    for name in old.fields:
        if name in new.fields:
            _types(old.fields[name], new.fields[name], '%s.%s' % (new.name, name), out, seen)
        elif not new.unknown - old.unknown:     # else a class diloom cannot read may hold it
            out.append(('changed', '%s.%s' % (old.name, name),
                        'gone' if old.name == new.name else 'gone, now %s' % new.name))
    if not old.unknown - new.unknown:
        out += [('added', '%s.%s' % (new.name, name), t.model.name if t.model else t.label)
                for name, t in new.fields.items() if name not in old.fields]


def together(kind, rows, least=4):
    """The fields of one model that go, come or may be null for the same routes, on one line from `least` on."""
    groups, out = collections.OrderedDict(), []
    for r in rows:
        model, dot, field = r['what'].partition('.')
        detail = r['detail'] if kind == 'changed' else 'new'
        same = dot and (detail.startswith('gone') or detail in ('may now be null', 'new')) and r['detail'] != 'is never null any more'
        groups.setdefault((model, detail, str(r['routes'])) if same else (r['what'], r['detail']), []).append(r)
    for (model, detail, *_routes), those in groups.items():
        if len(those) < least:
            out += those
            continue
        fields = [r['what'].partition('.')[2] for r in those]
        out.append({'what': model, 'fields': fields, 'routes': those[0]['routes'], 'detail': '%d %s: %s%s' % (
            len(fields), 'fields ' + detail if detail != 'new' else 'new fields',
            ', '.join(fields[:5]), ', ...' if len(fields) > 5 else '')})
    return out


def compare(pairs):
    """{'changed': [...], 'added': [...]}: each difference once, with the routes that show it."""
    rows = collections.OrderedDict()
    for old, new in pairs:
        if not old.get('answers') or not new.get('answers'):
            continue
        for kind, what, detail in differences(old['answers'], new['answers']):
            row = rows.setdefault((kind, what, detail), {'what': what, 'detail': detail, 'routes': []})
            route = {k: new[k] for k in ('verb', 'path', 'file', 'line')}
            if route not in row['routes']:
                row['routes'].append(route)
    out = {'changed': [], 'added': []}
    for (kind, _what, _detail), row in rows.items():
        row['routes'].sort(key=lambda r: (r['path'], r['verb']))
        out[kind].append(row)
    out = {kind: together(kind, side) for kind, side in out.items()}
    # fields first, by model; then statuses
    for side in out.values():
        side.sort(key=lambda r: (r['what'] in ('success', 'error'), r['what'], r['detail']))
    return out
