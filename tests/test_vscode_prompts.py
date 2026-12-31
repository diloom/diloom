"""The requests the VS Code extension hands to the coding assistant (editors/vscode/src/prompts.ts),
run under node with a fake of VS Code (tests/vscode_ts.py)."""
import json
import os
import tempfile
import unittest

import vscode_ts

GRAPH = {'nodes': [
    {'id': 's.a.001', 'type': 'requirement', 'title': 'Refund', 'status': 'assumed',
     'statement': 'The system SHALL refund.', 'source': 'openspec/specs/s/a/spec.md:12',
     'suspect': ['refunds twice', 'rounds down']},
    {'id': 's.a.002', 'type': 'requirement', 'title': 'Nowhere', 'status': 'confirmed'},
    {'id': 'artifact:src/r.py::refund', 'type': 'artifact', 'path': 'src/r.py', 'lines': [3, 9],
     'symbol': 'refund', 'kind': 'function'}],
    'edges': [{'from': 'artifact:src/r.py::refund', 'to': 's.a.001', 'type': 'implements'}]}

BUILD = '''
const g = new graph.Graph(%(file)s, %(root)s);
const ask = (action, id) => prompts.buildPrompt(action, g, g.nodes.get(id), 'diloom graph');
out(%(expr)s);
'''


@unittest.skipUnless(vscode_ts.READY, 'node or the TypeScript of the extension is missing')
class RequestsToTheAssistant(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.file = os.path.join(cls.tmp.name, 'graph.json')
        with open(cls.file, 'w', encoding='utf-8') as fh:
            json.dump(GRAPH, fh)
        expr = '{suspect: ask("suspect", "s.a.001"), confirm: ask("confirm", "s.a.001"), ' \
               'explain: ask("explain", "s.a.001"), nowhere: ask("suspect", "s.a.002")}'
        cls.asked = vscode_ts.run(BUILD % {'file': json.dumps(cls.file), 'root': json.dumps('/work/shop'),
                                           'expr': expr},
                                  imports=[('graph', 'graph'), ('prompts', 'prompts')])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_suspect_action_asks_to_settle_each_suspect(self):
        """vscode.prompts.002"""
        text = self.asked['suspect']
        self.assertIn('Suspect:\n- refunds twice\n- rounds down', text)
        for part in ('Check each suspect line above against the code', 'the smallest fix and a test that fails before it '
                     'and passes after', 'show me the plan before editing', 'For a false alarm, explain why',
                     'Remove only the suspect lines that are settled'):
            self.assertIn(part, text)

    def test_the_confirm_action_checks_the_statement_against_the_code(self):
        """vscode.prompts.004"""
        text = self.asked['confirm']
        self.assertIn('Code linked to it:\n- src/r.py:3-9 (refund, function)', text)
        for part in ('point by point', 'Quote the lines', 'change the status to **confirmed**',
                     'keep the status **contradictory**', '`- Contradiction:` line'):
            self.assertIn(part, text)

    def test_the_explain_action_edits_nothing(self):
        """vscode.prompts.005"""
        text = self.asked['explain']
        self.assertIn('Walk me through how the linked code meets this requirement', text)
        self.assertTrue(text.endswith('Do not edit anything.'))
        self.assertNotIn('rebuild the graph', text)

    def test_the_spec_update_depends_on_a_known_location(self):
        """vscode.prompts.006"""
        self.assertIn('Then update the requirement block in openspec/specs/s/a/spec.md (line 12) so it matches the '
                      'code, and rebuild the graph with `diloom graph`.', self.asked['suspect'])
        nowhere = self.asked['nowhere']
        self.assertIn('Then rebuild the graph with `diloom graph`.', nowhere)
        self.assertNotIn('update the requirement block', nowhere)

    def test_the_drift_request_lists_every_pending_request(self):
        """vscode.prompts.007"""
        text = vscode_ts.run('out(prompts.buildDriftPrompt("/specs", [{request: "r/1.md", answer: "a/1.json"}, '
                             '{request: "r/2.md", answer: "a/2.json"}], "diloom drift --collect"))',
                             imports=[('prompts', 'prompts')])
        self.assertIn('2 request(s) to answer; paths are relative to /specs:', text)
        self.assertIn('- read r/1.md and write ONLY its answer to a/1.json\n- read r/2.md and write ONLY its answer '
                      'to a/2.json', text)
        self.assertIn('    diloom drift --collect', text)
        for part in ('in a short table, which requirements drift and why', 'point to the line to fix',
                     'show the proposed amendment', 'Do not edit the code or the specs.'):
            self.assertIn(part, text)


if __name__ == '__main__':
    unittest.main()
