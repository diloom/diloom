#!/usr/bin/env python3
"""diloom declared: the rules a code base declares, read without a model.

    diloom declared <unit> [--json] [--repo CODE] [--spec-root SPECS]

Much of what a specification says is declared in the code rather than
computed: who may read or change what, which values are unique or required,
which values a field may take, what runs on a schedule, which state a method
moves a record to. Those rules are read here into framework-neutral facts,
each with the anchor it comes from and a sentence in requirement form, so the
extraction model does not have to read them again nor restate them.

Fact kinds (one schema for every framework):

    access      subject, operations, who, condition   (ACL, record rules, route
                                                       middleware, groups on menus,
                                                       buttons and fields)
    constraint  subject, fields, rule, detail, message (unique, required, choice,
                                                       foreign, check, validation)
    schedule    target, when                           (crons, scheduler entries)
    transition  subject, field, value, by              (a method setting a state)

Every fact: {id, kind, unit, anchor, subject, ..., text, roles}. `roles` maps
the framework identifiers (groups, positions, permissions) to role ids through
the `grants:` lists of openspec/roles.yml (`odoo_groups:` is read too); a
schedule is performed by the journey-free role when there is one.

Extractors exist per profile (Odoo from the parsed symbols, Laravel from
routes, migrations, validation rules and the scheduler); what a framework
looks like stays in its pack where it is a pattern.

Writes openspec/specs/<unit>/_declared.json and _declared.md, and the
capability openspec/specs/<unit>/declared/spec.md: the facts grouped into
requirements by templates (access rights per model, data model per model,
lifecycle per state field, routes or menus per role, one per check and
schedule). Ids are kept by title from one run to the next; a spec.md edited by
hand is not overwritten (spec.extracted.md, unless --overwrite). `bundle`
writes the same capability before its requests. The facts are not listed in
the requests: on shop_credits, saying they were already specified saved no
output (the model writes behaviour) and cost 4 % more input.
"""
import argparse
import ast
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

OPS = ('read', 'write', 'create', 'delete')
# Laravel symbols that may hold validation rules; `validation`: rules() of a form request or a Livewire component
VALIDATING = ('method', 'livewire_action', 'action', 'validation')


# ---------------------------------------------------------------------------
# shared
# ---------------------------------------------------------------------------

def load_roles(project):
    """(identifier -> [role ids], journey-free role ids) from roles.yml."""
    path = project.openspec('roles.yml')
    grants, free = {}, []
    if os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            roles = sl.load_yaml(fh.read()) or []
        for role in roles:
            if not isinstance(role, dict) or not role.get('id'):
                continue
            for key in ('grants', 'odoo_groups'):
                for ident in role.get(key) or []:
                    grants.setdefault(str(ident), []).append(role['id'])
            if role.get('journeys') is False:
                free.append(role['id'])
    return grants, free


def _roles(idents, grants):
    out = []
    for ident in idents:
        for rid in grants.get(ident, []) or grants.get(ident.split('.')[-1], []):
            if rid not in out:
                out.append(rid)
    return out


def _who(idents, roles):
    if roles:
        return ', '.join('`%s`' % r for r in roles)
    if idents and all(re.search(r'[()\s=!<>]', i) for i in idents):    # conditions of a screen
        return 'users for whom ' + ' or '.join('`%s`' % i for i in idents) + ' holds'
    if idents:
        return 'members of ' + ', '.join('`%s`' % i for i in idents)
    return 'everyone'


def _ops(ops):
    ops = [o for o in OPS if o in ops] + [o for o in ops if o not in OPS]
    return ', '.join(ops[:-1]) + ' and ' + ops[-1] if len(ops) > 1 else (ops[0] if ops else 'access')


def fact(kind, unit, anchor, **attrs):
    attrs = {k: v for k, v in attrs.items() if v not in (None, '', [], {})}
    # one anchor may declare several facts of a kind (required and choice on one field)
    tail = ':'.join(x for x in (attrs.get('rule'), attrs.get('discriminator')) if x)
    ident = '%s:%s:%s' % (kind, anchor, tail)
    attrs.pop('discriminator', None)
    return dict({'id': ident.rstrip(':'), 'kind': kind, 'unit': unit, 'anchor': anchor}, **attrs)


def text_of(f):
    """The fact as a requirement sentence, completing "The system SHALL"."""
    k = f['kind']
    if k == 'access':
        cond = ' limited to records where `%s`' % f['condition'] if f.get('condition') else ''
        if f.get('global_rule'):
            return 'limit every user\'s access to %s to records where `%s`' % (f['subject'], f.get('condition'))
        if f.get('effect') == 'deny':
            return 'refuse to let anyone but %s %s %s' % (_who(f.get('who'), f.get('roles')),
                                                          _ops(f['operations']), f['subject'])
        who = 'signed-in users' if f.get('signed_in') and not f.get('who') else _who(f.get('who'), f.get('roles'))
        return 'let %s %s %s%s' % (who, _ops(f['operations']), f['subject'], cond)
    if k == 'constraint':
        fields = ', '.join('`%s`' % x for x in f.get('fields') or [])
        rule = f['rule']
        msg = ' ("%s")' % f['message'] if f.get('message') else ''
        if rule == 'unique':
            return 'refuse two %s with the same %s%s' % (f['subject'], fields, msg)
        if rule == 'required':
            return 'require %s on every %s' % (fields, f['subject'])
        if rule == 'choice':
            return 'accept for %s of %s only %s' % (fields, f['subject'], f.get('detail'))
        if rule == 'foreign':
            return 'link %s of %s to %s' % (fields, f['subject'], f.get('detail'))
        if rule == 'validation':
            return 'accept %s of %s only when it satisfies `%s`' % (fields, f['subject'], f.get('detail'))
        on = ' on %s' % fields if fields else ''
        return 'refuse %s that fails its check%s%s' % (f['subject'], on, msg or ' (`%s`)' % f.get('detail', ''))
    if k == 'schedule':
        return 'run %s %s' % (f['target'], f.get('when') or 'on a schedule')
    if k == 'transition':
        return 'set `%s` of %s to `%s` in %s' % (f['field'], f['subject'], f['value'], f['by'])
    return f.get('detail', '')


