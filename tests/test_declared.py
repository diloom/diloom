"""diloom declared: framework-neutral facts read from Odoo and Laravel code
without a model."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import declared  # noqa: E402
import spec_lib as sl  # noqa: E402

ROLES = """- id: role.customer
  odoo_groups: [base.group_portal]
- id: role.manager
  grants: [my_mod.group_manager, can:offres.delete]
- id: role.system
  journeys: false
"""


def put(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


def by(facts, kind, **attrs):
    return [f for f in facts if f['kind'] == kind and all(f.get(k) == v for k, v in attrs.items())]


class TestOdoo(unittest.TestCase):

    def test_odoo_facts(self):
        previous = sl.PROJECT
        with tempfile.TemporaryDirectory() as root:
            put(root, 'my_mod/__manifest__.py', "{'name': 'M', 'depends': ['base']}\n")
            put(root, 'my_mod/models/offer.py', '''from odoo import api, fields, models
from odoo.exceptions import ValidationError


class Offer(models.Model):
    _name = 'my.offer'
    name = fields.Char(required=True)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Done')], required=True)
    secret = fields.Char(groups='my_mod.group_manager')
    _sql_constraints = [('name_uniq', 'unique(name, state)', 'One offer per name and state.')]

    @api.constrains('name')
    def _check_name(self):
        raise ValidationError("The name is too short.")

    def action_done(self):
        self.write({'state': 'done'})
''')
            put(root, 'my_mod/security/ir.model.access.csv',
                'id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink\n'
                'access_offer_portal,offer portal,model_my_offer,base.group_portal,1,0,0,0\n')
            put(root, 'my_mod/security/rules.xml', '''<odoo>
<record id="offer_portal_rule" model="ir.rule">
  <field name="model_id" ref="model_my_offer"/>
  <field name="domain_force">[('state', '=', 'done')]</field>
  <field name="groups" eval="[(4, ref('base.group_portal'))]"/>
  <field name="perm_write" eval="False"/>
</record>
<record id="cron_offer" model="ir.cron">
  <field name="model_id" ref="model_my_offer"/>
  <field name="code">model._cron_close()</field>
  <field name="interval_number">1</field>
  <field name="interval_type">days</field>
</record>
</odoo>
''')
            put(root, 'openspec/roles.yml', ROLES)
            try:
                facts = declared.build(sl.configure(root), 'my_mod')
            finally:
                sl.PROJECT = previous
        acl = by(facts, 'access', scope='model')[0]
        self.assertEqual((acl['operations'], acl['roles']), (['read'], ['role.customer']))
        self.assertEqual(acl['text'], 'The system SHALL let `role.customer` read `my.offer` records.')
        rule = by(facts, 'access', scope='record')[0]
        self.assertEqual(rule['operations'], ['read', 'create', 'delete'])
        self.assertIn("[('state', '=', 'done')]", rule['text'])
        self.assertEqual(by(facts, 'access', scope='field')[0]['roles'], ['role.manager'])
        self.assertEqual({f['fields'][0] for f in by(facts, 'constraint', rule='required')}, {'name', 'state'})
        self.assertIn('`draft`, `done`', by(facts, 'constraint', rule='choice')[0]['text'])
        unique = by(facts, 'constraint', rule='unique')[0]
        self.assertEqual((unique['fields'], unique['message']), (['name', 'state'], 'One offer per name and state.'))
        self.assertEqual(by(facts, 'constraint', rule='check')[0]['message'], 'The name is too short.')
        cron = by(facts, 'schedule')[0]
        self.assertEqual((cron['when'], cron['roles']), ('every day', ['role.system']))
        move = by(facts, 'transition')[0]
        self.assertEqual((move['field'], move['value'], move['by']), ('state', 'done', '`Offer.action_done`'))
        self.assertEqual(len({f['id'] for f in facts}), len(facts))


class TestLaravel(unittest.TestCase):

    def test_laravel_facts(self):
        previous = sl.PROJECT
        with tempfile.TemporaryDirectory() as root:
            put(root, 'routes/web.php', """<?php
use Illuminate\\Support\\Facades\\Route;
Route::get('/flux', [FluxController::class, 'index'])->name('flux');
Route::middleware(['auth'])->group(function () {
    Route::get('/offres', [OffreController::class, 'index']);
    Route::delete('/offres/{id}', [OffreController::class, 'destroy'])->middleware('can:offres.delete');
});
""")
            put(root, 'routes/console.php', """<?php
use Illuminate\\Support\\Facades\\Schedule;
Schedule::call(new Tasks\\Purge)->name("Purge l'historique")->dailyAt('01:00');
""")
            put(root, 'database/migrations/2026_01_01_000000_create_offre.php', """<?php
return new class extends Migration {
    public function up(): void
    {
        Schema::create('offre', function (Blueprint $table) {
            $table->id();
            $table->string('reference')->unique();
            $table->enum('statut', ['brouillon', 'publiee']);
            $table->foreignId('acteur_id')->constrained('acteur')->cascadeOnDelete();
        });
    }
};
""")
            put(root, 'app/Livewire/EditOffre.php', """<?php
