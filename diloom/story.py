#!/usr/bin/env python3
"""diloom story: what a product became, release by release, read from its code.

    diloom story [--repo CODE] [--releases N | --from TAG] [--output story.html] [--name NAME] [--json]

Each release (a git tag) is compared with the one before, as `diloom diff` does:
its new routes grouped by what they serve, the routes gone, the guards that
changed, the declared rules. One HTML page, no script loaded from elsewhere, to
keep, send or publish. No specs, no configuration, no model; no code is run.
"""
import argparse
import collections
import concurrent.futures
import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import behaviour as bh  # noqa: E402

VERSION_RE = re.compile(r'^(?!(?i:branch|develop|dev|nightly|beta|alpha|test|cloud))(?:[A-Za-z][\w@/]*[-@/_])?v?'
                        r'(\d{1,4})\.(\d{1,4})(?:\.(\d{1,4}))?$')
VERBS = {'api', 'v1', 'v2', 'v3', 'v4', 'rest', 'app', 'public', 'web', 'internal'}


def releases(repo, limit=None, start=None):
    """[(tag, date)] oldest first: the versions, pre-releases left out; one per minor
    version (its first tag) when they are more than `limit`."""
    out = []
    fields = '%(refname:short)%00%(creatordate:short)'
    for row in bh.git(repo, 'for-each-ref', 'refs/tags', '--sort=creatordate', '--format=' + fields).decode().split('\n'):
        tag, _, date = row.partition('\0')
        m = VERSION_RE.match(re.sub(r'-(?:dev|stable|release)$', '', tag))
        if m:
            out.append((tuple(int(x or 0) for x in m.groups()), tag, date))
    if start:
        names = [t for _v, t, _d in out]
        if start not in names:
            raise bh.Unreadable('%s: no such release' % start)
        out = out[names.index(start):]
    if limit and len(out) > limit:
        first = {}
        for v, tag, date in out:
            first.setdefault(v[:2], (v, tag, date))
        last = out[-1]
        out = sorted(first.values(), key=lambda x: (x[2], x[0]))
        out = out + [last] if last not in out else out
    out = out[-limit:] if limit else out
    return [(tag, date) for _v, tag, date in out]


def area(path):
    """What a route serves: the first word of its path that is not plumbing."""
    for part in path.strip('/').split('/'):
        if part and part.lower() not in VERBS and not re.match(r'^(?:[{<\[:]|v?\d)', part):
            return re.sub(r'[-_]+', ' ', re.sub(r'\.\w+$', '', part)).lower()
    return 'home'


def _step(job):
    repo, before, after = job
    return bh.compare(repo, before, after, paths=True)


def build(repo, limit=12, start=None, workers=None):
    tags = releases(repo, limit, start)
    if len(tags) < 2:
        raise bh.Unreadable('fewer than two releases tagged (git fetch --tags in a shallow clone)')
    jobs = [(repo, a[0], b[0]) for a, b in zip(tags, tags[1:])]
    workers = workers or min(4, os.cpu_count() or 1, len(jobs))
    if workers > 1:
        with concurrent.futures.ProcessPoolExecutor(workers) as pool:
            steps = list(pool.map(_step, jobs))
    else:
        steps = [_step(j) for j in jobs]
    if not any(s['routes_read'] for s in steps):
        raise bh.Unreadable('no route could be read in these releases')
    # A release whose routes cannot be read (an older framework, a rewrite) is not one that serves none.
    counts = [steps[0]['routes_before']] + [s['routes_read'] for s in steps]
    known = [i for i, n in enumerate(counts) if n]
    if known[0] == known[-1]:
        raise bh.Unreadable('routes could be read in one release only, %s' % tags[known[0]][0])
    unread = [t for t, _d in tags[:known[0]] + tags[known[-1] + 1:]]
    tags, steps, first = tags[known[0]:known[-1] + 1], steps[known[0]:known[-1]], counts[known[0]]
    out = []
    seen = set()
    for (tag, date), step in zip(tags[1:], steps):
        r = step['routes']
        areas = collections.Counter(area(x['path']) for x in r['added'])
        left = {area(p) for p in step['paths']}
        gone = collections.Counter(a for a in (area(x['path']) for x in r['removed']) if a not in left)
        if not out:                              # what the first release already served
            seen |= left - set(areas) | {area(x['path']) for x in r['removed']}
        out.append({'tag': tag, 'date': date, 'since': step['base'], 'files': step['files_changed'],
                    'routes_read': step['routes_read'], 'added': len(r['added']), 'removed': len(r['removed']),
                    'areas': [{'name': a, 'routes': n, 'new': a not in seen}
                              for a, n in areas.most_common()],
                    'gone': [{'name': a, 'routes': n} for a, n in gone.most_common()],
                    'opened': r['opened'], 'changed': r['changed'], 'closed': r['closed'],
                    'rules': {k: len(v) for k, v in step['rules'].items()}, 'mostly_gone': bh.mostly_gone(step)})
        seen |= left
    return {'first': {'tag': tags[0][0], 'date': tags[0][1],
                      'routes_read': first}, 'unread': unread,
            'frameworks': sorted({a['framework'] for s in steps for a in s['applications']}), 'releases': out}


