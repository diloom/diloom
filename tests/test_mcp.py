"""The specs served to agents over the Model Context Protocol (no network)."""
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import mcp_server  # noqa: E402
import spec_lib as sl  # noqa: E402

SPEC = """### Requirement: Cancel an order
`shop.orders.001` · **confirmed** · cancel

The system SHALL cancel an order not yet shipped.
"""


def shop(root):
    """The specs of a shop: two requirements built in shop/orders.py, one elsewhere."""
    os.makedirs(os.path.join(root, 'openspec', 'specs', 'shop', 'orders'))
    with open(os.path.join(root, 'openspec', 'specs', 'shop', 'orders', 'spec.md'), 'w') as fh:
        fh.write(SPEC)
    req = lambda rid, title, statement: {  # noqa: E731
        'id': rid, 'type': 'requirement', 'title': title, 'status': 'confirmed',
        'statement': statement, 'capability': 'cap.shop.orders',
        'source': 'openspec/specs/shop/orders/spec.md:1'}
    graph = {
        'nodes': [
            {'id': 'product.shop', 'type': 'product', 'title': 'Shop', 'vision': 'Sell online.',
             'objectives': ['Orders are cancelled in time.'],
             'indicators': [{'id': 'validated', 'title': 'Validated', 'objective': 1,
                             'measure': 'validated', 'target': '>= 90', 'value': 50.0}]},
            dict(req('shop.orders.001', 'Cancel an order',
                     'The system SHALL cancel an order not yet shipped.'),
                 validation={'product.shop': 'validated'}),
            req('shop.orders.002', 'Total of an order', 'The system SHALL total the lines.'),
            req('shop.stock.001', 'Reserve stock', 'The system SHALL reserve the stock.'),
            {'id': 'shop.orders.001#1', 'type': 'scenario', 'title': 'Not shipped',
             'requirement': 'shop.orders.001',
             'steps': [{'keyword': 'GIVEN', 'text': 'an order not shipped'}]},
        ],
        'edges': [
            {'from': 'artifact:shop/orders.py::Order.cancel', 'to': 'shop.orders.001', 'type': 'implements'},
            {'from': 'artifact:tests/test_orders.py::TestOrder.test_cancel', 'to': 'shop.orders.001',
             'type': 'verifies'},
            {'from': 'artifact:shop/orders.py::Order.total', 'to': 'shop.orders.002', 'type': 'implements'},
            {'from': 'artifact:tests/test_orders.py::TestOrder.test_total', 'to': 'shop.orders.002',
             'type': 'verifies'},
            {'from': 'artifact:shop/stock.py::reserve', 'to': 'shop.stock.001', 'type': 'implements'},
        ],
        'index': {
            'code': {'shop/orders.py::Order.cancel': ['shop.orders.001'],
                     'shop/orders.py::Order.total': ['shop.orders.002'],
                     'shop/stock.py::reserve': ['shop.stock.001']},
            'tests': {'tests/test_orders.py::TestOrder.test_cancel': ['shop.orders.001'],
                      'tests/test_orders.py::TestOrder.test_total': ['shop.orders.002']},
            'untested_requirements': ['shop.stock.001'],
        },
    }
    with open(os.path.join(root, 'openspec', 'graph.json'), 'w') as fh:
        json.dump(graph, fh)
    return sl.configure(root, None)


def converse(project, *messages):
    """The answers of the server to these messages, over its stdio loop."""
    stdin = io.StringIO(''.join(json.dumps(m) + '\n' for m in messages))
    stdout = io.StringIO()
    mcp_server.Server(project).serve(stdin, stdout)
    return [json.loads(line) for line in stdout.getvalue().splitlines()]


def call(n, name, **arguments):
    return {'jsonrpc': '2.0', 'id': n, 'method': 'tools/call',
            'params': {'name': name, 'arguments': arguments}}


CONNECT = [{'jsonrpc': '2.0', 'id': 0, 'method': 'initialize',
            'params': {'protocolVersion': '2025-06-18', 'capabilities': {},
                       'clientInfo': {'name': 'agent', 'version': '1'}}},
           {'jsonrpc': '2.0', 'method': 'notifications/initialized'}]


