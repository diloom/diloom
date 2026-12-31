#!/usr/bin/env python3
"""diloom entries: deterministic sheet of every entry point of a unit.

    diloom entries <unit> [--repo CODE] [--spec-root SPECS] [--no-semgrep]
    diloom skeleton <unit> ...

An entry point is what a user or a system can trigger: a route, a controller
action, a UI component action, a command, a job, an RPC-callable model method.
For each one the sheet states, with no model call:

- reach: the route and its middleware or auth level, when known;
- guard: `route` (permission middleware), `server` (a check in the code it runs),
  `template-only` (the permission only hides the button), `none`;
- inputs: parameters, client-writable properties, request reads; identifiers
  (ids, paths, statuses) are told apart from form fields;
- effects: writes, mails, files, external calls, jobs, over the methods it calls;
- signals: Semgrep findings (raw SQL, file paths from the request, shell, weak
  random...) inside the code it runs, plus privilege escalation (Odoo sudo).

What a framework looks like is data: a pack in `packs/<profile>.yml` (regexes)
and `packs/<profile>.semgrep.yml` (Semgrep rules). The engine is generic.

Outputs, next to the unit's specs: `_entries.json` (full) and `_entries.md`
(about one line per entry point, for an extraction agent's context).
`skeleton` adds `_skeleton.md`: one draft requirement per file with its anchors,
test candidates and suspect candidates, for the model to name and state.
"""
import argparse
import collections
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

PACKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'packs')
DEPTH = 3


def load_pack(profile):
    path = os.path.join(PACKS, '%s.yml' % profile)
    with open(path, encoding='utf-8') as fh:
        pack = sl.load_yaml(fh.read()) or {}
    if pack.get('semgrep'):
        pack['semgrep_path'] = os.path.join(PACKS, pack['semgrep'])
    return pack


def _rx(patterns):
    patterns = [p for p in (patterns or []) if p]
    return re.compile('|'.join('(?:%s)' % p for p in patterns)) if patterns else None


def all_units(project):
    return project.all_units()


