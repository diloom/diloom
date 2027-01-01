#!/usr/bin/env python3
"""diloom suspects: the triage of the suspects, kept beside the specs (cap.review.suspects).

    diloom suspects [--json] [--to-triage]
    diloom suspects triage REQ [--suspect N] --verdict real|false [--severity S]
                    [--ticket T] [--ticket-url URL] [--note TEXT] [--by NAME]
                    [--commit --author "Name <mail>"]

A `- Suspect:` line says the code looks wrong; a person reads it and decides.
The triage lives in openspec/suspects.yml, one entry per suspect, so the spec
file keeps the line as the extraction wrote it:

    - requirement: shop.orders.003
      suspect: 3f2a9c0b1d4e        # fingerprint of the suspect's text
      verdict: real                # real | false
      severity: security           # user | operator | security | accessibility | cosmetic
      ticket: "2589"               # the ticket that already tracks it, if any
      url: "https://gitlab.example.com/team/shop/-/issues/2589"
      note: "Reachable without login."
      by: "Marie Dupont"
      date: 2026-12-06

An entry holds for the text it was given on: when the extraction rewords the
suspect, its fingerprint changes and the suspect is to triage again
(review.suspects.003). The graph leaves a suspect triaged as false out of its
counts (review.suspects.004), and a site rendered for publication, as the pages
written in the repository, leaves out the text of the security suspects and of
those not triaged yet (review.suspects.005, review.suspects.007).
"""
import argparse
import hashlib
import json
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

VERDICTS = ('real', 'false')
SEVERITIES = ('user', 'operator', 'security', 'accessibility', 'cosmetic')
HEADER = ('# Triage of the suspects of the specs, written by `diloom suspects triage`.\n'
          '# verdict: real | false · severity: %s\n' % ' | '.join(SEVERITIES))
WHERE_RE = re.compile(r'([A-Za-z0-9_./-]+\.[A-Za-z0-9]+):L?(\d+)')


def fingerprint(text):
    """Fingerprint of what was triaged: the suspect's text, spaces folded."""
    return hashlib.sha256(' '.join(str(text).split()).encode('utf-8')).hexdigest()[:12]


def where(text):
    """(file, line) the suspect names, or (None, None)."""
    found = WHERE_RE.search(text or '')
    return (found.group(1), int(found.group(2))) if found else (None, None)


def path_of(project):
    return project.openspec('suspects.yml')


def read(project):
    path = path_of(project)
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as fh:
        data = sl.load_yaml(fh.read()) or []
    entries = [e for e in data if isinstance(e, dict) and e.get('requirement') and e.get('suspect')]
    for e in entries:
        if e.get('verdict') is False:                   # `verdict: false` written by hand
            e['verdict'] = 'false'
    return entries


def by_key(entries):
    """{(requirement id, fingerprint): entry}."""
    return {(e['requirement'], str(e['suspect'])): e for e in entries}


def _yaml_value(value):
    return json.dumps(str(value), ensure_ascii=False)


def write(project, entries):
    lines = [HEADER.rstrip('\n')]
    for e in sorted(entries, key=lambda e: (e['requirement'], str(e['suspect']))):
        lines.append('- requirement: %s' % e['requirement'])
        for key in ('suspect', 'verdict', 'severity', 'ticket', 'url', 'note', 'by', 'date'):
            if e.get(key) not in (None, ''):
                plain = key in ('severity', 'date')     # a bare false would read as a boolean
                lines.append('  %s: %s' % (key, e[key] if plain else _yaml_value(e[key])))
    path = path_of(project)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')
    return path


def current(project):
    """{requirement id: [suspect text, ...]} of every spec of the project."""
    import composition as cp
    out = {}
    for path, owner in cp.all_specs(project):
        with cp.using(owner):
            for req in sl.parse_spec(path):
                if req.get('id') and req.get('suspect'):
                    out[req['id']] = list(req['suspect'])
    return out


def triage_of(entry):
    """What the graph and the views show of a triage. Its address becomes a link: a web one, or none."""
    shown = {k: str(entry[k]) for k in ('verdict', 'severity', 'ticket', 'url')
             if entry.get(k) not in (None, '')}
    if not re.match(r'https?://', shown.get('url', ''), re.I):
        shown.pop('url', None)
    return shown


def split(rid, texts, triaged):
    """The suspects of a requirement as the graph holds them: (counted texts,
    their triage aligned, the texts triaged as false). A false suspect stays in
    the spec with its triage and is counted nowhere (review.suspects.004)."""
    counted, triage, dismissed = [], [], []
    for text in texts:
        entry = triaged.get((rid, fingerprint(text)))
        if entry and entry.get('verdict') == 'false':
            dismissed.append(text)
            continue
        counted.append(text)
        triage.append(triage_of(entry) if entry else {})
    return counted, triage, dismissed


