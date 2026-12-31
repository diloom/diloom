"""Role and journey candidates of a Laravel code base (`diloom nodes`).

Deterministic: no model call. Four sources, read from the code:

  roles      enums whose name holds "Role" (cases and values), the profiles
             their `get<Profile>Roles()` methods group, and `role:` middlewares
  menus      PHP config arrays named menu*.php: one top-level key per profile,
             items keyed by route name (or with a 'route' key), children nested
  routes     routes/*.php through the adapter, resource routes expanded, the
             handler resolved to its controller or component file
  machines   Spatie model states: AllowTransition attributes or
             allowTransition() calls, the default state, and the methods
             that call transitionTo() towards each state

Each menu item, route and transition carries the requirements whose code
anchors it, through the `implements` edges of openspec/graph.json. The model
(or the coding assistant) then only writes the prose of the journeys and
picks requirement ids among those: `--collect` refuses any other id.
"""
import collections
import glob
import json
import os
import re

import spec_lib as sl

RESOURCE_ACTIONS = ['index', 'create', 'store', 'show', 'edit', 'update', 'destroy']
API_ACTIONS = ['index', 'store', 'show', 'update', 'destroy']

USE_RE = re.compile(r'^use\s+([\w\\]+?)(?:\s+as\s+(\w+))?\s*;', re.M)
NAMESPACE_RE = re.compile(r'^namespace\s+([\w\\]+)\s*;', re.M)
CLASS_RE = re.compile(r'^(?:(?:final|abstract|readonly)\s+)*(?:class|enum|trait|interface)\s+(\w+)', re.M)
HANDLER_RE = re.compile(r'([A-Z]\w*)::class\s*,\s*[\'"](\w+)[\'"]')
CLASS_ONLY_RE = re.compile(r'([A-Z]\w*)::class')
ENUM_RE = re.compile(r'^\s*enum\s+(\w*Role\w*)\b', re.M)
CASE_RE = re.compile(r'^\s*case\s+(\w+)\s*=\s*[\'"]([^\'"]+)[\'"]\s*;', re.M)
GROUP_FN_RE = re.compile(r'function\s+get(\w+?)Roles\s*\([^)]*\)[^{]*\{(.*?)\n\s*\}', re.S)
SELF_CASE_RE = re.compile(r'(?:self|static|\w+Enum)::(\w+)\b')
ALLOW_ATTR_RE = re.compile(
    r'AllowTransition\(\s*(\[[^\]]*\]|[\w\\]+::class)\s*,\s*([\w\\]+)::class'
    r'(?:\s*,\s*([\w\\]+)::class)?\s*\)')
ALLOW_CALL_RE = re.compile(
    r'allowTransition\(\s*(\[[^\]]*\]|[\w\\]+::class)\s*,\s*([\w\\]+)::class'
    r'(?:\s*,\s*([\w\\]+)::class)?\s*\)')
DEFAULT_RE = re.compile(r'(?:DefaultState\(|->default\()\s*([\w\\]+)::class')
TRANSITION_TO_RE = re.compile(r'transitionTo\(\s*([\w\\]+)::class')


def _short(name):
    return name.rsplit('\\', 1)[-1]


def _read(repo, rel):
    try:
        with open(os.path.join(repo, rel), encoding='utf-8', errors='replace') as fh:
            return fh.read()
    except OSError:
        return ''


def _php_files(repo, *roots):
    out = []
    for root in roots:
        for path in glob.glob(os.path.join(repo, root, '**', '*.php'), recursive=True):
            rel = os.path.relpath(path, repo)
            if '/vendor/' not in '/' + rel and '/node_modules/' not in '/' + rel:
                out.append(rel)
    return sorted(out)


class ClassIndex:
    """Short and fully qualified class names -> repo-relative file."""

    def __init__(self, repo):
        self.by_fqn, self.by_short = {}, collections.defaultdict(list)
        for rel in _php_files(repo, 'app'):
            text = _read(repo, rel)
            ns = NAMESPACE_RE.search(text)
            for m in CLASS_RE.finditer(text):
                fqn = '%s\\%s' % (ns.group(1), m.group(1)) if ns else m.group(1)
                self.by_fqn[fqn] = rel
                self.by_short[m.group(1)].append(rel)

    def resolve(self, name, uses=None):
        name = name.lstrip('\\')
        fqn = (uses or {}).get(name.split('\\')[0])
        if fqn and '\\' in name:
            fqn = fqn + '\\' + name.split('\\', 1)[1]
        for candidate in (fqn, name):
            if candidate and candidate in self.by_fqn:
                return self.by_fqn[candidate]
        files = self.by_short.get(_short(name), [])
        return files[0] if len(files) == 1 else None