def _source(project, rel, cache={}):
    path = os.path.join(project.code_root, rel)
    if path not in cache:
        try:
            with open(path, encoding='utf-8', errors='replace') as fh:
                cache[path] = fh.read()
        except OSError:
            cache[path] = ''
    return cache[path]


def _body(project, sym):
    lines = _source(project, sym.path).split('\n')
    return '\n'.join(lines[sym.start - 1:sym.end])


# ---------------------------------------------------------------------------
# Odoo: from the parsed symbols (models, fields, ACL rows, XML records)
# ---------------------------------------------------------------------------

def _refs(value):
    return re.findall(r"ref\(\s*['\"]?([\w.]+)['\"]?\s*\)", str(value or ''))


def _model_names(symbols):
    """{model_xxx_yyy: 'xxx.yyy'} for the models the code defines."""
    out = {}
    for s in symbols:
        model = s.info.get('model') if isinstance(s.info, dict) else None
        if model and s.kind in ('field', 'method', 'class', 'constraint', 'attribute'):
            out['model_' + model.replace('.', '_')] = model
    return out


def _model_of(ref, names):
    ref = ref.split('.')[-1]
    return names.get(ref) or (ref[len('model_'):].replace('_', '.') if ref.startswith('model_') else ref)


def _qualify(ref, unit):
    """A group id written without its module (in the module's own files) is the module's."""
    ref = ref.strip()
    return ref if '.' in ref or not ref else '%s.%s' % (unit, ref)


def _truthy(value):
    return str(value).strip().strip('"\'').lower() in ('1', 'true')