class Analyzer:
    """Call index over the whole code base, entry sheets for one unit."""

    def __init__(self, project, pack, symbols, sources=None):
        self.project, self.pack, self.symbols = project, pack, symbols
        # path -> text overriding the working tree (another revision of some files)
        self.lines = {p: (t or '').split('\n') for p, t in (sources or {}).items()}
        self.by_key = {s.key: s for s in symbols}
        self.by_path = collections.defaultdict(list)
        self.index = {}
        self.candidates = collections.defaultdict(list)   # (class, method) -> symbols
        self.by_method = collections.defaultdict(list)
        for s in symbols:
            self.by_path[s.path].append(s)
            if s.kind in ('class', 'field', 'constant', 'test', 'template', 'livewire_prop',
                          'model_attr', 'route', 'route_group', 'view', 'acl', 'rule', 'data'):
                continue
            if '.' in s.name:
                cls, meth = s.name.split('.', 1)
            elif self.project.profile not in ('odoo', 'laravel'):
                cls, meth = '', s.name      # module-level function (JS/TS)
            else:
                continue
            self.index.setdefault((cls, meth), s)
            self.candidates[(cls, meth)].append(s)
            self.by_method[meth].append(s)
            if meth == 'default':   # `export default X`: resolve calls of X too
                for alias in s.info.get('calls', [])[:1]:
                    self.by_method.setdefault(alias, [])
        calls = pack.get('calls', {})
        self.rx_self = re.compile(calls['self']) if calls.get('self') else None
        self.rx_static = re.compile(calls['static']) if calls.get('static') else None
        self.rx_new = re.compile(calls['new']) if calls.get('new') else None
        self.rx_invoke = re.compile(calls['invoke']) if calls.get('invoke') else None
        self.rx_instance = re.compile(calls['instance']) if calls.get('instance') else None
        self.generic = set(calls.get('generic', []))
        guards = pack.get('guards', {})
        self.rx_guard = _rx(guards.get('server'))
        self.rx_escalation = _rx(guards.get('escalation'))
        inputs = pack.get('inputs', {})
        self.rx_request = _rx(inputs.get('request'))
        self.rx_identifier = re.compile(inputs['identifier'], re.I) if inputs.get('identifier') else None
        self.effects = {k: _rx(v) for k, v in (pack.get('effects') or {}).items()}
        self.bases = self._bases()
        self.closures = {}
        self.http = self._http_routes(pack.get('http_links'))

    # -- source -------------------------------------------------------------
    def body(self, sym):
        if sym.path not in self.lines:
            try:
                with open(os.path.join(self.project.code_root, sym.path), encoding='utf-8',
                          errors='replace') as fh:
                    self.lines[sym.path] = fh.read().split('\n')
            except OSError:
                self.lines[sym.path] = []
        return '\n'.join(self.lines[sym.path][sym.start - 1:sym.end])

    def _bases(self):
        if self.project.profile == 'laravel':
            import php_laravel
            php_laravel.load_hierarchy(self.project.code_root)
            return {cls: [cls] + php_laravel._base_chain(php_laravel.HIERARCHY.get(cls, ''))
                    for cls in {k[0] for k in self.index}}
        return {}

    def _http_routes(self, spec):
        """[(verb, uri regex, route symbol)] when the pack links front calls to routes."""
        if not spec:
            return []
        out = []
        for s in self.symbols:
            uri = s.info.get('uri') if s.kind == 'route' and isinstance(s.info, dict) else None
            if uri:
                if spec.get('strip'):                    # /api/v1.0/documents/ -> /documents/ (Django)
                    import django_profile
                    uri = django_profile.route_path(uri, spec)
                parts = re.split(r'\{[^}]*\}|<[^>]*>', uri.rstrip('/') or '/')   # {id} (FastAPI), <id> (Flask)
                rx = '[^/]+'.join(re.escape(p) for p in parts)
                for verb in s.info.get('verbs') or [s.info.get('verb') or '']:     # an action of several verbs
                    out.append((verb.upper(), re.compile('^%s/?$' % rx), s))
        return out

    def http_targets(self, sym):
        """Routes a front-end function calls: its URL strings (template parts as
        wildcards, the pack's prefixes added) matched against route URIs, narrowed
        by the HTTP verb its helper calls name (`get('/x')`, `del(...)`)."""
        if not self.http or not isinstance(sym.info, dict):
            return []
        spec = self.pack['http_links']
        if spec.get('relative'):          # Django: `documents/${id}/` under the client's API prefix
            import django_profile
            urls = django_profile.request_paths(sym.info.get('strings', []), spec)
        else:
            urls = [re.sub(r'\$\{[^}]*\}', 'X', u).split('?')[0] for u in sym.info.get('strings', [])
                    if u.startswith('/')]
        if not urls:
            return []
        verbs = {spec.get('verb_helpers', {}).get(c) for c in sym.info.get('calls', [])} - {None}
        verbs |= {v for v in ('GET', 'POST', 'PUT', 'PATCH', 'DELETE') if v in sym.info.get('strings', [])}
        out = []
        for url in urls:
            for prefix in spec.get('prefixes', ['']):
                hits = [r for v, rx, r in self.http if rx.match(prefix + url)
                        and (not verbs or v in verbs or v == 'ANY')]
                if hits:
                    for r in hits:
                        if r not in out:
                            out.append(r)
                    break
        return out

    # -- calls --------------------------------------------------------------
    def lookup(self, cls, meth, near):
        """Symbol of `cls.meth`, preferring the file of `near` when the short
        class name is not unique (same name in two namespaces)."""
        found = self.candidates.get((cls, meth)) or []
        if len(found) > 1:
            same = [s for s in found if s.path == near.path]
            if same:
                return same[0]
            folder = os.path.dirname(near.path)
            close = [s for s in found if os.path.dirname(s.path) == folder]
            if len(close) == 1:
                return close[0]
        if not found and cls and self.project.profile not in ('odoo', 'laravel'):
            # `module.function(`: the function of that module (file stem), else the only one
            cands = self.by_method.get(meth) or []
            stem = [s for s in cands if os.path.splitext(os.path.basename(s.path))[0] == cls]
            found = stem or (cands if len(cands) == 1 else [])
        return found[0] if found else None

    def callees(self, sym):
        if isinstance(sym.info, dict) and sym.info.get('factory'):
            return []       # an application factory: what it calls is its routes' business
        text = self.body(sym)
        cls = sym.name.split('.', 1)[0]
        chain = self.bases.get(cls, [cls])
        found = set()
        if self.rx_self:
            for groups in self.rx_self.findall(text):
                meth = next((g for g in (groups if isinstance(groups, tuple) else (groups,)) if g), '')
                for owner in chain:
                    if (owner, meth) in self.index:
                        found.add((owner, meth))
                        break
        if self.rx_static:
            for c, m in self.rx_static.findall(text):
                found.add((c, m))
        if self.rx_new:
            for groups in self.rx_new.findall(text):
                *classes, meth = groups
                found.add((next((c for c in classes if c), ''), meth))
        if self.rx_invoke:
            for groups in self.rx_invoke.findall(text):
                c = next((g for g in groups if g), '')
                found.update({(c, '__invoke'), (c, 'handle')})
        indirect = (self.pack.get('calls') or {}).get('indirect')
        if indirect and '.' in sym.name and re.search(indirect['trigger'], text):
            owner = self.lookup('', sym.name.split('.', 1)[0], sym)
            if owner is not None:
                for groups in re.findall(indirect['owner_pattern'], self.body(owner)):
                    name = next((g for g in (groups if isinstance(groups, tuple) else (groups,)) if g), '')
                    if len(self.by_method.get(name, [])) == 1:
                        found.add(('', name))
        if self.pack.get('language') == 'ts':
            for comp in re.findall(r'<([A-Z]\w*)[\s/>]', text) + list(sym.info.get('calls', [])):
                if len(self.by_method.get(comp, [])) == 1:
                    found.add(tuple(self.by_method[comp][0].name.split('.', 1))
                              if '.' in self.by_method[comp][0].name else ('', comp))
        if self.rx_instance:
            for meth in self.rx_instance.findall(text):
                meth = meth if isinstance(meth, str) else next(g for g in meth if g)
                cands = self.by_method.get(meth, [])
                if meth not in self.generic and len(cands) > 1 and self.http:
                    cands = [c for c in cands if c.path == sym.path]     # local function of a component
                if meth not in self.generic and len(cands) == 1:
                    target = cands[0].name
                    found.add(tuple(target.split('.', 1)) if '.' in target else ('', target))
        out = []
        for cls, meth in sorted(found):     # a set: sorted, or requests differ between runs
            target = self.lookup(cls, meth, sym)
            if target is not None and target is not sym:
                out.append(target)
        out += [r for r in self.http_targets(sym) if r not in out and r is not sym]
        return out

    def closure(self, sym):
        if sym.key not in self.closures:
            seen, frontier = {sym.key: sym}, [sym]
            for _ in range(DEPTH):
                nxt = []
                for s in frontier:
                    for c in self.callees(s):
                        if c.key not in seen:
                            seen[c.key] = c
                            nxt.append(c)
                frontier = nxt
            self.closures[sym.key] = list(seen.values())
        return self.closures[sym.key]

    # -- entry points -------------------------------------------------------
    def entries(self, unit_symbols):
        spec = self.pack.get('entries', {})
        kinds = set(spec.get('kinds', []))
        component_paths = {s.path for s in unit_symbols if s.kind in spec.get('component_kinds', [])}
        lifecycle = set(spec.get('lifecycle_methods', []))
        named = re.compile(spec['named_methods']) if spec.get('named_methods') else None
        out = []
        for s in unit_symbols:
            if self.project.is_test(s.path):
                continue
            short = s.name.split('.')[-1]
            if s.kind in kinds:
                out.append(s)
            elif s.kind == 'method' and s.path in component_paths and short in lifecycle:
                out.append(s)
            elif (spec.get('public_model_methods') and s.kind == 'method'
                  and s.info.get('model') and not short.startswith('_')):
                out.append(s)
            elif named and s.kind in ('method', 'function') and named.match(short):
                out.append(s)
        return out

    def route_links(self):
        """handler key -> route symbol (Laravel `[X::class, 'm']`)."""
        rx = re.compile(self.pack.get('routes', {}).get('handler') or r'(?!)')
        links = {}
        for s in self.symbols:
            if s.kind != 'route':
                continue
            m = rx.search(str(s.info.get('action', '')))
            if m and tuple(m.groups()[:2]) in self.index:
                links[self.index[tuple(m.groups()[:2])].key] = s
        return links

    def route_guard(self, route):
        rules = self.pack.get('routes', {})
        text = json.dumps(route.info, ensure_ascii=False)
        public = bool(rules.get('public_if') and re.search(rules['public_if'], text)) or bool(
            rules.get('public_unless') and not re.search(rules['public_unless'], text))
        guarded = bool(rules.get('guarded_if') and re.search(rules['guarded_if'], text))
        return public, guarded

    def template_permissions(self, sym):
        """Permissions shown around this action in the component's own view."""
        tpl = self.pack.get('guards', {}).get('template')
        if not tpl:
            return []
        cls = sym.name.split('.', 1)[0]
        meth = sym.name.split('.')[-1]
        if tpl.get('per_action'):           # the template is in the component's own file
            rx = re.compile(tpl['permission']) if tpl.get('permission') else None
            perms = []
            for t in self.by_path.get(sym.path, []):
                if t.kind == tpl['kind']:
                    perms += [c for c in (t.info.get(tpl['per_action']) or {}).get(meth, [])
                              if rx is None or rx.search(c)]
            return sorted(set(perms))
        render = self.lookup(cls, 'render', sym)
        views = re.findall(r"view\(\s*['\"]([\w.\-/:]+)['\"]", self.body(render)) if render else []
        paths = {'resources/views/%s.blade.php' % v.replace('.', '/') for v in views}
        perms = []
        for path in paths:
            for t in self.by_path.get(path, []):
                if t.kind != tpl['kind']:
                    continue
                actions = ' '.join(t.info.get(tpl['actions'], []) or [])
                if re.search(r'\b%s\b' % re.escape(meth), actions):
                    perms += t.info.get(tpl['permissions'], []) or []
        return sorted(set(perms))

    def class_guard(self, sym):
        cls = sym.name.split('.', 1)[0]
        for hook in self.pack.get('guards', {}).get('class_hooks', []):
            for owner in self.bases.get(cls, [cls]):
                h = self.lookup(owner, hook, sym)
                if h and self.rx_guard and self.rx_guard.search(self.body(h)):
                    return '%s.%s' % (owner, hook)
        return ''

    def parameters(self, sym):
        # The symbol may start on a decorator or an attribute: find the signature.
        text = self.body(sym)
        m = re.search(r'(?:\bdef|\bfunction)\s*\w*\s*\((.*?)\)\s*(?:->[^:{]*)?[:{]', text, re.S)
        if not m and self.pack.get('language') == 'ts':   # const f = async (a, b) => ...
            m = re.search(r'\((.*?)\)\s*(?::[^=>{]+)?=>', text, re.S)
        if not m:
            return []
        if self.pack.get('language') == 'ts':
            inner = re.sub(r':\s*[^,{}]+', '', m.group(1))       # drop type annotations
            return [n for n in re.findall(r'\b([A-Za-z_]\w*)\b', inner)
                    if n not in ('async', 'await', 'string', 'number', 'any')]
        chunks = [c.strip() for c in m.group(1).split(',') if c.strip()]
        if self.pack.get('language') == 'php':
            # A framework-injected request object is not a client value by itself.
            return [re.search(r'\$(\w+)', c).group(1) for c in chunks
                    if re.search(r'\$(\w+)', c) and not re.match(r'(?:\\?\w+\\)*Request\b', c)]
        names = [c.split(':')[0].split('=')[0].strip(' *') for c in chunks]
        return [n for n in names if n and n not in ('self', 'cls')]

    def client_properties(self, sym, text):
        inputs = self.pack.get('inputs', {})
        kind = inputs.get('property_kind')
        if not kind:
            return []
        safe = inputs.get('safe_property_attributes', [])
        out = []
        for p in self.by_path.get(sym.path, []):
            if p.kind != kind:
                continue
            attrs = ' '.join(p.info.get('attributes', []) or [])
            if any(a in attrs for a in safe):
                continue
            name = p.name.split('.$')[-1].split('.')[-1].lstrip('$')
            if re.search(r'\$this->%s\b' % re.escape(name), text):
                out.append(name)
        return sorted(set(out))

    def sheet(self, sym, route=None, signals=None):
        members = self.closure(sym)
        text = '\n'.join(self.body(m) for m in members)
        evidence = self.rx_guard.search(text) if self.rx_guard else None
        hook = self.class_guard(sym)
        perms = self.template_permissions(sym) if sym.kind != 'route' else []
        public = guarded = False
        if route is not None:
            public, guarded = self.route_guard(route)
        elif sym.kind == 'route':
            public, guarded = self.route_guard(sym)
            if guarded and not hook and isinstance(sym.info, dict) and sym.info.get('guards'):
                hook = ', '.join(sym.info['guards'])     # what the routes table says guards it
        # a front-end action is as guarded as the routes it calls: the server decides
        # routes the action calls itself or through its client function (api.save -> PUT /x);
        # not those reached further down (a session refresh after saving says nothing of the save)
        called = []
        if self.http and sym.kind != 'route':
            for c in [sym] + self.callees(sym):
                called += [r for r in ([c] if c.kind == 'route' else self.http_targets(c)) if r not in called]
        if called and route is None and sym.kind != 'route':
            states = [self.route_guard(m) for m in called]
            if all(g or (not p and self.rx_guard and self.rx_guard.search(self.body(m)))
                   for (p, g), m in zip(states, called)):
                guarded = True
                evidence = None
                hook = 'route ' + ', '.join('%s %s' % (m.info.get('verb', '').upper(), m.info.get('uri'))
                                            for m in called[:3])
            elif any(p for p, _g in states):
                public = True       # it reaches a route open to anyone
        if guarded:
            guard = 'route'
        elif evidence or hook:
            guard = 'server'
        elif perms:
            guard = 'template-only'
        else:
            guard = 'none'
        params = self.parameters(sym)
        props = self.client_properties(sym, text)
        idrx = self.rx_identifier
        identifiers = [n for n in params + props if idrx and idrx.search(n)]
        effects = sorted(k for k, rx in self.effects.items() if rx and rx.search(text))
        sig = sorted({s for m in members for s in (signals or {}).get(m.key, [])})
        if self.rx_escalation and self.rx_escalation.search(text):
            sig.append('privilege-escalation')
        return {
            'key': sym.key, 'kind': sym.kind, 'lines': [sym.start, sym.end],
            'route': (route.name if route is not None else sym.name if sym.kind == 'route' else None),
            'public': public, 'guard': guard,
            'guard_evidence': (evidence.group(0) if evidence else hook or ', '.join(perms)) or None,
            'template_permissions': perms,
            'parameters': params, 'client_properties': props, 'identifiers': identifiers,
            'reads_request': bool(self.rx_request and self.rx_request.search(text)),
            'effects': effects, 'signals': sig,
            'calls': [m.key for m in members[1:]],
        }


