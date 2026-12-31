#!/usr/bin/env python3
"""diloom bundle: bounded extraction, one self-contained request per capability.

    diloom bundle <unit> [--max-chars N] [--repo CODE] [--spec-root SPECS]

Instead of an agent exploring the code base, the unit is cut into capability
groups (the skeleton's grouping) and each group becomes ONE request holding
everything the model needs and nothing else:

- the output format and the rules (statuses, anchors, suspects);
- the role ids and the requirement id prefix;
- the entry-point sheet lines and the skeleton section of the group;
- the full source of the group's files, the bodies of the methods they call in
  other files, and the views their components render.

Requests are written to openspec/specs/<unit>/_bundle/<capability>.md. Each one
is answered by one model call that writes openspec/specs/<unit>/<capability>/spec.md;
`check` follows, and only failing files get a repair call. Tokens are bounded
by the code read once plus the output.

Runs are incremental: a capability whose request is the same as the one its
spec.yml answered is not asked again (`--force` to ask anyway), and a spec.md
edited by hand is never overwritten: the new extraction goes to
spec.extracted.md (`--overwrite` to replace it). `--adopt` records the current
requests for answers made before this cache existed.
"""
import argparse
import collections
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import declared as dc  # noqa: E402
import django_profile  # noqa: E402
import entries as en  # noqa: E402
import spec_lib as sl  # noqa: E402
import stated  # noqa: E402
import style  # noqa: E402

RULES_MD = """You write ONE OpenSpec capability file, reverse-engineered from the code below.
Describe what the code DOES (not what it should do). Write in {language}.

Output: only the file content, starting with the YAML front matter:
---
id: cap.{unit}.{cap}
type: capability
module: {unit}
title: "<short title>"
description: "<one sentence>"
status: draft
scope:
  in: ["<item>", ...]
  out: ["<item>", ...]
---
# <title>

## Purpose
<2-4 sentences>

## Requirements

### Requirement: <the rule, in 3-8 words, as a sentence>
`{unit}.{cap}.001` · **assumed** · <feature, a few words>

[When <condition>,] the system SHALL <one observable response, 40 words at most>.

- Code: `<full key>`, `<full key>`  (full keys exactly as in the `### key` headers, e.g. `app/Livewire/X/Edit.php::Edit.save`)
- Tests: `<test key>` (only when a test in the inventory exercises it; else omit the line)
- Stated: `<one of the Code keys>` · `<the code fragment that writes the rule, copied exactly>` (omit when the rule is inferred)
- Roles: role.<id>, ...
- Suspect: <bug or security issue, with file:line> (only when you saw it in the code below)
- Contradiction: <with status contradictory only: what the code does and what the test or doc says instead>

#### Scenario: <name>
- **GIVEN** <state>
- **WHEN** <action>
- **THEN** <observable result>

Rules:
- One requirement per business rule (state change, validation, computation, message,
  access rule), not per method. Usually 3 to 12 requirements. Numbers 001, 002, ...
- Anchors: only keys listed in "Anchors you may cite" (copy them exactly, in backticks).
  Every entry point of the group should be cited by at least one requirement.
- Status: `assumed` unless a test shown below states the rule (`confirmed`); `contradictory`
  when a test or doc shown below says otherwise than the code, explained on a Contradiction
  line (a test that cannot pass, a doc describing another flow). Not a Suspect line: a
  Suspect says the code looks wrong, a Contradiction says the sources disagree.
- Roles: only these ids: {roles}.
- Suspect candidates in the skeleton are hints computed by a program: keep one only
  after checking it in the code shown (a guard may exist; a field may be harmless);
  add the bugs you see. Security first: unchecked permissions (only hidden in the view),
  client-chosen ids, raw SQL, paths, unescaped output, uploads, secrets, public routes.
- Stated: """ + stated.RULE.replace('{', '{{').replace('}', '}}') + """.
- Quote YAML values containing ": ". No text before or after the file.

""" + style.RULES.replace('{', '{{').replace('}', '}}') + '\n'



RULES = """You describe ONE capability of the code below, reverse-engineered: what the code
DOES, not what it should do. Write in {language}. Answer with YAML only, no prose, no fences:

title: <short title>
description: <one sentence>
purpose: <2-4 sentences>
scope_in: [<item>, ...]
scope_out: [<item>, ...]
requirements:
  - name: <the rule, in 3-8 words, as a sentence>
    feature: <a few words>
    status: assumed            # confirmed only if a test shown below states the rule;
                               # contradictory if a test or doc below says otherwise
    shall: <one observable response, completing "[When <condition>,] the system SHALL ...", 40 words at most>
    code: [<n>, <n>]           # numbers of the [n] headers of the code below
    tests: [<n>]               # optional, [n] of a test below
    stated: [<n>, "<code>"]    # optional: [n] of `code` and the fragment of it, copied exactly, that
                               # writes the rule (one line); omit when the rule is inferred
    roles: [<id>, ...]         # among: {roles}
    suspect: [<issue with file:line>]   # optional: the code looks wrong
    contradiction: [<what disagrees>]   # with status contradictory only: code vs tests/docs
    scenarios:                 # at least one per requirement
      - [<name>, <given>, <when>, <then>]

Rules:
- One requirement per business rule (state change, validation, computation, message,
  access rule), not per method; usually 3 to 12. Every entry point should be in some `code`.
- Suspect candidates in the skeleton are computed hints: keep one only after checking the
  code shown (a guard may exist; a field may be harmless); add the bugs you see. Security
  first: permissions only hidden in the view, client-chosen ids, raw SQL, paths, unescaped
  output, uploads, secrets, public routes.
- Quote strings containing ": " or starting with a special character.

""" + style.RULES.replace('{', '{{').replace('}', '}}') + '\n'



def statement(shall):
    """The statement from a model's `shall`: the response alone ("refuse ...") or
    a whole sentence with its condition ("When ..., the system SHALL ...")."""
    shall = str(shall or '').strip().rstrip('.')
    if re.search(r'\bSHALL\b', shall) and not re.match(r'(?i)(the system\s+)?shall\s', shall):
        return shall[0].upper() + shall[1:] + '.'
    return 'The system SHALL %s.' % re.sub(r'^(?:the system\s+)?shall\s+', '', shall, flags=re.I)