def odoo_facts(project, unit, symbols, grants, free):
    names = _model_names(symbols)
    selections = {}
    out = []
    for s in symbols:
        info = s.info if isinstance(s.info, dict) else {}
        if s.kind == 'acl':
            ops = [o for o, col in zip(OPS, ('perm_read', 'perm_write', 'perm_create', 'perm_unlink'))
                   if _truthy(info.get(col))]
            group = _qualify(info.get('group_id:id') or '', unit)
            who = [group] if group else []
            subject = '`%s` records' % _model_of(info.get('model_id:id', ''), names)
            if ops:
                out.append(fact('access', unit, s.key, subject=subject, operations=ops, who=who,
                                roles=_roles(who, grants) if who else [], scope='model',
                                model=_model_of(info.get('model_id:id', ''), names)))
        elif s.kind == 'rule':
            fields = info.get('fields') or {}
            who = [_qualify(g, unit) for g in _refs(fields.get('groups'))]
            ops = [o for o, col in zip(OPS, ('perm_read', 'perm_write', 'perm_create', 'perm_unlink'))
                   if str(fields.get(col, 'True')).strip() not in ('False', '0')]
            model = _model_of((_refs(fields.get('model_id')) or [''])[0], names)
            out.append(fact('access', unit, s.key, subject='`%s` records' % model, model=model,
                            operations=ops, who=who,
                roles=_roles(who, grants), condition=' '.join(str(fields.get('domain_force', '')).split()),
                scope='record', global_rule=not who))
        elif s.kind == 'field':
            model = info.get('model', '')
            fname = s.name.split('.')[-1]
            if _truthy(info.get('required')):
                out.append(fact('constraint', unit, s.key, subject='`%s` record' % model, model=model,
                                fields=[fname], rule='required'))
            if info.get('type') == 'Selection' and info.get('args'):
                try:
                    values = [v[0] for v in ast.literal_eval(str(info['args'][0]))]
                except (ValueError, SyntaxError, TypeError, IndexError):
                    values = []
                if values:
                    selections.setdefault(model, {})[fname] = values
                    out.append(fact('constraint', unit, s.key, subject='`%s` record' % model, model=model,
                                    fields=[fname], rule='choice',
                                    detail=', '.join('`%s`' % v for v in values)))
            if info.get('groups'):
                who = [_qualify(g, unit) for g in str(info['groups']).strip('\'"').split(',') if g.strip()]
                out.append(fact('access', unit, s.key, subject='field `%s` of `%s`' % (fname, model),
                                operations=['read', 'write'], who=who, roles=_roles(who, grants),
                                scope='field', effect='deny', model=model, fields=[fname]))
            if info.get('type') == 'Many2one' and info.get('ondelete'):
                target = str((info.get('args') or [''])[0]).strip('\'"')
                out.append(fact('constraint', unit, s.key, subject='`%s` record' % model, model=model,
                                fields=[fname], rule='foreign', detail='`%s` (on delete: %s)' % (
                                    target, str(info['ondelete']).strip('\'"'))))
        elif s.kind == 'sql_constraint':
            value = str(info.get('value', ''))
            m = re.search(r"(?i)unique\s*\(([^)]*)\)", value)
            msg = re.findall(r"['\"]([^'\"]{8,})['\"]", value)
            if m:
                out.append(fact('constraint', unit, s.key, subject='`%s` records' % info.get('model', ''),
                                model=info.get('model'),
                                fields=[f.strip() for f in m.group(1).split(',')], rule='unique',
                                message=msg[-1] if msg else None))
            else:
                out.append(fact('constraint', unit, s.key, subject='`%s` record' % info.get('model', ''),
                                model=info.get('model'), rule='check', detail=value[:200], message=msg[-1] if msg else None))
        elif s.kind == 'constraint':
            deco = next((d for d in info.get('decorators', []) if d.get('name') == 'api.constrains'), {})
            fields = [str(a).strip('\'"') for a in deco.get('args', [])]
            for i, r in enumerate(info.get('raises') or [{}]):
                out.append(fact('constraint', unit, s.key, subject='a `%s` record' % info.get('model', ''),
                                model=info.get('model'), fields=fields, rule='check', message=r.get('message'),
                                discriminator=str(i) if i else ''))
        elif s.kind == 'cron':
            fields = info.get('fields') or {}
            target = fields.get('code') or fields.get('method_direct_trigger') or fields.get('name')
            every = fields.get('interval_number'), fields.get('interval_type')
            n, unit_ = (str(x).strip('\'"') if x else '' for x in every)
            when = ('every %s' % unit_.rstrip('s') if n == '1' else 'every %s %s' % (n, unit_)) \
                if n and unit_ else 'on a schedule'
            if str(fields.get('active', 'True')).strip() in ('False', '0'):
                when += ' (inactive by default)'
            out.append(fact('schedule', unit, s.key, target='`%s`' % ' '.join(str(target).split())[:120],
                            when=when, roles=free[:1]))
        elif s.kind == 'menu':
            who = [_qualify(g, unit) for g in str(info.get('groups', '')).split(',') if g.strip()]
            if who:
                out.append(fact('access', unit, s.key, subject='the menu "%s"' % info.get('name', info.get('id')),
                                operations=['open'], who=who, roles=_roles(who, grants), scope='menu'))
        elif s.kind == 'view':
            for b in info.get('buttons') or []:
                if b.get('groups'):
                    who = [_qualify(g, unit) for g in b['groups'].split(',') if g.strip()]
                    out.append(fact('access', unit, s.key, subject='the button "%s" (`%s`)' % (
                        b.get('string') or b.get('name'), b.get('name')), operations=['use'], who=who,
                        roles=_roles(who, grants), scope='button', discriminator=b.get('name', '')))
    # transitions: methods writing a selection value of their model
    for s in symbols:
        if s.kind not in ('method', 'compute', 'onchange', 'route') or not isinstance(s.info, dict):
            continue
        fields = selections.get(s.info.get('model'), {})
        if not fields:
            continue
        body = _body(project, s)
        seen = set()
        for fname, values in fields.items():
            pat = r"(?:['\"]%s['\"]\s*:\s*|\.%s\s*=\s*)['\"](\w+)['\"]" % (re.escape(fname), re.escape(fname))
            for value in re.findall(pat, body):
                if value in values and (fname, value) not in seen:
                    seen.add((fname, value))
                    out.append(fact('transition', unit, s.key, subject='a `%s` record' % s.info['model'],
                                    model=s.info['model'],
                                    field=fname, value=value, by='`%s`' % s.name, discriminator=fname + '=' + value))
    return out


# ---------------------------------------------------------------------------
# Laravel: routes, migrations, validation rules, scheduler
# ---------------------------------------------------------------------------

def laravel_facts(project, unit, symbols, grants, free, pack):
    spec = pack.get('declared') or {}
    out = []
    guard = re.compile(spec.get('guard_middleware', r'^(?:can|role|permission|ability):(.+)$'))
    for s in symbols:
        info = s.info if isinstance(s.info, dict) else {}
        if s.kind == 'route':
            # middleware is kept as argument text: 'auth', ['auth', 'can:x'], "-'auth'"
            mws = []
            for m in info.get('middleware') or []:
                m = str(m)
                names = re.findall(r"['\"]([^'\"]+)['\"]", m) or [m.strip('[]() ')]
                mws += [('-' if m.startswith('-') else '') + n for n in names]
            removed = {m[1:] for m in mws if m.startswith('-')}
            mws = [m for m in mws if not m.startswith('-') and m not in removed]
            who, raw = [], []
            for m in mws:
                g = guard.match(m)
                if g:
                    raw.append(m)
                    who += [x.strip() for x in re.split(r'[|,]', g.group(1)) if x.strip()]
            authed = any(re.match(spec.get('auth_middleware', r'^auth\b'), m) for m in mws)
            subject = 'the route `%s %s`' % (str(info.get('verb', '')).upper(), info.get('uri', ''))
            if who:
                # roles.yml may grant the ability (offres.delete) or the middleware (can:offres.delete)
                out.append(fact('access', unit, s.key, subject=subject, operations=['call'], who=who,
                                roles=_roles(who + raw, grants), scope='route'))
            elif not authed:
                out.append(fact('access', unit, s.key, subject=subject, operations=['call'],
                                scope='route', public=True))
    paths = sorted({s.path for s in symbols})
    mig = re.compile(spec.get('migrations', r'^database/migrations/'))
    for rel in [p for p in paths if mig.search(p)]:
        out += _migration_facts(project, unit, rel, [s for s in symbols if s.path == rel])
    for s in symbols:
        if s.kind in VALIDATING and (
                s.name.endswith('.rules') or 'validate(' in _body(project, s)):
            out += _validation_facts(project, unit, s)
    for rel in spec.get('schedule_files', ['routes/console.php', 'app/Console/Kernel.php']):
        # such files often hold no class nor route: no symbol puts them in the unit
        if project.unit_of(rel) == unit and os.path.exists(os.path.join(project.code_root, rel)):
            out += _schedule_facts(project, unit, rel, free, sl.module_symbols(project.code_root, unit))
    return out