# ---------------------------------------------------------------------------
# Semgrep
# ---------------------------------------------------------------------------

def run_semgrep(project, pack, files):
    """{symbol key: [rule ids]} for the pack's Semgrep rules over `files`."""
    rules = pack.get('semgrep_path')
    exe = shutil.which('semgrep')
    if not rules or not exe or not files:
        return {}, (not exe and rules) and 'semgrep not installed: signals limited to the pack regexes'
    results = []
    for i in range(0, len(files), 400):
        res = subprocess.run([exe, '--metrics=off', '--quiet', '--json', '--config', rules]
                             + files[i:i + 400], cwd=project.code_root,
                             capture_output=True, text=True, timeout=1800)
        try:
            results += json.loads(res.stdout or '{}').get('results', [])
        except ValueError:
            return {}, 'semgrep output unreadable: %s' % res.stderr[-300:]
    return results, None


def attach(results, symbols_by_path):
    out = collections.defaultdict(set)
    for r in results:
        path, line = r['path'], r['start']['line']
        best = None
        for s in symbols_by_path.get(path, []):
            if s.kind in ('class', 'field', 'constant') or not (s.start <= line <= s.end):
                continue
            if best is None or s.end - s.start < best.end - best.start:
                best = s
        if best is not None:
            out[best.key].add(r['check_id'].rsplit('.', 1)[-1])
    return {k: sorted(v) for k, v in out.items()}