def group_files(data, profile):
    by_cap = collections.defaultdict(list)
    seen = set()
    for e in data['entries']:
        path = e['key'].split('::')[0]
        if path not in seen:
            seen.add(path)
            by_cap[en.capability_of(path, profile)].append(path)
    return by_cap


def views_of(analyzer, path):
    out = []
    for s in analyzer.by_path.get(path, []):
        if s.name.endswith('.render'):
            for v in re.findall(r"view\(\s*['\"]([\w.\-/:]+)['\"]", analyzer.body(s)):
                rel = 'resources/views/%s.blade.php' % v.replace('.', '/')
                if os.path.exists(os.path.join(analyzer.project.code_root, rel)):
                    out.append(rel)
    return out


def read(project, rel):
    try:
        with open(os.path.join(project.code_root, rel), encoding='utf-8', errors='replace') as fh:
            return fh.read()
    except OSError:
        return ''


COMMENT_RE = re.compile(r'^\s*(?://|#(?!\[)|\*|/\*\*?|\*/)')


def compact(text):
    """Code without blank lines and comment-only lines, indentation kept."""
    return '\n'.join(l.rstrip() for l in text.split('\n') if l.strip() and not COMMENT_RE.match(l))


BLADE_KEEP = re.compile(r'wire:|@can|@cannot|@role|\{!!|@if|@elseif|@foreach|<form|<input|<select|'
                        r'<textarea|<button|href=|action=|@livewire|<livewire:|x-on:|@click|\$dispatch')


def blade_digest(text):
    return '\n'.join(l.strip()[:200] for l in text.split('\n') if BLADE_KEEP.search(l))


def numbered(text, start=1):
    return '\n'.join('%4d  %s' % (i, line) for i, line in enumerate(text.split('\n'), start))