def _enclosing(symbols, rel, line):
    """Key of the innermost symbol of `rel` holding `line`, else `rel:L<line>`
    (a requirement cites symbols: `up` of a migration, `Kernel.schedule`)."""
    holding = [s for s in symbols if s.path == rel and s.start <= line <= s.end and s.kind != 'class']
    if holding:
        return min(holding, key=lambda s: s.end - s.start).key
    return '%s:L%d' % (rel, line)


def _migration_facts(project, unit, rel, symbols=()):
    text = _source(project, rel)
    out = []
    for block in re.finditer(r"Schema::(?:create|table)\(\s*['\"](\w+)['\"](.*?)\n\s*\}\s*\)\s*;", text, re.S):
        table, body = block.group(1), block.group(2)
        line0 = text[:block.start()].count('\n') + 1
        for m in re.finditer(r"\$table->(\w+)\(\s*(?:\[([^\]]*)\]|['\"](\w+)['\"])?([^;]*);", body):
            col_type, arr, col, chain = m.group(1), m.group(2), m.group(3), m.group(4)
            line = line0 + body[:m.start()].count('\n')
            anchor = _enclosing(symbols, rel, line)
            cols = [c.strip(' \'"') for c in arr.split(',')] if arr else ([col] if col else [])
            disc = '%s.%s' % (table, ','.join(cols) or 'L%d' % line)
            if col_type == 'unique' or '->unique()' in chain:
                out.append(fact('constraint', unit, anchor, subject='`%s` rows' % table, fields=cols,
                                rule='unique', model=table, line=line, discriminator=disc))
            if col_type == 'enum':
                values = re.findall(r"['\"]([^'\"]+)['\"]", chain.split(')')[0])
                out.append(fact('constraint', unit, anchor, subject='a `%s` row' % table, fields=cols,
                                model=table, rule='choice', detail=', '.join('`%s`' % v for v in values),
                                line=line, discriminator=disc))
            ref = re.search(r"->(?:constrained|references)\(\s*['\"]?(\w*)", chain)
            if col_type == 'foreignId' and '->constrained(' in chain or ref and '->on(' in chain:
                target = re.search(r"->(?:constrained|on)\(\s*['\"](\w+)", chain)
                ondelete = re.search(r"->(?:cascadeOnDelete|nullOnDelete|restrictOnDelete)\(|"
                                     r"onDelete\(\s*['\"](\w+)", chain)
                out.append(fact('constraint', unit, anchor, subject='a `%s` row' % table, fields=cols,
                                model=table, rule='foreign', detail='`%s`%s' % (
                                    target.group(1) if target else (cols[0][:-3] + 's' if cols else '?'),
                                    ' (%s)' % ondelete.group(0).strip('->(') if ondelete else ''),
                                line=line, discriminator=disc))
    return out


def _validation_facts(project, unit, sym):
    body = _body(project, sym)
    out = []
    owner = sym.name.split('.')[0]
    for m in re.finditer(r"['\"]([\w.*]+)['\"]\s*=>\s*(\[[^\]]*\]|['\"][^'\"]+['\"])", body):
        field, rules = m.group(1), m.group(2)
        items = re.findall(r"['\"]([^'\"]+)['\"]", rules) if rules.startswith('[') else rules.strip('\'"').split('|')
        items = [i for i in items if i and not i.startswith('$')]
        if not items or not any(re.match(r'^(required|nullable|string|integer|numeric|max|min|email|date|'
                                         r'in|exists|unique|boolean|array|file|image|mimes|size|between|'
                                         r'regex|url|after|before|same|different|confirmed|digits)', i)
                                for i in items):
            continue                    # an array that is not validation rules
        out.append(fact('constraint', unit, sym.key, subject='`%s` input' % owner, fields=[field],
                        rule='validation', detail='|'.join(items), discriminator=field))
    return out


def _schedule_facts(project, unit, rel, free, symbols=()):
    text = _source(project, rel)
    out = []
    for m in re.finditer(r"(?:Schedule::|\$schedule->)(call|command|job|exec)\((.*?)\)\s*((?:->\w+\([^;]*?\))*)\s*;",
                         text, re.S):
        what, chain = ' '.join(m.group(2).split()), m.group(3)
        name = re.search(r"->name\(\s*(['\"])(.*?)\1\s*\)", chain)
        freq = [f for f in re.findall(r"->(\w+)\(([^)]*)\)", chain)
                if f[0] not in ('name', 'withoutOverlapping', 'onOneServer', 'runInBackground',
                                'description', 'environments', 'when', 'skip', 'evenInMaintenanceMode')]
        when = ', '.join('%s(%s)' % (f, a) if a else f for f, a in freq)
        when = 'on `%s`' % when if when else 'on a schedule'
        line = text[:m.start()].count('\n') + 1
        out.append(fact('schedule', unit, _enclosing(symbols, rel, line), target='`%s`%s' % (
            what[:100], ' ("%s")' % name.group(2) if name else ''), when=when, roles=free[:1],
            line=line, discriminator='L%d' % line))
    return out