# ---------------------------------------------------------------------------
# outputs
# ---------------------------------------------------------------------------

def build(project, unit, use_semgrep=True):
    pack = load_pack(project.profile)
    symbols = []
    for u in all_units(project):
        symbols += sl.module_symbols(project.code_root, u)
    analyzer = Analyzer(project, pack, symbols)
    unit_symbols = [s for s in symbols if project.unit_of(s.path) == unit]
    note = None
    signals = {}
    if use_semgrep:
        files = sorted({s.path for s in unit_symbols if not project.is_test(s.path)
                        and not s.path.endswith(('.xml', '.csv', '.blade.php'))})
        # Signals in shared code called from the unit count too.
        entries = analyzer.entries(unit_symbols)
        files = sorted(set(files) | {m.path for e in entries for m in analyzer.closure(e)
                                     if not m.path.endswith(('.xml', '.csv', '.blade.php'))})
        results, note = run_semgrep(project, pack, files)
        signals = attach(results or [], analyzer.by_path)
    links = analyzer.route_links()
    sheets = [analyzer.sheet(e, links.get(e.key), signals) for e in analyzer.entries(unit_symbols)]
    return {'unit': unit, 'profile': project.profile, 'pack': pack.get('id'),
            'note': note, 'entries': sheets}


def summary(data):
    c = collections.Counter()
    for e in data['entries']:
        c['entries'] += 1
        c['guard:' + e['guard']] += 1
        effectful = bool(set(e['effects']) & {'write', 'send', 'file', 'external', 'job'})
        c['effectful'] += effectful
        if effectful and e['guard'] in ('none', 'template-only') and (e['identifiers'] or e['reads_request']):
            c['candidates'] += 1
        c['with_signals'] += bool(e['signals'])
    return c