def bundle(project, unit, max_chars):
    pack = en.load_pack(project.profile)
    symbols = []
    for u in en.all_units(project):
        symbols += sl.module_symbols(project.code_root, u)
    analyzer = en.Analyzer(project, pack, symbols)
    data_path = project.openspec('specs', unit, '_entries.json')
    if os.path.exists(data_path):
        with open(data_path, encoding='utf-8') as fh:
            data = json.load(fh)
    else:
        data = en.build(project, unit)
    by_key = {s.key: s for s in symbols}
    roles = []
    roles_path = project.openspec('roles.yml')
    if os.path.exists(roles_path):
        with open(roles_path, encoding='utf-8') as fh:
            roles = [r.get('id') for r in (sl.load_yaml(fh.read()) or []) if isinstance(r, dict)]
    # A capability names no product: products list their units (a unit may serve several).
    product = None
    tests = [s for s in symbols if s.kind == 'test']
    out_dir = project.openspec('specs', unit, '_bundle')
    os.makedirs(out_dir, exist_ok=True)
    # the declared rules become their own capability, written without a model; they are not
    # listed in the requests: measured on shop_credits (9 calls), telling the model they were
    # specified cost 4 % more input and saved no output (it writes behaviour, and kept the checks)
    facts = dc.build(project, unit)
    n, written = dc.write_spec(project, unit, facts)
    if n:
        print('declared: %d facts -> %d requirements in %s/%s (no model)' % (len(facts), n, dc.CAP, written))
    stats = []
    groups = group_files(data, project.profile)
    whole, resources = {}, {}
    if pack.get('bundle', {}).get('by_resource'):
        # one request per API resource: its routes, views, serializers, models and the front
        # end calling them, not one per file (profiles.django.008)
        import django_profile
        by_resource = django_profile.resource_groups(analyzer, data)
        routed = {k for g in by_resource.values() for k in g['keys']}
        for cap, paths in list(groups.items()):
            paths[:] = [p for p in paths if any(e['key'] not in routed for e in data['entries']
                                                if e['key'].split('::')[0] == p)]
            if not paths:
                del groups[cap]
        for res, g in by_resource.items():
            name = res if res not in groups else res + '_api'
            groups[name], whole[name], resources[name] = g['paths'], g['whole'], g['keys']

    def own_code(x):
        return (project.unit_of(x.path) == unit and not project.is_test(x.path)
                and x.kind not in ('class', 'field', 'constant', 'template', 'route', 'route_group', 'schedule')
                and x.path.endswith(('.php', '.py', '.ts', '.tsx', '.js', '.jsx')))
    if pack.get('bundle', {}).get('by_feature'):
        # a front end: one request per feature folder, its screens, hooks and client
        # calls together, not one per file (profiles.django.013)
        import django_profile
        entry_files = {e['key'].split('::')[0] for e in data['entries']}
        written = django_profile.written_caps(project, unit)
        features = django_profile.feature_groups(
            {p for p in entry_files if project.unit_of(p) == unit} | {x.path for x in symbols if own_code(x)},
            written)
        # a file whose own request is already written keeps it (profiles.django.016)
        for name, paths in list(features.items()):
            paths[:] = [p for p in paths if name in written or p not in written.get(
                en.capability_of(p, project.profile), ())]
            if not paths:
                del features[name]
        moved = {p for ps in features.values() for p in ps}
        for cap, paths in list(groups.items()):
            if cap in resources:
                continue
            paths[:] = [p for p in paths if p not in moved]
            if not paths:
                del groups[cap]
        for name, paths in features.items():
            groups[name if name not in groups else name + '_feature'] = paths
        # the capabilities still written per file inside a feature: to fold (profiles.django.020)
        folds = django_profile.fold_proposals(project, unit, written)
        if folds:
            print('written per file inside a feature, to fold (diloom fold %s <capability>):' % unit)
            for cap, into in folds.items():
                print('  %s -> %s' % (cap, into))
    covered_files = {p for ps in groups.values() for p in ps}
    leftovers = sorted({x.path for x in symbols if own_code(x) and x.path not in covered_files})
    only = split_big_files(groups, data, by_key, pack)
    only.update(resources)
    entry_groups = set(groups)
    for p in leftovers:
        # e.g. app/States/Offres/... -> states ; kept apart from entry-point groups
        parts = p.split('/')
        if pack.get('bundle', {}).get('leftovers_by_file'):
            name = re.sub(r'[^a-z0-9_]', '_', en.capability_of(p, project.profile).lower())
        else:
            name = re.sub(r'[^a-z0-9_]', '_', (parts[1] if len(parts) > 2 else 'internals').lower())
        groups.setdefault(name + '_internals' if name in entry_groups else name, []).append(p)
    for cap, paths in sorted(groups.items()):
        keep = only.get(cap)            # a big file cut in parts: this part's entry points only
        group = [e for e in data['entries'] if e['key'].split('::')[0] in paths
                 and (keep is None or e['key'] in keep)]
        # anchors: entry points, what they call, other symbols of the files
        sheet = en.render_md({'unit': unit, 'pack': data.get('pack'), 'note': None, 'entries': group})
        sheet = sheet.split('\n', 6)[-1]
        skeleton = en.render_skeleton({'unit': unit, 'entries': group}, {}, project.profile)
        skeleton = '\n'.join(l for l in skeleton.split('\n')[6:]
                             if not l.startswith(('- Code:', '#### Scenario', '- GIVEN', '- WHEN', '- THEN')))
        parts = [RULES.format(language=project.language or 'English', unit=unit, cap=cap,
                              roles=', '.join(roles) or 'role.user'),
                 '# Group `%s` of unit `%s`' % (cap, unit), '',
                 'Code below is cut per symbol: cite a symbol by the number of its `### [n]` header;',
                 'L<n> is the line of its first line in the file (for Suspect file:line).', '',
                 '## Entry points (computed, no model)', sheet, '',
                 '## Skeleton (computed hints)', skeleton, '']
        code = ['## Source of the group']
        budget = max_chars
        cited = set()
        numbers = {}

        def num(key):
            if key not in numbers:
                numbers[key] = len(numbers) + 1
            return numbers[key]
        shown = whole.get(cap, set())      # classes shown whole (the models of a resource)
        for p in paths:
            syms = sorted(analyzer.by_path.get(p, []), key=lambda x: x.start)
            props = [x for x in syms if x.kind in ('livewire_prop', 'field', 'model_attr', 'constant')]
            if props:
                code.append('### `%s` properties: %s' % (p, ', '.join(
                    '%s%s' % (x.name.split('.')[-1], ' (locked)' if '#[Locked]' in ' '.join(
                        x.info.get('attributes', []) or []) else '') for x in props)))
            for x in syms:
                if x.kind in ('class', 'livewire_prop', 'field', 'model_attr', 'constant', 'template') \
                        and x.key not in shown:
                    continue
                if keep is not None and x.key not in keep and x.key not in shown:
                    continue                # another part of the file; its helpers come below
                if any(o.start <= x.start and x.end <= o.end and o is not x
                       for o in syms if o.kind not in ('class', 'livewire_prop', 'field', 'constant')
                       or o.key in shown):
                    continue   # nested in another symbol already shown
                body = compact(analyzer.body(x))
                budget -= len(body)
                cited.add(x.key)
                code += ['### [%d] `%s` · L%d' % (num(x.key), x.key, x.start), body]
        direct, deeper = [], []
        for e in group:
            members = {m.key for m in analyzer.closure(by_key[e['key']])} if e['key'] in by_key else set()
            first = {c.key for c in analyzer.callees(by_key[e['key']])} if e['key'] in by_key else set()
            for k in e['calls']:
                if k in cited or by_key.get(k) is None or (keep is None and by_key[k].path in paths):
                    continue
                (direct if k in first else deeper).append(k)
        direct = list(dict.fromkeys(direct))
        deeper = [k for k in dict.fromkeys(deeper) if k not in direct]
        if pack.get('bundle', {}).get('entries_by_signature'):
            # another group's entry point, or an application factory (its body is every route):
            # specified where it belongs, cited here by its signature only
            others = {e['key'] for e in data['entries']} - {e['key'] for e in group}
            moved = [k for k in direct if k in others or by_key[k].info.get('factory')]
            direct = [k for k in direct if k not in moved]
            deeper = moved + [k for k in deeper if k not in moved]
        if direct or deeper:
            code.append('## Methods called in other files' if keep is None else '## Methods called')
        for k in direct:
            sym = by_key[k]
            lines = compact(analyzer.body(sym)).split('\n')
            body = '\n'.join(lines[:120]) + ('\n… (%d more lines)' % (len(lines) - 120) if len(lines) > 120 else '')
            if budget - len(body) < 0:
                deeper.append(k)
                continue
            budget -= len(body)
            code += ['### [%d] `%s` · L%d' % (num(k), k, sym.start), body]
        own_deep = [k for k in deeper if project.unit_of(by_key[k].path) == unit
                    and not (pack.get('bundle', {}).get('entries_by_signature')
                             and (k in {e['key'] for e in data['entries']} or by_key[k].info.get('factory')))]
        for k in own_deep:
            sym = by_key[k]
            lines = compact(analyzer.body(sym)).split('\n')
            body = '\n'.join(lines[:80]) + ('\n… (%d more lines)' % (len(lines) - 80) if len(lines) > 80 else '')
            if budget - len(body) < 0:
                continue
            budget -= len(body)
            code += ['### [%d] `%s` · L%d (called further down)' % (num(k), k, sym.start), body]
            deeper.remove(k)
        if deeper:
            code.append('Called further down (signature only): ' + '; '.join(
                '[%d] `%s` %s' % (num(k), k, analyzer.body(by_key[k]).split('\n', 1)[0].strip()[:120])
                for k in deeper))
        for p in paths:
            for v in views_of(analyzer, p):
                text = blade_digest(read(project, v))
                if text and budget - len(text) >= 0:
                    budget -= len(text)
                    code += ['### view `%s` (behaviour lines only)' % v, text]
        names = {k.split('::')[1].split('.')[-1] for k in cited | set(direct)}
        related = [t for t in tests if set(t.info.get('calls', [])) & names][:6]
        if related:
            code.append('## Tests that call these names')
            for t in related:
                code += ['### [%d] `%s`' % (num(t.key), t.key), compact(analyzer.body(t))[:3000]]
        text = '\n'.join(parts + code) + '\n'
        with open(os.path.join(out_dir, '%s.map.json' % cap), 'w', encoding='utf-8') as fh:
            json.dump({'unit': unit, 'cap': cap, 'product': product,
                       'anchors': {str(n): k for k, n in numbers.items()}}, fh, indent=0)
        path = os.path.join(out_dir, '%s.md' % cap)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(sl.redact(text))
        stats.append((cap, len(paths), len(group), len(text)))
    return stats