def rows(project):
    """Every suspect of the spec project with its requirement, the file and
    line it names and its triage (review.suspects.002)."""
    triaged = by_key(read(project))
    out = []
    for rid, texts in sorted(current(project).items()):
        prints = [fingerprint(t) for t in texts]
        former = [e for (r, k), e in sorted(triaged.items()) if r == rid and k not in prints]
        for n, (text, key) in enumerate(zip(texts, prints), start=1):
            entry = triaged.get((rid, key)) or {}
            path, line = where(text)
            out.append({'requirement': rid, 'n': n, 'text': text, 'file': path, 'line': line,
                        **{k: entry.get(k) for k in ('verdict', 'severity', 'ticket', 'url', 'note', 'by')},
                        'date': str(entry['date']) if entry.get('date') else None,
                        'to_triage': not entry,
                        # a triage given on a former wording no longer holds (review.suspects.003)
                        'reworded': not entry and bool(former),
                        # but is shown, for the developer to confirm or change (review.suspects.009)
                        'former': [{**triage_of(e), 'by': e.get('by'), 'date': str(e['date']) if e.get('date')
                                    else None} for e in former] if not entry else []})
    return out


def ticket_url(project, ticket):
    """Web address of `ticket` on the project's tracker; a full address is kept."""
    ticket = str(ticket or '').strip()
    if not ticket:
        return None
    if re.match(r'^https?://', ticket):
        return ticket
    import connectors
    t = connectors.settings(project.code_root, project.spec_root)['tracker']
    ref = ticket.lstrip('#')
    if t['tool'] == 'jira':
        return '%s/browse/%s' % (t['url'].rstrip('/'), ref) if t.get('url') else None
    if t['tool'] not in ('github', 'gitlab', 'gitea') or not t.get('project'):
        return None
    root = re.sub(r'/api(/v\d+)?/?$', '', (t.get('url') or '').rstrip('/'))
    if not root or re.match(r'^https?://api\.github\.com(/|$)', root):
        host = t.get('host') or {'github': 'github.com', 'gitlab': 'gitlab.com'}.get(t['tool'])
        if not host:
            return None
        root = 'https://%s' % host
    return '%s/%s/%s/%s' % (root, t['project'], '-/issues' if t['tool'] == 'gitlab' else 'issues', ref)


def triage(project, rid, verdict, severity=None, ticket=None, url=None, note=None, by=None,
           n=None, when=None):
    """Record the triage of the n-th suspect (1-based) of a requirement
    (review.suspects.001); returns the file written."""
    if verdict not in VERDICTS:
        raise ValueError('verdict must be one of %s' % ', '.join(VERDICTS))
    if severity not in (None, '') + SEVERITIES:
        raise ValueError('severity must be one of %s' % ', '.join(SEVERITIES))
    if verdict == 'real' and not severity:
        raise ValueError('a real suspect needs its severity: %s' % ', '.join(SEVERITIES))
    texts = current(project).get(rid)
    if not texts:
        raise ValueError('%s holds no Suspect line' % rid)
    if n is None and len(texts) > 1:
        raise ValueError('%s holds %d suspects: say which with --suspect 1..%d' % (rid, len(texts), len(texts)))
    n = n or 1
    if not 1 <= n <= len(texts):
        raise ValueError('%s has no suspect %d (1..%d)' % (rid, n, len(texts)))
    entries = by_key(read(project))
    key = fingerprint(texts[n - 1])
    entries[(rid, key)] = {'requirement': rid, 'suspect': key, 'verdict': verdict, 'severity': severity,
                           'ticket': str(ticket).lstrip('#') if ticket else None,
                           'url': url or ticket_url(project, ticket), 'note': note, 'by': by,
                           'date': (when or date.today()).isoformat()}
    return write(project, list(entries.values()))


def check(project, requirements):
    """(errors, warnings) of openspec/suspects.yml against the graph's
    requirement nodes {id: node}."""
    errors, warnings = [], []
    rel = sl.relpath(path_of(project), project.spec_root)
    for e in read(project):
        rid = e['requirement']
        if e.get('verdict') not in VERDICTS:
            errors.append('%s: %s: verdict %r is not one of %s' % (rel, rid, e.get('verdict'), ', '.join(VERDICTS)))
        if e.get('severity') not in (None, '') + SEVERITIES:
            errors.append('%s: %s: severity %r is not one of %s' % (
                rel, rid, e.get('severity'), ', '.join(SEVERITIES)))
        node = requirements.get(rid)
        if node is None:
            warnings.append('%s: %s is not a requirement: its triage applies to nothing' % (rel, rid))
            continue
        texts = (node.get('suspect') or []) + (node.get('suspect_dismissed') or [])
        if str(e['suspect']) not in {fingerprint(t) for t in texts}:
            warnings.append('%s: %s: a suspect triaged %s on %s by %s was reworded since: to triage' % (
                rel, rid, e.get('verdict'), e.get('date') or '?', e.get('by') or '?'))
    return errors, warnings