# ---------------------------------------------------------------------------
# Python web (FastAPI, Flask) with a JS front end: route dependencies, SQL
# schemas kept as text, conditions a screen puts around its actions
# ---------------------------------------------------------------------------

def fastapi_facts(project, unit, symbols, grants, free, pack):
    spec = pack.get('declared') or {}
    role_rx = re.compile(spec.get('guard_dependency', r'require\w*\(\s*["\']([\w.-]+)["\']'))
    auth_rx = re.compile(spec.get('auth_dependency', r'^(?:current_user|get_current_user)\b'))
    tpl = (pack.get('guards') or {}).get('template') or {}
    perm_rx = re.compile(tpl['permission']) if tpl.get('permission') else None
    out = []
    for s in symbols:
        info = s.info if isinstance(s.info, dict) else {}
        if s.kind == 'route' and info.get('uri'):
            subject = 'the route `%s %s`' % (str(info.get('verb', '')).upper(), info['uri'])
            who = []
            for dep in info.get('guards') or []:
                m = role_rx.search(dep)
                if m:
                    who.append(m.group(1))
                elif not auth_rx.search(dep):
                    who.append(re.sub(r'\(.*$', '', dep))      # require_correction, has_scope(...)
            if who:
                out.append(fact('access', unit, s.key, subject=subject, operations=['call'], who=who,
                                roles=_roles(who, grants), scope='route'))
            elif not info.get('guards'):
                out.append(fact('access', unit, s.key, subject=subject, operations=['call'],
                                scope='route', public=True))
        elif s.kind == 'schema':
            out += _sql_facts(project, unit, s)
        elif s.kind == 'component' and perm_rx:
            for action, conds in sorted((info.get('guarded_actions') or {}).items()):
                conds = [c for c in conds if perm_rx.search(c)]
                if conds:
                    out.append(fact('access', unit, s.key, subject='the action `%s` of the `%s` screen' % (
                        action, s.name), operations=['use'], who=conds, roles=_roles(conds, grants),
                        scope='button', discriminator=action))
    return out


def _split_top(text):
    """Comma-separated items of a column list, commas inside parentheses kept."""
    out, depth, cur = [], 0, ''
    for ch in text:
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        if ch == ',' and depth == 0:
            out.append(cur)
            cur = ''
        else:
            cur += ch
    return out + [cur]


def _sql_facts(project, unit, sym):
    text = re.sub(r'--[^\n]*', '', _body(project, sym))
    out = []
    for m in re.finditer(r'CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?["`]?(\w+)["`]?\s*\((.*?)\)\s*;', text,
                         re.S | re.I):
        table, cols = m.group(1), m.group(2)
        required = []
        for item in _split_top(cols):
            item = ' '.join(item.split())
            if not item:
                continue
            up = item.upper()
            if re.match(r'(?:CONSTRAINT\s+\w+\s+)?UNIQUE\s*\(', up):
                fields = [c.strip(' "`') for c in re.search(r'\(([^)]*)\)', item).group(1).split(',')]
                out.append(fact('constraint', unit, sym.key, subject='`%s` rows' % table, model=table,
                                fields=fields, rule='unique', discriminator='%s.%s' % (table, ','.join(fields))))
                continue
            if re.match(r'(?:CONSTRAINT\s+\w+\s+)?(?:PRIMARY\s+KEY|FOREIGN\s+KEY|CHECK)\b', up):
                check = re.search(r'CHECK\s*\((.*)\)', item, re.I)
                if check:
                    out.append(fact('constraint', unit, sym.key, subject='a `%s` row' % table, model=table,
                                    rule='check', detail=check.group(1)[:200],
                                    discriminator='%s.%s' % (table, check.group(1)[:40])))
                continue
            col = item.split()[0].strip('"`')
            disc = '%s.%s' % (table, col)
            if 'NOT NULL' in up and 'DEFAULT' not in up and 'PRIMARY KEY' not in up:
                required.append(col)
            if re.search(r'\bUNIQUE\b', up):
                out.append(fact('constraint', unit, sym.key, subject='`%s` rows' % table, model=table,
                                fields=[col], rule='unique', discriminator=disc))
            choice = re.search(r'CHECK\s*\(\s*\w+\s+IN\s*\(([^)]*)\)', item, re.I)
            if choice:
                values = re.findall(r"'([^']*)'", choice.group(1))
                out.append(fact('constraint', unit, sym.key, subject='a `%s` row' % table, model=table,
                                fields=[col], rule='choice', detail=', '.join('`%s`' % v for v in values),
                                discriminator=disc))
            ref = re.search(r'REFERENCES\s+["`]?(\w+)', item, re.I)
            if ref:
                on = re.search(r'ON\s+DELETE\s+(\w+(?:\s+NULL)?)', item, re.I)
                out.append(fact('constraint', unit, sym.key, subject='a `%s` row' % table, model=table,
                                fields=[col], rule='foreign', detail='`%s`%s' % (
                                    ref.group(1), ' (on delete: %s)' % on.group(1).lower() if on else ''),
                                discriminator=disc))
        for col in required:
            out.append(fact('constraint', unit, sym.key, subject='`%s` row' % table, model=table,
                            fields=[col], rule='required', discriminator='%s.%s' % (table, col)))
    for m in re.finditer(r'CREATE\s+UNIQUE\s+INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?\w+\s+ON\s+["`]?(\w+)["`]?\s*'
                         r'\(([^)]*)\)', text, re.I):
        fields = [c.strip(' "`').split()[0] for c in m.group(2).split(',')]
        out.append(fact('constraint', unit, sym.key, subject='`%s` rows' % m.group(1), model=m.group(1),
                        fields=fields, rule='unique', discriminator='%s.%s' % (m.group(1), ','.join(fields))))
    return out