def split_big_files(groups, data, by_key, pack):
    """Cut a file holding many entry points (all routes of an application in one
    module, every command of a CLI) into parts: routes by the first segments of
    their URI, other entry points by the first word of their name after the prefix
    they share. Returns {part: entry keys} and rewrites `groups` in place.
    Only for packs asking for it (`bundle: {split_over: N}`)."""
    spec = pack.get('bundle') or {}
    limit = spec.get('split_over')
    if not limit:
        return {}
    prefixes = sorted((pack.get('http_links') or {}).get('prefixes', []), key=len, reverse=True)
    broad = set(spec.get('broad_segments', ['admin']))
    only = {}
    for cap, paths in list(groups.items()):
        for path in list(paths):
            entries = [e for e in data['entries'] if e['key'].split('::')[0] == path]
            if len(entries) <= limit:
                continue
            names = [e['key'].split('::')[1].split('.')[-1] for e in entries]
            # the prefix most of them share (cmd_ of cmd_import, cmd_user_add...), main aside
            first = collections.Counter(n.split('_')[0] + '_' for n in names if '_' in n).most_common(1)
            shared = first[0][0] if first and first[0][1] > len(names) / 2 else ''
            parts = collections.defaultdict(set)
            for e, name in zip(entries, names):
                sym = by_key.get(e['key'])
                uri = sym.info.get('uri') if sym is not None and isinstance(sym.info, dict) else None
                if uri:
                    for pre in prefixes:
                        if pre and uri.startswith(pre + '/'):
                            uri = uri[len(pre):]
                            break
                    segs = [x for x in uri.split('/') if x and not x.startswith(('{', '<'))]
                    segs = [re.split(r'[.\-]', x)[0] for x in segs] or ['root']
                    word = '_'.join(segs[:2]) if segs[0] in broad and len(segs) > 1 else segs[0]
                else:
                    word = (name[len(shared):] if shared and name.startswith(shared) else name).split('_')[0]
                parts[re.sub(r'[^a-z0-9_]', '_', ('%s_%s' % (cap, word)).lower())].add(e['key'])
            paths.remove(path)
            for part, keys in parts.items():
                groups.setdefault(part, []).append(path)
                only[part] = only.get(part, set()) | keys
        if not paths:
            del groups[cap]
    return only


def fix_anchors(project, unit):
    """Rewrite short anchors (`Class.method`) to full keys when only one symbol
    matches, preferring the unit's own files. Deterministic, no model call."""
    symbols = []
    for u in en.all_units(project):
        symbols += sl.module_symbols(project.code_root, u)
    by_name = collections.defaultdict(list)
    for s in symbols:
        by_name[s.name].append(s)
        by_name[os.path.basename(s.path) + '::' + s.name].append(s)
    keys = {s.key for s in symbols}
    fixed = unresolved = 0
    for path in sl.find_specs(project.code_root):
        if sl.spec_module(path) != unit:
            continue
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        cap = os.path.basename(os.path.dirname(path))

        def repl(m):
            nonlocal fixed, unresolved
            ref = m.group(1)
            if ref in keys or '::' in ref and ref.split('::')[0].count('/'):
                return m.group(0)
            found = by_name.get(ref, [])
            own = [s for s in found if project.unit_of(s.path) == unit]
            group = [s for s in own if en.capability_of(s.path, project.profile) == cap]
            pick = (group if len(group) == 1 else own if len(own) == 1
                    else found if len(found) == 1 else [])
            if pick:
                fixed += 1
                return '`%s`' % pick[0].key
            unresolved += 1
            return m.group(0)

        def line(m):
            return re.sub(r'`([^`]+)`', repl, m.group(0))
        new = re.sub(r'^- (?:Code|Tests):.*$', line, text, flags=re.M)
        if new != text:
            with open(path, 'w', encoding='utf-8') as fh:
                fh.write(new)
    return fixed, unresolved


# ---------------------------------------------------------------------------
# emit: compact YAML answer -> OpenSpec Markdown
# ---------------------------------------------------------------------------

def _q(text):
    text = str(text).replace('"', "'").replace('\n', ' ').strip()
    return '"%s"' % text


def emit_one(answer, mapping, roles_known):
    """Markdown of one capability from the model's YAML and the bundle's map."""
    unit, cap = mapping['unit'], mapping['cap']
    anchors = mapping['anchors']
    title = answer.get('title') or cap.replace('_', ' ').capitalize()
    out = ['---', 'id: cap.%s.%s' % (unit, cap), 'type: capability', 'module: %s' % unit] + (
           []) + [
           'title: %s' % _q(title),
           'description: %s' % _q(answer.get('description') or title), 'status: draft', 'scope:',
           '  in: [%s]' % ', '.join(_q(x) for x in answer.get('scope_in') or []),
           '  out: [%s]' % ', '.join(_q(x) for x in answer.get('scope_out') or []), '---',
           '# %s' % title, '', '## Purpose', '', str(answer.get('purpose') or '').strip(), '',
           '## Requirements', '']
    missing = []
    for i, req in enumerate(answer.get('requirements') or [], 1):
        def keys(nums):
            res = []
            for n in nums or []:
                k = anchors.get(str(n).strip('[] '))
                if k:
                    res.append('`%s`' % k)
                else:
                    missing.append(str(n))
            return res
        status = req.get('status') if req.get('status') in sl.STATUSES else 'assumed'
        out += ['### Requirement: %s' % str(req.get('name') or 'Rule %d' % i).strip(),
                '`%s.%s.%03d` · **%s** · %s' % (unit, cap, i, status, str(req.get('feature') or '').strip()),
                '', statement(req.get('shall')), '']
        code = keys(req.get('code'))
        if code:
            out.append('- Code: ' + ', '.join(code))
        tests = keys(req.get('tests'))
        if tests:
            out.append('- Tests: ' + ', '.join(tests))
        said = req.get('stated')
        if isinstance(said, list) and len(said) == 2 and stated.usable(str(said[1])):
            key = anchors.get(str(said[0]).strip('[] '))
            if key and '`%s`' % key in code:
                out.append('- Stated: `%s` · `%s`' % (key, str(said[1]).strip()))
        roles = []
        for r in req.get('roles') or []:
            rid = r if str(r).startswith('role.') else 'role.%s' % r
            if not roles_known or rid in roles_known:
                roles.append(rid)
        if roles:
            out.append('- Roles: ' + ', '.join('`%s`' % r for r in roles))
        for sus in req.get('suspect') or []:
            out.append('- Suspect: %s' % str(sus).strip())
        for con in req.get('contradiction') or []:
            out.append('- Contradiction: %s' % str(con).strip())
        for sc in req.get('scenarios') or []:
            if isinstance(sc, dict):
                sc = [sc.get('name'), sc.get('given'), sc.get('when'), sc.get('then')]
            sc = (list(sc) + ['', '', '', ''])[:4]
            out += ['', '#### Scenario: %s' % sc[0], '- **GIVEN** %s' % sc[1],
                    '- **WHEN** %s' % sc[2], '- **THEN** %s' % sc[3]]
        out.append('')
    return '\n'.join(out) + '\n', missing