def publishable(node):
    """A requirement node as a published site shows it: the text of a suspect
    triaged as security or not triaged yet is left out, and counted in
    `suspect_withheld` (review.suspects.005)."""
    texts, triage = node.get('suspect') or [], node.get('suspect_triage') or []
    kept, kept_triage, withheld = [], [], 0
    for i, text in enumerate(texts):
        t = triage[i] if i < len(triage) else {}
        if not t.get('verdict') or t.get('severity') == 'security':
            withheld += 1
            continue
        kept.append(text)
        kept_triage.append(t)
    out = {k: v for k, v in node.items() if k not in ('suspect', 'suspect_triage', 'suspect_dismissed')}
    if kept:
        out['suspect'], out['suspect_triage'] = kept, kept_triage
    if withheld:
        out['suspect_withheld'] = withheld
    return out


def label(t):
    """`real, security` of a triage, or `to triage`."""
    return ', '.join(t[k] for k in ('verdict', 'severity') if t.get(k)) if t.get('verdict') else 'to triage'


def former_label(t):
    """`real, security, #1942` of a former triage (review.suspects.009)."""
    return label(t) + (', #%s' % t['ticket'] if t.get('ticket') else '')


def mark(triage):
    """` — _real, security_ · [#2589](url)` after a suspect's text on a
    Markdown page: its triage and the ticket that tracks it, as a link
    (review.suspects.006)."""
    out = ' — _%s_' % label(triage)
    if triage.get('ticket') or triage.get('url'):
        name = '#%s' % triage['ticket'] if triage.get('ticket') else 'ticket'
        out += ' · [%s](%s)' % (name, triage['url']) if triage.get('url') else ' · %s' % name
    return out


def withheld_sentence(count):
    return ('%d suspect%s left out of this publication: about security, or not triaged yet.'
            % (count, ' was' if count == 1 else 's were'))


def withheld_notice(count):
    """The line of a published site saying how many suspects it leaves out
    (review.suspects.005)."""
    if not count:
        return ''
    return '<p class="withheld" id="withheld">%s</p>' % withheld_sentence(count)


def withheld_quote(count):
    """The same line on a Markdown page written in the repository
    (review.suspects.007)."""
    return ['> 🔒 %s' % withheld_sentence(count), ''] if count else []


def main(argv=None):
    argv = list(argv or [])
    if argv[:1] == ['triage']:
        return main_triage(argv[1:])
    if argv[:1] == ['list']:
        argv = argv[1:]
    parser = argparse.ArgumentParser(prog='diloom suspects', description=__doc__.split('\n')[0])
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--to-triage', action='store_true', help='only the suspects not triaged yet')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    every = rows(project)
    found = [r for r in every if r['to_triage']] if args.to_triage else every
    if args.json:
        print(json.dumps(found, indent=1, ensure_ascii=False))
        return 0
    for r in found:
        state = label(r) + (' (reworded since its triage)' if r['reworded'] else '')
        if r['former']:
            state += ' (formerly %s)' % '; '.join(former_label(t) for t in r['former'])
        place = '%s:%s' % (r['file'], r['line']) if r['file'] else '-'
        ticket = ' %s' % (r['url'] or '#' + str(r['ticket'])) if r.get('ticket') or r.get('url') else ''
        print('%-28s #%d  %-24s %s%s\n    %s' % (r['requirement'], r['n'], state, place, ticket, r['text']))
    print('%d suspect(s), %d to triage' % (len(every), sum(1 for r in every if r['to_triage'])))
    return 0


def main_triage(argv):
    parser = argparse.ArgumentParser(prog='diloom suspects triage')
    parser.add_argument('requirement')
    parser.add_argument('--suspect', type=int, help='which suspect of the requirement, 1..n (needed when several)')
    parser.add_argument('--verdict', required=True, choices=VERDICTS)
    parser.add_argument('--severity', choices=SEVERITIES, help='needed for a real suspect')
    parser.add_argument('--ticket', help='the ticket that already tracks it (number, key or address)')
    parser.add_argument('--ticket-url', help='its address, when the tracker cannot give it')
    parser.add_argument('--note')
    parser.add_argument('--by', help='who triages (default: git user.name)')
    parser.add_argument('--commit', action='store_true', help='commit the change in the spec repository')
    parser.add_argument('--author', help='"Name <mail>" of the person (default: git config)')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    author = None
    if args.commit or not args.by:
        import gitops
        author = gitops.parse_author(args.author) if args.author else gitops.default_author(project.spec_root)
    by = args.by or (author[0] if author else None)
    try:
        path = triage(project, args.requirement, args.verdict, args.severity, args.ticket, args.ticket_url,
                      args.note, by, args.suspect)
    except ValueError as exc:
        print(exc)
        return 1
    shown = label({'verdict': args.verdict, 'severity': args.severity})
    print('%s: %s #%d %s' % (sl.relpath(path, project.spec_root), args.requirement, args.suspect or 1, shown))
    if args.commit:
        import gitops
        subject = 'Suspect of %s triaged %s' % (args.requirement, shown)
        print(gitops.commit(project.spec_root, [path], subject, author,
                            [('Diloom-Requirement', args.requirement)]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
