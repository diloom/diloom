"""Laravel role and journey candidates (`diloom nodes`) on a miniature app."""
import os
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))

try:
    import tree_sitter_php  # noqa: F401
except ImportError:  # pragma: no cover
    tree_sitter_php = None

FILES = {
    'app/Enums/RoleEnum.php': '''<?php
namespace App\\Enums;
enum RoleEnum: string
{
    case Manager = 'manager';
    case Clerk = 'clerk';
    case Customer = 'customer';
    public static function getStaffRoles(): array
    {
        return [self::Manager, self::Clerk];
    }
}
''',
    'app/Menu/config/menu.php': '''<?php
return [
    'staff' => [
        'orders.index' => ['label' => 'orders', 'ability' => 'viewAny'],
        'admin' => ['label' => 'admin', 'children' => [
            'stock' => ['label' => 'stock', 'route' => 'admin.stock.index'],
        ]],
    ],
    'customer' => [
        'shop' => ['label' => 'shop'],
    ],
];
''',
    'routes/web.php': '''<?php
use App\\Http\\Controllers\\OrderController;
use App\\Http\\Controllers\\ShopController;
use App\\Http\\Controllers\\StockController;
Route::middleware(['auth'])->group(function () {
    Route::resource('orders', OrderController::class)->only(['index', 'update']);
    Route::get('shop', ShopController::class)->name('shop');
    Route::name('admin.')->group(function () {
        Route::get('stock', [StockController::class, 'index'])->name('stock.index');
    });
});
''',
    'app/Http/Controllers/OrderController.php': '''<?php
namespace App\\Http\\Controllers;
use App\\States\\Paid;
class OrderController
{
    public function index() { return view('orders'); }
    public function update($order) { $order->status->transitionTo(Paid::class); }
}
''',
    'app/Http/Controllers/ShopController.php': '''<?php
namespace App\\Http\\Controllers;
class ShopController
{
    public function __invoke() { return view('shop'); }
}
''',
    'app/Http/Controllers/StockController.php': '''<?php
namespace App\\Http\\Controllers;
class StockController
{
    public function index() { return view('stock'); }
}
''',
    'app/States/OrderStatus.php': '''<?php
namespace App\\States;
use Spatie\\ModelStates\\Attributes\\AllowTransition;
use Spatie\\ModelStates\\Attributes\\DefaultState;
#[
    AllowTransition(Draft::class, Paid::class),
    DefaultState(Draft::class),
]
abstract class OrderStatus extends State {}
''',
    'app/States/Paid.php': '''<?php
namespace App\\States;
class Paid extends OrderStatus {}
''',
}

GRAPH = {'nodes': [
    {'id': 'product.shop', 'type': 'product'},
    {'id': 'role.user', 'type': 'role'},
    {'id': 'cap.m.orders', 'type': 'capability'},
    {'id': 'm.orders.001', 'type': 'requirement'},
    {'id': 'm.orders.002', 'type': 'requirement'},
    {'id': 'm.orders.003', 'type': 'requirement'},
], 'edges': [
    {'from': 'cap.m.orders', 'to': 'm.orders.001', 'type': 'contains'},
    {'from': 'cap.m.orders', 'to': 'm.orders.002', 'type': 'contains'},
    {'from': 'cap.m.orders', 'to': 'm.orders.003', 'type': 'contains'},
    {'from': 'artifact:app/Http/Controllers/OrderController.php::OrderController.index',
     'to': 'm.orders.001', 'type': 'implements'},
    {'from': 'artifact:app/Http/Controllers/OrderController.php::OrderController.update',
     'to': 'm.orders.002', 'type': 'implements'},
    {'from': 'artifact:app/Http/Controllers/StockController.php::StockController.index',
     'to': 'm.orders.003', 'type': 'implements'},
]}


