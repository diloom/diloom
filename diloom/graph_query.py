#!/usr/bin/env python3
"""Questions asked of openspec/graph.json.

  impact [--base REV] [--head REV] [FILE ...]
        requirements, capabilities, journeys and roles reached by changed
        code: by the symbols a diff touches (--base), or by whole files
  untested                 requirements no test verifies
  orphans                  tests attached to no requirement
  journeys REQUIREMENT ... journeys (and steps) meeting these requirements
  show ID                  one node and its neighbours
  levels [--below LEVEL]   how strongly each requirement is proved
  cases [--capability ID]  requirements no scenario of which describes a refusal,
                           an error or what does not happen (information)

Add --json for machine-readable output.
"""
import argparse
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402


class GraphView:
    def __init__(self, graph):
        self.graph = graph
        self.nodes = {n['id']: n for n in graph['nodes']}
        self.out = collections.defaultdict(list)
        self.inc = collections.defaultdict(list)
        for edge in graph['edges']:
            self.out[edge['from']].append(edge)
            self.inc[edge['to']].append(edge)
        self.replaced = {}      # former id -> the requirement that replaces it
        for node in graph['nodes']:
            for former in node.get('replaces') or []:
                self.replaced.setdefault(former, node['id'])

    def replacing(self, node_id):
        """The id a lookup of `node_id` shows: itself when it is a node, else the
        requirement replacing it, followed when that one was replaced in turn, else
        None (profiles.django.019)."""
        seen = set()
        while node_id not in self.nodes and node_id in self.replaced and node_id not in seen:
            seen.add(node_id)
            node_id = self.replaced[node_id]
        return node_id if node_id in self.nodes else None

    def title(self, node_id):
        node = self.nodes.get(node_id)
        return node['title'] if node else node_id

    def requirements_of_keys(self, keys):
        """Symbol keys → {requirement id: [keys]} (code and tests)."""
        index = self.graph['index']
        hit = collections.defaultdict(list)
        for key in keys:
            for rid in index['code'].get(key, []) + index['tests'].get(key, []):
                if key not in hit[rid]:
                    hit[rid].append(key)
        return dict(hit)

    def journeys_of(self, requirement_ids):
        """{journey id: {'role':..., 'steps': {n: [requirement ids]}}}"""
        wanted = set(requirement_ids)
        out = {}
        for rid in wanted:
            for edge in self.inc.get(rid, []):
                if edge['type'] != 'encounters':
                    continue
                jid = edge['from']
                entry = out.setdefault(jid, {'role': None, 'steps': {}})
                entry['steps'].setdefault(edge['step'], []).append(rid)
        for jid, entry in out.items():
            roles = [e['to'] for e in self.out.get(jid, [])
                     if e['type'] == 'performed_by']
            entry['role'] = roles[0] if roles else None
        return out

    def impact(self, keys):
        reqs = self.requirements_of_keys(keys)
        caps = sorted({self.nodes[r]['capability'] for r in reqs if r in self.nodes})
        journeys = self.journeys_of(reqs)
        roles = set()
        for rid in reqs:
            roles.update(e['to'] for e in self.out.get(rid, [])
                         if e['type'] == 'concerns')
        roles.update(j['role'] for j in journeys.values() if j['role'])
        return {'requirements': reqs, 'capabilities': caps,
                'journeys': journeys, 'roles': sorted(roles)}

    def journeys_markdown(self, journeys, flagged=()):
        """Business wording for an MR comment: journey, role, steps."""
        lines = []
        for jid in sorted(journeys, key=self.title):
            entry = journeys[jid]
            node = self.nodes[jid]
            role = self.title(entry['role']) if entry['role'] else '?'
            mark = ' ⚠️' if any(r in flagged for rs in entry['steps'].values()
                                for r in rs) else ''
            lines.append('- **%s** (%s)%s' % (node['title'], role, mark))
            for n in sorted(entry['steps']):
                step = node['steps'][n - 1]['text']
                drifted = [r for r in entry['steps'][n] if r in flagged]
                suffix = ' — drifting: %s' % ', '.join(
                    '`%s`' % r for r in drifted) if drifted else ''
                lines.append('  - step %d: %s%s' % (n, step, suffix))
        return '\n'.join(lines)


def changed_keys(repo, base, head):
    import spec_drift
    graph = sl.load_graph(repo)
    modules = set(graph['index']['modules'])
    changes, _specs, _other = spec_drift.analyse(repo, base, head, modules)
    return [c.key for c in changes if not c.cosmetic and c.kind != 'class']


def file_keys(repo, files):
    keys = []
    for path in files:
        source = sl.read_at(repo, None, path)
        if source is not None:
            keys.extend(s.key for s in sl.parse_source(path, source))
    return keys


