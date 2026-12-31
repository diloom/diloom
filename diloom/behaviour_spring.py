"""The routes of a Spring application and who may call them, for `diloom diff` (review.behaviour.016).

The Java is read by the grammar of tree-sitter-language-pack (`languages`), the names Spring gives are in
`packs/spring.routes.yml`. What is here is what Spring does with them: the paths of a class before those
of its methods, a mapping written on an interface or a parent class, the annotations that ask for
a right, the rules of a SecurityFilterChain, where the first that takes a path answers, and the
interceptors that stand before a route: what they check is not read, so they only raise a question.
"""
import collections
import functools
import itertools
import os
import re

import languages
import spec_lib as sl

BUILD = ('pom.xml', 'build.gradle', 'build.gradle.kts')
TYPES = ('class_declaration', 'interface_declaration', 'record_declaration', 'enum_declaration', 'annotation_type_declaration')
CONDITIONS = ('if_statement', 'for_statement', 'enhanced_for_statement', 'while_statement', 'switch_expression', 'ternary_expression')
MAX_PATHS = 40


@functools.lru_cache(maxsize=None)
def pack():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'packs', 'spring.routes.yml'), encoding='utf-8') as fh:
        return sl.load_yaml(fh.read())


def detect(root, files):
    """Whether one of the build files of a folder speaks of Spring."""
    for rel in files:
        if os.path.basename(rel) in BUILD:
            with open(os.path.join(root, *rel.split('/')), encoding='utf-8', errors='replace') as fh:
                if re.search(r'org\.springframework|spring-(?:boot|web)', fh.read()):
                    return True
    return False


def _text(node):
    return node.text.decode('utf-8', 'replace') if node is not None else ''


def _said(args):
    """Arguments on one line, whatever their layout."""
    if args is None:
        return ''
    return re.sub(r'\s*([()])\s*', r'\1', re.sub(r'\s*=\s*(?!=)', ' = ', ' '.join(_text(args).split())))


def _one(said):
    """`hasAnyRole('X')`, of one name, is `hasRole('X')`."""
    return re.sub(r"""hasAny(Role|Authority)(?=\((?:'[^',]*'|"[^",]*"|[\w.]+)\))""", r'has\1', said)


def _simple(name):
    """The last word of a name: `javax.annotation.security.DenyAll`, `Base<Long>`."""
    return re.sub(r'<.*', '', name, flags=re.S).split('.')[-1].strip()


def _up(node, kinds):
    node = node.parent
    while node is not None and node.type not in kinds:
        node = node.parent
    return node


def _named(node):
    """The children of a node without its comments."""
    return [c for c in node.named_children if 'comment' not in c.type] if node is not None else []


def _annotations(node):
    """[(name, its arguments or None, its text on one line)] written on a class or a method."""
    out = []
    for mods in (c for c in node.children if c.type == 'modifiers'):
        for a in mods.named_children:
            if a.type in ('annotation', 'marker_annotation'):
                name, args = _simple(_text(a.child_by_field_name('name'))), a.child_by_field_name('arguments')
                out.append((name, args, name + re.sub(r'^\(value = ', '(', _one(_said(args)))))
    return out


class Type:
    """A class or an interface, as far as routes go."""

    def __init__(self, node, rel):
        self.node, self.rel, self.name = node, rel, _text(node.child_by_field_name('name'))
        self.annotations, self.methods, self.constants = _annotations(node), [], {}
        above = [c for c in node.children if c.type in ('superclass', 'super_interfaces', 'extends_interfaces')]
        named = [(c.type, _simple(_text(t))) for c in above for t in
                 (_named(c.named_children[0]) if c.named_children and c.named_children[0].type == 'type_list' else c.named_children)]
        self.above, self.interfaces = [n for _k, n in named], [n for k, n in named if k != 'superclass']

    def has(self, names):
        return any(a[0] in names for a in self.annotations)