namespace App\\Livewire;
class EditOffre extends Component {
    public function save() {
        $this->validate(['titre' => 'required|string|max:120', 'prix' => ['required', 'integer']]);
    }
}
""")
            put(root, 'openspec/roles.yml', ROLES)
            put(root, 'openspec/config.yaml', 'profile: laravel\nunits:\n  app: [app, routes, database]\n')
            try:
                facts = declared.build(sl.configure(root), 'app')
            finally:
                sl.PROJECT = previous
        routes = {f['subject']: f for f in by(facts, 'access', scope='route')}
        self.assertTrue(routes['the route `GET /flux`'].get('public'))
        self.assertNotIn('the route `GET /offres`', routes)            # auth from its group
        self.assertEqual(routes['the route `DELETE /offres/{id}`']['roles'], ['role.manager'])
        self.assertEqual(by(facts, 'constraint', rule='unique')[0]['fields'], ['reference'])
        self.assertIn('`brouillon`, `publiee`', by(facts, 'constraint', rule='choice')[0]['text'])
        self.assertIn('`acteur`', by(facts, 'constraint', rule='foreign')[0]['detail'])
        rules = {f['fields'][0]: f['detail'] for f in by(facts, 'constraint', rule='validation')}
        self.assertEqual(rules, {'titre': 'required|string|max:120', 'prix': 'required|integer'})
        sched = by(facts, 'schedule')[0]
        self.assertIn("Purge l'historique", sched['target'])
        self.assertEqual(sched['roles'], ['role.system'])
        # every requirement cites a symbol: the schedule statement, the migration's up()
        self.assertEqual(sched['anchor'], "routes/console.php::schedule Purge l'historique")
        self.assertTrue(by(facts, 'constraint', rule='unique')[0]['anchor'].endswith('.up'))
        reqs = {r['title']: r for r in declared.requirements(facts)}
        self.assertIn('let only `role.manager` call `DELETE /offres/{id}`',
                      reqs['Routes reserved to `role.manager`']['statement'])
        model = reqs['Data model of `offre`']['statement']
        self.assertIn('accept for `statut` only `brouillon`, `publiee`', model)
        self.assertIn('link `acteur_id` to `acteur`', model)
        self.assertTrue(all(r['code'] for r in reqs.values()))


class TestDeclaredSpec(unittest.TestCase):
    """The capability `declared`: facts grouped into requirements, ids kept by
    title across runs, a spec.md edited by hand left alone."""

    def setUp(self):
        self.previous = sl.PROJECT
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        put(self.root, 'm/__manifest__.py', "{'name': 'M', 'depends': ['base']}\n")
        put(self.root, 'openspec/roles.yml', ROLES)
        self.model(['draft', 'done'])

    def tearDown(self):
        sl.PROJECT = self.previous
        self.tmp.cleanup()

    def model(self, states, extra=''):
        put(self.root, 'm/models/offer.py', '''from odoo import fields, models


class Offer(models.Model):
    _name = 'my.offer'
    name = fields.Char(required=True)
    state = fields.Selection(%r, required=True)
%s
    def action_done(self):
        self.write({'state': 'done'})

    def action_reset(self):
        self.state = 'draft'
''' % ([(v, v.title()) for v in states], extra))

    def run_once(self, **kw):
        project = sl.configure(self.root)
        return declared.write_spec(project, 'm', declared.build(project, 'm'), **kw)

    def spec(self, name='spec.md'):
        with open(os.path.join(self.root, 'openspec', 'specs', 'm', 'declared', name)) as fh:
            return fh.read()

    def ids(self):
        return {r['title']: r['id'] for r in sl.parse_spec(
            os.path.join(self.root, 'openspec', 'specs', 'm', 'declared', 'spec.md'))}

    def test_grouping_ids_and_protection(self):
        self.assertEqual(self.run_once(), (2, 'spec.md'))
        text = self.spec()
        self.assertIn('require `name` and `state` on every `my.offer` record; '
                      'accept for `state` only `draft`, `done`', text)
        self.assertIn('set `state` of a `my.offer` record to `done` in `Offer.action_done` '
                      'and to `draft` in `Offer.action_reset`', text)
        self.assertIn('#### Scenario:', text)
        before = self.ids()
        # a unique constraint sorts first: the earlier requirements keep their ids
        self.model(['draft', 'done'], "    _sql_constraints = [('n', 'unique(name)', 'Names are unique.')]\n")
        self.assertEqual(self.run_once(), (3, 'spec.md'))
        after = self.ids()
        for title, rid in before.items():
            self.assertEqual(after[title], rid)
        self.assertEqual(after['Unique `name` of `my.offer` records'], 'm.declared.003')
        # a person edits the spec: the next run goes to spec.extracted.md
        path = os.path.join(self.root, 'openspec', 'specs', 'm', 'declared', 'spec.md')
        with open(path, 'a') as fh:
            fh.write('\nedited\n')
        self.model(['draft', 'done', 'cancel'])
        self.assertEqual(self.run_once(), (2, 'spec.extracted.md'))
        self.assertTrue(self.spec().endswith('edited\n'))
        self.assertIn('`cancel`', self.spec('spec.extracted.md'))
        self.assertEqual(self.run_once(overwrite=True), (2, 'spec.md'))
        self.assertFalse(os.path.exists(os.path.join(self.root, 'openspec', 'specs', 'm', 'declared',
                                                     'spec.extracted.md')))


class TestHostileCode(unittest.TestCase):
    def test_a_schedule_that_never_ends(self):
        """A file written to block the reading: each more call doubled the time."""
        code = "Schedule::job()->0(" + ")->0(" * 2000
        started = time.time()
        with mock.patch.object(declared, '_source', return_value=code):
            self.assertEqual(declared._schedule_facts(None, 'routes', 'routes/console.php', lambda *a: None), [])
        self.assertLess(time.time() - started, 5)


if __name__ == '__main__':
    unittest.main()