@unittest.skipIf(tree_sitter_php is None, 'needs diloom[laravel]')
class TestNodesLaravel(unittest.TestCase):
    def setUp(self):
        import spec_lib as sl
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        for path, text in FILES.items():
            full = os.path.join(self.repo, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, 'w', encoding='utf-8') as fh:
                fh.write(text)
        os.makedirs(os.path.join(self.repo, 'openspec'))
        with open(os.path.join(self.repo, 'openspec', 'config.yml'), 'w') as fh:
            fh.write('profile: laravel\nunits:\n  m: [app]\n')
        self.previous = sl.PROJECT
        sl.configure(self.repo)

    def tearDown(self):
        import spec_lib as sl
        sl.PROJECT = self.previous          # the other tests expect the default project
        self.tmp.cleanup()

    def test_candidates(self):
        import nodes_laravel
        c = nodes_laravel.collect(self.repo, GRAPH)
        self.assertEqual([r['value'] for r in c['roles']], ['manager', 'clerk', 'customer'])
        self.assertEqual(c['profiles']['staff'], ['manager', 'clerk'])
        orders = c['menus']['staff'][0]
        self.assertEqual(orders['handler'], 'OrderController.index')
        self.assertEqual(orders['requirements'], ['m.orders.001'])
        self.assertEqual(orders['related_routes'], {'orders.update': ['m.orders.002']})
        stock = c['menus']['staff'][1]['children'][0]       # name('admin.') group prefix
        self.assertEqual(stock['requirements'], ['m.orders.003'])
        self.assertEqual(c['menus']['customer'][0]['handler'], 'ShopController')
        machine = c['machines'][0]
        self.assertEqual(machine['default'], 'Draft')
        self.assertEqual(machine['transitions'][0]['to'], 'Paid')
        self.assertIn('m.orders.002', machine['transitions'][0]['requirements'])
        self.assertIn('OrderController', nodes_laravel.markdown(c))

    def test_request_keeps_existing_journeys(self):
        import copy
        import nodes_laravel
        graph = copy.deepcopy(GRAPH)
        graph['nodes'].append({'id': 'journey.old', 'type': 'journey', 'title': 'Old',
                               'goal': 'g', 'steps': [{'text': 's', 'requirements': []}]})
        graph['edges'].append({'from': 'journey.old', 'to': 'role.user', 'type': 'performed_by'})
        c = nodes_laravel.collect(self.repo, graph)
        self.assertEqual(c['existing']['journeys'][0]['role'], 'role.user')
        text = nodes_laravel.request_text(c)
        self.assertIn('this is an update', text)
        self.assertIn('journey.old', text)
        self.assertNotIn('this is an update', nodes_laravel.request_text(
            nodes_laravel.collect(self.repo, GRAPH)))

    def test_apply_refuses_an_unknown_requirement(self):
        import nodes_laravel
        c = nodes_laravel.collect(self.repo, GRAPH)
        answer = {'roles': [{'id': 'role.staff', 'title': 'Staff'}],
                  'journeys': [{'id': 'journey.pay', 'title': 'Pay', 'role': 'role.staff',
                                'steps': [{'text': 'Pay.', 'requirements': ['m.orders.999']}]}]}
        written, errors = nodes_laravel.apply(answer, c, GRAPH, os.path.join(self.repo, 'openspec'), [])
        self.assertEqual(written, [])
        self.assertTrue(any('m.orders.999' in e for e in errors), errors)

    def test_apply_writes_roles_journeys_and_remaps_roles_lines(self):
        import nodes_laravel
        c = nodes_laravel.collect(self.repo, GRAPH)
        spec = os.path.join(self.repo, 'openspec', 'specs', 'm', 'orders', 'spec.md')
        os.makedirs(os.path.dirname(spec))
        with open(spec, 'w') as fh:
            fh.write('### Requirement: A\n- Roles: role.user\n\n### Requirement: B\n- Roles: `role.app`\n')
        answer = {'roles': [{'id': 'role.staff', 'title': 'Staff', 'access': 'manager, clerk'}],
                  'role_map': {'role.user': ['role.staff']},
                  'journeys': [{'id': 'journey.pay-order', 'title': 'Pay an order',
                                'role': 'role.staff', 'goal': 'Get paid.',
                                'steps': [{'text': 'Open the orders.', 'requirements': ['m.orders.001']},
                                          {'text': 'Mark it paid.', 'requirements': ['m.orders.002']}]}]}
        openspec = os.path.join(self.repo, 'openspec')
        written, errors = nodes_laravel.apply(answer, c, GRAPH, openspec, [spec])
        self.assertEqual(errors, [])
        with open(os.path.join(openspec, 'journeys', 'pay-order.md')) as fh:
            journey = fh.read()
        self.assertIn('role: role.staff', journey)
        self.assertIn('- cap.m.orders', journey)
        self.assertIn('product: product.shop', journey)
        with open(spec) as fh:
            text = fh.read()
        self.assertIn('- Roles: `role.staff`', text)
        self.assertNotIn('role.app', text)                 # unmapped placeholder dropped
        with open(os.path.join(openspec, 'roles.yml')) as fh:
            self.assertIn('id: role.staff', fh.read())


if __name__ == '__main__':
    unittest.main()