def _uses(text):
    return {(m.group(2) or _short(m.group(1))): m.group(1) for m in USE_RE.finditer(text)}


def _fqn(name, text):
    """Fully qualified name of a class written `name` in a file: through its
    `use` lines, else in the file's own namespace."""
    if name.startswith('\\'):
        return name.lstrip('\\')
    head, _sep, rest = name.partition('\\')
    used = _uses(text).get(head)
    if used:
        return used + ('\\' + rest if rest else '')
    ns = NAMESPACE_RE.search(text)
    return '%s\\%s' % (ns.group(1), name) if ns else name


class Graph:
    """The parts of openspec/graph.json the candidates need."""

    def __init__(self, graph):
        self.req_of = collections.defaultdict(set)      # artifact key -> requirement ids
        self.cap_of = {}                                 # requirement -> capability
        self.nodes = {n['id']: n for n in graph.get('nodes', [])}
        for e in graph.get('edges', []):
            if e['type'] == 'implements' and e['from'].startswith('artifact:'):
                self.req_of[e['from'][len('artifact:'):]].add(e['to'])
            elif e['type'] == 'contains':
                self.cap_of[e['to']] = e['from']
        self.keys = sorted(self.req_of)

    def requirements(self, path, symbol=None):
        """Requirements anchored in a method (Class.method), a whole class
        (Class) or a whole file (None)."""
        if path is None:
            return []
        prefix = '%s::' % path
        out = set()
        for key in self.keys:
            if not key.startswith(prefix):
                continue
            name = key[len(prefix):]
            if symbol is None or name == symbol or name.startswith(symbol + '.'):
                out |= self.req_of[key]
        return sorted(out)

    def route_requirements(self, route_key):
        return sorted(self.req_of.get(route_key, ()))


# ---------------------------------------------------------------------------
# roles
# ---------------------------------------------------------------------------

def find_roles(repo):
    roles, groups = [], {}
    for rel in _php_files(repo, 'app'):
        text = _read(repo, rel)
        enum = ENUM_RE.search(text)
        if not enum:
            continue
        cases = {m.group(1): m.group(2) for m in CASE_RE.finditer(text)}
        for case, value in cases.items():
            roles.append({'value': value, 'case': case, 'enum': enum.group(1), 'path': rel})
        for m in GROUP_FN_RE.finditer(text):
            members = [cases[c] for c in SELF_CASE_RE.findall(m.group(2)) if c in cases]
            if members:
                groups[m.group(1).lower()] = sorted(set(members), key=members.index)
    return roles, groups


# ---------------------------------------------------------------------------
# routes
# ---------------------------------------------------------------------------

def _options(action, word):
    m = re.search(r'->%s\(\s*(\[[^\]]*\]|[^)]*)\)' % word, action)
    return re.findall(r'[\'"](\w+)[\'"]', m.group(1)) if m else None


