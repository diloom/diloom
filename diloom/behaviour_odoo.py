"""What diloom diff reads of Odoo beyond one file: a route an addon serves again by extending its
controller, and the rights that let more people in.

Read from the text of the addons; every addon of the repository is taken as installed.
"""
import ast
import collections
import re

import spec_lib as sl

OPEN = ('public', 'none')
OUTSIDE = ('base.group_public', 'base.group_portal')
INTERNAL = 'base.group_user'
EVERYONE = ''
ALWAYS = re.compile(r"^\[?\(?1,?'?=+'?,?1\)?\]?$|^\[\]$|^$")


# ---------------------------------------------------------------------------
# controllers
# ---------------------------------------------------------------------------

class Controller:
    def __init__(self, rel, node, imports):
        self.rel, self.name, self.addon = rel, node.name, rel.split('/')[0]
        self.bases = [b for b in (_base(n, imports, self) for n in node.bases) if b]
        self.routes = {}
        self.parents = []


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return '.'.join([node.id] + parts[::-1]) if isinstance(node, ast.Name) else ''


def _value(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _imports(tree, rel):
    """{local name: (module as a path of the repository, name in it or '')}."""
    out = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom):
            if n.level:
                folder = rel.split('/')[:-n.level]
                module = '/'.join(folder + (n.module or '').split('.')).strip('/')
            else:
                module = re.sub(r'^(?:odoo|openerp)/addons/?', '', (n.module or '').replace('.', '/'))
            for a in n.names:
                out[a.asname or a.name] = (module, a.name)
        elif isinstance(n, ast.Import):
            for a in n.names:
                if a.asname:
                    out[a.asname] = (re.sub(r'^odoo/addons/', '', a.name.replace('.', '/')), '')
    return out


def _base(node, imports, cls):
    """(module or None, class name) of a parent as the file names it."""
    first, _dot, rest = _dotted(node).partition('.')
    if not first:
        return None
    if first not in imports:
        return (None, rest.rsplit('.', 1)[-1]) if rest else (cls.rel[:-3], first)
    module, name = imports[first]
    if not rest:
        return module, name
    *middle, last = rest.split('.')
    return '/'.join([p for p in [module, name] + middle if p]), last


def _declared(node):
    """What the @http.route of a method states; None without one."""
    for d in node.decorator_list:
        if isinstance(d, ast.Call) and _dotted(d.func) in ('http.route', 'route'):
            kw = {k.arg: k.value for k in d.keywords}
            where = d.args[0] if d.args else kw.get('route')
            out = {'line': node.lineno}
            paths = [p for p in map(_value, getattr(where, 'elts', [where])) if p] if where is not None else []
            if paths:
                out['paths'] = paths
            if _value(kw.get('auth')):
                out['auth'] = _value(kw['auth'])
            if 'methods' in kw:
                out['verbs'] = [m.upper() for m in map(_value, getattr(kw['methods'], 'elts', [])) if m] or ['ANY']
            return out
    return None


def controllers(files):
    """The controllers of {path: text}, each with its parents found in the repository."""
    out = []
    for rel, text in files.items():
        # a controller that routes nothing itself may stand between the route and its extension
        if 'class ' not in text or not ('route(' in text or 'Controller' in text or '/controllers/' in rel):
            continue
        try:
            tree = sl.parse_module(text)
        except (SyntaxError, ValueError):
            continue
        imports = _imports(tree, rel)
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            c = Controller(rel, node, imports)
            for m in node.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    said = _declared(m)
                    if said:
                        c.routes[m.name] = said
            out.append(c)
    named = collections.defaultdict(list)
    for c in out:
        named[c.name].append(c)
    for c in out:
        for module, name in c.bases:
            those = [o for o in named[name] if o is not c and (module is None or o.rel[:-3] == module)]
            if not those and module:            # imported from the package that gathers the controllers
                those = [o for o in named[name] if o is not c and o.rel.startswith(module + '/')]
            if len(those) == 1:
                c.parents.append(those[0])
    return out


def _ancestors(c, method, seen=()):
    """The nearest controllers above `c` that route this method."""
    out = []
    for p in c.parents:
        if p in seen:
            continue
        out += [p] if method in p.routes else _ancestors(p, method, tuple(seen) + (c,))
    return out


