"""diloom import openspec: OpenSpec specs taken in as capabilities of a unit
(cap.connectors.imports).

    diloom import openspec SOURCE --unit UNIT [--write] [--move] [--force] [--json]

SOURCE is an OpenSpec folder (a project, its openspec/, its specs/, one
capability folder) or one spec.md. Each spec becomes
openspec/specs/<unit>/<capability>/spec.md: a front matter, its text kept word
for word, each requirement given an id line `<unit>.<capability>.NNN` ·
**proposed**, scenario steps written GIVEN/WHEN/THEN/AND. No model is called.
Without --write it only shows what it would write.
"""
import argparse
import json
import os
import re
import sys

import spec_lib as sl

TITLE_RE = re.compile(r'^#\s+(.+?)\s*$')
SECTION_RE = re.compile(r'^##\s+(.+?)\s*$')
# a step of a scenario: bold keyword in any case, or a bare keyword in capitals
STEP_BOLD_RE = re.compile(r'^\s*[-*]\s+(?:\*\*|__)(given|when|then|and|but)(?:\*\*|__)\s*:?\s*(.*)$', re.I)
STEP_BARE_RE = re.compile(r'^\s*[-*]\s+(GIVEN|WHEN|THEN|AND|BUT)\b\s*:?\s*(.*)$')
UNIT_RE = re.compile(r'^[a-z0-9_]+$')


def slug(name):
    return re.sub(r'_+', '_', re.sub(r'[^a-z0-9]+', '_', name.lower())).strip('_')


def _yaml_str(text):
    return json.dumps(text, ensure_ascii=False)


def locate(source):
    """(folder to search for specs, folder of open changes or None) of a
    source; one file: (the file, None)."""
    source = os.path.abspath(source)
    if os.path.isfile(source):
        return source, None
    for base in (os.path.join(source, 'openspec'), source):
        if os.path.isdir(os.path.join(base, 'specs')):
            return os.path.join(base, 'specs'), os.path.join(base, 'changes')
    if os.path.basename(source) == 'specs':
        return source, os.path.join(os.path.dirname(source), 'changes')
    return source, None


def spec_files(where):
    if os.path.isfile(where):
        return [where]
    out = []
    for dirpath, dirs, files in os.walk(where):
        dirs[:] = sorted(d for d in dirs if d != 'changes')
        if 'spec.md' in files:
            out.append(os.path.join(dirpath, 'spec.md'))
    return sorted(out)


def open_changes(changes):
    if not changes or not os.path.isdir(changes):
        return []
    return sorted(d for d in os.listdir(changes)
                  if d != 'archive' and os.path.isdir(os.path.join(changes, d)))


def _purpose(lines):
    """First paragraph of the Purpose section, on one line."""
    inside, para = False, []
    for line in lines:
        m = SECTION_RE.match(line)
        if m:
            if inside:
                break
            inside = m.group(1).strip().lower() == 'purpose'
            continue
        if inside:
            if line.strip():
                para.append(line.strip())
            elif para:
                break
    return ' '.join(para)


def _step(line):
    m = STEP_BOLD_RE.match(line) or STEP_BARE_RE.match(line)
    if not m:
        return None
    word = m.group(1).upper()
    return '- **%s** %s' % ('AND' if word == 'BUT' else word, m.group(2).strip())


def convert(text, unit, cap):
    """(diloom spec text, summary) of one OpenSpec spec, or (None, reason)."""
    fm, body, _n = sl.split_front_matter(text)
    if fm and (sl.load_yaml(fm) or {}).get('id'):
        return None, "already in diloom's layout"
    lines = body.split('\n')
    if not any(sl.REQ_RE.match(line) for line in lines):
        return None, 'no requirement in it'
    prefix = '%s.%s' % (unit, cap)
    title = next((TITLE_RE.match(line).group(1) for line in lines if TITLE_RE.match(line)), '')
    title = re.sub(r'\s+specification$', '', title, flags=re.I) or cap.replace('_', ' ').capitalize()
    description = _purpose(lines) or title

    # ids written in the source for this capability are kept; the others follow
    kept = set()
    for i, line in enumerate(lines):
        if sl.REQ_RE.match(line):
            nxt = next((ln for ln in lines[i + 1:] if ln.strip()), '')
            m = sl.ID_RE.search(nxt)
            if m and m.group(1).startswith(prefix + '.'):
                kept.add(m.group(1))
    used = {int(r.rsplit('.', 1)[1]) for r in kept}
    counter = [0]

    def next_id():
        counter[0] += 1
        while counter[0] in used:
            counter[0] += 1
        return '%s.%03d' % (prefix, counter[0])

    out, reqs, scenarios, without = [], 0, 0, 0
    in_req = in_scenario = False
    req_scenarios = 0
    i = 0
    while i < len(lines):
        line = lines[i]
        if sl.REQ_RE.match(line) or SECTION_RE.match(line):
            if in_req and not req_scenarios:
                without += 1
            in_req = in_scenario = False
        if sl.REQ_RE.match(line):
            in_req, req_scenarios = True, 0
            reqs += 1
            out.append(line)
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            m = sl.ID_RE.search(lines[j]) if j < len(lines) else None
            if m and m.group(1).startswith(prefix + '.'):
                rid, i = m.group(1), j      # the old id line is rewritten
            else:
                rid = next_id()
            out.append('`%s` · **%s**' % (rid, sl.PROPOSED))
            i += 1
            continue
        if in_req and sl.SCENARIO_RE.match(line):
            in_scenario = True
            req_scenarios += 1
            scenarios += 1
        elif in_scenario:
            step = _step(line)
            if step:
                line = step
        out.append(line)
        i += 1
    if in_req and not req_scenarios:
        without += 1

    head = ['---',
            'id: cap.%s' % prefix,
            'type: capability',
            'module: %s' % unit,
            'title: %s' % _yaml_str(title),
            'description: %s' % _yaml_str(description),
            'status: draft',
            '---']
    spec = '\n'.join(head + out).rstrip('\n') + '\n'
    return spec, {'requirements': reqs, 'scenarios': scenarios,
                  'without_scenario': without, 'kept_ids': sorted(kept)}


