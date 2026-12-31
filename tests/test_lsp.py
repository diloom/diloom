"""Language server index (no editor, no network)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import types
import unittest
import unittest.mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import lsp  # noqa: E402
import spec_lib as sl  # noqa: E402


class TestSpecIndex(unittest.TestCase):

    def test_symbol_to_requirements_and_back(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, 'shop', 'models'))
            os.makedirs(os.path.join(root, 'openspec'))
            open(os.path.join(root, 'shop', '__manifest__.py'), 'w').write("{'name': 'Shop'}")
            src = 'class Order:\n    def cancel(self):\n        return 1\n'
            graph = {'nodes': [{'id': 'shop.orders.001', 'type': 'requirement', 'title': 'Cancel',
                                'status': 'assumed', 'statement': 'The system SHALL cancel.',
                                'source': 'openspec/specs/shop/orders/spec.md:12',
                                'suspect': ['no check']}],
                     'index': {'code': {'shop/models/order.py::Order.cancel': ['shop.orders.001']}}}
            json.dump(graph, open(os.path.join(root, 'openspec', 'graph.json'), 'w'))
            json.dump({'rules:cap.shop.orders': {'input': 'x', 'output': {'rules': [
                {'id': 'shop.orders.001', 'text': 'An order can be cancelled.'}]}}},
                open(os.path.join(root, 'openspec', 'narrative.json'), 'w'))
            index = lsp.SpecIndex(sl.configure(root, None))
            syms = index.symbols('shop/models/order.py', src)
            sym = index.symbol_at(syms, 3)
            self.assertEqual(sym.key, 'shop/models/order.py::Order.cancel')
            self.assertEqual(index.requirements_of(sym.key), ['shop.orders.001'])
            text = index.describe('shop.orders.001')
            self.assertIn('An order can be cancelled.', text)       # plain language first
            self.assertIn('Suspect: no check', text)
            path, line = index.spec_location('shop.orders.001')
            self.assertTrue(path.endswith('openspec/specs/shop/orders/spec.md'))
            self.assertEqual(line, 12)


class TestLsp(unittest.TestCase):

    def test_whether_it_can_start(self):
        """vscode.extension.002: said before an editor starts it"""
        gone = {'pygls': None, 'lsprotocol': None, 'lsprotocol.types': None}
        said = io.StringIO()
        with unittest.mock.patch.dict(sys.modules, gone), contextlib.redirect_stderr(said):
            self.assertEqual(lsp.main(['--check']), 3)
            self.assertEqual(lsp.main([]), 3, 'nor does it start')
        self.assertIn('the packages of the editor features are missing', said.getvalue())
        here = {name: types.ModuleType(name) for name in gone}
        here['lsprotocol'].types = here['lsprotocol.types']
        with unittest.mock.patch.dict(sys.modules, here):
            self.assertEqual(lsp.main(['--check']), 0)


if __name__ == '__main__':
    unittest.main()