# ---------------------------------------------------------------------------
# the page
# ---------------------------------------------------------------------------

CSS = """
:root{--bg:#fbfaf7;--ink:#1d2321;--mute:#66706b;--line:#dedbd2;--card:#fff;--new:#1f7a5c;--gone:#a8492f;--guard:#8a5a00}
@media(prefers-color-scheme:dark){:root{--bg:#141817;--ink:#e9ece8;--mute:#98a39d;--line:#2d3532;--card:#1b211f;
--new:#6cc9a4;--gone:#eb9078;--guard:#e2b14f}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,sans-serif}
main{max-width:920px;margin:0 auto;padding:56px 20px 80px}h1{font-size:clamp(30px,6vw,52px);line-height:1.08;margin:0 0 14px;
letter-spacing:-.02em;text-wrap:balance}.lead{font-size:19px;color:var(--mute);max-width:62ch;margin:0 0 34px}
.chart{width:100%;height:auto;display:block}.chart text{fill:var(--mute);font-size:12px}
.chart rect{fill:var(--new)}.chart .was{fill:var(--line)}
section{border-top:1px solid var(--line);padding:26px 0;display:grid;grid-template-columns:150px minmax(0,1fr);gap:8px 28px}
h2{margin:0;font-size:22px;font-variant-numeric:tabular-nums}.when{color:var(--mute);font-size:14px}
p{margin:0 0 8px}ul{margin:6px 0 0;padding:0;list-style:none}.areas{display:flex;flex-wrap:wrap;gap:6px}
.areas li{border:1px solid var(--line);background:var(--card);border-radius:4px;padding:2px 9px;font-size:14px}
.areas .new{border-color:var(--new);color:var(--new)}.areas .gone{color:var(--gone);text-decoration:line-through}
.guards{margin-top:12px}.guards li{padding:7px 0;border-top:1px dashed var(--line);font-size:14px;overflow-wrap:anywhere}
code{font:13px/1.5 ui-monospace,Menlo,monospace}.mark{color:var(--guard);font-weight:600}.closed .mark{color:var(--new)}
.opened .mark{color:var(--gone)}
footer{border-top:1px solid var(--line);padding-top:22px;color:var(--mute);font-size:14px}footer code{color:var(--ink)}
@media(max-width:640px){section{grid-template-columns:1fr}}
"""
e = html.escape


def _chart(points):
    """Bars: routes at each release, the ones already there under the new ones."""
    top = max(p[1] for p in points) or 1
    width, height, gap = 880, 170, 8
    w = (width - gap * (len(points) - 1)) / len(points)
    out = ['<svg class="chart" viewBox="0 0 %d %d" role="img" aria-label="Routes at each release, from %d to %d">' % (
        width, height + 44, points[0][1], points[-1][1])]
    for i, (tag, n, added) in enumerate(points):
        x, h, new = i * (w + gap), n / top * height, min(added, n) / top * height
        out.append('<g><title>%s: %d routes, %d new</title><rect class="was" x="%.1f" y="%.1f" width="%.1f" height="%.1f"/>'
                   '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f"/></g>' % (
                       e(tag), n, added, x, 20 + height - h, w, h - new, x, 20 + height - new, w, new))
        out.append('<text x="%.1f" y="%.1f" text-anchor="middle">%d</text>' % (x + w / 2, 14 + height - h, n))
        if len(points) <= 14 or i % 2 == 0:
            out.append('<text x="%.1f" y="%d" text-anchor="middle">%s</text>' % (x + w / 2, height + 38, e(tag[:9])))
    return '\n'.join(out + ['</svg>'])