def routes(files):
    """One route for each path and verb of a family of controllers, as its last extensions serve it:
    an extension keeps what it does not state again, and the one that lets anybody in counts."""
    served = {}
    found = controllers(files)

    def state(c, method, seen=()):
        """What `c` serves once merged with what it extends, as Odoo merges it."""
        if (c, method) in served:
            return served[(c, method)]
        above = [p for p in _ancestors(c, method) if p not in seen]
        said = c.routes[method]
        base = state(above[0], method, tuple(seen) + (c,)) if above else None
        top = base['top'] if base else c
        auth = said.get('auth') or (base['auth'] if base else 'user' if said.get('paths') else None)
        out = {'paths': said.get('paths') or (base['paths'] if base else []), 'auth': auth,
               'verbs': said.get('verbs') or (base['verbs'] if base else ['ANY']), 'top': top, 'base': base,
               'by': (c, said['line']) if not base or auth != base['auth'] or not base['paths'] else base['by']}
        for p in out['paths']:
            if base and p not in base['paths']:
                out.setdefault('own', {})[p] = (c, said['line'])
        served[(c, method)] = out
        return out

    families = collections.OrderedDict()
    for c in found:
        for method in c.routes:
            s = state(c, method)
            families.setdefault((s['top'], method), []).append((c, s))
    for (top, method), members in families.items():
        extended = {id(s['base']) for _c, s in members if s['base']}
        paths = collections.OrderedDict((p, None) for _c, s in members for p in s['paths'])
        if not paths:
            # it extends a route written outside the repository: told only when it says who may call
            opened = [s for _c, s in members if s['auth'] in OPEN]
            for s in opened[:1]:
                parent = (top.bases or [(None, top.name)])[0][1]
                paths['(the route of %s.%s)' % (parent, method)] = s
        for path, forced in paths.items():
            those = [forced] if forced else [s for _c, s in members if path in s['paths']]
            last = [s for s in those if id(s) not in extended] or those
            s = next((s for s in last if s['auth'] in OPEN), last[-1])
            c, line = (s.get('own') or {}).get(path) or s['by']
            for verb in s['verbs']:
                yield {'verb': verb, 'path': path, 'file': c.rel, 'line': line, 'handler': method,
                       'guards': [] if s['auth'] in OPEN else ['auth=%s' % s['auth']], 'public': s['auth'] in OPEN}


# ---------------------------------------------------------------------------
# rights
# ---------------------------------------------------------------------------

def models(files):
    """{model: True} of the models the addons define (`_name`)."""
    out = {}
    for rel, text in files.items():
        if rel.endswith('.py') and '_name' in text:
            for m in re.finditer(r'''(?m)^\s+_name\s*=\s*['"]([\w.]+)['"]''', text):
                out[m.group(1)] = True
    return out


def rights(files):
    """The access rights and record rules of every addon, changed or not:
    {'models', 'acl': {(model, group): {operation: fact}}, 'rules': [fact]}."""
    import declared as dc
    known = models(files)
    names = {'model_' + m.replace('.', '_'): m for m in known}
    acl, rules = collections.defaultdict(dict), []
    for rel, text in files.items():
        if '/' not in rel or not (rel.endswith('.csv') and 'model_id' in text
                                  or rel.endswith('.xml') and 'ir.rule' in text):
            continue
        unit = rel.split('/')[0]
        symbols = [s for s in sl.parse_source(rel, text) if s.kind in ('acl', 'rule')]
        for f in dc.odoo_facts(None, unit, symbols, {}, []):
            if f['kind'] != 'access' or not f.get('model'):
                continue
            shown = f['model']
            f['model'] = names.get('model_' + shown.replace('.', '_'), shown)
            f['subject'] = f['subject'].replace('`%s`' % shown, '`%s`' % f['model'])
            if f['scope'] == 'model':
                for op in f['operations']:
                    acl[(f['model'], (f.get('who') or [EVERYONE])[0])].setdefault(op, f)
            elif f['scope'] == 'record':
                rules.append(f)
    return {'models': known, 'acl': acl, 'rules': rules}


def _always(f):
    return bool(ALWAYS.match(re.sub(r'[\s"]', lambda m: "'" if m.group() == '"' else '', f.get('condition') or '')))


def _has(acl, model, group, op):
    """A group has a right given to it, to everyone or, inside the company, to every employee."""
    wider = [group, EVERYONE] + ([] if group in OUTSIDE else [INTERNAL])
    return any(op in acl.get((model, g), {}) for g in wider)