# ---------------------------------------------------------------------------
# requirements written from the facts (capability `declared`, no model)
# ---------------------------------------------------------------------------
#
# Facts are grouped the way a reader looks for them: the access rights of one
# model, its data model (required fields, allowed values, links), the
# lifecycle of one state field, the routes or menus one role is given. Each
# group is one requirement; its id is kept from the previous spec.md by title,
# so a rule keeps its id while the code around it changes.

CAP = 'declared'
LIST_INLINE = 5            # past this, items are counted in the sentence and listed as anchors


def _symbol_anchor(anchor):
    return '::' in anchor


def _join(items):
    items = list(items)
    return ', '.join(items[:-1]) + ' and ' + items[-1] if len(items) > 1 else ''.join(items)


def _req(title, feature, statement, facts, scenario):
    roles = []
    for f in facts:
        for r in f.get('roles') or []:
            if r not in roles:
                roles.append(r)
    return {'title': title, 'feature': feature, 'statement': statement,
            'code': list(dict.fromkeys(f['anchor'] for f in facts if _symbol_anchor(f['anchor']))),
            'sources': list(dict.fromkeys(f['anchor'] for f in facts if not _symbol_anchor(f['anchor']))),
            'roles': roles, 'scenario': scenario, 'facts': [f['id'] for f in facts]}


def _who_key(f):
    return tuple(f.get('roles') or f.get('who') or [])


def _items(things, noun):
    things = list(dict.fromkeys(things))
    if len(things) <= LIST_INLINE:
        return _join(things)
    return 'the %d %s cited below' % (len(things), noun)