def find_routes(repo, classes, graph):
    """Route name -> {verb, uri, handler, path, symbol, middleware, requirements}."""
    routes = {}
    for rel in sorted(glob.glob(os.path.join(repo, 'routes', '*.php'))):
        rel = os.path.relpath(rel, repo)
        text = _read(repo, rel)
        uses = _uses(text)
        lines = text.splitlines()
        for sym in sl.parse_source(rel, text):
            if sym.kind != 'route':
                continue
            info = sym.info
            full = '\n'.join(lines[sym.start - 1:sym.end])
            mw = [m.strip(" '\"[]") for m in ','.join(info.get('middleware', [])).split(',') if m.strip(" '\"[]")]
            if info['verb'] in ('resource', 'apiResource', 'resources'):
                pairs = re.findall(r'[\'"]([\w.-]+)[\'"]\s*(?:,|=>)\s*([A-Z][\w\\]*)::class', full)
                for res, ctrl in pairs:
                    actions = RESOURCE_ACTIONS if info['verb'] != 'apiResource' else API_ACTIONS
                    only, except_ = _options(full, 'only'), _options(full, 'except')
                    if only:
                        actions = [a for a in actions if a in only]
                    if except_:
                        actions = [a for a in actions if a not in except_]
                    path = classes.resolve(ctrl, uses)
                    for act in actions:
                        cls = _short(ctrl)
                        routes['%s.%s' % (res, act)] = {
                            'verb': 'resource', 'uri': res, 'handler': '%s.%s' % (cls, act),
                            'path': path, 'middleware': mw,
                            'requirements': graph.requirements(path, '%s.%s' % (cls, act))}
                continue
            name = info.get('name') or sym.name
            handler = HANDLER_RE.search(info['action'])
            if handler:
                cls, method = _short(handler.group(1)), handler.group(2)
                path, symbol = classes.resolve(handler.group(1), uses), '%s.%s' % (cls, handler.group(2))
            else:
                only_cls = CLASS_ONLY_RE.search(info['action'])
                if only_cls:
                    cls = _short(only_cls.group(1))
                    path, symbol = classes.resolve(only_cls.group(1), uses), cls
                else:
                    path, symbol, cls = None, None, None
            reqs = set(graph.route_requirements(sym.key))
            reqs |= set(graph.requirements(path, symbol)) if path else set()
            routes[name] = {'verb': info['verb'], 'uri': info['uri'],
                            'handler': symbol, 'path': path, 'middleware': mw,
                            'requirements': sorted(reqs)}
    return routes


def lookup_route(routes, name):
    """Exact name, else the longest known suffix: a group `->name('admin.')`
    prefix is not seen by the route parser."""
    if name in routes:
        return name
    parts = name.split('.')
    for i in range(1, len(parts)):
        tail = '.'.join(parts[i:])
        if tail in routes:
            return tail
    return None


# ---------------------------------------------------------------------------
# menus
# ---------------------------------------------------------------------------

def _string(node, src):
    if node.type in ('string', 'encapsed_string'):
        return sl_text(node, src).strip('\'"')
    return None


def sl_text(node, src):
    import php_laravel
    return php_laravel._text(node, src)


def _array(node, src):
    """PHP array literal -> list of (key or None, value node)."""
    out = []
    for el in node.named_children:
        if el.type != 'array_element_initializer':
            continue
        kids = el.named_children
        if len(kids) == 2:
            out.append((_string(kids[0], src), kids[1]))
        elif kids:
            out.append((None, kids[0]))
    return out


def _menu_items(node, src, prefix):
    items = []
    for key, value in _array(node, src):
        if key is None or value.type != 'array_creation_expression':
            continue
        fields = dict(_array(value, src))
        scalar = {k: _string(v, src) for k, v in fields.items() if k and _string(v, src) is not None}
        route = scalar.get('route') or ('%s.%s' % (prefix, key) if prefix else key)
        item = {'key': key, 'route': route, 'label': scalar.get('label', key),
                'ability': scalar.get('ability') or (sl_text(fields['ability'], src)
                                                     if 'ability' in fields else None)}
        if 'children' in fields and fields['children'].type == 'array_creation_expression':
            item['children'] = _menu_items(fields['children'], src, scalar.get('prefix') or route)
        items.append(item)
    return items


def find_menus(repo):
    """{profile: [item]} from config arrays named menu*.php."""
    import php_laravel
    menus = {}
    paths = set(glob.glob(os.path.join(repo, 'config', 'menu*.php')))
    paths |= set(glob.glob(os.path.join(repo, 'app', '**', 'menu*.php'), recursive=True))
    for path in sorted(paths):
        with open(path, 'rb') as fh:
            src = fh.read()
        root = php_laravel.parser().parse(src).root_node
        ret = next((n for n in root.named_children if n.type == 'return_statement'), None)
        arr = ret.named_children[0] if ret is not None and ret.named_children else None
        if arr is None or arr.type != 'array_creation_expression':
            continue
        for profile, value in _array(arr, src):
            if profile and value.type == 'array_creation_expression':
                items = _menu_items(value, src, None)
                if items:
                    menus.setdefault(profile, []).extend(items)
    return menus


# ---------------------------------------------------------------------------
# state machines
# ---------------------------------------------------------------------------

def _class_list(text):
    return [_short(c) for c in re.findall(r'([\w\\]+)::class', text)]


