#!/usr/bin/env python3
"""The alerts of `diloom diff` a person said are meant, with the reason (review.behaviour.020).

They are kept in `.diloom-accepted.yml`, at the top of the repository, committed with the code: the
terminal, the editor, the change request and the team read the same. Nothing is hidden by it: an
alert accepted is listed apart, with its reason and who gave it, and no longer counts as one.

An entry holds for one route and one change of its guards, or for one access right and what it was:
the same route losing another guard is an alert again.
"""
import datetime
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

FILE = '.diloom-accepted.yml'
ROUTES = ('opened', 'unsure', 'changed')        # the lists of routes that can be accepted
KEYS = ('route', 'application', 'before', 'after', 'right', 'was')      # what an entry holds for
LONGEST = 300
HEADER = """\
# Alerts of `diloom diff` that are meant, and why. Written by `diloom diff --accept`, or by hand.
# Each holds for one route and one change of its guards: another change is an alert again.
"""


class Refused(Exception):
    """An entry that cannot be read, or an alert that is not there."""


def key_of(kind, row):
    """What an alert is, whatever list it is in and wherever its file goes."""
    if kind == 'widened':
        return {'right': row['text'], 'was': row.get('was') or ''}
    out = {'route': '%s %s' % (row['verb'], row['path'])}
    if row.get('app'):
        out['application'] = row['app']
    return dict(out, before=sorted(row['before']), after=sorted(set(row['after']) | set(row.get('unknown') or ())))


def name(kind, row):
    """The alert, short, to be named on a command line."""
    return hashlib.sha256(json.dumps(key_of(kind, row), sort_keys=True).encode()).hexdigest()[:12]


def label(kind, row):
    return row['text'].replace('`', '') if kind == 'widened' else '%s %s' % (row['verb'], row['path'])


def parse(text):
    """The entries of the file; Refused says which one cannot be read."""
    import yaml
    try:
        entries = sl.load_yaml(text) or []
    except yaml.YAMLError as exc:
        raise Refused('%s cannot be read: %s' % (FILE, ' '.join(str(exc).split())))
    if not isinstance(entries, list):
        raise Refused('%s should be a list of entries' % FILE)
    for i, e in enumerate(entries, 1):
        if not isinstance(e, dict) or not (isinstance(e.get('route'), str) or isinstance(e.get('right'), str)):
            raise Refused('%s: entry %d names no route and no right' % (FILE, i))
        if not str(e.get('reason') or '').strip():
            raise Refused('%s: entry %d (%s) gives no reason' % (FILE, i, e.get('route') or e.get('right')))
        for k in ('before', 'after'):
            if not isinstance(e.get(k) or [], list):
                raise Refused('%s: entry %d: %s should be a list' % (FILE, i, k))
    return entries


def path_of(top):
    """The file, never through a link: a repository could make it lead out of itself."""
    path = os.path.join(top, FILE)
    if os.path.islink(path):
        raise Refused('%s is a link: it should be a file of the repository' % FILE)
    return path


def read(top):
    path = path_of(top)
    if not os.path.isfile(path):
        return []
    with open(path, encoding='utf-8') as fh:
        return parse(fh.read())


def _key(entry):
    if 'right' in entry:
        return json.dumps({'right': entry['right'], 'was': str(entry.get('was') or '')}, sort_keys=True)
    out = {'route': entry['route'], 'before': sorted(map(str, entry.get('before') or [])),
           'after': sorted(map(str, entry.get('after') or []))}
    if entry.get('application'):
        out['application'] = str(entry['application'])
    return json.dumps(out, sort_keys=True)


def alerts(result):
    """[(kind, row)] of what can be accepted."""
    return [(k, r) for k in ROUTES for r in result['routes'][k]] + [('widened', r) for r in result['rules']['widened']]


def apply(result, entries):
    """Takes the accepted alerts out of their lists, into `result['accepted']`."""
    by_key = {_key(e): e for e in entries}
    out = []
    for kind, row in alerts(result):
        entry = by_key.get(json.dumps(key_of(kind, row), sort_keys=True))
        if entry:
            (result['rules'] if kind == 'widened' else result['routes'])[kind].remove(row)
            out.append(dict(row, kind=kind, reason=' '.join(str(entry['reason']).split()), by=str(entry.get('by') or ''),
                            date=str(entry.get('date') or '')))
    result['accepted'] = out
    return result


def write(top, entries):
    path = path_of(top)
    lines = [HEADER.rstrip('\n')]
    for e in sorted(entries, key=_key):
        first = True
        for k in KEYS + ('reason', 'by', 'date'):
            if e.get(k) or k in ('before', 'after') and 'route' in e:
                value = [str(x) for x in e.get(k) or []] if k in ('before', 'after') else str(e[k])
                lines.append('%s%s: %s' % ('- ' if first else '  ', k, json.dumps(value, ensure_ascii=False)))
                first = False
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')
    return path


def _chosen(named, rows):
    """The alerts a person names, by the name diloom gives them or as they are written."""
    out = []
    for n in named:
        found = [(k, r) for k, r in rows if n in (name(k, r), label(k, r))]
        if not found:
            raise Refused('no alert named %r in this comparison' % n)
        if len({name(k, r) for k, r in found}) > 1:
            raise Refused('%s is an alert of several applications: name one, %s' % (
                n, ' or '.join('%s (%s)' % (name(k, r), r.get('file')) for k, r in found)))
        out += found[:1]
    return out


def accept(top, result, named, reason, by):
    """The alerts named are meant. Returns their labels."""
    reason = ' '.join((reason or '').split())
    if not reason:
        raise Refused('say why it is meant: --reason "..."')
    if len(reason) > LONGEST:
        raise Refused('the reason is longer than %d characters' % LONGEST)
    chosen = _chosen(named, alerts(result))
    entries = {_key(e): e for e in read(top)}
    for kind, row in chosen:
        entry = dict(key_of(kind, row), reason=reason, by=by, date=datetime.date.today().isoformat())
        entries[_key(entry)] = entry
    write(top, list(entries.values()))
    return [label(k, r) for k, r in chosen]


def withdraw(top, result, named):
    """The alerts named are alerts again. `result` has been through `apply`."""
    chosen = _chosen(named, [(r['kind'], r) for r in result['accepted']])
    gone = {json.dumps(key_of(k, r), sort_keys=True) for k, r in chosen}
    left = [e for e in read(top) if _key(e) not in gone]
    if left:
        write(top, left)
    else:
        os.remove(path_of(top))
    return [label(k, r) for k, r in chosen]