def levels(view, below=None, as_json=False):
    """The requirements by the level of their strongest proof that holds; with
    `below`, only those under it, weakest first."""
    import proofs
    if below and below not in proofs.LEVELS:
        print('--below: one of %s' % ', '.join(proofs.LEVELS))
        return 1
    reqs = [n for n in view.nodes.values() if n.get('type') == 'requirement']
    rank = {lv: i for i, lv in enumerate(proofs.LEVELS)}
    shown = sorted((n for n in reqs if not below or rank[n.get('proof_level') or 'none'] < rank[below]),
                   key=lambda n: (rank[n.get('proof_level') or 'none'], n['id']))
    if as_json:
        print(json.dumps({'levels': {lv: sum(1 for n in reqs if (n.get('proof_level') or 'none') == lv)
                                     for lv in proofs.LEVELS},
                          'requirements': [{'id': n['id'], 'title': n.get('title'),
                                            'level': n.get('proof_level') or 'none'} for n in shown]},
                         ensure_ascii=False, indent=1))
        return 0
    print(' · '.join('%s %d' % (lv, sum(1 for n in reqs if (n.get('proof_level') or 'none') == lv))
                     for lv in proofs.LEVELS))
    if below:
        for n in shown:
            print('%-8s %s  %s' % (n.get('proof_level') or 'none', n['id'], n.get('title')))
    return 0


def cases(view, capability=None, as_json=False):
    """The requirements whose scenarios describe no negative case (review.proofs.011):
    information to write one, not a warning."""
    import proofs
    read, listed = proofs.without_negative(view.graph, capability)
    if as_json:
        print(json.dumps({'read': len(read), 'requirements': [
            {'id': n['id'], 'title': n.get('title'), 'capability': n.get('capability'),
             'scenarios': [s.get('title') for s in scs]} for n, scs in listed]}, ensure_ascii=False, indent=1))
        return 0
    print('%d of %d requirements with scenarios describe no refusal, error or case where nothing happens '
          '(read from the words of their scenarios: a hint, not a warning)' % (len(listed), len(read)))
    for n, scs in listed:
        print('%s  %s  (%s)' % (n['id'], n.get('title'), ' · '.join(s.get('title') or '' for s in scs)))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    parser.add_argument('--json', action='store_true')
    sub = parser.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('impact')
    p.add_argument('--base')
    p.add_argument('--head', default='HEAD')
    p.add_argument('files', nargs='*')
    sub.add_parser('untested')
    sub.add_parser('orphans')
    p = sub.add_parser('journeys')
    p.add_argument('requirements', nargs='+')
    p = sub.add_parser('show')
    p.add_argument('id')
    p = sub.add_parser('levels', help='how strongly each requirement is proved (review.proofs.007)')
    p.add_argument('--below', help='only the requirements under this level (e.g. tested)')
    p = sub.add_parser('cases', help='requirements no scenario of which is a negative case (review.proofs.011)')
    p.add_argument('--capability', help='only the requirements of this capability (cap.x.y)')
    args = parser.parse_args(argv)
    repo = sl.configure(os.path.abspath(args.repo), args.spec_root).code_root
    graph = sl.load_graph(repo)
    if not graph:
        print('openspec/graph.json absent: run tools/build_graph.py')
        return 1
    view = GraphView(graph)

    if args.cmd == 'impact':
        keys = (changed_keys(repo, args.base, args.head) if args.base
                else file_keys(repo, args.files))
        result = view.impact(keys)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=1))
            return 0
        print('%d requirement(s), %d capability(ies), %d journey(s), roles: %s' % (
            len(result['requirements']), len(result['capabilities']),
            len(result['journeys']),
            ', '.join(view.title(r) for r in result['roles']) or '—'))
        for rid in sorted(result['requirements']):
            print('  %s  %s' % (rid, view.title(rid)))
        if result['journeys']:
            print(view.journeys_markdown(result['journeys']))
    elif args.cmd == 'untested':
        for rid in graph['index']['untested_requirements']:
            print('%s  %s' % (rid, view.title(rid)))
    elif args.cmd == 'orphans':
        for key in graph['index']['orphan_tests']:
            print(key)
    elif args.cmd == 'journeys':
        journeys = view.journeys_of(args.requirements)
        if args.json:
            print(json.dumps(journeys, ensure_ascii=False, indent=1))
        else:
            print(view.journeys_markdown(journeys, flagged=args.requirements))
    elif args.cmd == 'levels':
        return levels(view, args.below, args.json)
    elif args.cmd == 'cases':
        return cases(view, args.capability, args.json)
    elif args.cmd == 'show':
        found = view.replacing(args.id)
        if not found:
            print('unknown id %s' % args.id)
            return 1
        if found != args.id:            # a former id: the requirement that replaced it
            print('%s is replaced by %s' % (args.id, found))
        shown = {k: v for k, v in view.nodes[found].items() if k != 'text'}
        print(json.dumps(shown, ensure_ascii=False, indent=1))
        for edge in view.out.get(found, []):
            print('  -%s-> %s  %s' % (edge['type'], edge['to'], view.title(edge['to'])))
        for edge in view.inc.get(found, []):
            print('  <-%s- %s  %s' % (edge['type'], edge['from'], view.title(edge['from'])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