def find_machines(repo, classes, graph):
    machines = []
    callers = collections.defaultdict(list)     # target state FQN -> [(path, symbol)]
    for rel in _php_files(repo, 'app'):
        text = _read(repo, rel)
        if 'transitionTo(' not in text:
            continue
        lines = text.splitlines()
        symbols = [s for s in sl.parse_source(rel, text) if '.' in s.name]
        for n, line in enumerate(lines, start=1):
            for m in TRANSITION_TO_RE.finditer(line):
                owner = next((s for s in symbols if s.start <= n <= s.end), None)
                callers[_fqn(m.group(1), text)].append((rel, owner.name if owner else None))
    for rel in _php_files(repo, 'app'):
        text = _read(repo, rel)
        found = list(ALLOW_ATTR_RE.finditer(text)) + list(ALLOW_CALL_RE.finditer(text))
        if not found:
            continue
        cls = CLASS_RE.search(text)
        uses = _uses(text)
        default = DEFAULT_RE.search(text)
        transitions = []
        for m in found:
            to = _short(m.group(2))
            via = _short(m.group(3)) if m.group(3) else None
            via_path = classes.resolve(m.group(3), uses) if m.group(3) else None
            reqs = set(graph.requirements(via_path, via)) if via_path else set()
            triggers = []
            targets = callers.get(_fqn(m.group(2), text), [])
            if m.group(3):
                targets = targets + callers.get(_fqn(m.group(3), text), [])
            for path, symbol in targets:
                triggers.append('%s::%s' % (path, symbol))
                reqs |= set(graph.requirements(path, symbol))
            transitions.append({'from': _class_list(m.group(1)), 'to': to, 'via': via,
                                'triggers': sorted(set(triggers)), 'requirements': sorted(reqs)})
        machines.append({'state': cls.group(1) if cls else rel, 'path': rel,
                         'default': _short(default.group(1)) if default else None,
                         'transitions': transitions})
    return machines


# ---------------------------------------------------------------------------
# candidates
# ---------------------------------------------------------------------------

def _menu_with_routes(items, routes):
    out = []
    for item in items:
        name = lookup_route(routes, item['route'])
        route = routes.get(name) if name else None
        res = item['route'].rsplit('.', 1)[0]
        siblings = sorted(n for n in routes if name and n.rsplit('.', 1)[0] == name.rsplit('.', 1)[0])
        entry = {'label': item['label'], 'route': item['route'], 'ability': item['ability'],
                 'handler': route['handler'] if route else None,
                 'requirements': route['requirements'] if route else [],
                 # what the screen leads to: the other actions of the same resource
                 'related_routes': {n: routes[n]['requirements'] for n in siblings
                                    if n != name and routes[n]['requirements']}}
        if not route:
            entry['note'] = 'route %s not found in routes/*.php' % res
        if item.get('children'):
            entry['children'] = _menu_with_routes(item['children'], routes)
        out.append(entry)
    return out


def existing(graph_json):
    """Roles and journeys already in the graph: the request keeps them."""
    nodes = graph_json.get('nodes', [])
    by_role = {e['from']: e['to'] for e in graph_json.get('edges', [])
               if e['type'] == 'performed_by'}
    roles = [{'id': n['id'], 'title': n.get('title'), 'description': n.get('description'),
              'access': n.get('access')} for n in nodes if n['type'] == 'role']
    journeys = [{'id': n['id'], 'title': n.get('title'), 'role': by_role.get(n['id']),
                 'goal': n.get('goal'),
                 'steps': [{'text': st.get('text'), 'requirements': st.get('requirements', [])}
                           for st in n.get('steps') or []]}
                for n in nodes if n['type'] == 'journey']
    return {'roles': roles, 'journeys': journeys}


def collect(repo, graph_json):
    graph = Graph(graph_json)
    classes = ClassIndex(repo)
    roles, groups = find_roles(repo)
    routes = find_routes(repo, classes, graph)
    menus = find_menus(repo)
    machines = find_machines(repo, classes, graph)
    used = set()
    for m in machines:
        for t in m['transitions']:
            used |= set(t['requirements'])
    menu_out = {p: _menu_with_routes(items, routes) for p, items in menus.items()}

    def walk(items):
        for it in items:
            used.update(it['requirements'])
            for reqs in it['related_routes'].values():
                used.update(reqs)
            walk(it.get('children', []))
    for items in menu_out.values():
        walk(items)
    return {
        'roles': roles,
        'profiles': {p: groups.get(p, []) for p in menus} if menus else groups,
        'role_middleware': sorted({m.split(':', 1)[1] for r in routes.values()
                                   for m in r['middleware'] if m.startswith('role:')}),
        'menus': menu_out,
        'machines': machines,
        'other_routes': {n: r['requirements'] for n, r in sorted(routes.items())
                         if r['requirements'] and not set(r['requirements']) <= used},
        'roles_in_graph': sorted(n for n, x in graph.nodes.items() if x['type'] == 'role'),
        'products': sorted(n for n, x in graph.nodes.items() if x['type'] == 'product'),
        'existing': existing(graph_json),
    }


