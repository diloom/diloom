"""`diloom mcp`: the specs of a project served to any agent, read-only.

A server of the Model Context Protocol over stdio (JSON-RPC, one message per
line), the language server's twin for agents: Claude Code, Codex, the Jira
Coding Agent... ask the graph of the project through its tools

  requirement ID     a requirement: statement, scenarios, code, tests, validation
  file PATH          the requirements a file implements (or its tests verify)
  product [ID]       the vision, objectives and indicators of a product
  untested           the requirements no test verifies
  weakest [BELOW]    the requirements whose proof is weakest: what to test first
  journeys ID ...    the journeys (and steps) meeting these requirements

No tool changes the specs: a change asked is refused, with how to propose it.

    claude mcp add diloom -- diloom mcp --repo /path/to/project
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402
from graph_query import GraphView  # noqa: E402

PROTOCOL = '2025-06-18'
SUPPORTED = ('2024-11-05', '2025-03-26', '2025-06-18')

PROPOSE = ('diloom serves the specs read-only: nothing was changed. To change a requirement, '
           'propose the change instead: edit its spec in a branch (`diloom edit requirement '
           '<id> ...`, or `diloom add requirement <capability>` for a new rule) and open a change '
           'request; the product owner validates the new wording.')


def _tool(name, title, description, properties=None, required=()):
    schema = {'type': 'object', 'properties': properties or {}}
    if required:
        schema['required'] = list(required)
    return {'name': name, 'title': title, 'description': description, 'inputSchema': schema,
            'annotations': {'readOnlyHint': True, 'destructiveHint': False,
                            'idempotentHint': True, 'openWorldHint': False}}


TOOLS = [
    _tool('requirement', 'A requirement',
          'One requirement by its key (e.g. shop.orders.001): title, statement, status, '
          'scenarios, the code implementing it, the tests verifying it, its validation by product.',
          {'id': {'type': 'string', 'description': 'the requirement key'}}, ['id']),
    _tool('file', 'What a file implements',
          'The requirements a file of the project implements (or its tests verify): their keys, '
          'statements, tests, and the symbols of the file anchored to them.',
          {'path': {'type': 'string', 'description': 'the file, relative to the project or absolute'}},
          ['path']),
    _tool('product', 'The objectives of a product',
          'A product: its vision, objectives and their indicators. Without an id, the products.',
          {'id': {'type': 'string', 'description': 'the product id (e.g. product.shop)'}}),
    _tool('untested', 'Requirements no test verifies', 'The requirements no test verifies yet.'),
    _tool('weakest', 'Requirements proved the least',
          'The requirements whose strongest proof that still holds is below a level, weakest first, '
          'with how each is proved and its code: what to test first. Levels, from the weakest: none, '
          'anchored, stated, tested, passed, played. Also the count of requirements at each level.',
          {'below': {'type': 'string', 'enum': ['anchored', 'stated', 'tested', 'passed', 'played'],
                     'description': 'list the requirements under this level (default: tested)'},
           'capability': {'type': 'string', 'description': 'only this capability (e.g. cap.shop.orders)'},
           'limit': {'type': 'integer', 'description': 'at most this many (default 50)'}}),
    _tool('journeys', 'Journeys meeting requirements',
          'The user journeys, with their role and steps, meeting these requirements.',
          {'requirements': {'type': 'array', 'items': {'type': 'string'}}}, ['requirements']),
]


class SpecReader:
    """The answers of the tools, from openspec/graph.json reloaded when it changes."""

    def __init__(self, project):
        self.project = project
        self.mtime = None
        self.view = None

    def load(self):
        path = self.project.openspec('graph.json')
        if not os.path.exists(path):
            raise LookupError('openspec/graph.json absent: run `diloom graph` in the project')
        mtime = os.path.getmtime(path)
        if mtime != self.mtime:
            with open(path, encoding='utf-8') as fh:
                self.view = GraphView(json.load(fh))
            self.mtime = mtime
        return self.view

    @staticmethod
    def _linked(view, rid, edge_type):
        return sorted(e['from'].split(':', 1)[1] for e in view.inc.get(rid, [])
                      if e['type'] == edge_type)

    def requirement(self, id):
        view = self.load()
        asked, id = id, view.replacing(id) or id     # a former id: the one replacing it (profiles.django.019)
        node = view.nodes.get(id)
        if not node or node.get('type') != 'requirement':
            raise LookupError('no requirement %s' % asked)
        scenarios = [{'title': n['title'], 'steps': ['%s %s' % (s['keyword'], s['text'])
                                                     for s in n.get('steps', [])]}
                     for n in view.nodes.values()
                     if n.get('type') == 'scenario' and n.get('requirement') == id]
        out = {k: node[k] for k in ('id', 'title', 'status', 'statement', 'capability',
                                    'source', 'conformance') if k in node}
        out.update(scenarios=scenarios, code=self._linked(view, id, 'implements'),
                   tests=self._linked(view, id, 'verifies'),
                   validation=node.get('validation') or {})
        if asked != id:
            out['replaces'] = asked
        for key in ('suspect', 'suspect_triage', 'contradiction', 'proof_level', 'proof'):
            if node.get(key):
                out[key] = node[key]
        return out

    def file(self, path):
        view = self.load()
        if os.path.isabs(path):
            path = os.path.relpath(path, self.project.code_root)
        path = os.path.normpath(path).replace(os.sep, '/')
        index = view.graph.get('index', {})
        found = {}
        for kind in ('code', 'tests'):
            for key, rids in index.get(kind, {}).items():
                if key.partition('::')[0] != path:
                    continue
                for rid in rids:
                    found.setdefault(rid, {}).setdefault(kind, []).append(key.partition('::')[2])
        reqs = []
        for rid in sorted(found):
            node = view.nodes.get(rid, {})
            reqs.append({'id': rid, 'title': node.get('title'), 'status': node.get('status'),
                         'statement': node.get('statement'), 'proof_level': node.get('proof_level'),
                         'tests': self._linked(view, rid, 'verifies'),
                         'symbols': sorted(set(found[rid].get('code', []))),
                         'test_symbols': sorted(set(found[rid].get('tests', [])))})
        return {'file': path, 'requirements': reqs}

    def product(self, id=None):
        view = self.load()
        products = [n for n in view.nodes.values() if n.get('type') == 'product']
        if not id:
            return {'products': [{'id': n['id'], 'title': n.get('title')} for n in products]}
        node = view.nodes.get(id)
        if not node or node.get('type') != 'product':
            raise LookupError('no product %s (products: %s)' % (
                id, ', '.join(n['id'] for n in products) or 'none'))
        indicators = node.get('indicators') or []
        objectives = [{'number': n, 'text': text,
                       'indicators': [i for i in indicators if i.get('objective') == n]}
                      for n, text in enumerate(node.get('objectives') or [], 1)]
        return {'id': id, 'title': node.get('title'), 'vision': node.get('vision'),
                'modules': node.get('modules') or [], 'objectives': objectives}

    def untested(self):
        view = self.load()
        return {'requirements': [{'id': rid, 'title': view.title(rid)}
                                 for rid in view.graph.get('index', {}).get('untested_requirements', [])]}

    def weakest(self, below='tested', capability=None, limit=50):
        """review.proofs.010: what to test first."""
        import proofs
        if below not in proofs.LEVELS:
            raise LookupError('below: one of %s' % ', '.join(proofs.LEVELS))
        view = self.load()
        rank = {lv: i for i, lv in enumerate(proofs.LEVELS)}
        reqs = [n for n in view.nodes.values() if n.get('type') == 'requirement'
                and (not capability or n.get('capability') == capability)]
        if capability and not reqs:
            raise LookupError('no requirement in %s' % capability)
        weak = sorted((n for n in reqs if rank[n.get('proof_level') or 'none'] < rank[below]),
                      key=lambda n: (rank[n.get('proof_level') or 'none'], n['id']))
        return {'levels': {lv: sum(1 for n in reqs if (n.get('proof_level') or 'none') == lv) for lv in proofs.LEVELS},
                'below': below, 'total': len(weak),
                'requirements': [{'id': n['id'], 'title': n.get('title'), 'level': n.get('proof_level') or 'none',
                                  'proof': proofs.says(n), 'statement': n.get('statement'),
                                  'code': self._linked(view, n['id'], 'implements')}
                                 for n in weak[:max(0, int(limit))]]}

    def journeys(self, requirements):
        view = self.load()
        out = {}
        for jid, entry in view.journeys_of(requirements).items():
            steps = view.nodes[jid].get('steps') or []
            out[jid] = {'title': view.title(jid), 'role': entry['role'],
                        'steps': [{'step': n, 'text': steps[n - 1]['text'] if n <= len(steps) else '',
                                   'requirements': entry['steps'][n]}
                                  for n in sorted(entry['steps'])]}
        return {'journeys': out}


class Server:
    """JSON-RPC messages in, answers out; no message changes a file."""

    def __init__(self, project):
        self.reader = SpecReader(project)

    def handle(self, message):
        """The answer to one message, None for a notification."""
        mid, method = message.get('id'), message.get('method')
        if mid is None:
            return None
        params = message.get('params') or {}
        if method == 'initialize':
            asked = params.get('protocolVersion')
            result = {'protocolVersion': asked if asked in SUPPORTED else PROTOCOL,
                      'capabilities': {'tools': {'listChanged': False}},
                      'serverInfo': {'name': 'diloom', 'version': sl.__dict__.get('VERSION', '0.1.0')},
                      'instructions': 'The functional specs of the project, read-only: ask what a '
                                      'file implements before changing it, and the requirement '
                                      'it builds. Changes to the specs are proposed, never made here.'}
        elif method == 'ping':
            result = {}
        elif method == 'tools/list':
            result = {'tools': TOOLS}
        elif method == 'tools/call':
            result = self.call(params.get('name'), params.get('arguments') or {})
        else:
            return {'jsonrpc': '2.0', 'id': mid,
                    'error': {'code': -32601, 'message': 'method not found: %s' % method}}
        return {'jsonrpc': '2.0', 'id': mid, 'result': result}

    def call(self, name, arguments):
        if name not in {t['name'] for t in TOOLS}:
            return _text(PROPOSE + ' (unknown tool %r; the tools only read: %s)' % (
                name, ', '.join(t['name'] for t in TOOLS)), error=True)
        try:
            answer = getattr(self.reader, name)(**arguments)
        except (LookupError, TypeError) as exc:
            return _text(str(exc), error=True)
        return {'content': [{'type': 'text', 'text': json.dumps(answer, ensure_ascii=False, indent=1)}],
                'structuredContent': answer, 'isError': False}

    def serve(self, stdin, stdout):
        for line in stdin:
            if not line.strip():
                continue
            try:
                message = json.loads(line)
            except ValueError:
                answer = {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'parse error'}}
            else:
                answer = self.handle(message) if isinstance(message, dict) else None
            if answer is not None:
                stdout.write(json.dumps(answer, ensure_ascii=False) + '\n')
                stdout.flush()


def _text(text, error=False):
    return {'content': [{'type': 'text', 'text': text}], 'isError': error}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    Server(project).serve(sys.stdin, sys.stdout)
    return 0


if __name__ == '__main__':
    sys.exit(main())