def _limited(side, model, group, op):
    """The record rules of its groups limit what a group sees: they add up, one without condition frees it."""
    groups = {group} if group in OUTSIDE else {group, INTERNAL}
    those = [f for f in side['rules'] if f['model'] == model and op in f['operations'] and groups & set(f.get('who') or [])]
    return bool(those) and not any(_always(f) for f in those)


def _global(side, model, op):
    return [f for f in side['rules'] if f['model'] == model and f.get('global_rule') and op in f['operations']
            and not _always(f)]


def _replaced(held, side, model, op):
    """Another condition came with the change: narrower or wider, only a reader can tell."""
    return any(f['model'] == model and op in f['operations'] and not _always(f)
               and (f['id'], f.get('condition')) not in held
               for f in side['rules'])


def widened(old, new, renamed=None):
    """[{text, was, file, ids}]: the rights that let in people they kept out. A model the change creates
    is left out, what it declares is new and not wider; so is one it removes."""
    import declared as dc
    name = lambda m: (renamed or {}).get(m, m)                                     # noqa: E731
    acl = {(name(m), g): ops for (m, g), ops in old['acl'].items()}
    before = {'rules': [dict(f, model=name(f['model'])) for f in old['rules']]}
    had = {name(m) for m in old['models']}
    created = {m for m in new['models'] if m not in had and not any(k[0] == m for k in acl)}
    gone = {m for m in had if m not in new['models']}
    out = []
    for (model, group), ops in sorted(new['acl'].items()):
        if model in created or group == 'base.group_system':
            continue
        more = [op for op in ops if not _has(acl, model, group, op)]
        # a role a change adds may well get its rights: told for everyone, employees, portal and visitors,
        # and for a role that had fewer
        if not more or group not in OUTSIDE + (INTERNAL, EVERYONE) and (model, group) not in acl:
            continue
        others = sorted({g or 'everyone' for (m, g), held in acl.items() if m == model and set(more) & set(held)})
        mine = sorted(acl.get((model, group), {}))
        said = 'let %s only %s them' % (dc._who([group] if group else [], []), dc._ops(mine)) if mine else (
            '%s only for %s' % (dc._ops(more), ', '.join(others)) if others else 'no such right')
        limited = all(_global(new, model, op) or _limited(new, model, group, op) for op in more)
        facts = {f['id']: f for op, f in ops.items() if op in more}
        out.append({'text': 'let %s %s `%s` records%s' % (
            dc._who([group] if group else [], []), dc._ops(more), model, ', the ones its record rules allow' if limited else ''),
                    'was': said, 'file': next(iter(facts.values()))['anchor'].split('::')[0], 'ids': sorted(facts)})
    told, held = set(), {(f['id'], f.get('condition')) for f in old['rules']}
    for f in before['rules']:
        model = f['model']
        if model in gone or _always(f) or f['id'] in told:
            continue
        ops = [op for op in f['operations'] if any(k[0] == model and op in v for k, v in new['acl'].items())
               and not _replaced(held, new, model, op)]
        if f.get('global_rule'):
            free = [op for op in ops if not _global(new, model, op)]
            who = "every user's access"
        else:
            groups = [g for g in f.get('who') or [] if g != 'base.group_system']
            free = [op for op in ops if any(
                _has(acl, model, g, op) and _has(new['acl'], model, g, op) and _limited(before, model, g, op)
                and not _limited(new, model, g, op) for g in groups)]
            who = 'what %s may reach' % dc._who(groups, [])
        if free:
            told.add(f['id'])
            out.append({'text': 'no longer limit %s in `%s` records (%s)' % (who, model, dc._ops(free)),
                        'was': dc.text_of(f), 'file': f['anchor'].split('::')[0], 'ids': [f['id']]})
    return out


def renames(old, new, changed):
    """{old model: new model}: a rule kept under its name that says the same thing of another model,
    the old name no longer defined, the new one not defined before."""
    gone, fresh = set(old) - set(new), set(new) - set(old)
    votes = collections.defaultdict(set)
    for was, now in changed:
        for a in re.findall(r'`([\w.]+)`', was):
            if a not in gone:
                continue
            for b in re.findall(r'`([\w.]+)`', now):
                if b in fresh and rename(was, {a: b}) == now:
                    votes[a].add(b)
    back = collections.Counter(b for bs in votes.values() for b in bs)
    return {a: next(iter(bs)) for a, bs in sorted(votes.items()) if len(bs) == 1 and back[next(iter(bs))] == 1}


def rename(text, names):
    return re.sub(r'(?<![\w.])[a-z_][\w.]*\w', lambda m: names.get(m.group(), m.group()), text)