class TestAgentsReadTheSpecs(unittest.TestCase):

    def test_what_does_this_file_implement(self):
        with tempfile.TemporaryDirectory() as root:
            project = shop(root)
            hello, answer = converse(project, *CONNECT,
                                     call(1, 'file', path=os.path.join(root, 'shop', 'orders.py')))
            self.assertEqual(hello['result']['serverInfo']['name'], 'diloom')
            self.assertIn('tools', hello['result']['capabilities'])
            result = answer['result']
            self.assertFalse(result['isError'])
            reqs = result['structuredContent']['requirements']
            self.assertEqual([r['id'] for r in reqs], ['shop.orders.001', 'shop.orders.002'])
            self.assertEqual(reqs[0]['statement'], 'The system SHALL cancel an order not yet shipped.')
            self.assertEqual(reqs[0]['tests'], ['tests/test_orders.py::TestOrder.test_cancel'])
            self.assertEqual(reqs[1]['tests'], ['tests/test_orders.py::TestOrder.test_total'])
            self.assertEqual(json.loads(result['content'][0]['text']), result['structuredContent'])

    def test_a_requirement_its_code_tests_and_validation_and_a_product(self):
        with tempfile.TemporaryDirectory() as root:
            project = shop(root)
            _hello, req, product, untested = converse(
                project, *CONNECT, call(1, 'requirement', id='shop.orders.001'),
                call(2, 'product', id='product.shop'), call(3, 'untested'))
            req = req['result']['structuredContent']
            self.assertEqual(req['code'], ['shop/orders.py::Order.cancel'])
            self.assertEqual(req['tests'], ['tests/test_orders.py::TestOrder.test_cancel'])
            self.assertEqual(req['validation'], {'product.shop': 'validated'})
            self.assertEqual(req['scenarios'][0]['steps'], ['GIVEN an order not shipped'])
            objective = product['result']['structuredContent']['objectives'][0]
            self.assertEqual(objective['text'], 'Orders are cancelled in time.')
            self.assertEqual(objective['indicators'][0]['target'], '>= 90')
            self.assertEqual(untested['result']['structuredContent']['requirements'][0]['id'],
                             'shop.stock.001')

    def test_the_requirements_proved_the_least(self):
        """review.proofs.010: what to test first."""
        with tempfile.TemporaryDirectory() as root:
            project = shop(root)
            path = os.path.join(root, 'openspec', 'graph.json')
            with open(path) as fh:
                graph = json.load(fh)
            levels = {'shop.orders.001': 'played', 'shop.orders.002': 'tested', 'shop.stock.001': 'anchored'}
            for n in graph['nodes']:
                if n['id'] in levels:
                    n['proof_level'] = levels[n['id']]
            graph['nodes'][2]['proof'] = {'result': 'passed', 'date': '2026-12-01', 'state': 'stale', 'changed': ['code']}
            with open(path, 'w') as fh:
                json.dump(graph, fh)
            _hello, weak, below, one, wrong, file_ = converse(
                project, *CONNECT, call(1, 'weakest'), call(2, 'weakest', below='played'),
                call(3, 'weakest', below='played', limit=1), call(4, 'weakest', below='great'),
                call(5, 'file', path='shop/orders.py'))
            got = weak['result']['structuredContent']
            self.assertEqual(got['levels'], {'none': 0, 'anchored': 1, 'stated': 0, 'tested': 1, 'passed': 0, 'played': 1})
            self.assertEqual([r['id'] for r in got['requirements']], ['shop.stock.001'])
            self.assertEqual(got['requirements'][0]['code'], ['shop/stock.py::reserve'])
            self.assertEqual(got['requirements'][0]['proof'], 'code anchored, no test')
            got = below['result']['structuredContent']
            self.assertEqual([(r['id'], r['level']) for r in got['requirements']],
                             [('shop.stock.001', 'anchored'), ('shop.orders.002', 'tested')], 'weakest first')
            self.assertIn('no longer holds: its code changed', got['requirements'][1]['proof'])
            self.assertEqual((one['result']['structuredContent']['total'],
                              len(one['result']['structuredContent']['requirements'])), (2, 1))
            self.assertTrue(wrong['result']['isError'])
            self.assertEqual([r['proof_level'] for r in file_['result']['structuredContent']['requirements']],
                             ['played', 'tested'])

    def test_a_change_asked(self):
        with tempfile.TemporaryDirectory() as root:
            project = shop(root)
            before = {}
            for folder, _dirs, files in os.walk(root):
                for name in files:
                    with open(os.path.join(folder, name), 'rb') as fh:
                        before[os.path.join(folder, name)] = fh.read()
            _hello, tools, reword, misuse = converse(
                project, *CONNECT, {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'},
                call(2, 'edit_requirement', id='shop.orders.001',
                     statement='The system SHALL cancel any order.'),
                call(3, 'requirement', id='shop.orders.001', statement='The system SHALL cancel any order.'))
            self.assertTrue(all(t['annotations']['readOnlyHint'] for t in tools['result']['tools']))
            self.assertTrue(reword['result']['isError'])
            self.assertIn('nothing was changed', reword['result']['content'][0]['text'])
            self.assertIn('propose the change instead', reword['result']['content'][0]['text'])
            self.assertTrue(misuse['result']['isError'])
            after = {}
            for folder, _dirs, files in os.walk(root):
                for name in files:
                    with open(os.path.join(folder, name), 'rb') as fh:
                        after[os.path.join(folder, name)] = fh.read()
            self.assertEqual(after, before)


if __name__ == '__main__':
    unittest.main()
