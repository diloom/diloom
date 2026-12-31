#!/usr/bin/env python3
"""diloom link: the specs of OpenSpec linked to the code, their files left as OpenSpec writes them.

    diloom link [--unit UNIT] [--json]        read the specs again: an id for each new requirement, what is
                                              left to link or to check again
    diloom link <id> --code K... [--tests K...]   link one requirement by hand
    diloom link --delegate, then --collect    the coding assistant proposes the links, from the code and the
                                              tests each archived change wrote (--run: a model does)
    diloom link --accept [<id>...]            the links are right, for the wording of today

OpenSpec replaces the whole text of a requirement when a change is archived: an id line or a `- Code:` line
written there is lost. So what diloom adds to a spec of OpenSpec (openspec/specs/<capability>/spec.md, without
the front matter of diloom) lives apart, in openspec/diloom-links.yml:

    specs:
      orders:                                 # openspec/specs/orders/spec.md
        id: cap.main.orders
        unit: main
        requirements:
          main.orders.001:
            title: Order cancellation         # how it is found again; a rename is followed by `diloom link`
            status: confirmed
            code: [main.py::cancel_order]
            tests: [tests/test_orders.py::test_a_shipped_order_is_not_cancelled]
            wording: 0f3a...                  # what it said when it was linked; another wording: to check again
            reviewed: true                    # false: links proposed, nobody has accepted them

`complete` gives the text of a spec as if it were written in the layout of diloom: every tool reads and edits
that text (spec_lib.spec_rows, edit._rewrite), and `divide` puts each part back where it belongs.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

FILE = 'diloom-links.yml'
HEADER = ('# What diloom adds to the specs of OpenSpec, which stay as OpenSpec writes them (`diloom link`).\n'
          '# Requirements are found by their title; `reviewed: false` waits for `diloom link --accept`.\n')
ADDED_RE = re.compile(r'^- (Code|Tests|Roles|Parameters|Stated|Suspect|Contradiction|Replaces)\s*:')
RENAME_RE = re.compile(r'^\s*-?\s*(FROM|TO):\s*`?(?:###\s*Requirement:\s*)?(.+?)`?\s*$')
_CACHE = {}


# ---------------------------------------------------------------------------
# the file
# ---------------------------------------------------------------------------

def where(path):
    """(openspec folder, key of the spec) of .../openspec/specs/<key>/spec.md, or (None, None)."""
    head, name = os.path.split(os.path.abspath(path))
    parts = head.split(os.sep)
    if name == 'spec.md':
        for i in range(len(parts) - 1, 0, -1):
            if parts[i] == 'specs' and parts[i - 1] == 'openspec' and i + 1 < len(parts):
                return os.sep.join(parts[:i]), '/'.join(parts[i + 1:])
    return None, None


def load(openspec):
    """{key: entry} of openspec/diloom-links.yml; {} without the file."""
    path = os.path.join(openspec, FILE)
    try:
        stat = os.stat(path)
    except OSError:
        return {}
    mark = (stat.st_mtime_ns, stat.st_size)
    if _CACHE.get(path, (None,))[0] != mark:
        with open(path, encoding='utf-8') as fh:
            data = sl.load_yaml(fh.read()) or {}
        _CACHE[path] = (mark, data.get('specs') or {})
    return _CACHE[path][1]


def save(openspec, specs):
    import yaml
    path = os.path.join(openspec, FILE)
    text = HEADER + yaml.safe_dump({'specs': {k: specs[k] for k in sorted(specs)}}, sort_keys=False,
                                   allow_unicode=True, width=1000)
    _CACHE.pop(path, None)
    if os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            if fh.read() == text:
                return False
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)
    return True


def entry(path):
    """What diloom keeps apart for this spec, or None."""
    openspec, key = where(path)
    return load(openspec).get(key) if openspec else None


def file_of(path):
    """The file of links next to a linked spec, or None."""
    return os.path.join(where(path)[0], FILE) if entry(path) else None


# ---------------------------------------------------------------------------
# one text out of two files, and back
# ---------------------------------------------------------------------------

def _front(kept, lines):
    """The front matter a linked spec would have in the layout of diloom."""
    import import_specs as im
    title = next((m.group(1) for m in map(im.TITLE_RE.match, lines) if m), '')
    title = re.sub(r'\s+specification$', '', title, flags=re.I) or kept['id'].split('.')[-1]
    if title == title.lower():
        title = title.replace('_', ' ').replace('-', ' ').capitalize()
    said = im._purpose(lines)
    front = {'id': kept['id'], 'type': 'capability', 'module': kept['unit'], 'title': title,
             'description': title if not said or said.startswith('TBD') else said, 'status': 'draft'}
    front.update(kept.get('front') or {})
    if kept.get('retired'):     # read by edit.next_id: the id of a requirement removed is never given again
        front['retired'] = ' '.join('`%s`' % rid for rid in kept['retired'])
    return front


def _added(req):
    lines = []
    for name, key in (('Code', 'code'), ('Tests', 'tests')):
        if req.get(key):
            lines.append('- %s: %s' % (name, ', '.join('`%s`' % ref for ref in req[key])))
    return lines + list(req.get('more') or [])


def rows(text, kept):
    """[(line number in the file, line)] of the spec as the layout of diloom would write it; a line diloom
    adds has the number of the line it follows."""
    lines = text.split('\n')
    head = ['---'] + ['%s: %s' % (k, json.dumps(v, ensure_ascii=False)) for k, v in _front(kept, lines).items()] + ['---']
    out = [(1, line) for line in head]
    by_title = {}
    for rid, req in (kept.get('requirements') or {}).items():
        by_title.setdefault(req['title'], (rid, req))
    pending, last = [], None        # what goes under the statement; where it ends in `out`

    def flush():
        if pending:
            number = out[last][0]
            out[last + 1:last + 1] = [(number, '')] + [(number, line) for line in pending]
            del pending[:]
    for number, line in enumerate(lines, start=1):
        match = sl.REQ_RE.match(line)
        if match or line.startswith('## ') or sl.SCENARIO_RE.match(line):
            flush()
        out.append((number, line))
        if match:
            rid, req = by_title.pop(match.group(1), (None, None))
            if rid:
                out.append((number, '`%s` · **%s**%s' % (rid, req.get('status') or sl.PROPOSED,
                                                         ' · ' + req['feature'] if req.get('feature') else '')))
                pending = _added(req)
        if line.strip():
            last = len(out) - 1
    flush()
    return out


def complete(text, kept):
    return '\n'.join(line for _n, line in rows(text, kept))


def plain(text):
    """A requirement (or a spec) without the lines diloom adds: what OpenSpec merges."""
    out, heading = [], False
    in_req = in_scenario = False
    for line in text.split('\n'):
        if sl.REQ_RE.match(line):
            in_req, in_scenario, heading = True, False, True
        elif line.startswith('## '):
            in_req = False
        elif sl.SCENARIO_RE.match(line):
            in_scenario = True
        elif in_req and not in_scenario:
            if heading and line.strip():
                heading = False
                if sl.ID_RE.search(line):
                    continue
            if ADDED_RE.match(line):
                if out and not out[-1].strip() and not (len(out) > 1 and sl.REQ_RE.match(out[-2])):
                    out.pop()       # the empty line above what diloom adds
                continue
        out.append(line)
    return '\n'.join(out)


def divide(text, kept):
    """(text of the file, entry) from a text in the layout of diloom: the inverse of `complete`."""
    fm, body, _n = sl.split_front_matter(text)
    raw = plain(body)
    front = sl.load_yaml(fm) or {}
    usual = _front({k: v for k, v in kept.items() if k != 'front'}, raw.split('\n'))
    more = {k: v for k, v in front.items() if usual.get(k) != v}
    new = {k: v for k, v in kept.items() if k not in ('front', 'requirements')}
    if more:
        new['front'] = more
    before, new['requirements'] = kept.get('requirements') or {}, {}
    lines = body.split('\n')
    starts = [i for i, line in enumerate(lines) if sl.REQ_RE.match(line)] + [len(lines)]
    for a, b in zip(starts, starts[1:]):
        block = lines[a:b]
        head = next((line for line in block[1:] if line.strip()), '')
        found = sl.ID_RE.search(head)
        if not found:
            continue
        rid = found.group(1)
        status, feature = sl.STATUS_RE.search(head), sl.FEATURE_RE.search(head)
        req = {'title': sl.REQ_RE.match(block[0]).group(1), 'status': status.group(1) if status else sl.PROPOSED}
        if feature:
            req['feature'] = feature.group(1)
        added = []
        for line in block:
            if sl.SCENARIO_RE.match(line) or line.startswith('## '):
                break
            if ADDED_RE.match(line):
                added.append(line)
        for name, key in (('Code', 'code'), ('Tests', 'tests')):
            refs = [r for line in added if line.startswith('- %s' % name) for r in sl.ANCHOR_RE.findall(line)]
            if refs:
                req[key] = refs
        rest = [line for line in added if not line.startswith(('- Code', '- Tests'))]
        if rest:
            req['more'] = rest
        old = before.get(rid) or {}
        for key in ('wording', 'reviewed'):
            if key in old:
                req[key] = old[key]
        new['requirements'][rid] = req
    gone = [rid for rid in before if rid not in new['requirements']]
    if gone:
        new['retired'] = sorted(set(kept.get('retired') or []) | set(gone))
    return raw, new


def rewrite(path, change):
    """Apply `change` to a linked spec, read and written as one text; True when something changed."""
    openspec, key = where(path)
    specs = dict(load(openspec))
    with open(path, encoding='utf-8') as fh:
        text = fh.read()
    before = complete(text, specs[key])
    after = change(before)
    if after == before:
        return False
    raw, new = divide(after, specs[key])
    if raw != text:
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(raw)
    old, words = specs[key].get('requirements') or {}, wordings(raw, new)
    for rid, req in new['requirements'].items():
        if {k: req.get(k) for k in ('code', 'tests')} != {k: (old.get(rid) or {}).get(k) for k in ('code', 'tests')}:
            req.update(wording=words[rid], reviewed=True)       # linked by whoever makes this change
    specs[key] = new
    save(openspec, specs)
    return True


# ---------------------------------------------------------------------------
# what the specs say today
# ---------------------------------------------------------------------------

def requirements(text, kept):
    """The requirements of the text of a spec, as spec_lib.parse_spec gives them."""
    return sl.parse_rows(rows(text, kept), kept['unit'], '')


def wordings(text, kept):
    import validations as vl
    return {r['id']: vl.wording(r) for r in requirements(text, kept) if r['id']}


def to_link(req, wording):
    """Why the links of a requirement wait for someone: 'unlinked', 'reworded', 'proposed', or ''."""
    if not req.get('code'):
        return 'unlinked'
    if req.get('wording') != wording:
        return 'reworded'
    return '' if req.get('reviewed') else 'proposed'


def in_openspec_layout(project):
    """[(path, key)] of the specs without the front matter of diloom, in this spec root."""
    out = []
    for path in sl.find_specs(project.code_root, project.openspec('specs')):
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        fm = sl.load_yaml(sl.split_front_matter(text)[0]) or {}
        if not fm.get('id') and any(sl.REQ_RE.match(line) for line in text.split('\n')):
            out.append((path, where(path)[1]))
    return out


def archived_renames(openspec, key):
    """{former title: new title} from the RENAMED sections of the changes archived on this spec."""
    out, base = {}, os.path.join(openspec, 'changes', 'archive')
    for name in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        path = os.path.join(base, name, 'specs', *key.split('/'), 'spec.md')
        if not os.path.exists(path):
            continue
        with open(path, encoding='utf-8') as fh:
            former = None
            for line in fh:
                m = RENAME_RE.match(line)
                if m and m.group(1) == 'FROM':
                    former = m.group(2)
                elif m and former:
                    out[former], former = m.group(2), None
    return out


def capability(project, unit, key, taken):
    """The id of the capability of a spec: cap.<unit>.<name of its folder>."""
    import import_specs as im
    names = [im.slug(p) for p in key.split('/')]
    if len(names) > 1 and names[0] == im.slug(unit):
        names = names[1:]
    cap = 'cap.%s.%s' % (unit, '_'.join(names))
    n = 2
    while cap in taken:
        cap, n = 'cap.%s.%s_%d' % (unit, '_'.join(names), n), n + 1
    return cap


def unit_for(project, key, unit=None):
    """The unit a new spec describes: the one given, the only one, or the one of its name; else None."""
    if unit:
        return unit
    units = project.all_units()
    names = [p.replace('-', '_').lower() for p in key.split('/')]
    named = [u for u in units if u.lower() in names]
    return units[0] if len(units) == 1 else named[0] if len(named) == 1 else None


def sync(project, unit=None, choose=unit_for):
    """Read the specs of OpenSpec again: ids for the new requirements, renames followed, the ids of the
    requirements removed retired. {'specs': [...], 'homeless': [keys no unit is known for], 'changed': bool}"""
    import validations as vl
    openspec = project.openspec()
    specs, out, homeless = dict(load(openspec)), [], []
    here = in_openspec_layout(project)
    taken = {sl.read_front_matter(p).get('id') for p in sl.find_specs(project.code_root, project.openspec('specs'))}
    for path, key in here:
        kept = json.loads(json.dumps(specs.get(key) or {}))
        if not kept:
            home = choose(project, key, unit)
            if not home:
                homeless.append(key)
                continue
            kept = {'id': capability(project, home, key, taken), 'unit': home, 'requirements': {}}
            taken.add(kept['id'])
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        known = kept.setdefault('requirements', {})
        titles = [r['title'] for r in requirements(text, dict(kept, requirements={}))]
        said = {r['title']: r for r in requirements(text, dict(kept, requirements={}))}
        report = {'key': key, 'path': path, 'new': [], 'renamed': [], 'removed': []}
        lost = [rid for rid, r in known.items() if r['title'] not in said]
        fresh = [t for t in dict.fromkeys(titles) if t not in {r['title'] for r in known.values()}]
        renamed = archived_renames(openspec, key)
        for rid in lost:
            former = title = known[rid]['title']
            while title in renamed and title not in fresh:
                title = renamed.pop(title)
            if title not in fresh:      # the same rule under another title
                title = next((t for t in fresh if vl.wording(dict(said[t], title=former)) == known[rid].get('wording')), None)
            if title:
                fresh.remove(title)
                known[rid]['title'] = title
                if vl.wording(dict(said[title], title=former)) == known[rid].get('wording'):
                    known[rid]['wording'] = vl.wording(said[title])      # only its name changed
                report['renamed'].append((rid, former, title))
            else:
                kept['retired'] = sorted(set(kept.get('retired') or []) | {rid})
                report['removed'].append((rid, known.pop(rid)['title']))
        prefix = kept['id'][len('cap.'):]
        used = [int(r.rsplit('.', 1)[1]) for r in list(known) + list(kept.get('retired') or [])]
        for n, title in enumerate(fresh, start=max(used, default=0) + 1):
            rid = '%s.%03d' % (prefix, n)
            known[rid] = {'title': title, 'status': sl.PROPOSED}
            report['new'].append((rid, title))
        specs[key] = kept
        out.append(report)
    present = {key for _path, key in here}
    for key in [k for k in specs if k not in present]:
        path = project.openspec('specs', *key.split('/'), 'spec.md')
        if not os.path.exists(path):        # the whole spec removed or moved
            out.append({'key': key, 'path': path, 'new': [], 'renamed': [],
                        'removed': [(rid, r['title']) for rid, r in (specs[key].get('requirements') or {}).items()]})
            del specs[key]
    changed = (bool(specs) or os.path.exists(os.path.join(openspec, FILE))) and save(openspec, specs)
    return {'specs': out, 'homeless': homeless, 'changed': changed}


def state(project):
    """[{id, title, spec, why, code, tests, status}] of the requirements linked apart, in order."""
    out = []
    for key, kept in sorted(load(project.openspec()).items()):
        path = project.openspec('specs', *key.split('/'), 'spec.md')
        if not os.path.exists(path):
            continue
        with open(path, encoding='utf-8') as fh:
            words = wordings(fh.read(), kept)
        for rid, req in (kept.get('requirements') or {}).items():
            if rid in words:
                out.append({'id': rid, 'title': req['title'], 'spec': os.path.relpath(path, project.spec_root),
                            'status': req.get('status'), 'code': req.get('code') or [], 'tests': req.get('tests') or [],
                            'why': to_link(req, words[rid])})
    return out


def ids_by_title(openspec, key):
    return {r['title']: rid for rid, r in ((load(openspec).get(key) or {}).get('requirements') or {}).items()}


def key_of(openspec, module, cap):
    """The key of the linked spec holding cap.<module>.<cap>, or None."""
    return next((k for k, e in load(openspec).items() if e.get('id') == 'cap.%s.%s' % (module, cap)), None)


# ---------------------------------------------------------------------------
# linking
# ---------------------------------------------------------------------------

def set_links(project, rid, code, tests, reviewed=True):
    """Link a requirement to its code and tests; its status follows (a test: confirmed, else assumed)."""
    openspec = project.openspec()
    specs = json.loads(json.dumps(load(openspec)))
    key = next((k for k, e in specs.items() if rid in (e.get('requirements') or {})), None)
    if key is None:
        raise KeyError(rid)
    req = specs[key]['requirements'][rid]
    with open(project.openspec('specs', *key.split('/'), 'spec.md'), encoding='utf-8') as fh:
        words = wordings(fh.read(), specs[key])
    req.pop('tests', None)
    req['code'] = list(code)
    if tests:
        req['tests'] = list(tests)
    if req.get('status') != 'contradictory':
        req['status'] = 'confirmed' if tests and reviewed else 'assumed'      # a proposal confirms nothing
    req.update(wording=words.get(rid), reviewed=reviewed)
    save(openspec, specs)


def accept(project, ids=()):
    """The links proposed or to check again are right: [ids accepted]."""
    openspec = project.openspec()
    specs, done = json.loads(json.dumps(load(openspec))), []
    for item in state(project):
        if item['why'] in ('proposed', 'reworded') and (not ids or item['id'] in ids):
            key = where(os.path.join(project.spec_root, item['spec']))[1]
            with open(os.path.join(project.spec_root, item['spec']), encoding='utf-8') as fh:
                words = wordings(fh.read(), specs[key])
            req = specs[key]['requirements'][item['id']]
            if item['why'] == 'proposed' and req.get('tests') and req.get('status') == 'assumed':
                req['status'] = 'confirmed'
            req.update(wording=words[item['id']], reviewed=True)
            done.append(item['id'])
    if done:
        save(openspec, specs)
    return done


WHY = {'unlinked': 'not linked to its code yet', 'reworded': 'reworded since it was linked: check its code and tests',
       'proposed': 'links proposed, to accept'}


STRAYS = ('written by a change but in no unit, so never proposed: %s\n'
          '    add them to a unit in openspec/config.yaml, then run diloom link again')


def told(result, items, found=None, strays=()):
    """What `diloom link` answers; `found`: what each requirement waiting could be linked to."""
    out = []
    for spec in result['specs']:
        for rid, title in spec['new']:
            out.append('new       %s  %s' % (rid, title))
        for rid, former, title in spec['renamed']:
            out.append('renamed   %s  %s -> %s' % (rid, former, title))
        for rid, title in spec['removed']:
            out.append('removed   %s  %s' % (rid, title))
    if out:
        out.append('')
    for key in result['homeless']:
        out.append('openspec/specs/%s: which unit does it describe? diloom link --unit <unit> (units: openspec/config.yaml)' % key)
    if strays:
        out += [STRAYS % ', '.join(sorted(strays)), '']
    waiting = [i for i in items if i['why']]
    for item in waiting:
        out.append('%s  %s' % (item['id'], item['title']))
        out.append('    ' + WHY[item['why']])
        for name in ('code', 'tests'):
            if item[name]:
                out.append('    %-6s%s' % (name, ', '.join(item[name])))
        if item['id'] in (found or {}):
            import link_search
            out += link_search.told(item, found[item['id']])
    if waiting:
        out.append('')
    out.append('%d requirement%s of OpenSpec, %d linked%s' % (
        len(items), '' if len(items) == 1 else 's', len([i for i in items if i['code']]),
        ', %d to look at' % len(waiting) if waiting else ''))
    if any(i['why'] == 'unlinked' for i in waiting):
        out.append('link them: ask your coding assistant "link the specs to the code" (diloom link --delegate)')
        out.append('link one yourself: diloom link <id> --code <file>::<function> --tests <file>::<test>')
    if any(i['why'] in ('proposed', 'reworded') for i in waiting):
        out.append('when they are right: diloom link --accept [<id>...]')
    if not waiting and items:
        out.append('next: diloom graph')
    return '\n'.join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='diloom link', description=__doc__.split('\n')[0])
    parser.add_argument('ids', nargs='*', help='requirements (with --code, --accept)')
    parser.add_argument('--unit', help='the unit the specs not linked yet describe')
    parser.add_argument('--code', nargs='+', metavar='KEY', help='<file>::<symbol> implementing the requirement')
    parser.add_argument('--tests', nargs='+', metavar='KEY', default=[], help='<file>::<test> verifying it')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--delegate', action='store_true', help='write the request for the coding assistant')
    mode.add_argument('--collect', action='store_true', help="keep the assistant's answer, as links to accept")
    mode.add_argument('--run', action='store_true', help='let the model configured propose the links')
    mode.add_argument('--accept', action='store_true', help='the links are right (all of them, or those named)')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    if args.unit and not project.is_unit(args.unit):
        parser.error('no unit %s: %s' % (args.unit, ', '.join(project.all_units()) or 'none in openspec/config.yaml'))
    if args.code and len(args.ids) != 1:
        parser.error('--code links one requirement: name it')
    if args.tests and not args.code:
        parser.error('--tests goes with --code')
    mode = 'delegate' if args.delegate else 'collect' if args.collect else 'run' if args.run else ''
    if args.code and mode:
        parser.error('--code links by hand: not with --%s' % mode)
    if args.json and mode:
        parser.error('--json shows what is left: not with --%s' % mode)
    import link_search
    search = link_search.Search(project) if in_openspec_layout(project) else None
    result = sync(project, args.unit, search.unit_for if search else unit_for)
    known = {i['id']: i for i in state(project)}
    unknown = [i for i in args.ids if i not in known]
    if unknown:
        print('diloom link: no such requirement among the specs of OpenSpec: %s' % ', '.join(unknown), file=sys.stderr)
        return 2
    if args.code:
        unit = args.ids[0].split('.')[0]
        symbols = {s.key for u in project.all_units() for s in sl.module_symbols(project.code_root, u)}
        wrong = [k for k in args.code + args.tests if project.anchor_key(unit, k) not in symbols]
        if wrong:
            print('diloom link: not found in the code: %s' % ', '.join(wrong), file=sys.stderr)
            return 2
        set_links(project, args.ids[0], args.code, args.tests)
    if args.accept:
        done = accept(project, args.ids)
        if not args.json:
            print('%d accepted%s' % (len(done), ': ' + ', '.join(done) if done else ''))
    if mode and search and not result['homeless']:
        code = link_search.choose(project, search, mode, args.ids)
        if code or mode == 'delegate':
            if search.strays:
                print(STRAYS % ', '.join(sorted(search.strays)))
            return code
    items = state(project)
    found = link_search.as_json(link_search.waiting(project, search)) if search else {}
    if args.json:
        print(json.dumps(dict(result, strays=sorted(search.strays) if search else [], requirements=[dict(i, candidates=found[i['id']]) if i['id'] in found else i
                                                    for i in items]), ensure_ascii=False, indent=1))
    elif not items and not result['homeless']:
        print('no spec of OpenSpec here: nothing to link')
    else:
        print(told(result, items, found, search.strays if search else ()))
    return 2 if result['homeless'] else 0


if __name__ == '__main__':
    sys.exit(main())