def _shown(path, root):
    """A path relative to the spec root when inside it, else absolute."""
    rel = os.path.relpath(path, root)
    return path if rel.startswith('..') else rel


def run(project, source, unit, write=False, move=False, force=False):
    where, changes = locate(source)
    root = project.spec_root
    result = {'unit': unit, 'written': write, 'capabilities': [], 'left_out': [],
              'changes': open_changes(changes),
              'unit_known': project.is_unit(unit)}
    seen = {}
    for path in spec_files(where):
        rel = _shown(path, root)
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        cap = slug(os.path.basename(os.path.dirname(path)))
        spec, info = convert(text, unit, cap) if cap else (None, 'no capability name')
        if spec is None:
            result['left_out'].append({'source': rel, 'reason': info})
            continue
        if cap in seen:
            result['left_out'].append({'source': rel, 'reason': 'capability %s already taken from %s'
                                       % (cap, seen[cap])})
            continue
        seen[cap] = rel
        target = project.openspec('specs', unit, cap, 'spec.md')
        exists = os.path.exists(target)
        if exists and not force:
            state = 'kept, exists'
        elif write:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, 'w', encoding='utf-8') as fh:
                fh.write(spec)
            state = 'overwritten' if exists else 'written'
            if move and os.path.abspath(path) != os.path.abspath(target):
                os.remove(path)
                state += ', original removed'
                try:
                    os.rmdir(os.path.dirname(path))
                except OSError:
                    state += ' (its folder kept: other files)'
        else:
            state = 'to overwrite' if exists else 'to write'
        result['capabilities'].append(dict(info, capability='cap.%s.%s' % (unit, cap), source=rel,
                                           target=os.path.relpath(target, root), state=state))
    return result


def report(result):
    lines = []
    for c in result['capabilities']:
        lines.append('%-28s %3d requirements, %3d scenarios  %s -> %s  %s' % (
            c['capability'], c['requirements'], c['scenarios'], c['source'], c['target'], c['state']))
        if c['without_scenario']:
            lines.append('%28s %d requirement(s) without scenario (the graph warns)' % ('', c['without_scenario']))
    for item in result['left_out']:
        lines.append('left out  %s: %s' % (item['source'], item['reason']))
    for name in result['changes']:
        lines.append('change %s still open: not imported; archive it first (openspec archive %s)'
                     % (name, name))
    if not result['capabilities']:
        lines.append('no OpenSpec spec to import')
    elif not result['written']:
        lines.append('nothing written: add --write (and --move to remove the originals)')
    else:
        lines.append('next: diloom graph; anchor each requirement in its code (- Code: / - Tests:), '
                     'then make it assumed or confirmed')
    if not result['unit_known']:
        lines.append('unit %s is not in openspec/config.yaml: add it under units:' % result['unit'])
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='diloom import', description=__doc__.split('\n')[0])
    parser.add_argument('format', choices=('openspec',), help='format of the specs to take in')
    parser.add_argument('source', help='an OpenSpec folder or one spec.md')
    parser.add_argument('--unit', required=True, help='unit the capabilities go to')
    parser.add_argument('--write', action='store_true', help='write the capabilities (else only show them)')
    parser.add_argument('--move', action='store_true', help='with --write: remove each original written again')
    parser.add_argument('--force', action='store_true', help='overwrite a capability that exists')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    args = parser.parse_args(argv)
    if not UNIT_RE.match(args.unit):
        parser.error('unit %r: lowercase letters, digits and _ only' % args.unit)
    if args.move and not args.write:
        parser.error('--move needs --write')
    if not os.path.exists(args.source):
        parser.error('%s: no such file or folder' % args.source)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    result = run(project, args.source, args.unit, args.write, args.move, args.force)
    print(json.dumps(result, ensure_ascii=False, indent=1) if args.json else report(result))
    return 0


if __name__ == '__main__':
    sys.exit(main())