def markdown(c):
    out = ['# Node candidates (Laravel)', '',
           'Read from the code by `diloom nodes`; nothing is applied. Copy into '
           '`openspec/roles.yml` and `openspec/journeys/`, or run `diloom nodes --delegate`.', '',
           '## Roles', '']
    for p, members in c['profiles'].items():
        out.append('- profile **%s**: %s' % (p, ', '.join(members) or '(no role group found)'))
    out += ['', '```yaml']
    for r in c['roles']:
        out += ['- id: role.%s' % r['value'].replace('_', '-'), '  title: %s' % r['case'],
                '  description: ', '  access: "%s::%s"' % (r['enum'], r['case'])]
    out += ['```', '', '## Menus (one journey start per item)', '']

    def items(lst, depth):
        for it in lst:
            out.append('%s- **%s** `%s` → %s%s — %d requirement(s)%s' % (
                '  ' * depth, it['label'], it['route'], it['handler'] or '?',
                ' (ability %s)' % it['ability'] if it['ability'] else '',
                len(it['requirements']),
                ', then: ' + ', '.join(it['related_routes']) if it['related_routes'] else ''))
            items(it.get('children', []), depth + 1)
    for profile, lst in c['menus'].items():
        out += ['### %s' % profile, '']
        items(lst, 0)
        out.append('')
    out += ['## State machines (the order of the steps)', '']
    for m in c['machines']:
        out.append('### %s (default %s)' % (m['state'], m['default'] or '?'))
        for t in m['transitions']:
            out.append('- %s → **%s**%s — %d requirement(s); called from %s' % (
                ', '.join(t['from']), t['to'], ' via %s' % t['via'] if t['via'] else '',
                len(t['requirements']), ', '.join(t['triggers']) or '—'))
        out.append('')
    return '\n'.join(out) + '\n'


KEEP = '''
Existing roles and journeys (`existing`): this is an update. Keep every
existing role with its id, and every existing journey with its id (you may
improve its steps and cite new candidate requirements); return them all in
your answer with the new ones: what you leave out is lost. `role_map` is
then only needed for ids of `roles_in_graph` you replace.
'''


def request_text(c):
    """Self-contained request: write the journeys from the candidates."""
    keep = KEEP if (c.get('existing') or {}).get('journeys') else ''
    return '''You write the user journeys of a software product from candidates read
in its code. A journey is one real task of one role, from a menu entry to its
outcome, in 3 to 8 steps. Use ONLY the facts given; when in doubt, leave it out.

Roles: propose the roles of the product (a few profiles is better than every
technical role; give each the technical roles it covers in `access`). Map the
current placeholder roles of the graph (`roles_in_graph`) to your new ids in
`role_map` (one old id -> list of new ids), so the requirements keep a role.

Journeys: one per real task. Cover every menu entry and every state machine
whose candidates carry requirements; group the entries that make one task;
leave out entries with nothing to cite and no clear task. A step
is a short sentence for a user (no class, route or field names). Each step
cites requirement ids taken ONLY from the candidates (menu `requirements`,
`related_routes`, machine `transitions`, `other_routes`); a step may cite none. Follow the
state machines for the order of the steps.
''' + keep + '''
Answer in YAML:

roles:
  - id: role.<slug>
    title: <Title>
    description: <who, what for>
    access: <technical roles or permission>
role_map:
  role.<old>: [role.<new>, ...]
journeys:
  - id: journey.<slug>
    title: <Title>
    role: role.<slug>
    goal: <one sentence>
    steps:
      - text: <sentence>
        requirements: [<id>, ...]

Candidates (JSON):

''' + json.dumps({k: c.get(k) for k in ('profiles', 'roles', 'role_middleware', 'menus',
                                          'machines', 'other_routes', 'roles_in_graph',
                                          'existing')},
                 indent=1, ensure_ascii=False)