def requirements(facts):
    """Requirements (dicts) grouping the facts, in a stable order."""
    out = []
    groups = {}

    def add(key, f):
        groups.setdefault(key, []).append(f)
    for f in facts:
        k, scope, rule = f['kind'], f.get('scope'), f.get('rule')
        if k == 'access' and scope == 'model':
            add(('1access', f.get('model') or f['subject']), f)
        elif k == 'access' and scope == 'record':
            add(('2rule', f['anchor']), f)
        elif k == 'access' and scope == 'field':
            add(('3field', f.get('model') or '', _who_key(f)), f)
        elif k == 'access' and scope == 'route':
            add(('4route', 'public' if f.get('public') else _who_key(f)), f)
        elif k == 'access':
            add(('5' + (scope or 'access'), _who_key(f)), f)
        elif k == 'constraint' and rule in ('required', 'choice', 'foreign'):
            add(('6model', f.get('model') or f['subject']), f)
        elif k == 'constraint' and rule == 'validation':
            add(('7validation', f['anchor']), f)
        elif k == 'constraint':
            add(('8' + rule, f['id']), f)
        elif k == 'transition':
            add(('9lifecycle', f.get('model') or f['subject'], f['field']), f)
        elif k == 'schedule':
            add(('9schedule', f['id']), f)
    for key in sorted(groups, key=lambda k: tuple(str(x) for x in k)):
        fs = groups[key]
        kind, f0 = key[0][1:], fs[0]
        who = _who(f0.get('who'), f0.get('roles'))
        if kind == 'access':
            model = f0.get('model') or f0['subject']
            by_ops = {}
            for f in fs:
                by_ops.setdefault(tuple(f['operations']), []).append(f)
            parts = ['%s %s' % (_join(_who(f.get('who'), f.get('roles')) for f in same), _ops(list(ops)))
                     for ops, same in by_ops.items()]
            out.append(_req('Access rights on `%s`' % model, 'access',
                            'let %s `%s` records' % ('; '.join(parts) if len(parts) > 2 else _join(parts), model), fs,
                            ('Granted operations', 'a user who is %s' % who,
                             'they %s `%s` records' % (_ops(f0['operations']), model),
                             'the operation is allowed')))
        elif kind == 'rule':
            name = f0['anchor'].split('::')[-1]
            out.append(_req('Record rule `%s`' % name, 'access', text_of(f0), fs,
                            ('Records outside the rule', 'a user who is %s' % who,
                             'they %s %s' % (_ops(f0['operations']), f0['subject']),
                             'only records where `%s` are reached' % f0.get('condition')
                             if f0.get('condition') else 'the rule applies')))
        elif kind == 'field':
            names = ['`%s`' % (f.get('fields') or ['?'])[0] for f in fs]
            model = f0.get('model', '')
            out.append(_req('Fields of `%s` reserved to %s' % (model, who), 'access',
                            'refuse to let anyone but %s read or write %s of `%s`' % (
                                who, _items(names, 'fields'), model), fs,
                            ('Another user', 'a user who is not %s' % who,
                             'they open a `%s` record' % model, 'the fields %s are neither shown nor written'
                             % _join(names[:LIST_INLINE]))))
        elif kind == 'route':
            routes = [f['subject'].replace('the route ', '') for f in fs]
            if key[1] == 'public':
                out.append(_req('Routes open without authentication', 'access',
                                'let anyone, signed in or not, call %s' % _items(routes, 'routes'), fs,
                                ('Anonymous call', 'a visitor who is not signed in',
                                 'they call %s' % routes[0], 'the route answers')))
            else:
                out.append(_req('Routes reserved to %s' % who, 'access',
                                'let only %s call %s' % (who, _items(routes, 'routes')), fs,
                                ('Another user', 'a signed-in user who is not %s' % who,
                                 'they call %s' % routes[0], 'the call is refused')))
        elif kind in ('menu', 'button'):
            things = [f['subject'] for f in fs]
            noun = 'menus' if kind == 'menu' else 'buttons'
            out.append(_req('%s reserved to %s' % (noun.capitalize(), who), 'access',
                            'show %s only to %s' % (_items(things, noun), who), fs,
                            ('Another user', 'a user who is not %s' % who,
                             'they open the screen', '%s is not shown' % things[0])))
        elif kind == 'model':
            model = f0.get('model') or f0['subject']
            req = [x for f in fs if f['rule'] == 'required' for x in f.get('fields') or []]
            parts = []
            if req:
                parts.append('require %s on every `%s` record' % (_items(['`%s`' % x for x in req], 'fields'), model))
            for f in fs:
                if f['rule'] == 'choice':
                    parts.append('accept for `%s` only %s' % ((f.get('fields') or ['?'])[0], f.get('detail')))
            links = ['`%s` to %s' % ((f.get('fields') or ['?'])[0], f.get('detail')) for f in fs if f['rule'] == 'foreign']
            if links:
                parts.append('link %s' % _items(links, 'links'))
            first = fs[0]
            out.append(_req('Data model of `%s`' % model, 'data model', '; '.join(parts), fs,
                            ('Incomplete or invalid record', 'a `%s` record' % model,
                             'it is saved without `%s`' % first['fields'][0] if first['rule'] == 'required'
                             and first.get('fields') else 'it is saved with a value outside the model',
                             'the save is refused')))
        elif kind == 'validation':
            owner = f0['anchor'].split('::')[-1]
            rules = ['`%s` satisfies `%s`' % (f['fields'][0], f.get('detail')) for f in fs]
            # the file tells homonyms apart (many Livewire components have an Edit.save)
            out.append(_req('Input checked by `%s`' % f0['anchor'], 'validation',
                            'accept input in `%s` only when %s' % (owner, _items(rules, 'rules')), fs,
                            ('Invalid input', 'a form handled by `%s`' % owner,
                             'it is sent with `%s` breaking `%s`' % (f0['fields'][0], f0.get('detail')),
                             'the input is refused with a message on the field')))
        elif kind == 'unique':
            out.append(_req('Unique %s of %s' % (', '.join('`%s`' % x for x in f0.get('fields') or []),
                                                 f0['subject']), 'data model', text_of(f0), fs,
                            ('Duplicate', 'an existing record', 'another one is saved with the same %s'
                             % ', '.join('`%s`' % x for x in f0.get('fields') or []), 'the save is refused')))
        elif kind == 'check':
            label = f0.get('message') or f0['anchor'].split('::')[-1]
            out.append(_req('Check: %s' % label.rstrip('.'), 'data model', text_of(f0), fs,
                            ('Failing record', f0['subject'], 'it is saved failing the check',
                             'the save is refused%s' % (' with "%s"' % f0['message'] if f0.get('message') else ''))))
        elif kind == 'lifecycle':
            model, field = key[1], key[2]
            by_method = {}
            for f in fs:
                by_method.setdefault(f['by'], []).append('`%s`' % f['value'])
            moves = ['to %s in %s' % (' or '.join(v), m) for m, v in by_method.items()]
            out.append(_req('Lifecycle of `%s` of `%s`' % (field, model), 'lifecycle',
                            'set `%s` of a `%s` record %s' % (field, model, _items(moves, 'methods')), fs,
                            ('State change', 'a `%s` record' % model, '%s runs' % f0['by'],
                             '`%s` is `%s`' % (field, f0['value']))))
        elif kind == 'schedule':
            out.append(_req('Scheduled: %s' % f0['target'].replace('`', '')[:80], 'schedule', text_of(f0), fs,
                            ('Scheduled run', 'the scheduler is running', 'the time comes (%s)' % (
                                f0.get('when') or 'on a schedule'), '%s runs' % f0['target'])))
    seen = {}
    for r in out:                       # titles are the id key: keep them unique
        n = seen.get(r['title'], 0)
        seen[r['title']] = n + 1
        if n:
            r['title'] += ' (%d)' % (n + 1)
    return out


def previous_ids(path):
    """{title: id} of the spec.md written before, to keep ids stable."""
    if not os.path.exists(path):
        return {}
    return {r['title']: r['id'] for r in sl.parse_spec(path) if r.get('id')}


def render_spec(unit, reqs, ids=None, product=None):
    ids = dict(ids or {})
    used = {int(i.rsplit('.', 1)[1]) for i in ids.values()}
    nxt = max(used or {0}) + 1
    out = ['---', 'id: cap.%s.%s' % (unit, CAP), 'type: capability', 'module: %s' % unit] + (
          ['product: %s' % product] if product else []) + [
          'title: "Declared rules"',
          'description: "Rules the code declares: access rights, data model, lifecycles, schedules."',
          'status: draft', 'scope:', '  in: ["access rights", "data model", "lifecycles", "schedules"]',
          '  out: ["behaviour computed in methods: see the other capabilities"]', '---',
          '# Declared rules', '', '## Purpose', '',
          'Written by `diloom declared` from what the code declares, without a model. '
          'Regenerated from the code: edit the code, or copy a rule into another capability '
          'before changing its wording.', '', '## Requirements', '']
    for r in reqs:
        rid = ids.get(r['title'])
        if not rid:
            rid = '%s.%s.%03d' % (unit, CAP, nxt)
            nxt += 1
        out += ['### Requirement: %s' % r['title'], '`%s` · **assumed** · %s' % (rid, r['feature']), '',
                'The system SHALL %s.' % r['statement'], '']
        if r['code']:
            out.append('- Code: ' + ', '.join('`%s`' % k for k in r['code']))
        if r['sources']:
            out.append('- Source: ' + ', '.join(r['sources']))
        if r['roles']:
            out.append('- Roles: ' + ', '.join('`%s`' % x for x in r['roles']))
        name, given, when, then = r['scenario']
        out += ['', '#### Scenario: %s' % name, '- **GIVEN** %s' % given, '- **WHEN** %s' % when,
                '- **THEN** %s' % then, '']
    return '\n'.join(out) + '\n'