class Spring:

    def __init__(self, sources, builds=None):
        """`sources`: {path: text} of the Java files; `builds`: {path: text} of the build files."""
        self.pack, self.types, self.chains, self.standing = pack(), collections.defaultdict(list), [], []
        self.builds, words = builds or {}, re.compile('|'.join(['Mapping', 'static', '@interface', 'interface '] + self.pack['chain']
                                                              + self.pack['controllers'] + ['WebSecurity', 'addInterceptor', 'setAuth']))
        self.files, calls = {}, []
        for rel, text in sources.items():
            if not words.search(text):
                continue
            found, by_id = languages.captures('java', text, self.pack['query']), {}
            for node in found.get('type', ()):
                by_id[node.id] = t = Type(node, rel)
                self.types[t.name].append(t)
            for node in found.get('constant', ()):
                owner = _up(node, TYPES)
                if owner is not None and owner.id in by_id:
                    for d in node.children_by_field_name('declarator'):
                        by_id[owner.id].constants[_text(d.child_by_field_name('name'))] = d.child_by_field_name('value')
            for node in found.get('method', ()):
                owner = _up(node, TYPES)
                if owner is not None and owner.id in by_id:
                    by_id[owner.id].methods.append(node)
            if re.search('|'.join(self.pack['chain'] + ['WebSecurity']), text):
                calls.append((rel, by_id, found.get('call', ())))
            if re.search(r'\.\s*(?:addInterceptor|setAuth)\s*\(', text):
                self._stand(rel, by_id, found.get('call', ()))
        self.takers = collections.defaultdict(set)      # the functions of the repository that are given the HttpSecurity
        for t in [t for those in self.types.values() for t in those]:
            for m in t.methods:
                if m.child_by_field_name('body') is not None and self._http(m):
                    self.takers[_text(m.child_by_field_name('name'))].add(t.name)
        for rel, by_id, nodes in calls:
            self._security(rel, by_id, nodes)
        self.chains.sort(key=lambda c: c['order'])

    # -- the strings of an annotation or a call -------------------------------------------------

    def strings(self, node, owner, depth=0):
        """[text] an expression is worth; None when one of its parts is not known."""
        if node is None or depth > 8:
            return None
        if node.type == 'string_literal':
            return [re.sub(r'^"+|"+$', '', _text(node))]
        if node.type == 'parenthesized_expression':
            return self.strings(_named(node)[0], owner, depth + 1)
        if node.type in ('array_initializer', 'element_value_array_initializer'):
            parts = [self.strings(c, owner, depth + 1) for c in _named(node)]
            return None if None in parts else [s for p in parts for s in p]
        if node.type == 'array_creation_expression':
            return self.strings(node.child_by_field_name('value'), owner, depth + 1)
        if node.type == 'binary_expression' and _text(node.child_by_field_name('operator')) == '+':
            a, b = (self.strings(node.child_by_field_name(s), owner, depth + 1) for s in ('left', 'right'))
            return None if a is None or b is None else [x + y for x in a for y in b][:MAX_PATHS]
        if node.type in ('identifier', 'field_access'):
            words = _text(node).split('.')
            holders = self.types.get(words[-2], []) if len(words) > 1 and words[-2] != 'this' else self._family(owner)
            values = [(t, t.constants[words[-1]]) for t in holders if words[-1] in t.constants]
            if not values and len(words) == 1:          # imported by its name
                values = [(t, t.constants[words[0]]) for those in self.types.values() for t in those if words[0] in t.constants]
                values = values if len(values) == 1 else []
            return self.strings(values[0][1], values[0][0], depth + 1) if values else None
        return None

    def _family(self, t, seen=()):
        """A type, then those it extends or implements that are in the repository under one name."""
        if t is None or t in seen:
            return []
        out = [t]
        for name in t.above:
            those = self.types.get(name, [])
            if len(those) == 1:
                out += [x for x in self._family(those[0], tuple(seen) + tuple(out)) if x not in out]
        return out

    # -- the routes -----------------------------------------------------------------------------

    def _mapping(self, annotations, owner):
        """(verbs, paths) of the first mapping among some annotations, or None."""
        for name, args, _said in annotations:
            if name not in self.pack['mappings']:
                continue
            verbs, paths = [self.pack['mappings'][name]], ['']
            for arg in _named(args):
                pair = arg.type == 'element_value_pair'
                key, value = (_text(arg.child_by_field_name('key')), arg.child_by_field_name('value')) if pair else ('value', arg)
                if key in ('value', 'path'):
                    paths = self.strings(value, owner)
                    if paths is None:           # a constant of a library: said as it is written
                        paths = ['{%s}' % ' '.join(_text(value).split())]
                elif key == 'method':
                    verbs = re.findall(r'\b[A-Z]+\b', _text(value)) or verbs
            return verbs, paths[:MAX_PATHS] or ['']
        return None

    def _asked(self, annotations):
        """(guards, other annotations, whether it says that anyone may call) of some annotations."""
        guards, others, public = {}, [], False
        for name, args, said in annotations:
            if name in self.pack['mappings'] or name in self.pack['controllers'] or name in self.pack['silent']:
                continue
            inside = re.sub(r'''^\(\s*(?:value\s*=\s*)?"?|"?\s*\)$''', '', _text(args))
            if name in self.pack['open'] or name in self.pack['guards'] and inside in self.pack['open_said']:
                public = True
            elif name in self.pack['guards']:
                guards[name] = said
            else:                                           # @IsAdmin, itself annotated in the repository
                own = self.types.get(name, [])
                if len(own) == 1 and own[0].node.type == 'annotation_type_declaration' and own[0].has(self.pack['guards']):
                    guards[name] = name
                else:
                    others.append(name)
        return guards, others, public

    def routes(self):
        import behaviour
        found = []
        for t in [t for those in self.types.values() for t in those]:
            if not t.has(self.pack['controllers']) or t.has(self.pack['clients']):
                continue
            family = self._family(t)
            before = next((m for m in (self._mapping(x.annotations, x) for x in family) if m), ([], ['']))[1]
            of_class, others, open_class = self._asked(t.annotations)
            for x in family[1:]:                            # what a parent asks for, unless the class says it again
                more, wraps, _open = self._asked(x.annotations)
                of_class = {**more, **of_class}
                others = others + wraps
            declared = collections.defaultdict(list)
            for x in family:
                for node in x.methods:
                    declared[self._signature(node)].append((x, node))
            for those in declared.values():
                mapped = next(((x, self._mapping(_annotations(n), x)) for x, n in those if self._mapping(_annotations(n), x)), None)
                if not mapped:
                    mapped = self._contract(t, those)
                if not mapped:
                    continue
                own, node = those[0]                        # the nearest: the one that runs
                at = node if own is t else t.node
                guards, wraps, public = {}, [], False
                for _x, n in those:
                    g, w, o = self._asked(_annotations(n))
                    guards, wraps, public = {**g, **guards}, wraps + w, public or o
                asked = {**({} if public else {k: v for k, v in of_class.items()}), **guards}
                verbs, paths = mapped[1]
                name = _text(node.child_by_field_name('name'))
                body = _text(node.child_by_field_name('body'))
                calls = sorted(set(re.findall(r'(?<!new )\b([a-z]\w*)\s*\(', body)) - {'if', 'for', 'while', 'switch', 'catch', 'return', 'synchronized'})
                served = mapped[0] is not None
                for verb, a, b in itertools.product(verbs, before if served else [''], paths):
                    path = '/' + '/'.join(p.strip('/') for p in (a, b) if p.strip('/')) if served else b
                    rule, unread = self.rule(t.rel, verb, path) if served else (None, [])
                    stands = self._before(t.rel, path) if served and 'SaIgnore' not in {a[0] for _x, n in those for a in _annotations(n)} else []
                    names = list(asked.values()) + behaviour.guards_of(wraps + others)
                    central = [rule['guard']] if rule and rule['guard'] else []
                    found.append({
                        'verb': verb, 'path': path, 'file': t.rel, 'line': at.start_point[0] + 1, 'handler': '%s.%s' % (t.name, name),
                        'guards': sorted(set(names + central)), 'unsure': unread, 'calls': calls, 'stands': stands,
                        'wraps': [w for w in behaviour.wraps_of(wraps + others, behaviour.guards_of(wraps + others))],
                        'trial': True, 'contract': not served and bool(self._chains(t.rel)),
                        'public': not names and not central and (public or open_class or bool(rule))})
        return found

    def _contract(self, t, those):
        """A method that answers for an interface the repository does not hold (generated from an OpenAPI file):
        its guards are compared under its name, its address is not known. A parent class it does not hold is no
        contract: what one overrides there may be a setting as well as a route."""
        absent = [n for n in t.interfaces if n not in self.types and re.search(r'(?:Api|Resource|Controller|Delegate|Endpoint)$', n)]
        node = those[0][1]
        if not absent or those[0][0] is not t or 'Override' not in {a[0] for a in _annotations(node)}:
            return None
        return None, (['API'], ['%s.%s' % (absent[0], _text(node.child_by_field_name('name')))])

    @staticmethod
    def _signature(node):
        """The name of a method and how many parameters it has: what tells an override."""
        return _text(node.child_by_field_name('name')), len(_named(node.child_by_field_name('parameters')))

    # -- what stands before the routes ----------------------------------------------------------

    def _stand(self, rel, by_id, calls):
        """The interceptors of a file whose name speaks of who calls, and the filters of Sa-Token that check."""
        import behaviour
        for call in calls:
            name, args = _text(call.child_by_field_name('name')), _named(call.child_by_field_name('arguments'))
            if not args or name not in ('addInterceptor', 'setAuth'):
                continue
            if name == 'setAuth':
                who = 'setAuth' if re.search(r'\bcheck\w*\s*\(|::\s*check', _text(args[0])) else ''
            else:
                made = args[0].type == 'object_creation_expression'
                who = _simple(_text(args[0].child_by_field_name('type')) if made else _text(args[0]).split('(')[0])
                if who == 'SaInterceptor':              # without a function, it only reads the annotations
                    who = who if not made or _named(args[0].child_by_field_name('arguments')) else ''
                elif who in self.pack['interceptors_silent'] or who not in self.pack['interceptors'] and not behaviour.STRONG_RE.search(who):
                    who = ''
            if not who:
                continue
            owner, said, node = by_id.get(getattr(_up(call, TYPES), 'id', None)), {'on': [], 'off': []}, call
            while node.parent is not None and node.parent.type == 'method_invocation' and node.parent.child_by_field_name('object') == node:
                node = node.parent
            while node is not None and node.type == 'method_invocation':
                side = {'addPathPatterns': 'on', 'addInclude': 'on', 'excludePathPatterns': 'off', 'addExclude': 'off'}.get(
                    _text(node.child_by_field_name('name')))
                if side:
                    said[side] += [self.strings(a, owner) for a in _named(node.child_by_field_name('arguments'))]
                node = node.child_by_field_name('object')
            if name == 'setAuth' and node is not None and node.type == 'object_creation_expression':
                who = _simple(_text(node.child_by_field_name('type')))          # SaServletFilter, SaReactorFilter
            self.standing.append({'name': who, 'module': self._module(rel), 'on': None if None in said['on'] else sum(said['on'], []),
                                  'off': sum((p for p in said['off'] if p), [])})

    def _before(self, rel, path):
        """The names of what stands before a path; paths that could not be read are taken for all."""
        module = self._module(rel)
        return sorted({s['name'] for s in self.standing if (not s['on'] or any(takes(p, path) for p in s['on']))
                       and not any(takes(p, path) for p in s['off'])
                       and (s['module'] == module or not module or self._uses(module, s['module']) or self._uses(s['module'], module))})

    def _uses(self, module, other):
        """Whether the build file of a module names another one."""
        text = ' '.join(t for b, t in self.builds.items() if os.path.dirname(b) == module)
        return bool(re.search(r'[>:"\'/]%s[<:"\'/]' % re.escape(os.path.basename(other) or '\0'), text))

    # -- the rules written in one place ---------------------------------------------------------

    def _http(self, method):
        """The name a method gives to the HttpSecurity it receives, or None."""
        return next((_text(p.child_by_field_name('name')) for p in _named(method.child_by_field_name('parameters'))
                     if _text(p.child_by_field_name('type')) in self.pack['chain']), None)

    def _handed(self, call, http, owner):
        """Whether a call gives the rules to write to a function diloom does not read."""
        name, args = _text(call.child_by_field_name('name')), _named(call.child_by_field_name('arguments'))
        if name in self.pack['authorize'] and args and args[0].type != 'lambda_expression':
            return True
        given = {_text(a) for a in args if a.type == 'identifier'}
        if http in given:
            on = _text(call.child_by_field_name('object'))
            known = self.takers.get(name, set())
            return on == 'super' or not (known if on in ('', 'this') else known - {owner.name if owner else ''})
        above = _up(call, ('lambda_expression',))
        while given and above is not None:              # `a -> rules.forEach(r -> r.write(a))`
            holder = above.parent.parent if above.parent is not None else None
            if holder is not None and holder.type == 'method_invocation' and _text(holder.child_by_field_name('name')) in self.pack['authorize'] \
                    and _text(above.child_by_field_name('parameters')).strip('() ') in given:
                return True
            above = _up(above, ('lambda_expression',))
        return False

    def _security(self, rel, by_id, calls):
        """The chains of a file: one for each method that builds one."""
        methods = collections.OrderedDict()
        for call in calls:
            method = _up(call, ('method_declaration',))
            if method is not None:
                methods.setdefault(method.id, (method, []))[1].append(call)
        for method, inside in methods.values():
            types = ' '.join(_text(p.child_by_field_name('type')) for p in _named(method.child_by_field_name('parameters')))
            kind = 'ignored' if 'WebSecurity' in types.split() else 'chain' if set(types.split()) & set(self.pack['chain']) else None
            if not kind:
                continue
            owner = by_id.get(_up(method, TYPES).id)
            order = next((int(m.group(1)) for x in (_annotations(method), owner.annotations if owner else []) for n, _a, said in x
                          if n == 'Order' for m in [re.search(r'\(\s*(?:value\s*=\s*)?(\d+)', said)] if m), 10 ** 6)
            chain = {'file': rel, 'order': order, 'scope': None, 'rules': [], 'module': self._module(rel)}
            inside.sort(key=lambda c: c.child_by_field_name('name').start_byte)
            for call in inside:
                self._rule(chain, call, owner, method, kind)
            if kind == 'ignored':
                chain['order'] = -1
                chain['scope'] = [p for r in chain['rules'] for p in r['paths'] or ()]
                chain['rules'] = [{'verb': None, 'paths': None, 'guard': None, 'said': ''}]
                if not chain['scope']:
                    continue
            if chain['rules'] or chain['scope']:
                self.chains.append(chain)

    def _rule(self, chain, call, owner, method, kind):
        name, args = _text(call.child_by_field_name('name')), _named(call.child_by_field_name('arguments'))
        if kind == 'chain' and self._handed(call, self._http(method), owner):
            on = _text(call.child_by_field_name('object'))
            said = '%s%s(%s)' % (on + '.' if re.fullmatch(r'[\w.]+', on) else '', name, ', '.join(' '.join(_text(a).split()) for a in args))
            chain['rules'].append({'verb': None, 'guard': None, 'paths': None, 'unread': True, 'said': said if len(said) < 90 else name + '(…)'})
            return
        above = call.parent             # what is said of these paths: `.requestMatchers(...).hasRole("ADMIN")`
        then = _text(above.child_by_field_name('name')) if above is not None and above.type == 'method_invocation' \
            and above.child_by_field_name('object') == call else ''
        if name in self.pack['rules'] and (then in self.pack['rules_open'] + self.pack['rules_guard'] or kind == 'ignored'):
            verb, paths = None, []
            for arg in args:
                said = _text(arg)
                if re.fullmatch(r'(?:HttpMethod\.)?[A-Z]+', said) and arg.type in ('field_access', 'identifier') \
                        and said.split('.')[-1] in ('GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'HEAD', 'OPTIONS', 'TRACE'):
                    verb = said.split('.')[-1]
                    continue
                paths.append(self._paths(arg, owner))
            condition = _up(call, CONDITIONS + ('method_declaration',))
            unread = None in paths or condition is not None and condition.type in CONDITIONS
            guard = None
            if then not in self.pack['rules_open'] and kind != 'ignored':
                whole = above.child_by_field_name('arguments')
                guard = _one(then + _said(whole))
                guard = 'authenticated()' if re.fullmatch(r'access\(\s*\w*AuthorizationManager\.authenticated\(\)\s*\)', guard) else guard
            chain['rules'].append({
                'verb': verb, 'guard': guard, 'said': '%s(%s)' % (name, ', '.join(_text(a) for a in args)) if unread else '',
                'paths': [p for those in paths if those for p in those] if paths else None, 'unread': unread})
        elif name in self.pack['chain_scope'] and not then or name in ('securityMatcher', 'securityMatchers', 'antMatcher', 'mvcMatcher'):
            found = [p for a in args for p in self._paths(a, owner) or ()]
            if found and _text(call.child_by_field_name('object')).split('.')[0].strip() in ('http', 'httpSecurity', 'security'):
                chain['scope'] = found

    def _paths(self, arg, owner):
        """The paths of one argument of a matcher: a text, a constant, `new AntPathRequestMatcher("/x")`."""
        if arg.type == 'object_creation_expression' or arg.type == 'method_invocation' and re.search(
                r'(?:^|\.)(?:pattern|antMatcher|matcher|regexMatcher|pathPattern)$', _text(arg).split('(')[0]):
            if 'egex' in _text(arg).split('(')[0]:
                return None
            texts = [self.strings(a, owner) for a in _named(arg.child_by_field_name('arguments'))]
            known = [t for those in texts if those for t in those if t.startswith('/')]
            return known or None
        return self.strings(arg, owner)

    def _module(self, rel):
        """The folder of the nearest build file."""
        folders = {os.path.dirname(b) for b in self.builds}
        at = os.path.dirname(rel)
        while at and at not in folders:
            at = os.path.dirname(at)
        return at

    def _chains(self, rel):
        """The chains a controller is behind: those of its module, else those of the modules it uses."""
        module = self._module(rel)
        own = [c for c in self.chains if c['module'] == module]
        if own or not module:
            return own or ([] if len({c['module'] for c in self.chains}) > 1 else self.chains)
        return [c for c in self.chains if self._uses(module, c['module'])]

    def rule(self, rel, verb, path):
        """(the rule that answers for a path or None, the matchers before it that could not be read)."""
        unread = []
        for chain in self._chains(rel):
            if chain['scope'] and not any(takes(p, path) for p in chain['scope']):
                continue
            for r in chain['rules']:
                if r.get('unread'):         # under an `if`, or for paths not known: it may answer, or not
                    unread.append(r['said'])
                    continue
                if r['verb'] and r['verb'] != verb:
                    continue
                if r['paths'] is None or any(takes(p, path) for p in r['paths']):
                    return r, unread
            if not all(r.get('unread') for r in chain['rules']) or chain['scope']:
                return None, unread             # the first chain that takes a path is the only one that runs
        return None, unread


@functools.lru_cache(maxsize=4096)
def _ant(pattern):
    out = re.escape('/' + pattern.lstrip('/')).replace(r'/\*\*', '(?:/.*)?').replace(r'\*\*', '.*').replace(r'\*', '[^/]*').replace(r'\?', '[^/]')
    return re.compile(re.sub(r'\\\{[^/]*?\\\}', '[^/]+', out) + '/?$')


def takes(pattern, path):
    """Whether a pattern of Spring (`/api/**`, `/users/{id}`) takes the path of a route."""
    return bool(_ant(pattern).match(path))


def routes(root, files, text):
    """The routes of an application: `files`, its paths; `text(rel)`, what one holds."""
    java = {f: text(f) for f in files if f.endswith('.java')}
    app = Spring(java, {f: text(f) for f in files if os.path.basename(f) in BUILD})
    found = app.routes()
    sl.PROJECT.unreached = sorted(f for f, said in java.items() if re.search(r'\bRouterFunctions?\b.*\b(?:route|GET|POST)\(', said, re.S))
    return found