# ---------------------------------------------------------------------------
# extraction cache: a capability is asked again only when its request changed
# ---------------------------------------------------------------------------
#
# The answer <cap>/spec.yml starts with comment lines recording
#   # diloom-request: <hash of the bundle request that produced the answer>
#   # diloom-emitted: <hash of the spec.md written from it>
# The request holds the code of the group, the entry-point sheet, the roles and
# the rules, so an unchanged hash means the model would be asked the same thing:
# the capability is skipped (no tokens). spec.md is rewritten only while its hash
# is the emitted one; once a person edits it, a new extraction goes to
# spec.extracted.md for them to merge (unless --overwrite).

MARK = '# diloom-'
EXTRACTED = 'spec.extracted.md'


def _sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]


def _file_sha(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as fh:
        return _sha(fh.read())


def request_hash(project, unit, cap):
    return _file_sha(project.openspec('specs', unit, '_bundle', '%s.md' % cap))


def read_answer_file(path):
    """(marks, body) of a spec.yml: the diloom header lines and the YAML."""
    marks, body = {}, []
    with open(path, encoding='utf-8') as fh:
        lines = fh.read().split('\n')
    i = 0
    while i < len(lines) and lines[i].startswith(MARK):
        key, _, value = lines[i][len(MARK):].partition(':')
        marks[key.strip()] = value.strip()
        i += 1
    return marks, '\n'.join(lines[i:])


def write_answer_file(path, marks, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    head = ''.join('%s%s: %s\n' % (MARK, k, v) for k, v in sorted(marks.items()) if v)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(head + body.strip() + '\n')


FENCE = re.compile(r'^```\w*\n|\n```\s*$')
FLOW_ITEM = re.compile(r'^(\s*(?:-\s+|[\w-]+:\s+))\[(.*)\]\s*$')


def repair_yaml(raw):
    """The answer with the flow sequences YAML cannot read made readable: an
    item such as `"en cours" is displayed` (a quote that opens a plain text) has
    its straight quotes turned into typographic ones. Lines that parse are kept."""
    import yaml
    out = []
    for line in raw.split('\n'):
        m = FLOW_ITEM.match(line)
        if m:
            try:
                yaml.safe_load('x: [%s]' % m.group(2))
            except yaml.YAMLError:
                body = m.group(2)

                def typographic(q):     # an item quoted whole stays as it is
                    head, tail = body[:q.start()].rstrip(), body[q.end():].lstrip()
                    if (not head or head.endswith(',')) and (not tail or tail.startswith(',')):
                        return q.group(0)
                    return '\u201c%s\u201d' % q.group(1)
                line = '%s[%s]' % (m.group(1), re.sub(r'"([^"\n]*)"', typographic, body))
        out.append(line)
    return '\n'.join(out)


def parse_answer(text):
    """(data, raw) of a model answer: fences dropped, YAML read as written, else
    once repaired (repair_yaml). Raises the YAML error when even that fails."""
    raw = FENCE.sub('', text.strip())
    try:
        return sl.load_yaml(raw) or {}, raw
    except Exception:
        fixed = repair_yaml(raw)
        if fixed == raw:
            raise
        return sl.load_yaml(fixed) or {}, fixed


def readable(path):
    """True when the stored answer at `path` parses (repaired or not)."""
    try:
        parse_answer(read_answer_file(path)[1])
        return True
    except Exception:
        return False


def store_answer(project, unit, cap, text):
    """Write the model's answer with the hash of the request it answers; an
    answer YAML cannot read, even repaired, is kept to look at but without that
    hash, so the next run asks again. Returns True when it was readable."""
    path = os.path.join(django_profile.cap_dir(project, unit, cap), 'spec.yml')
    marks = read_answer_file(path)[0] if os.path.exists(path) else {}
    try:
        raw, ok = parse_answer(text)[1], True
    except Exception:
        raw, ok = FENCE.sub('', text.strip()), False
    marks['request'] = request_hash(project, unit, cap) if ok else ''
    write_answer_file(path, marks, raw)
    return ok


def stale(project, unit, caps, force=False):
    """The capabilities whose request differs from the one their answer was
    made for, or whose answer cannot be read."""
    out = []
    for cap in caps:
        path = os.path.join(django_profile.cap_dir(project, unit, cap), 'spec.yml')
        if force or not os.path.exists(path) or \
                read_answer_file(path)[0].get('request') != request_hash(project, unit, cap) or \
                not readable(path):     # an unreadable answer is never up to date
            out.append(cap)
    return out


def adopt(project, unit, caps):
    """Record the current requests as answered by the spec.yml already there,
    without asking the model: for specs extracted before the cache existed,
    when the code has not changed since. spec.md stays protected."""
    done = []
    for cap in caps:
        path = os.path.join(django_profile.cap_dir(project, unit, cap), 'spec.yml')
        if os.path.exists(path):
            marks, body = read_answer_file(path)
            marks['request'] = request_hash(project, unit, cap)
            write_answer_file(path, marks, body)
            done.append(cap)
    return done


def emit(project, unit, caps=None, overwrite=False):
    """Expand <cap>/spec.yml answers of the unit into <cap>/spec.md (all of
    them, or only `caps`). Returns (cap, requirements, answer chars, unknown
    anchors, file written)."""
    bundle_dir = project.openspec('specs', unit, '_bundle')
    roles_known = set()
    if os.path.exists(project.openspec('roles.yml')):
        with open(project.openspec('roles.yml'), encoding='utf-8') as fh:
            roles_known = {r.get('id') for r in (sl.load_yaml(fh.read()) or []) if isinstance(r, dict)}
    done = []
    for name in sorted(os.listdir(bundle_dir)):
        if not name.endswith('.map.json') or name.startswith('_'):
            continue                    # _verify.map.json: the gate's, not a capability
        with open(os.path.join(bundle_dir, name), encoding='utf-8') as fh:
            mapping = json.load(fh)
        if not isinstance(mapping, dict) or 'cap' not in mapping:
            continue
        if caps is not None and mapping['cap'] not in caps:
            continue
        folder = django_profile.cap_dir(project, unit, mapping['cap'])
        ans_path = os.path.join(folder, 'spec.yml')
        if not os.path.exists(ans_path):
            continue
        marks, raw = read_answer_file(ans_path)
        try:
            answer, raw = parse_answer(raw)
        except Exception as exc:            # left for the next run to ask again (stale)
            done.append((mapping['cap'], 0, len(raw), [], 'unreadable: %s' % str(exc).split('\n')[0]))
            continue
        md, missing = emit_one(answer, mapping, roles_known)
        md_path = os.path.join(folder, 'spec.md')
        current = _file_sha(md_path)
        edited = current is not None and current != marks.get('emitted') and current != _sha(md)
        target = os.path.join(os.path.dirname(md_path), EXTRACTED) if edited and not overwrite else md_path
        with open(target, 'w', encoding='utf-8') as fh:
            fh.write(md)
        if target == md_path:
            marks['emitted'] = _sha(md)
            write_answer_file(ans_path, marks, raw)
            stale_copy = os.path.join(os.path.dirname(md_path), EXTRACTED)
            if os.path.exists(stale_copy):
                os.remove(stale_copy)
        done.append((mapping['cap'], len(answer.get('requirements') or []), len(raw), missing,
                     os.path.basename(target)))
    return done


def print_emitted(done, indent='  '):
    for cap, n, _size, missing, written in done:
        print('%s%-24s %3d requirements%s%s' % (
            indent, cap, n, ', unknown anchors ' + ' '.join(missing[:6]) if missing else '',
            '' if written == 'spec.md' else
            ' -> answer %s (asked again on the next run)' % written if written.startswith('unreadable') else
            ' -> %s (spec.md was edited by hand: merge it, or --overwrite)' % written))


# ---------------------------------------------------------------------------
# gate: risky entry points the spec does not mention
# ---------------------------------------------------------------------------

def risky(entry):
    effectful = bool(set(entry['effects']) & {'write', 'send', 'file', 'external', 'job'})
    if entry['public'] and (effectful or entry['signals']):
        return 'public, %s' % (', '.join(entry['effects'] + entry['signals']) or 'no guard')
    if effectful and entry['guard'] in ('none', 'template-only') and (
            entry['identifiers'] or entry['reads_request']):
        return '%s guard, client %s, %s' % (entry['guard'], ', '.join(entry['identifiers']) or 'request',
                                             ', '.join(entry['effects']))
    if entry['signals'] and set(entry['signals']) & {'raw-sql-concat', 'request-to-file-path',
                                                      'shell-command', 'sql-formatted', 'eval-like',
                                                      'client-extension-kept', 'loose-secret-compare'}:
        return 'signals ' + ', '.join(entry['signals'])
    return ''


def gate(project, unit, max_chars=120_000):
    """Risky entry points no Suspect line mentions, and one verification request."""
    with open(project.openspec('specs', unit, '_entries.json'), encoding='utf-8') as fh:
        data = json.load(fh)
    text = ''
    for path in sl.find_specs(project.code_root):
        if sl.spec_module(path) == unit:
            with open(path, encoding='utf-8') as fh:
                text += fh.read()
    suspects = '\n'.join(l for l in text.split('\n') if l.startswith('- Suspect:'))
    open_items = []
    for e in data['entries']:
        why = risky(e)
        if not why:
            continue
        path, name = e['key'].split('::')
        method = name.split('.')[-1]
        base = os.path.basename(path)
        route = (e.get('route') or '').split(' ')[-1]
        lo, hi = e['lines']
        by_line = any(lo <= int(a) <= hi or (b and int(a) <= hi and int(b) >= lo)
                      for a, b in re.findall(re.escape(base) + r':L?(\d+)(?:-L?(\d+))?', suspects))
        mentioned = by_line or (base in suspects and method in suspects) or (route and route in suspects)
        if not mentioned:
            open_items.append((e, why))
    pack = en.load_pack(project.profile)
    symbols = []
    for u in en.all_units(project):
        symbols += sl.module_symbols(project.code_root, u)
    analyzer = en.Analyzer(project, pack, symbols)
    by_key = {s.key: s for s in symbols}
    parts = ['You review entry points of the unit `%s` that a program flagged as risky and the '
             'specification does not discuss. For each, read its code and answer whether there is a '
             'real issue. Answer with YAML only:' % unit, '',
             'findings:', '  - entry: <n>', '    issue: <one sentence with file:line, or "none">', '',
             'Be strict: "none" when a guard exists elsewhere in the code shown, when the value is '
             'harmless, or when the behaviour is intended.', '']
    budget = max_chars
    numbers = {}
    for i, (e, why) in enumerate(open_items, 1):
        numbers[str(i)] = e['key']
        parts += ['## [%d] `%s` (%s) · flagged: %s' % (i, e['key'], e['kind'], why)]
        for k in [e['key']] + e['calls'][:6]:
            sym = by_key.get(k)
            if sym is None:
                continue
            lines = compact(analyzer.body(sym)).split('\n')
            body = '\n'.join(lines[:80]) + ('\n… (%d more lines)' % (len(lines) - 80) if len(lines) > 80 else '')
            if budget - len(body) < 0:
                break
            budget -= len(body)
            parts += ['### `%s` · L%d' % (k, sym.start), body]
        parts.append('')
    out_dir = project.openspec('specs', unit, '_bundle')
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, '_verify.md'), 'w', encoding='utf-8') as fh:
        fh.write(sl.redact('\n'.join(parts) + '\n'))
    with open(os.path.join(out_dir, '_verify.map.json'), 'w', encoding='utf-8') as fh:
        json.dump(numbers, fh, indent=0)
    return open_items


