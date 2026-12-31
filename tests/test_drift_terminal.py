"""What `diloom drift` prints: text in a terminal, the Markdown of the report when it is redirected."""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import spec_drift  # noqa: E402


def result(rid, title, verdict, why='', nature=None, lines=()):
    return {'id': rid, 'title': title, 'verdict': verdict, 'nature': nature, 'justification': why,
            'lines': list(lines), 'by_tests': False}


class TestTerminalText(unittest.TestCase):

    RESULTS = [result('m.m.001', 'Orders are listed', 'compliant', 'unchanged'),
               result('m.m.002', 'A shipped order cannot be cancelled', 'drift', 'The check is gone.', 'violation', ['main.py:L18-L24']),
               result('m.m.003', 'An order is refunded', 'uncertain', 'Not enough is shown.')]

    def test_drifts_first_with_their_reason_and_no_reason_for_what_holds(self):
        self.assertEqual(spec_drift.terminal_text('1 drift(s)', self.RESULTS, [], ['4 s']).split('\n'), [
            '1 drift(s)', '',
            '❌ m.m.002  A shipped order cannot be cancelled  drift (violation)',
            '   The check is gone. (main.py:L18-L24)',
            '❔ m.m.003  An order is refunded                 uncertain',
            '   Not enough is shown.',
            '✅ m.m.001  Orders are listed                    compliant', '',
            '4 s'])

    def test_a_narrow_terminal_cuts_between_words(self):
        why = 'The shipped-status check was removed, so a shipped order is now cancelled instead of refused.'
        text = spec_drift.terminal_text('1 drift(s)', [dict(self.RESULTS[1], justification=why)], [], [], 50)
        self.assertLessEqual(max(map(len, text.split('\n'))), 50)
        self.assertIn(why, ' '.join(text.split()))

    def test_color_only_when_asked(self):
        self.assertNotIn('\033', spec_drift.terminal_text('x', self.RESULTS, [], ['y']))
        self.assertIn('\033[1;31mdrift (violation)\033[0m', spec_drift.terminal_text('x', self.RESULTS, [], [], color=True))

    def test_a_long_list_says_what_is_left_out(self):
        text = spec_drift.terminal_text('x', [], [('Changed', ['f%d' % i for i in range(13)])], [])
        self.assertIn('  and 3 more, in the report', text)
        self.assertNotIn('f10', text)


class Terminal(io.StringIO):
    def isatty(self):
        return True


class TestWhereItIsPrinted(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = tmp.name
        self.write('main.py', 'def cancel(order):\n    if order.shipped:\n        raise ValueError\n    order.done = True\n')
        self.write('openspec/config.yaml', 'schema: spec-driven\nprofile: fastapi\ncode_root: .\nunits:\n  main: [main.py]\n')
        self.write('openspec/roles.yml', '- id: role.visitor\n  title: Visitor\n')
        self.write('openspec/products/shop.md', '---\nid: product.shop\ntype: product\ntitle: Shop\nmodules: [main]\n---\n# Shop\n')
        self.write('openspec/specs/main/orders/spec.md',
                   '---\nid: cap.main.orders\ntype: capability\nmodule: main\ntitle: Orders\n---\n# Orders\n\n## Requirements\n\n'
                   '### Requirement: A shipped order cannot be cancelled\n`main.orders.001` · **assumed** · Orders\n\n'
                   'The system SHALL refuse to cancel an order that has shipped.\n\n- Code: `main.py::cancel`\n\n'
                   '#### Scenario: Shipped\n- **GIVEN** a shipped order\n- **WHEN** it is cancelled\n- **THEN** it is refused\n')
        cli = os.path.join(os.path.dirname(spec_drift.__file__), 'cli.py')
        self.git('init', '-q')
        built = subprocess.run([sys.executable, cli, 'graph', '--repo', self.repo], capture_output=True, text=True)
        self.assertTrue(os.path.exists(os.path.join(self.repo, 'openspec', 'graph.json')), built.stdout + built.stderr)
        self.git('add', '-A')
        self.git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'shop')
        self.write('main.py', 'def cancel(order):\n    order.done = True\n')
        self.git('add', 'main.py')

    def write(self, path, text):
        path = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text)

    def git(self, *args):
        subprocess.run(['git', '-C', self.repo, *args], check=True, capture_output=True)

    def drift(self, out):
        report = os.path.join(self.repo, 'report.md')
        answer = json.dumps({'verdicts': [{'id': 'main.orders.001', 'verdict': 'drift', 'nature': 'violation',
                                           'justification': 'The check is gone.', 'lines': ['main.py:L1-L2']}]})
        with mock.patch.object(spec_drift.Judge, 'ask', lambda *a: json.loads(answer)), contextlib.redirect_stdout(out), \
                mock.patch.dict(os.environ, {'NO_COLOR': '1', 'COLUMNS': '100'}):
            code = spec_drift.main(['--repo', self.repo, '--staged', '--report', report])
        with open(report, encoding='utf-8') as fh:
            return code, out.getvalue(), fh.read()

    def test_text_in_a_terminal_markdown_elsewhere(self):
        code, shown, report = self.drift(Terminal())
        self.assertEqual(code, 1)
        self.assertIn('❌ main.orders.001  A shipped order cannot be cancelled  drift (violation)\n'
                      '   The check is gone. (main.py:L1-L2)\n', shown)
        self.assertIn('Touched requirements without a linked test\n  main.orders.001\n', shown)
        self.assertIsNone(re.search(r'<!--|\| |\*\*|`', shown), shown)
        self.assertIn('| ❌ | `main.orders.001` A shipped order cannot be cancelled | drift (violation) | '
                      'The check is gone. (main.py:L1-L2) |', report)
        code, piped, report = self.drift(io.StringIO())
        self.assertEqual((code, piped), (1, report))


if __name__ == '__main__':
    unittest.main()
