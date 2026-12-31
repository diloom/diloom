"""Entry-point sheets from framework packs (no Semgrep in unit tests)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import entries  # noqa: E402
import spec_lib as sl  # noqa: E402

try:
    import php_laravel  # noqa: F401
    HAVE_PHP = True
except ImportError:
    HAVE_PHP = False


def put(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


def sheets(root, spec_root, unit):
    project = sl.configure(root, spec_root)
    data = entries.build(project, unit, use_semgrep=False)
    return {e['key'].split('::')[1]: e for e in data['entries']}


class TestOdoo(unittest.TestCase):

    def test_public_route_and_rpc_method(self):
        with tempfile.TemporaryDirectory() as root:
            put(root, 'shop/__manifest__.py', "{'name': 'Shop'}")
            put(root, 'shop/controllers/main.py',
                'from odoo import http\nfrom odoo.http import request\n\n'
                'class Shop(http.Controller):\n'
                "    @http.route('/shop/<int:order_id>', auth='public')\n"
                '    def show(self, order_id, **kw):\n'
                "        request.env['shop.order'].sudo().browse(order_id).write({'seen': True})\n")
            put(root, 'shop/models/order.py',
                'from odoo import models\n\nclass Order(models.Model):\n'
                "    _name = 'shop.order'\n\n"
                '    def action_cancel(self):\n'
                "        self.check_access('write')\n"
                "        self.write({'state': 'cancel'})\n\n"
                '    def _private(self):\n        return 1\n')
            s = sheets(root, None, 'shop')
            show = s['Shop.show']
            self.assertTrue(show['public'])
            self.assertEqual(show['guard'], 'none')
            self.assertIn('order_id', show['identifiers'])
            self.assertIn('write', show['effects'])
            self.assertIn('privilege-escalation', show['signals'])
            self.assertEqual(s['Order.action_cancel']['guard'], 'server')
            self.assertNotIn('Order._private', s)


@unittest.skipUnless(HAVE_PHP, 'tree-sitter-php not installed')
class TestLaravel(unittest.TestCase):

    def test_livewire_action_guard_and_unlocked_identifier(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as specs:
            put(root, 'composer.json', '{"require": {"laravel/framework": "^11"}}')
            put(root, 'app/Livewire/PbComponent.php',
                '<?php\nnamespace App\\Livewire;\nuse Livewire\\Component;\n'
                'abstract class PbComponent extends Component {}\n')
            put(root, 'app/Livewire/Offres/Entete.php',
                '<?php\nnamespace App\\Livewire\\Offres;\nuse App\\Livewire\\PbComponent;\n'
                'use Livewire\\Attributes\\Locked;\n'
                'class Entete extends PbComponent {\n'
                '    public $fiche_offre_id;\n'
                '    #[Locked]\n    public $owner_id;\n'
                '    public function deleteOffre() { $this->purge(); }\n'
                '    protected function purge() { Offre::destroy($this->fiche_offre_id); }\n'
                "    public function archive() { $this->authorize('archive'); "
                "Offre::find($this->owner_id)->update(['a' => 1]); }\n"
                "    public function render() { return view('offres.entete'); }\n}\n")
            put(root, 'resources/views/offres/entete.blade.php',
                "<div>@can('offres.delete')<button wire:click=\"deleteOffre\">x</button>@endcan</div>\n")
            put(specs, 'openspec/config.yml',
                'profile: laravel\ncode_root: %s\nunits:\n  offres: [app/Livewire/Offres]\n'
                '  socle: [app, resources]\n' % root)
            s = sheets(root, specs, 'offres')
            delete = s['Entete.deleteOffre']
            self.assertEqual(delete['guard'], 'template-only')
            self.assertEqual(delete['template_permissions'], ['offres.delete'])
            self.assertIn('fiche_offre_id', delete['identifiers'])
            self.assertIn('write', delete['effects'])          # through purge()
            archive = s['Entete.archive']
            self.assertEqual(archive['guard'], 'server')
            self.assertNotIn('owner_id', archive['client_properties'])  # locked


if __name__ == '__main__':
    unittest.main()