def _follow_emitted(md_path, before):
    """The emitted mark of the spec.yml beside `md_path` moved to its new text
    when it was the emitted one: lines the tool adds itself (Suspect) are not an
    edit by hand, and the next extraction still rewrites spec.md."""
    ans_path = os.path.join(os.path.dirname(md_path), 'spec.yml')
    if os.path.basename(md_path) != 'spec.md' or not os.path.exists(ans_path):
        return
    marks, body = read_answer_file(ans_path)
    if marks.get('emitted') == before:
        marks['emitted'] = _file_sha(md_path)
        write_answer_file(ans_path, marks, body)


def merge_verified(project, unit):
    """Append confirmed findings of _verify answer as Suspect lines to the
    requirement anchoring the entry point (else to the first requirement of
    the capability holding its file)."""
    out_dir = project.openspec('specs', unit, '_bundle')
    with open(os.path.join(out_dir, '_verify.map.json'), encoding='utf-8') as fh:
        numbers = json.load(fh)
    with open(os.path.join(out_dir, '_verify.yml'), encoding='utf-8') as fh:
        raw = re.sub(r'^```\w*\n|\n```\s*$', '', fh.read().strip())
    answer = sl.load_yaml(raw) or {}
    added = 0
    specs = [p for p in sl.find_specs(project.code_root) if sl.spec_module(p) == unit]
    for f in answer.get('findings') or []:
        key = numbers.get(str(f.get('entry')))
        issue = str(f.get('issue') or '').strip()
        if not key or not issue or issue.lower().startswith('none'):
            continue
        target = None
        for path in specs:
            with open(path, encoding='utf-8') as fh:
                lines = fh.read().split('\n')
            for i, line in enumerate(lines):
                if line.startswith('- Code:') and '`%s`' % key in line:
                    target = (path, lines, i)
                    break
            if target:
                break
        if target is None:
            continue
        path, lines, i = target
        before = _sha('\n'.join(lines))
        lines.insert(i + 1, '- Suspect: %s (found by the gate review)' % issue)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write('\n'.join(lines))
        _follow_emitted(path, before)
        added += 1
    return added


