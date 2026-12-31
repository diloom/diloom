#!/usr/bin/env python3
"""diloom edit: change one field of a spec file and nothing else in it.

    diloom edit requirement <id> [--title T] [--status S] [--statement T]
                                 [--roles ROLE...] [--parameters PARAM...] [--feature F]
                                 [--scenario NAME [--given G] [--when W] [--then T]
                                  [--rename-scenario NEW]] [--drop-scenario NAME]
    diloom edit journey <journey> [--title T] [--goal G] [--role R] [--status S]
                                  [--steps-json J] [--objectives N...]
    diloom edit product <product> [--title T] [--status S] [--vision T] [--indicators-json J]
                                  [--objectives O...]
    diloom add requirement <capability> --title T --statement S [--roles ROLE...]
                           [--feature F] [--scenario NAME --given G --when W --then T]
        [--commit [--author "Name <mail>"]]     one commit, the person as author

`add requirement` writes a new requirement, status **proposed**, at the end of the
requirements of a capability, with the next free id: the specs of what is to be
built, before its code exists.

The application and the CLI write the files people and models also write:
every other line keeps its bytes (anchors, scenarios, comments, order,
quoting), so a diff shows the change and only it. After the change the spec
is checked (`diloom check`): the edit is kept, the problems are printed.

Library: set_front_matter, set_section, and set_requirement (title, status,
statement, roles, parameters) take and return text; edit_requirement and
edit_product read and write the files.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

PLAIN = re.compile(r'^[\w .,()/\'’-]*$')


def _scalar(value):
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if text and PLAIN.match(text) and not text[0].isdigit() and text.strip() == text \
            and text.lower() not in ('true', 'false', 'yes', 'no', 'null', '~'):
        return text
    return json.dumps(text, ensure_ascii=False)


def _yaml(value):
    if isinstance(value, (list, tuple)):
        return '[%s]' % ', '.join(_scalar(v) for v in value)
    return _scalar(value)


# ---------------------------------------------------------------------------
# text transformations (pure)
# ---------------------------------------------------------------------------

def set_front_matter(text, key, value, block=None):
    """Replace (or add, at the end of the front matter) the top-level `key`;
    its old value may span several lines (a block list, a folded string).
    `block`: the lines to write instead of `key: value`."""
    lines = text.split('\n')
    if not lines or lines[0].strip() != '---':
        raise ValueError('no front matter')
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == '---'), None)
    if end is None:
        raise ValueError('front matter not closed')
    new = block or ['%s: %s' % (key, _yaml(value))]
    at = next((i for i in range(1, end) if re.match(r'^%s\s*:' % re.escape(key), lines[i])), None)
    if at is None:
        lines[end:end] = new
        return '\n'.join(lines)
    stop = at + 1
    while stop < end and (lines[stop].startswith((' ', '\t', '- ')) or not lines[stop].strip()):
        stop += 1
    while stop - 1 > at and not lines[stop - 1].strip():
        stop -= 1
    lines[at:stop] = new
    return '\n'.join(lines)


def set_section(text, heading, body):
    """Replace the body of the `## heading` section (added at the end when
    missing); the heading line and the other sections keep their bytes."""
    lines = text.split('\n')
    at = next((i for i, line in enumerate(lines) if line.strip() == '## ' + heading), None)
    new_body = [''] + body.strip('\n').split('\n') + ['']
    if at is None:
        while lines and not lines[-1].strip():
            lines.pop()
        return '\n'.join(lines + ['', '## ' + heading] + new_body)
    stop = next((i for i in range(at + 1, len(lines)) if lines[i].startswith('## ')), len(lines))
    # a blank line after the body: before the next heading, or the final newline
    lines[at + 1:stop] = new_body
    return '\n'.join(lines)


def _requirement_span(lines, rid):
    """(start, end) 0-based, end exclusive, of the requirement with `rid`."""
    start = None
    for i, line in enumerate(lines):
        if sl.REQ_RE.match(line):
            if start is not None:
                return start, i
            ahead = next((lines[j] for j in range(i + 1, min(i + 4, len(lines)))
                          if sl.ID_RE.search(lines[j])), '')
            if sl.ID_RE.search(ahead) and sl.ID_RE.search(ahead).group(1) == rid:
                start = i
        elif start is not None and line.startswith('## '):
            return start, i
    if start is None:
        raise KeyError(rid)
    return start, len(lines)


def _list_line(field, values):
    return '- %s: %s' % (field, ', '.join('`%s`' % v for v in values))


def set_requirement(text, rid, title=None, status=None, statement=None, roles=None,
                    parameters=None, feature=None, tests=None, stated=None):
    """The spec text with the given fields of requirement `rid` changed."""
    lines = text.split('\n')
    start, end = _requirement_span(lines, rid)
    block = lines[start:end]
    if title is not None:
        block[0] = '### Requirement: %s' % title.strip()
    id_at = next(i for i, line in enumerate(block) if sl.ID_RE.search(line))
    if status is not None:
        if status not in sl.STATUSES:
            raise ValueError('status must be one of %s' % ', '.join(sl.STATUSES))
        if sl.STATUS_RE.search(block[id_at]):
            block[id_at] = sl.STATUS_RE.sub('**%s**' % status, block[id_at], count=1)
        else:
            block[id_at] = re.sub(r'(`[^`]+`)', r'\1 · **%s**' % status, block[id_at], count=1)
    if feature is not None:
        head = block[id_at]
        mark = sl.STATUS_RE.search(head) or sl.ID_RE.search(head)
        block[id_at] = head[:mark.end()] + (' · %s' % feature.strip() if feature.strip() else '')
    first_scenario = next((i for i, line in enumerate(block) if sl.SCENARIO_RE.match(line)), len(block))
    if statement is not None:
        para = [i for i in range(id_at + 1, first_scenario)
                if block[i].strip() and not block[i].startswith(('-', '#', '`'))]
        # the first paragraph only: contiguous lines from the first one
        if para:
            first, last = para[0], para[0]
            while last + 1 < first_scenario and block[last + 1].strip() \
                    and not block[last + 1].startswith(('-', '#', '`')):
                last += 1
            block[first:last + 1] = [statement.strip()]
        else:
            block[id_at + 1:id_at + 1] = ['', statement.strip()]
        first_scenario = next((i for i, line in enumerate(block) if sl.SCENARIO_RE.match(line)), len(block))
    for field, values in (('Tests', tests), ('Roles', roles), ('Parameters', parameters)):
        if values is None:
            continue
        at = next((i for i in range(id_at + 1, first_scenario)
                   if re.match(r'^- %s\s*:' % field, block[i])), None)
        if at is not None:
            if values:
                block[at] = _list_line(field, values)
            else:
                del block[at]
        elif values:
            items = [i for i in range(id_at + 1, first_scenario) if re.match(r'^- \w+\s*:', block[i])]
            code = [i for i in items if re.match(r'^- Code\s*:', block[i])]
            if field == 'Tests' and code:       # the tests under the code they prove
                block.insert(code[0] + 1, _list_line(field, values))
            elif items:
                block.insert(items[-1] + 1, _list_line(field, values))
            else:
                where = first_scenario
                while where - 1 > id_at and not block[where - 1].strip():
                    where -= 1
                block[where:where] = ['', _list_line(field, values)]
        first_scenario = next((i for i, line in enumerate(block) if sl.SCENARIO_RE.match(line)), len(block))
    if stated is not None:      # [(anchor as written, fragment)]: under the Code and Tests lines
        block = [line for line in block if not sl.STATED_RE.match(line)]
        first_scenario = next((i for i, line in enumerate(block) if sl.SCENARIO_RE.match(line)), len(block))
        after = [i for i in range(id_at + 1, first_scenario) if re.match(r'^- (Code|Tests)\s*:', block[i])]
        if stated and after:
            block[after[-1] + 1:after[-1] + 1] = ['- Stated: `%s` · `%s`' % (ref, frag.strip())
                                                   for ref, frag in stated]
    lines[start:end] = block
    return '\n'.join(lines)


STEP_ORDER = ('GIVEN', 'WHEN', 'THEN')


def _scenario_span(block, name):
    """(start, end) in the requirement block of the scenario called `name`, or None."""
    for i, line in enumerate(block):
        m = sl.SCENARIO_RE.match(line)
        if m and m.group(1).strip() == name.strip():
            end = next((j for j in range(i + 1, len(block))
                        if block[j].startswith(('#### ', '### ', '## '))), len(block))
            while end - 1 > i and not block[end - 1].strip():
                end -= 1
            return i, end
    return None


def set_scenario(text, rid, name, given=None, when=None, then=None, new_name=None):
    """The spec text with scenario `name` of requirement `rid` changed: each step
    given (GIVEN, WHEN, THEN) replaces that step and its AND lines, an empty one
    removes it; a scenario that does not exist is added at the end of the
    requirement. Lines that are not these steps (tests of the scenario) are kept."""
    if not (name or '').strip():
        raise ValueError('a scenario needs a name')
    lines = text.split('\n')
    start, end = _requirement_span(lines, rid)
    block = lines[start:end]
    steps = {'GIVEN': given, 'WHEN': when, 'THEN': then}
    span = _scenario_span(block, name)
    if span is None:
        if new_name is not None or not any((v or '').strip() for v in steps.values()):
            raise KeyError('%s has no scenario %r' % (rid, name))
        where = len(block)
        while where - 1 > 0 and not block[where - 1].strip():
            where -= 1
        new = ['', '#### Scenario: %s' % name.strip()] + [
            '- **%s** %s' % (k, steps[k].strip()) for k in STEP_ORDER if (steps[k] or '').strip()]
        block[where:where] = new
        lines[start:end] = block
        return '\n'.join(lines)
    s, e = span
    body = block[s + 1:e]
    # groups: a GIVEN / WHEN / THEN line and the AND lines that follow it
    groups, current = {}, None
    for i, line in enumerate(body):
        m = sl.STEP_RE.match(line)
        if m and m.group(1) in STEP_ORDER:
            current = m.group(1)
            groups[current] = [i, i + 1]
        elif m and m.group(1) == 'AND' and current:
            groups[current][1] = i + 1
        else:
            current = None
    for keyword in reversed(STEP_ORDER):     # from the end: indexes stay right
        value = steps[keyword]
        if value is None:
            continue
        new = ['- **%s** %s' % (keyword, value.strip())] if value.strip() else []
        if keyword in groups:
            a, b = groups[keyword]
            body[a:b] = new
        elif new:
            after = [groups[k][1] for k in STEP_ORDER[:STEP_ORDER.index(keyword)] if k in groups]
            before = [groups[k][0] for k in STEP_ORDER[STEP_ORDER.index(keyword) + 1:] if k in groups]
            at = max(after) if after else (min(before) if before else 0)
            body[at:at] = new
    head = '#### Scenario: %s' % new_name.strip() if (new_name or '').strip() else block[s]
    block[s:e] = [head] + body
    lines[start:end] = block
    return '\n'.join(lines)


def drop_scenario(text, rid, name):
    """The spec text without scenario `name` of requirement `rid`."""
    lines = text.split('\n')
    start, end = _requirement_span(lines, rid)
    block = lines[start:end]
    span = _scenario_span(block, name)
    if span is None:
        raise KeyError('%s has no scenario %r' % (rid, name))
    s, e = span
    while s - 1 > 0 and not block[s - 1].strip():
        s -= 1
    del block[s:e]
    lines[start:end] = block
    return '\n'.join(lines)


def next_id(text, prefix):
    """The next free id `prefix.NNN` among those of the spec text."""
    used = [int(m.group(1)[len(prefix) + 1:]) for m in sl.ID_RE.finditer(text)
            if m.group(1).startswith(prefix + '.')]
    return '%s.%03d' % (prefix, max(used, default=0) + 1)


def requirement_block(rid, title, statement, roles=(), feature='', scenario=None):
    """The lines of a new proposed requirement; scenario: {name, given, when, then}."""
    head = '`%s` · **%s**' % (rid, sl.PROPOSED) + (' · %s' % feature.strip() if feature and feature.strip() else '')
    lines = ['### Requirement: %s' % title.strip(), head, '', statement.strip()]
    if roles:
        lines += ['', _list_line('Roles', roles)]
    if scenario and scenario.get('name'):
        lines += ['', '#### Scenario: %s' % scenario['name'].strip()]
        for key in ('given', 'when', 'then'):
            if (scenario.get(key) or '').strip():
                lines.append('- **%s** %s' % (key.upper(), scenario[key].strip()))
    return lines


def add_requirement(text, prefix, title, statement, roles=(), feature='', scenario=None):
    """(new text, new id): a proposed requirement appended at the end of the
    `## Requirements` section (the section is added when missing)."""
    if not title.strip() or not statement.strip():
        raise ValueError('a requirement needs a title and a statement')
    rid = next_id(text, prefix)
    block = requirement_block(rid, title, statement, roles, feature, scenario)
    lines = text.split('\n')
    at = next((i for i, line in enumerate(lines) if line.strip() == '## Requirements'), None)
    if at is None:
        while lines and not lines[-1].strip():
            lines.pop()
        return '\n'.join(lines + ['', '## Requirements', ''] + block + ['']), rid
    stop = next((i for i in range(at + 1, len(lines)) if lines[i].startswith('## ')), len(lines))
    end = stop
    while end - 1 > at and not lines[end - 1].strip():
        end -= 1
    lines[end:stop] = [''] + block + ['']
    out = '\n'.join(lines)
    return (out if out.endswith('\n') else out + '\n'), rid


# ---------------------------------------------------------------------------
# files
# ---------------------------------------------------------------------------

def _rewrite(path, change):
    import links
    if links.entry(path):       # a spec of OpenSpec: its text and what diloom adds are in two files
        return links.rewrite(path, change)
    with open(path, encoding='utf-8') as fh:
        before = fh.read()
    after = change(before)
    if after != before:
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(after)
    return after != before


def find_requirement(project, rid):
    """The spec.md holding the requirement, in this spec root or a module
    repository of the product (a submodule)."""
    import composition as cp
    for path, _owner in cp.all_specs(project):
        if '`%s`' % rid in sl.split_front_matter(sl.spec_text(path))[1]:
            return path
    return None


def edit_requirement(project, rid, scenario=None, given=None, when=None, then=None,
                     rename_scenario=None, drop=None, **fields):
    """Change fields of a requirement, and one of its scenarios (`scenario` with
    given / when / then / rename_scenario) or remove one (`drop`)."""
    path = find_requirement(project, rid)
    if not path:
        raise KeyError('%s: no such requirement' % rid)

    def change(text):
        if fields:
            text = set_requirement(text, rid, **fields)
        if scenario is not None:
            text = set_scenario(text, rid, scenario, given, when, then, rename_scenario)
        if drop is not None:
            text = drop_scenario(text, rid, drop)
        return text
    changed = _rewrite(path, change)
    return path, changed


def has_scenario(project, rid, name):
    """Whether the requirement already has a scenario called `name`."""
    path = find_requirement(project, rid)
    if not path:
        return False
    lines = sl.spec_text(path).split('\n')
    try:
        start, end = _requirement_span(lines, rid)
    except KeyError:
        return False
    return any(re.match(r'^#{3,4}\s*Scenario:\s*%s\s*$' % re.escape(name.strip()), l) for l in lines[start:end])


def find_capability(project, cap_id):
    """(spec.md path, requirement id prefix) of a capability."""
    import composition as cp
    for path, _owner in cp.all_specs(project):
        fm = sl.read_front_matter(path)
        if fm.get('id') == cap_id:
            module = fm.get('module') or sl.spec_module(path)
            return path, '%s.%s' % (module, cap_id.split('.')[-1])
    raise KeyError('%s: no such capability' % cap_id)


def new_requirement(project, cap_id, **fields):
    path, prefix = find_capability(project, cap_id)
    rid = []

    def change(text):
        out, new = add_requirement(text, prefix, **fields)
        rid.append(new)
        return out
    _rewrite(path, change)
    return path, rid[0]


def edit_product(project, path, title=None, status=None, vision=None, objectives=None, indicators=None):
    """Change a product page; `indicators` replaces its whole list, checked
    against the objectives it will have."""
    if indicators is not None:
        import indicators as ind
        count = len(objectives) if objectives is not None else len(_objectives(path))
        errors = ind.check(indicators, count)
        if errors:
            raise ValueError('; '.join(errors))
    elif objectives is not None:
        import indicators as ind
        fm = sl.read_front_matter(path)
        errors = ind.check(fm.get('indicators') or [], len(objectives))
        if errors:
            raise ValueError('the indicators would no longer match the objectives: ' + '; '.join(errors))
    if objectives is not None:
        pid = sl.read_front_matter(path).get('id')
        orphans = sorted(j for j, nums in journeys_serving(project, pid).items()
                         if any(not isinstance(n, int) or n > len(objectives) for n in nums))
        if orphans:
            raise ValueError('%s would serve an objective the product no longer has: change them first'
                             % ', '.join(orphans))

    def change(text):
        if title is not None:
            text = set_front_matter(text, 'title', title)
        if status is not None:
            text = set_front_matter(text, 'status', status)
        if vision is not None:
            text = set_section(text, 'Vision', vision)
        if objectives is not None:
            text = set_section(text, 'Objectives', '\n'.join('- %s' % o for o in objectives))
        if indicators is not None:
            import indicators as ind
            text = set_front_matter(text, 'indicators', None, block=ind.to_yaml(indicators))
        return text
    return path, _rewrite(path, change)


def _objectives(path):
    """The objectives of a product page, in order."""
    with open(path, encoding='utf-8') as fh:
        body = sl.split_front_matter(fh.read())[1]
    out, inside = [], False
    for line in body.splitlines():
        if line.startswith('## '):
            inside = line[3:].strip() in ('Objectives', 'Objectifs')
        elif inside and line.startswith('- '):
            out.append(line[2:].strip())
    return out


def set_steps(text, steps, capabilities=()):
    """Replace the `steps:` of a journey's front matter with `steps` ([{text,
    requirements}]), in the indentation the file already uses; the capabilities
    the requirements live in are added to `capabilities:` (the others kept)."""
    lines = text.split('\n')
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == '---'), None)
    if lines[0].strip() != '---' or end is None:
        raise ValueError('no front matter')
    at = next((i for i in range(1, end) if re.match(r'^steps\s*:', lines[i])), None)
    indent = '  '
    if at is not None:
        first = next((lines[i] for i in range(at + 1, end) if lines[i].lstrip().startswith('- ')), None)
        if first is not None:
            indent = first[:len(first) - len(first.lstrip())]
    block = ['steps:']
    for step in steps:
        text_ = (step.get('text') or '').strip()
        if not text_:
            raise ValueError('a step says what the user does: its text cannot be empty')
        block.append('%s- text: %s' % (indent, json.dumps(text_, ensure_ascii=False)))
        block.append('%s  requirements: %s' % (indent, _yaml(list(step.get('requirements') or []))))
    if at is None:
        lines[end:end] = block
    else:
        stop = at + 1
        while stop < end and (lines[stop].startswith((' ', '\t', '- ')) or not lines[stop].strip()):
            stop += 1
        lines[at:stop] = block
    text = '\n'.join(lines)
    if capabilities:
        have = _front_matter_list(text, 'capabilities')
        missing = [c for c in capabilities if c not in have]
        if missing:
            text = set_front_matter(text, 'capabilities', have + missing)
    return text


def _front_matter_list(text, key):
    """The values of a list `key` of the front matter, inline or as a block."""
    lines = text.split('\n')
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == '---'), len(lines))
    for i in range(1, end):
        m = re.match(r'^%s\s*:\s*(.*)$' % re.escape(key), lines[i])
        if not m:
            continue
        inline = m.group(1).strip()
        if inline.startswith('['):
            return [v.strip().strip('"\'') for v in inline.strip('[]').split(',') if v.strip()]
        out = []
        for line in lines[i + 1:end]:
            if not line.lstrip().startswith('- '):
                break
            out.append(line.lstrip()[2:].strip().strip('"\''))
        return out
    return []


def set_heading_and_lead(text, old_title, title, old_goal, goal):
    """Keep the markdown body in step with the front matter: its `# title` and,
    when it repeats the goal, its first paragraph."""
    lines = text.split('\n')
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == '---'), 0)
    for i in range(end + 1, len(lines)):
        if title is not None and lines[i].strip() == '# ' + (old_title or '').strip():
            lines[i] = '# ' + title.strip()
        elif goal is not None and old_goal and lines[i].strip() == old_goal.strip():
            lines[i] = goal.strip()
    return '\n'.join(lines)


def find_journey(project, jid):
    import journeys as jr
    for j in jr.load(project):
        if j['id'] == jid:
            return j
    raise KeyError('no journey %s' % jid)


def edit_journey(project, jid, title=None, goal=None, role=None, status=None, steps=None, objectives=None):
    """Change a journey: its title, goal, role, status, its steps as a whole, or
    the numbers of the objectives of its product it serves."""
    import journeys as jr
    journey = find_journey(project, jid)
    if objectives is not None:
        objectives = check_journey_objectives(project, journey['path'], objectives)
    caps = []
    if steps is not None:
        reqs = jr.requirements(project)
        unknown = [r for s in steps for r in (s.get('requirements') or []) if r not in reqs]
        if unknown:
            raise KeyError('no requirement %s' % ', '.join(unknown))
        caps = list(dict.fromkeys(reqs[r]['cap'] for s in steps for r in (s.get('requirements') or [])))

    def change(text):
        if title is not None:
            text = set_front_matter(text, 'title', title.strip())
        if goal is not None:
            text = set_front_matter(text, 'goal', goal.strip())
        if role is not None:
            text = set_front_matter(text, 'role', role)
        if status is not None:
            text = set_front_matter(text, 'status', status)
        if steps is not None:
            text = set_steps(text, steps, caps)
        if objectives is not None:
            text = set_front_matter(text, 'objectives', objectives)
        return set_heading_and_lead(text, journey['title'], title, journey['goal'], goal)
    return journey['path'], _rewrite(journey['path'], change)


def check_journey_objectives(project, path, numbers):
    """The objective numbers a journey serves, checked against its product."""
    import products as pr
    try:
        numbers = sorted({int(n) for n in numbers})
    except (TypeError, ValueError):
        raise ValueError('objectives: numbers of objectives of the product') from None
    pid = sl.read_front_matter(path).get('product')
    prod = pr.find(pr.inventory(project)[0], pid) if pid else None
    count = len(_objectives(prod['path'])) if prod else 0
    bad = [n for n in numbers if not 1 <= n <= count]
    if bad:
        raise ValueError('%s has no objective %s' % (pid or 'the journey names no product: it',
                                                     ', '.join(str(n) for n in bad)))
    return numbers


def journeys_serving(project, pid):
    """{journey id: [objective numbers]} of the journeys of a product."""
    import journeys as jr
    out = {}
    for j in jr.load(project):
        fm = sl.read_front_matter(j['path'])
        if fm.get('product') == pid and fm.get('objectives'):
            out[j['id']] = list(fm.get('objectives') or [])
    return out


# ---------------------------------------------------------------------------
# new journeys and products; removals that leave the graph valid
# ---------------------------------------------------------------------------

def new_journey(project, product, role, title, goal=None):
    """A journey of one role in a product, with a first step to write; its path."""
    import journeys as jr
    import products as pr
    prods, _o, _u, _p = pr.inventory(project)
    prod = pr.find(prods, product)
    if not prod:
        raise KeyError('no product %s' % product)
    role = role if role.startswith('role.') else 'role.' + role
    if role not in {r['id'] for r in jr.roles(project)}:
        raise KeyError('no role %s in openspec/roles.yml' % role)
    if not (title or '').strip():
        raise ValueError('a journey has a title')
    slug = pr.slugify(title)
    if os.path.exists(project.openspec('journeys', slug + '.md')):
        raise ValueError('a journey journey.%s exists already' % slug)
    return jr.write_journey(project, {
        'id': 'journey.' + slug, 'title': title.strip(), 'role': role,
        'goal': (goal or '').strip() or 'TODO: what the user gets at the end.',
        'steps': [{'text': 'TODO: first step, in the words of the user.', 'requirements': []}]}, prod['id'], {})


def new_product(project, title, units=(), vision=None):
    """A product page, holding `units` too (they stay in their other products); its path."""
    import products as pr
    if not (title or '').strip():
        raise ValueError('a product has a title')
    slug = pr.slugify(title)
    if os.path.exists(project.openspec('products', slug + '.md')):
        raise ValueError('a product product.%s exists already' % slug)
    path = pr.create(project, title.strip(), slug)
    if units:
        pr.add(project, {'id': 'product.' + slug}, list(units))
    if vision:
        _rewrite(path, lambda text: set_section(text, 'Vision', vision))
    return path


def drop_requirement_block(text, rid):
    lines = text.split('\n')
    start, end = _requirement_span(lines, rid)
    del lines[start:end]
    while start < len(lines) and start > 0 and not lines[start - 1].strip() and not lines[start].strip():
        del lines[start]
    out = '\n'.join(lines).rstrip('\n') + '\n'
    return out


def remove_requirement(project, rid):
    """Take a requirement out of its spec, of the journeys that cite it and of
    the validations given on it; the paths changed (the graph stays valid)."""
    import journeys as jr
    import validations as va
    path = find_requirement(project, rid)
    if not path:
        raise KeyError('no requirement %s' % rid)
    if len(sl.ID_RE.findall(sl.split_front_matter(sl.spec_text(path))[1])) < 2:
        raise ValueError('%s is the last requirement of its capability: a capability without requirement '
                         'is removed with its code, by developers' % rid)
    changed = [path]
    _rewrite(path, lambda text: drop_requirement_block(text, rid))
    for j in jr.load(project):
        if rid in j['requirements']:
            steps = [{'text': s['text'], 'requirements': [r for r in s['requirements'] if r != rid]}
                     for s in j['steps']]
            _rewrite(j['path'], lambda text, steps=steps: set_steps(text, steps))
            changed.append(j['path'])
    for pid, entries in va.load(project).items():
        if rid in entries:
            vpath = va.path_of(project, pid)
            va.write(vpath, pid, [e for r, e in entries.items() if r != rid])
            changed.append(vpath)
    return changed


def remove_journey(project, jid):
    journey = find_journey(project, jid)
    os.remove(journey['path'])
    return [journey['path']]


def remove_product(project, pid):
    """Remove a product page and its validations. Refused while journeys belong
    to it, or while a module would be left in no product."""
    import journeys as jr
    import products as pr
    prods, _o, _u, _p = pr.inventory(project)
    prod = pr.find(prods, pid)
    if not prod:
        raise KeyError('no product %s' % pid)
    # the journeys that name it (a journey without `product:` follows its requirements)
    mine = [j['id'] for j in jr.load(project) if sl.read_front_matter(j['path']).get('product') == prod['id']]
    if mine:
        raise ValueError('%s still has journeys: %s; remove them or move them first' % (prod['id'], ', '.join(mine)))
    # a lone product left holds every module: nothing is orphaned then
    alone = [] if len(prods) == 2 else sorted(u for u, ps in pr.owners(project).items() if ps == [prod['id']])
    if alone:
        raise ValueError('%s alone holds %s: put them in another product first' % (prod['id'], ', '.join(alone)))
    import validations as va
    changed = [prod['path']]
    os.remove(prod['path'])
    vpath = va.path_of(project, prod['id'])
    if os.path.exists(vpath):
        os.remove(vpath)
        changed.append(vpath)
    return changed


def _commit(project, args, paths, subject, trailers):
    if not args.commit:
        return
    import gitops
    author = gitops.parse_author(args.author) if args.author else gitops.default_author(project.spec_root)
    print(gitops.commit(project.spec_root, paths, subject, author, trailers))


def main_remove(argv=None):
    """diloom remove requirement|journey|product <id>"""
    parser = argparse.ArgumentParser(prog='diloom remove', description='remove a requirement, a journey or a product')
    parser.add_argument('kind', choices=('requirement', 'journey', 'product'))
    parser.add_argument('id')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    parser.add_argument('--commit', action='store_true', help='commit the change')
    parser.add_argument('--author', help='"Name <mail>" of the person (default: git config)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    remove = {'requirement': remove_requirement, 'journey': remove_journey, 'product': remove_product}[args.kind]
    try:
        paths = remove(project, args.id)
    except (KeyError, ValueError) as exc:
        print(str(exc).strip("'\""))
        return 1
    for path in paths:
        print('%s: changed' % os.path.relpath(path, project.spec_root))
    trailer = {'requirement': 'Diloom-Requirement', 'journey': 'Diloom-Journey', 'product': 'Diloom-Product'}[args.kind]
    _commit(project, args, paths, '%s %s removed' % (args.kind.capitalize(), args.id), [(trailer, args.id)])
    return 0


def main_add(argv=None):
    """diloom add requirement <capability> ..."""
    parser = argparse.ArgumentParser(prog='diloom add', description='add a proposed requirement, a journey or a product')
    sub = parser.add_subparsers(dest='kind', required=True)
    p = sub.add_parser('requirement')
    p.add_argument('capability', help='capability id (cap.<module>.<name>)')
    p.add_argument('--title', required=True)
    p.add_argument('--statement', required=True)
    p.add_argument('--roles', nargs='*', default=[])
    p.add_argument('--feature', default='')
    p.add_argument('--scenario', help='name of a first scenario')
    p.add_argument('--given')
    p.add_argument('--when')
    p.add_argument('--then')
    p.add_argument('--repo', default='.', help='code root')
    p.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    p.add_argument('--commit', action='store_true', help='commit the change')
    p.add_argument('--author', help='"Name <mail>" of the person (default: git config)')
    p = sub.add_parser('journey')
    p.add_argument('product', help='product id (product.<slug>)')
    p.add_argument('--role', required=True)
    p.add_argument('--title', required=True)
    p.add_argument('--goal')
    p = sub.add_parser('product')
    p.add_argument('--title', required=True)
    p.add_argument('--vision')
    p.add_argument('--units', nargs='*', default=[], help='modules it holds (they stay in their other products)')
    for name in ('journey', 'product'):
        sp = sub.choices[name]
        sp.add_argument('--repo', default='.', help='code root')
        sp.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
        sp.add_argument('--commit', action='store_true', help='commit the change')
        sp.add_argument('--author', help='"Name <mail>" of the person (default: git config)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    if args.kind in ('journey', 'product'):
        try:
            if args.kind == 'journey':
                path = new_journey(project, args.product, args.role, args.title, args.goal)
            else:
                path = new_product(project, args.title, args.units, args.vision)
        except (KeyError, ValueError) as exc:
            print(str(exc).strip("'\""))
            return 1
        new_id = '%s.%s' % (args.kind, os.path.basename(path).rsplit('.', 1)[0])
        print('%s: %s added' % (os.path.relpath(path, project.spec_root), new_id))
        _commit(project, args, [path], '%s %s added: %s' % (args.kind.capitalize(), new_id, args.title.strip()),
                [('Diloom-%s' % args.kind.capitalize(), new_id)])
        return 0
    scenario = {'name': args.scenario, 'given': args.given, 'when': args.when, 'then': args.then} \
        if args.scenario else None
    try:
        path, rid = new_requirement(project, args.capability, title=args.title, statement=args.statement,
                                    roles=args.roles, feature=args.feature, scenario=scenario)
    except (KeyError, ValueError) as exc:
        print(str(exc).strip("'\""))
        return 1
    rel = os.path.relpath(path, project.spec_root)
    print('%s: %s added (proposed)' % (rel, rid))
    import extract_specs
    idx = extract_specs.anchor_index(project.code_root, [path])
    _reqs, errors, warnings = extract_specs.check_spec(project.code_root, path, idx)
    for e in errors:
        print('  ERROR ' + e)
    for w in warnings:
        print('  warn  ' + w)
    if args.commit:
        import gitops
        author = gitops.parse_author(args.author) if args.author else gitops.default_author(project.spec_root)
        print(gitops.commit(project.spec_root, [path], 'Requirement %s proposed: %s' % (rid, args.title.strip()),
                            author, [('Diloom-Requirement', rid)]))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--repo', default='.', help='code root')
    common.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    common.add_argument('--commit', action='store_true', help='commit the change')
    common.add_argument('--author', help='"Name <mail>" of the person (default: git config)')
    sub = parser.add_subparsers(dest='kind', required=True)
    p = sub.add_parser('requirement', parents=[common])
    p.add_argument('id')
    p.add_argument('--title')
    p.add_argument('--status', choices=sl.STATUSES)
    p.add_argument('--statement')
    p.add_argument('--roles', nargs='*')
    p.add_argument('--parameters', nargs='*')
    p.add_argument('--feature', help='the feature it belongs to ("" for none)')
    p.add_argument('--scenario', metavar='NAME', help='the scenario to change (added when missing)')
    p.add_argument('--given', help='GIVEN step of the scenario ("" removes it)')
    p.add_argument('--when', help='WHEN step of the scenario')
    p.add_argument('--then', help='THEN step of the scenario')
    p.add_argument('--rename-scenario', metavar='NEW', help='new name of the scenario')
    p.add_argument('--drop-scenario', metavar='NAME', help='remove this scenario')
    p = sub.add_parser('journey', parents=[common])
    p.add_argument('id', help='journey id (journey.<slug>)')
    p.add_argument('--title')
    p.add_argument('--goal')
    p.add_argument('--role')
    p.add_argument('--status')
    p.add_argument('--steps-json', metavar='JSON',
                   help='the steps as a whole: [{"text": "...", "requirements": ["id", ...]}, ...]')
    p.add_argument('--objectives', nargs='*', metavar='N',
                   help='numbers of the objectives of its product the journey serves (none: serves none)')
    p = sub.add_parser('product', parents=[common])
    p.add_argument('product')
    p.add_argument('--title')
    p.add_argument('--status')
    p.add_argument('--vision')
    p.add_argument('--objectives', nargs='*')
    p.add_argument('--indicators-json', metavar='JSON',
                   help='the indicators as a whole: [{"id", "title", "objective", "measure", "target"}, ...]')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    trailers = []
    if args.kind == 'requirement':
        fields = {k: getattr(args, k) for k in ('title', 'status', 'statement', 'roles', 'parameters',
                                                'feature')
                  if getattr(args, k) is not None}
        if (args.given, args.when, args.then, args.rename_scenario) != (None,) * 4 and not args.scenario:
            print('diloom edit requirement: --given, --when, --then and --rename-scenario need --scenario NAME')
            return 1
        if not fields and not args.scenario and not args.drop_scenario:
            print('diloom edit requirement: nothing to change')
            return 1
        new_scenario = bool(args.scenario) and not has_scenario(project, args.id, args.scenario)
        try:
            path, changed = edit_requirement(project, args.id, scenario=args.scenario, given=args.given,
                                             when=args.when, then=args.then,
                                             rename_scenario=args.rename_scenario, drop=args.drop_scenario,
                                             **fields)
        except (KeyError, ValueError) as exc:
            print(str(exc).strip("'\""))
            return 1
        parts = ['%s changed' % ', '.join(fields)] if fields else []
        if args.scenario:
            parts.append('scenario %s %s' % (args.scenario, 'added' if new_scenario else 'changed'))
        if args.drop_scenario:
            parts.append('scenario %s removed' % args.drop_scenario)
        subject = 'Requirement %s: %s' % (args.id, '; '.join(parts))
        trailers.append(('Diloom-Requirement', args.id))
        import extract_specs
        idx = extract_specs.anchor_index(project.code_root, [path])
        _reqs, errors, warnings = extract_specs.check_spec(project.code_root, path, idx)
        for e in errors:
            print('  ERROR ' + e)
        for w in warnings:
            print('  warn  ' + w)
    elif args.kind == 'journey':
        fields = {k: getattr(args, k) for k in ('title', 'goal', 'role', 'status', 'objectives')
                  if getattr(args, k) is not None}
        if args.steps_json is not None:
            try:
                fields['steps'] = json.loads(args.steps_json)
            except ValueError as exc:
                print('diloom edit journey: --steps-json is not JSON (%s)' % exc)
                return 1
        if not fields:
            print('diloom edit journey: nothing to change')
            return 1
        try:
            path, changed = edit_journey(project, args.id, **fields)
        except (KeyError, ValueError) as exc:
            print(str(exc).strip("'\""))
            return 1
        subject = 'Journey %s: %s changed' % (args.id, ', '.join(fields))
        trailers.append(('Diloom-Journey', args.id))
    else:
        import products as pr
        prods, _o, _u, _p = pr.inventory(project)
        prod = pr.find(prods, args.product)
        if not prod:
            print('no product %r: %s' % (args.product, ', '.join(p['id'] for p in prods)))
            return 1
        fields = {k: getattr(args, k) for k in ('title', 'status', 'vision', 'objectives')
                  if getattr(args, k) is not None}
        if args.indicators_json is not None:
            try:
                fields['indicators'] = json.loads(args.indicators_json)
            except ValueError as exc:
                print('diloom edit product: --indicators-json is not JSON (%s)' % exc)
                return 1
        if not fields:
            print('diloom edit product: nothing to change')
            return 1
        try:
            path, changed = edit_product(project, prod['path'], **fields)
        except ValueError as exc:
            print('diloom edit product: %s' % exc)
            return 1
        subject = 'Product %s: %s changed' % (prod['title'], ', '.join(fields))
        trailers.append(('Diloom-Product', prod['id']))
    rel = os.path.relpath(path, project.spec_root)
    print('%s: %s' % (rel, 'changed' if changed else 'unchanged'))
    if args.commit and changed:
        import gitops
        author = gitops.parse_author(args.author) if args.author else gitops.default_author(project.spec_root)
        print(gitops.commit(project.spec_root, [path], subject, author, trailers))
    return 0


if __name__ == '__main__':
    sys.exit(main())