def short(key):
    path, _, name = key.partition('::')
    return '%s::%s' % (os.path.basename(path), name)


def render_md(data):
    c = summary(data)
    out = ['# Entry points — `%s` (pack %s)' % (data['unit'], data['pack']), '',
           'Generated by `diloom entries`, no model call. %d entry points; guard: %s; '
           '%d with effects; %d effect + no server guard + client identifier; %d with signals.' % (
               c['entries'], ', '.join('%s %d' % (k[6:], v) for k, v in sorted(c.items())
                                       if k.startswith('guard:')),
               c['effectful'], c['candidates'], c['with_signals']), '']
    if data.get('note'):
        out += ['> %s' % data['note'], '']
    out += ['One line per entry point: kind · guard (evidence) · inputs · effects · signals · '
            'number of methods it calls.', '']
    by_file = collections.defaultdict(list)
    for e in data['entries']:
        by_file[e['key'].split('::')[0]].append(e)
    for path in sorted(by_file):
        out.append('## `%s`' % path)
        for e in by_file[path]:
            inputs = []
            if e['identifiers']:
                inputs.append('ids: ' + ', '.join(e['identifiers']))
            other = [p for p in e['parameters'] + e['client_properties'] if p not in e['identifiers']]
            if other:
                inputs.append('fields: ' + ', '.join(other[:6]) + ('…' if len(other) > 6 else ''))
            if e['reads_request']:
                inputs.append('request')
            guard = e['guard'] + (' (%s)' % e['guard_evidence'] if e['guard_evidence'] else '')
            if e['public']:
                guard = 'PUBLIC ' + guard
            out.append('- `%s` %s%s · %s · %s · %s · %s · %d' % (
                e['key'].split('::')[1], e['kind'], ' ' + e['route'] if e['route'] and e['kind'] != 'route' else '',
                guard, '; '.join(inputs) or '-', ', '.join(e['effects']) or '-',
                ', '.join(e['signals']) or '-', len(e['calls'])))
        out.append('')
    return '\n'.join(out)