# ---------------------------------------------------------------------------
# run: the whole bounded extraction with the configured provider
# ---------------------------------------------------------------------------

SYSTEM = 'You reverse-engineer functional specifications from code. Follow the request exactly.'


def _answer(label, request, retries=2, task='extract'):
    """Ask, check the YAML parses (repaired if need be), ask again with the
    parse error, twice at most."""
    text = sl.ask_text(SYSTEM, request, label=label, task=task)
    for _ in range(retries):
        try:
            return parse_answer(text)[1]
        except Exception as exc:  # pragma: no cover - depends on the model
            text = sl.ask_text(SYSTEM, request + '\n\nYour previous answer was not valid YAML (%s). '
                               'Answer again, YAML only.' % exc, label=label + ':retry', task=task)
    return re.sub(r'^```\w*\n|\n```\s*$', '', text.strip())


def refresh_entries(project, unit):
    """Entry-point sheet of the unit from the current code (the requests,
    and so the cache keys, are built from it)."""
    en.main(['entries', unit, '--repo', project.code_root, '--spec-root', project.spec_root])


def run(project, unit, max_chars, jobs, verify, force=False, overwrite=False):
    import concurrent.futures
    import time
    started = time.time()
    log_start = 0
    if os.path.exists(sl.usage_log_path()):
        with open(sl.usage_log_path(), encoding='utf-8') as fh:
            log_start = sum(1 for _ in fh)
    conf = sl.llm_config('extract')
    if not sl.llm_available():
        raise SystemExit('no model provider available (see `diloom bundle --help`)')
    print('provider %s, model %s' % (conf['provider'], conf['model']))
    refresh_entries(project, unit)
    stats = bundle(project, unit, max_chars)
    out_dir = project.openspec('specs', unit, '_bundle')
    caps = stale(project, unit, [c for c, *_ in stats], force)
    print('%d of %d capabilities to extract, %d up to date' % (len(caps), len(stats), len(stats) - len(caps)))

    def one(cap):
        with open(os.path.join(out_dir, '%s.md' % cap), encoding='utf-8') as fh:
            request = fh.read()
        store_answer(project, unit, cap, _answer('%s:%s' % (unit, cap), request))
        return cap
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        for cap in pool.map(one, caps):
            print('  answered', cap)
    print_emitted(emit(project, unit, caps, overwrite))
    import extract_specs
    code = extract_specs.main(['--repo', project.code_root, '--spec-root', project.spec_root, 'check', unit])
    if verify and caps:
        items = gate(project, unit)
        print('gate: %d risky entry points not discussed' % len(items))
        if items:
            with open(os.path.join(out_dir, '_verify.md'), encoding='utf-8') as fh:
                answer = _answer('%s:verify' % unit, fh.read(), task='verify')
            with open(os.path.join(out_dir, '_verify.yml'), 'w', encoding='utf-8') as fh:
                fh.write(answer + '\n')
            print('gate: %d findings added' % merge_verified(project, unit))
    extract_specs.main(['--repo', project.code_root, '--spec-root', project.spec_root, 'report', unit])
    # usage of this run
    tot = collections.Counter()
    cost = 0.0
    with open(sl.usage_log_path(), encoding='utf-8') as fh:
        for i, line in enumerate(fh):
            if i < log_start:
                continue
            rec = json.loads(line)
            if not str(rec.get('label', '')).startswith(unit + ':'):
                continue
            u = rec.get('usage') or {}
            tot['calls'] += 1
            for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens',
                      'output_tokens', 'prompt_tokens', 'completion_tokens'):
                tot[k] += u.get(k) or 0
            cost += rec.get('cost_usd') or 0
    print('usage: %s%s; %.0f s' % (', '.join('%s %d' % kv for kv in tot.items()),
                                    '; list price %.2f USD' % cost if cost else '', time.time() - started))
    return code


# ---------------------------------------------------------------------------
# delegated extraction: the coding assistant answers the requests
# ---------------------------------------------------------------------------