def write_spec(project, unit, facts, overwrite=False):
    """Write openspec/specs/<unit>/declared/spec.md, unless a person edited the
    one written before: then spec.extracted.md. Returns (requirements, file
    written) or (0, None) when the unit declares nothing."""
    import pipeline
    reqs = requirements(facts)
    folder = project.openspec('specs', unit, CAP)
    md_path = os.path.join(folder, 'spec.md')
    mark = project.openspec('specs', unit, '_bundle', '_declared.emitted')
    if not reqs:
        return 0, None
    md = render_spec(unit, reqs, previous_ids(md_path))   # no product: a unit may serve several
    current = pipeline._file_sha(md_path)
    emitted = None
    if os.path.exists(mark):
        with open(mark, encoding='utf-8') as fh:
            emitted = fh.read().strip()
    edited = current is not None and current not in (emitted, pipeline._sha(md))
    target = os.path.join(folder, pipeline.EXTRACTED) if edited and not overwrite else md_path
    os.makedirs(folder, exist_ok=True)
    with open(target, 'w', encoding='utf-8') as fh:
        fh.write(md)
    if target == md_path:
        os.makedirs(os.path.dirname(mark), exist_ok=True)
        with open(mark, 'w') as fh:
            fh.write(pipeline._sha(md) + '\n')
        if os.path.exists(os.path.join(folder, pipeline.EXTRACTED)):
            os.remove(os.path.join(folder, pipeline.EXTRACTED))
    return len(reqs), os.path.basename(target)


# ---------------------------------------------------------------------------
# entry point
# ---------------------------------------------------------------------------

def build(project, unit):
    import entries as en
    symbols = sl.module_symbols(project.code_root, unit)
    grants, free = load_roles(project)
    if project.profile == 'odoo':
        facts = odoo_facts(project, unit, symbols, grants, free)
    elif project.profile == 'laravel':
        facts = laravel_facts(project, unit, symbols, grants, free, en.load_pack('laravel'))
    elif project.profile == 'fastapi':
        facts = fastapi_facts(project, unit, symbols, grants, free, en.load_pack('fastapi'))
    elif project.profile == 'django':
        import django_profile           # routes, models and serializers (profiles.django.005)
        facts = django_profile.declared_facts(project, unit, symbols, grants)
    else:
        facts = []
    seen, out = set(), []
    for f in facts:
        if f['id'] in seen:
            continue
        seen.add(f['id'])
        f['text'] = 'The system SHALL %s.' % text_of(f)
        out.append(f)
    return out


def render_md(unit, facts):
    by_kind = {}
    for f in facts:
        by_kind.setdefault(f['kind'], []).append(f)
    lines = ['# Declared rules of `%s`' % unit, '',
             'Read from the code without a model (`diloom declared`). %d facts.' % len(facts), '']
    for kind in ('access', 'constraint', 'schedule', 'transition'):
        items = by_kind.get(kind) or []
        if not items:
            continue
        lines += ['## %s (%d)' % (kind, len(items)), '']
        for f in items:
            roles = ' · roles %s' % ', '.join(f['roles']) if f.get('roles') else ''
            lines.append('- %s `%s`%s' % (f['text'], f['anchor'], roles))
        lines.append('')
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('unit', nargs='?')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    parser.add_argument('--all', action='store_true', help='every unit')
    parser.add_argument('--json', action='store_true', help='print the facts as JSON')
    parser.add_argument('--overwrite', action='store_true',
                        help='replace declared/spec.md even when it was edited by hand')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    units = project.all_units() if args.all or not args.unit else [args.unit]
    total = {}
    for unit in units:
        facts = build(project, unit)
        if args.json:
            print(json.dumps(facts, indent=1, ensure_ascii=False))
            continue
        out = project.openspec('specs', unit)
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, '_declared.json'), 'w', encoding='utf-8') as fh:
            json.dump(facts, fh, indent=1, ensure_ascii=False)
        with open(os.path.join(out, '_declared.md'), 'w', encoding='utf-8') as fh:
            fh.write(render_md(unit, facts) + '\n')
        n, written = write_spec(project, unit, facts, args.overwrite)
        counts = {}
        for f in facts:
            counts[f['kind']] = counts.get(f['kind'], 0) + 1
            total[f['kind']] = total.get(f['kind'], 0) + 1
        if len(units) == 1 or facts:
            print('%-32s %s%s' % (unit, ', '.join('%s %d' % kv for kv in sorted(counts.items())) or 'none',
                                  ' -> %d requirements in %s/%s' % (n, CAP, written) if n else ''))
    if len(units) > 1 and not args.json:
        print('total: %s' % ', '.join('%s %d' % kv for kv in sorted(total.items())))
    return 0


if __name__ == '__main__':
    sys.exit(main())