def page(story, name):
    rel, first = story['releases'], story['first']
    last = rel[-1]
    guards = sum(len(r[k]) for r in rel for k in ('opened', 'changed', 'closed'))
    out = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
           'initial-scale=1"><title>%s, told by its code</title><style>%s</style></head><body><main>' % (e(name), CSS),
           '<h1>%s, told by its code</h1>' % e(name),
           '<p class="lead">From %s to %s it went from %d to %d routes. %s. '
           'Nobody wrote this page: it is read from the source, release by release.</p>' % (
               e(first['tag']), e(last['tag']), first['routes_read'], last['routes_read'],
               'The guard of a route changed %s' % ('%d times' % guards if guards != 1 else 'once') if guards
               else 'No route changed guard'),
           _chart([(first['tag'], first['routes_read'], 0)] + [(r['tag'], r['routes_read'], r['added']) for r in rel])]
    for r in reversed(rel):
        said = []
        if r['added'] or r['removed']:
            said.append('%s, %d gone' % (bh._s(r['added'], 'new route'), r['removed']))
        n = sum(r['rules'].values())
        if n:
            said.append('%s changed' % bh._s(n, 'declared rule'))
        if r['mostly_gone']:
            said.append('Most routes went at once: a rewrite, or a way of declaring them that is not read')
        out.append('<section><div><h2>%s</h2><div class="when">%s</div></div><div><p>%s</p>' % (
            e(r['tag']), e(r['date']), e('. '.join(said) or 'No route, guard or declared rule changes')
            + ' <span class="when">(%s changed since %s)</span>' % (bh._s(r['files'], 'file'), e(r['since']))))
        chips = ['<li%s>%s%s</li>' % (' class="new" title="not seen before"' if a['new'] else '', e(a['name']),
                                      ' ×%d' % a['routes'] if a['routes'] > 1 else '') for a in r['areas'][:18]]
        chips += ['<li class="gone" title="no longer served">%s</li>' % e(a['name']) for a in r['gone'][:6]]
        if chips:
            out.append('<ul class="areas">%s</ul>' % ''.join(chips))
        rows = [(k, those, said) for k in ('opened', 'changed', 'closed') for those, said in bh.grouped(k, r[k])]
        if rows:
            out.append('<ul class="guards">')
            for kind, those, said in rows[:8]:
                x = those[0]
                more = ' and %s' % bh._s(len(those) - 1, 'other route') if len(those) > 1 else ''
                out.append('<li class="%s"><code>%s %s</code>%s<br><span class="mark">%s</span></li>' % (
                    kind, e(x['verb']), e(x['path']), more, e(said)))
            if len(rows) > 8:
                out.append('<li>and %d more</li>' % sum(len(t) for _k, t, _d in rows[8:]))
            out.append('</ul>')
        out.append('</div></section>')
    if story['unread']:
        out.append('<p class="when">No route could be read in %s: left out.</p>' % e(', '.join(story['unread'])))
    out.append('<footer><p>%s</p><p>Read from %s code by <a href="%s">diloom</a>, without a model. For your own product: '
               '<code>uvx diloom story</code></p></footer></main></body></html>' % (
                   e(bh.NOTE), e(' and '.join(story['frameworks'])), bh.HOME))
    return '\n'.join(out) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(prog='diloom story', description=__doc__.split('\n')[0])
    parser.add_argument('--repo', default='.', help='the repository')
    parser.add_argument('--releases', type=int, default=12, help='how many (default 12; one per minor version)')
    parser.add_argument('--from', dest='start', help='the first release told')
    parser.add_argument('--name', help='name of the product (default: the folder)')
    parser.add_argument('--output', default='story.html')
    parser.add_argument('--json', action='store_true', help='print the figures instead of writing the page')
    args = parser.parse_args(argv)
    if args.releases < 2:
        parser.error('--releases: at least 2')
    try:
        story = build(args.repo, args.releases, args.start)
    except bh.Unreadable as exc:
        print('diloom story: %s' % exc, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(story, ensure_ascii=False, indent=1))
        return 0
    name = args.name or os.path.basename(os.path.abspath(args.repo))
    with open(args.output, 'w', encoding='utf-8') as fh:
        fh.write(page(story, name))
    last = story['releases'][-1]
    print('%s: %s to %s, %d to %d routes -> %s' % (name, story['first']['tag'], last['tag'],
                                                   story['first']['routes_read'], last['routes_read'], args.output))
    return 0


if __name__ == '__main__':
    sys.exit(main())