# ---------------------------------------------------------------------------
# collect: write roles.yml, journeys/*.md, remap Roles lines
# ---------------------------------------------------------------------------

def _yaml_str(s):
    return json.dumps(str(s), ensure_ascii=False)


def apply(answer, candidates, graph_json, openspec, specs):
    """Write the answer. Returns (written paths, errors). Requirement ids
    outside the candidates are errors; nothing is written when there is one."""
    graph = Graph(graph_json)
    allowed = set()

    def walk(items):
        for it in items:
            allowed.update(it['requirements'])
            for reqs in it['related_routes'].values():
                allowed.update(reqs)
            walk(it.get('children', []))
    for items in candidates['menus'].values():
        walk(items)
    for m in candidates['machines']:
        for t in m['transitions']:
            allowed.update(t['requirements'])
    for reqs in candidates.get('other_routes', {}).values():
        allowed.update(reqs)
    for j in (candidates.get('existing') or {}).get('journeys', []):
        for step in j.get('steps') or []:
            allowed.update(step.get('requirements') or [])
    roles = answer.get('roles') or []
    role_ids = {r['id'] for r in roles}
    errors = []
    for j in answer.get('journeys') or []:
        if j.get('role') not in role_ids:
            errors.append('%s: role %s is not among the roles' % (j.get('id'), j.get('role')))
        for step in j.get('steps') or []:
            for rid in step.get('requirements') or []:
                if rid not in allowed:
                    errors.append('%s: %s is not a candidate requirement' % (j.get('id'), rid))
    role_map = answer.get('role_map') or {}
    for old, new in role_map.items():
        for rid in new:
            if rid not in role_ids:
                errors.append('role_map %s: %s is not among the roles' % (old, rid))
    if errors:
        return [], errors
    written = []
    product = (candidates.get('products') or ['product.main'])[0]
    lines = ['# Roles: user profiles, read from the code by `diloom nodes` and reviewed.']
    for r in roles:
        lines += ['- id: %s' % r['id'], '  title: %s' % _yaml_str(r.get('title', '')),
                  '  description: %s' % _yaml_str(r.get('description', '')),
                  '  access: %s' % _yaml_str(r.get('access', '')), '  odoo_groups: []']
    path = os.path.join(openspec, 'roles.yml')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')
    written.append(path)
    os.makedirs(os.path.join(openspec, 'journeys'), exist_ok=True)
    for j in answer.get('journeys') or []:
        reqs = [r for s in j.get('steps') or [] for r in s.get('requirements') or []]
        caps = sorted({graph.cap_of[r] for r in reqs if r in graph.cap_of})
        out = ['---', 'id: %s' % j['id'], 'type: journey', 'title: %s' % _yaml_str(j['title']),
               'role: %s' % j['role'], 'product: %s' % product, 'status: draft',
               'goal: %s' % _yaml_str(j.get('goal', '')), 'capabilities:']
        out += ['- %s' % c for c in caps] or []
        if not caps:
            out[-1] = 'capabilities: []'
        out.append('steps:')
        for s in j.get('steps') or []:
            out.append('- text: %s' % _yaml_str(s['text']))
            out.append('  requirements: [%s]' % ', '.join(s.get('requirements') or []))
        out += ['---', '# %s' % j['title'], '', j.get('goal', ''), '']
        path = os.path.join(openspec, 'journeys', j['id'].split('.', 1)[-1] + '.md')
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write('\n'.join(out))
        written.append(path)
    if role_map:
        line_re = re.compile(r'^(- Roles\s*:\s*)(.*)$', re.M)

        def remap(m):
            new = []
            for old in sl.ROLE_ID_RE.findall(m.group(2)):
                for rid in role_map.get(old, [old] if old in role_ids else []):
                    if rid not in new:
                        new.append(rid)
            return m.group(1) + ', '.join('`%s`' % r for r in new) if new else ''
        for spec in specs:
            with open(spec, encoding='utf-8') as fh:
                text = fh.read()
            new = line_re.sub(remap, text)
            new = re.sub(r'\n\n\n+', '\n\n', new) if new != text else new
            if new != text:
                with open(spec, 'w', encoding='utf-8') as fh:
                    fh.write(new)
                written.append(spec)
    return written, []