def capability_of(path, profile):
    parts = path.split('/')
    if profile == 'laravel':
        for marker in ('Livewire', 'Controllers', 'Commands', 'Jobs', 'Actions'):
            if marker in parts:
                rest = parts[parts.index(marker) + 1:-1]
                if rest:
                    return re.sub(r'(?<!^)(?=[A-Z])', '_', rest[0]).lower()
        return 'misc'
    import django_profile
    stem = os.path.splitext(parts[-1])[0]
    return django_profile.cap_key(stem)     # DropButton.tsx -> dropbutton (profiles.django.015)


def render_skeleton(data, facts_candidates, profile):
    """One draft requirement per file holding entry points."""
    out = ['# Skeleton — `%s`' % data['unit'], '',
           'Draft requirements built from `_entries.json`, one per file holding entry points.',
           'Name each one, write the SHALL statement and the scenarios from the code, merge or',
           'split as the behaviour requires, keep or drop each suspect candidate after reading.',
           '']
    by_file = collections.defaultdict(list)
    for e in data['entries']:
        by_file[e['key'].split('::')[0]].append(e)
    by_cap = collections.defaultdict(list)
    for path in sorted(by_file):
        by_cap[capability_of(path, profile)].append(path)
    for cap in sorted(by_cap):
        out += ['## Capability (proposed): `%s`' % cap, '']
        for path in by_cap[cap]:
            entries = by_file[path]
            cls = path.rsplit('/', 1)[-1].split('.')[0]
            anchors = []
            for e in entries:
                for k in [e['key']] + e['calls']:
                    if k not in anchors:
                        anchors.append(k)
            tests = sorted({t for k in anchors for t in facts_candidates.get(k, [])})
            suspects = []
            for e in entries:
                name = e['key'].split('::')[1]
                effectful = bool(set(e['effects']) & {'write', 'send', 'file', 'external', 'job'})
                if e['public'] and effectful:
                    suspects.append('`%s` is reachable without login and has effects (%s).' % (
                        name, ', '.join(e['effects'])))
                if effectful and e['guard'] == 'template-only':
                    suspects.append('`%s`: permission %s is checked only in the view.' % (
                        name, ', '.join(e['template_permissions'])))
                elif effectful and e['guard'] == 'none' and (e['identifiers'] or e['reads_request']):
                    suspects.append('`%s`: no server-side check, client-chosen %s.' % (
                        name, ', '.join(e['identifiers']) or 'request input'))
                for s in e['signals']:
                    suspects.append('`%s`: signal `%s`.' % (name, s))
            out += ['### Requirement: <%s — name it>' % cls,
                    '`%s.%s.NNN` · **assumed** · <feature>' % (data['unit'], cap), '',
                    'The system SHALL <what %s does, from the code>.' % ', '.join(
                        e['key'].split('.')[-1] for e in entries[:6]), '',
                    '- Code: ' + ', '.join('`%s`' % a for a in anchors[:40]),
                    ]
            if tests:
                out.append('- Tests (candidates): ' + ', '.join('`%s`' % t for t in tests[:10]))
            for s in suspects[:12]:
                out.append('- Suspect (candidate): ' + s)
            out += ['', '#### Scenario: <name>', '- GIVEN <state>', '- WHEN <action>',
                    '- THEN <observable result>', '']
    return '\n'.join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('command', choices=('entries', 'skeleton'))
    parser.add_argument('unit')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    parser.add_argument('--no-semgrep', action='store_true')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    data = build(project, args.unit, use_semgrep=not args.no_semgrep)
    out_dir = project.openspec('specs', args.unit)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, '_entries.json'), 'w', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    md = render_md(data)
    with open(os.path.join(out_dir, '_entries.md'), 'w', encoding='utf-8') as fh:
        fh.write(md)
    c = summary(data)
    print('%s: %s -> %s' % (args.unit, dict(c), os.path.join(out_dir, '_entries.md')))
    if args.command == 'skeleton':
        import extract_specs
        facts = extract_specs.build_facts(project.code_root, args.unit)
        cands = facts.get('test_candidates') or {}
        if not isinstance(cands, dict):
            cands = {}
        path = os.path.join(out_dir, '_skeleton.md')
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(render_skeleton(data, cands, project.profile))
        print(path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