def delegate_extraction(project, unit, max_chars, force=False):
    import delegate
    refresh_entries(project, unit)
    stats = bundle(project, unit, max_chars)
    out_dir = project.openspec('specs', unit, '_bundle')
    caps = stale(project, unit, [c for c, *_ in stats], force)
    step = 'extract-' + unit
    if not caps:
        delegate.clear(project, step)
        print('all %d capabilities of %s are up to date: nothing to ask '
              '(--force to extract them again)' % (len(stats), unit))
        return 0
    items = []
    for cap in caps:
        with open(os.path.join(out_dir, '%s.md' % cap), encoding='utf-8') as fh:
            items.append(delegate.write_request(project, step, cap, fh.read(), 'yml', 'extract'))
    collect = 'diloom bundle %s --collect' % unit
    delegate.register(project, step, items, collect,
                      'one YAML answer per capability of unit %s' % unit)
    print('%d request(s) written, %d capabilities up to date (about %dk tokens to read); '
          'see `diloom next`, then run: %s' % (
              len(items), len(stats) - len(caps), sum(x[3] for x in stats if x[0] in caps) // 3500, collect))
    return 0


def _strip(text):
    return re.sub(r'^```\w*\n|\n```\s*$', '', text.strip()) + '\n'


def collect_extraction(project, unit, overwrite=False):
    import delegate
    import extract_specs
    pending = {s['step']: s for s in delegate.status(project)}
    step, vstep = 'extract-' + unit, 'verify-' + unit
    data = delegate._load(project)
    if step in data:
        missing, got = [], []
        for item in data[step]['items']:
            if not delegate.answered(project, item):
                item = django_profile.former_answer(project, item) or item
            if not delegate.answered(project, item):
                missing.append(item['id'])
                continue
            store_answer(project, unit, item['id'], delegate.read_answer(project, item))
            got.append(item['id'])
        if missing:
            print('not answered yet: %s (collecting the others)' % ', '.join(missing))
        print_emitted(emit(project, unit, got, overwrite))
        extract_specs.main(['--repo', project.code_root, '--spec-root', project.spec_root, 'check', unit])
        if not missing:
            delegate.clear(project, step)
        items = gate(project, unit)
        print('gate: %d risky entry points not discussed' % len(items))
        if items:
            with open(project.openspec('specs', unit, '_bundle', '_verify.md'), encoding='utf-8') as fh:
                req = delegate.write_request(project, vstep, 'verify', fh.read(), 'yml', 'verify')
            collect = 'diloom bundle %s --collect' % unit
            delegate.register(project, vstep, [req], collect, 'review of risky entry points')
            print('1 verification request written; answer it, then run: %s' % collect)
            return 0
    elif vstep in pending:
        item = data[vstep]['items'][0]
        if not delegate.answered(project, item):
            print('verification not answered yet: %s' % item['request'])
            return 1
        with open(project.openspec('specs', unit, '_bundle', '_verify.yml'), 'w', encoding='utf-8') as fh:
            fh.write(_strip(delegate.read_answer(project, item)))
        print('gate: %d findings added' % merge_verified(project, unit))
        delegate.clear(project, vstep)
    else:
        print('nothing delegated for %s: run `diloom bundle %s --delegate` first' % (unit, unit))
        return 1
    extract_specs.main(['--repo', project.code_root, '--spec-root', project.spec_root, 'report', unit])
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('unit')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    parser.add_argument('--max-chars', type=int, default=260_000,
                        help='source budget per request (characters)')
    parser.add_argument('--delegate', action='store_true',
                        help='write one request per capability for the coding assistant (no model call)')
    parser.add_argument('--collect', action='store_true',
                        help='read the assistant answers: emit, check, gate (then its verification)')
    parser.add_argument('--run', action='store_true',
                        help='whole extraction: bundle, one model call per capability, emit, check, '
                             'gate and verification, report (provider: SPEC_LLM_PROVIDER, auto)')
    parser.add_argument('--jobs', type=int, default=3, help='parallel model calls (--run)')
    parser.add_argument('--no-verify', action='store_true', help='skip the gate verification call (--run)')
    parser.add_argument('--emit', action='store_true',
                        help='after the model calls: expand <cap>/spec.yml answers into spec.md')
    parser.add_argument('--gate', action='store_true',
                        help='after emit: list risky entry points no Suspect mentions, write _verify.md')
    parser.add_argument('--merge-verified', action='store_true',
                        help='after the verification call: add its findings as Suspect lines')
    parser.add_argument('--fix-anchors', action='store_true',
                        help='after the model calls: rewrite short anchors to full keys')
    parser.add_argument('--force', action='store_true',
                        help='extract every capability again, even those whose request is unchanged')
    parser.add_argument('--overwrite', action='store_true',
                        help='write spec.md even when it was edited by hand (else spec.extracted.md)')
    parser.add_argument('--adopt', action='store_true',
                        help='no model: record the current requests as answered by the spec.yml '
                             'already there (specs extracted before the cache, code unchanged since)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    if args.delegate:
        return delegate_extraction(project, args.unit, args.max_chars, args.force)
    if args.collect:
        return collect_extraction(project, args.unit, args.overwrite)
    if args.run:
        return run(project, args.unit, args.max_chars, args.jobs, not args.no_verify,
                   args.force, args.overwrite)
    if args.emit:
        print_emitted(emit(project, args.unit, overwrite=args.overwrite), indent='')
        return 0
    if args.adopt:
        refresh_entries(project, args.unit)
        stats = bundle(project, args.unit, args.max_chars)
        done = adopt(project, args.unit, [c for c, *_ in stats])
        print('%d of %d capabilities adopted: their current answers stand for the current code' % (
            len(done), len(stats)))
        return 0
    if args.gate:
        items = gate(project, args.unit)
        for e, why in items:
            print('- %s: %s' % (e['key'], why))
        print('%d risky entry points not discussed -> _bundle/_verify.md' % len(items))
        return 0
    if args.merge_verified:
        print('%d findings added' % merge_verified(project, args.unit))
        return 0
    if args.fix_anchors:
        fixed, unresolved = fix_anchors(project, args.unit)
        print('%d anchors rewritten to full keys, %d left unresolved' % (fixed, unresolved))
        return 0
    stats = bundle(project, args.unit, args.max_chars)
    todo = set(stale(project, args.unit, [c for c, *_ in stats]))
    total = 0
    for cap, files, entries, size in stats:
        if cap in todo:
            total += size
        print('%-28s %3d files %4d entries %8d chars (~%dk tokens)%s' % (
            cap, files, entries, size, size // 4000, '' if cap in todo else '  up to date'))
    print('to extract: %d chars (~%dk tokens of input) in %d of %d requests' % (
        total, total // 4000, len(todo), len(stats)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
