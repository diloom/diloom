"""Unit tests of the spec tooling: python3 -m unittest discover tools/spec_tests"""
import os
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import spec_lib as sl  # noqa: E402

PY = textwrap.dedent('''\
    from odoo import api, fields, models


    class Offer(models.Model):
        _name = 'x.offer'

        qty = fields.Float(required=True, default=1)

        @api.constrains('qty')
        def _check_qty(self):
            """Doc."""
            for rec in self:
                if rec.qty < 0:
                    raise ValueError("Quantity must be positive")

        def action_go(self):
            # comment
            return self.qty * 2
    ''')


class TestPython(unittest.TestCase):

    def test_symbols_and_kinds(self):
        syms = {s.name: s for s in sl.parse_source('m/models/o.py', PY)}
        self.assertEqual(syms['Offer.qty'].kind, 'field')
        self.assertEqual(syms['Offer.qty'].info['required'], 'True')
        check = syms['Offer._check_qty']
        self.assertEqual(check.kind, 'constraint')
        self.assertEqual(check.start, 9)  # the decorator line
        self.assertEqual(check.info['raises'][0]['message'],
                         'Quantity must be positive')
        self.assertEqual(syms['Offer.action_go'].kind, 'method')

    def test_docstring_and_comment_edits_are_cosmetic(self):
        edited = PY.replace('"""Doc."""', '"""Another doc."""').replace(
            '# comment', '# other comment\n        # more')
        before = {s.name: s.norm for s in sl.parse_source('o.py', PY)}
        after = {s.name: s.norm for s in sl.parse_source('o.py', edited)}
        self.assertEqual(before, after)

    def test_behaviour_edit_changes_fingerprint(self):
        edited = PY.replace('rec.qty < 0', 'rec.qty <= 0')
        before = {s.name: s.norm for s in sl.parse_source('o.py', PY)}
        after = {s.name: s.norm for s in sl.parse_source('o.py', edited)}
        self.assertNotEqual(before['Offer._check_qty'], after['Offer._check_qty'])
        self.assertEqual(before['Offer.action_go'], after['Offer.action_go'])


XML = textwrap.dedent('''\
    <?xml version="1.0"?>
    <odoo>
        <record id="rule_a" model="ir.rule">
            <field name="domain_force">[('a', '=', 1)]</field>
            <field name="groups" eval="[(4, ref('base.group_portal'))]"/>
        </record>
        <record id="view_a" model="ir.ui.view">
            <field name="arch" type="xml">
                <form><button name="go" type="object" invisible="not id"/></form>
            </field>
        </record>
    </odoo>
    ''')


class TestKept(unittest.TestCase):
    def test_symbols_kept_by_another_version(self):
        """A file is read again once the code that reads it changed"""
        with tempfile.TemporaryDirectory() as kept, mock.patch.dict(os.environ, DILOOM_CACHE=kept), \
                mock.patch.object(sl, '_parse_source', side_effect=lambda *_a: []) as read:
            for version in 'aab':
                with mock.patch.object(sl, '_SYMBOL_MEMO', {}), mock.patch.object(sl, '_readers_digest', return_value=version):
                    sl.parse_source('o.py', PY)
            self.assertEqual(read.call_count, 2)
        self.assertRegex(sl._readers_digest(), '^[0-9a-f]{40}$')


class TestXmlCsv(unittest.TestCase):

    def test_xml_records_with_lines(self):
        syms = {s.name: s for s in sl.parse_source('m/security/s.xml', XML)}
        self.assertEqual((syms['rule_a'].start, syms['rule_a'].end), (3, 6))
        self.assertEqual(syms['rule_a'].kind, 'rule')
        self.assertEqual(syms['view_a'].info['buttons'][0]['invisible'], 'not id')

    def test_acl_rows(self):
        csv_src = 'id,name,perm_read\naccess_a,a,1\naccess_b,b,0\n'
        syms = sl.parse_source('m/security/ir.model.access.csv', csv_src)
        self.assertEqual([(s.name, s.start, s.kind) for s in syms],
                         [('access_a', 2, 'acl'), ('access_b', 3, 'acl')])


DIFF = textwrap.dedent('''\
    diff --git a/m/models/o.py b/m/models/o.py
    index 1..2 100644
    --- a/m/models/o.py
    +++ b/m/models/o.py
    @@ -14 +14 @@ class Offer(models.Model):
    -                raise ValueError("Quantity must be positive")
    +                pass
    @@ -18,0 +19,2 @@
    +    def extra(self):
    +        return 1
    ''')


class TestDiff(unittest.TestCase):

    def test_hunks_to_symbols(self):
        files = sl.parse_diff(DIFF)
        self.assertEqual(files['m/models/o.py']['hunks'], [(14, 1, 14, 1), (18, 0, 19, 2)])
        syms = sl.parse_source('m/models/o.py', PY)
        touched = sl.touched_symbols(syms, files['m/models/o.py']['hunks'], 'old')
        self.assertEqual([s.name for s in touched], ['Offer._check_qty'])


SPEC = textwrap.dedent('''\
    # m — Specification

    ## Purpose
    Test.

    ## Requirements

    ### Requirement: Positive quantity
    `m.integrity.001` · **confirmed** · constraints

    The system SHALL refuse a negative quantity.

    - Code: `models/o.py::Offer._check_qty`
    - Tests: `tests/test_o.py::TestO.test_neg`
    - Suspect: zero is accepted.

    #### Scenario: negative
    - **WHEN** qty = -1
    - **THEN** an error is raised
    ''')


class TestSpec(unittest.TestCase):

    def test_parse_spec(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, 'm'))
            path = os.path.join(tmp, 'm', 'spec.md')
            with open(path, 'w', encoding='utf-8') as fh:
                fh.write(SPEC)
            (req,) = sl.parse_spec(path)
        self.assertEqual(req['id'], 'm.integrity.001')
        self.assertEqual(req['status'], 'confirmed')
        self.assertEqual(req['code'], ['m/models/o.py::Offer._check_qty'])
        self.assertEqual(req['tests'], ['m/tests/test_o.py::TestO.test_neg'])
        self.assertEqual(req['scenarios'], ['negative'])
        self.assertEqual(req['suspect'], ['zero is accepted.'])
        self.assertEqual(req['contradiction'], [])

    def test_contradiction_is_kept_apart_from_suspect(self):
        text = SPEC.replace('**confirmed**', '**contradictory**').replace(
            '- Suspect: zero is accepted.',
            '- Contradiction: the test expects an error for 0, the code accepts it.\n'
            '- Suspect: zero is accepted.')
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, 'm'))
            path = os.path.join(tmp, 'm', 'spec.md')
            with open(path, 'w', encoding='utf-8') as fh:
                fh.write(text)
            (req,) = sl.parse_spec(path)
        self.assertEqual(req['status'], 'contradictory')
        self.assertEqual(req['contradiction'], ['the test expects an error for 0, the code accepts it.'])
        self.assertEqual(req['suspect'], ['zero is accepted.'])
        self.assertEqual(req['statement'], 'The system SHALL refuse a negative quantity.')


if __name__ == '__main__':
    unittest.main()


class TestRedact(unittest.TestCase):

    def test_masks_literal_credentials_only(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
        import spec_lib
        src = ("['user' => 'a@b.fr', 'pass' => 'Hunter2xyz'],\n"
               "API_KEY = \"sk-123456\"\n"
               "'password' => env('MASTER_PASSWORD'),\n"
               "token: abc\n")
        out = spec_lib.redact(src)
        self.assertNotIn('Hunter2xyz', out)
        self.assertNotIn('sk-123456', out)
        self.assertIn("'pass' => '***'", out)
        self.assertIn("env('MASTER_PASSWORD')", out)
        self.assertIn("'a@b.fr'", out)

    def test_a_model_is_told_what_the_mask_is(self):
        import spec_lib
        sent = spec_lib.redact_for_model("return ['token' => 'required|string'];")
        self.assertIn("'token' => '***'", sent)
        self.assertIn('was masked before this was sent', sent)
        self.assertEqual(spec_lib.redact_for_model(sent), sent)
        self.assertEqual(spec_lib.redact_for_model('return 1'), 'return 1')


class TestOdooJavaScript(unittest.TestCase):
    """The odoo profile reads the components of a module (static/src) and their tests
    (static/tests), so that a rule built in the browser can name its code; never the
    libraries a module ships, nor minified files."""

    def test_the_components_of_a_module_are_read(self):
        with tempfile.TemporaryDirectory() as root:
            files = {
                'shop/__manifest__.py': "{'name': 'Shop'}",
                'shop/models/order.py': 'class Order:\n    def cancel(self):\n        pass\n',
                'shop/static/src/tree/tree.js': 'export class Tree {\n    isOpen(cap) {\n        return true;\n    }\n}\n',
                'shop/static/tests/tree.test.js': 'test("folds", () => {});\n',
                'shop/static/src/lib/chart/chart.js': 'export class Chart {}\n',
                'shop/static/src/vendor.min.js': 'var a=1;\n',
                'shop/static/description/index.js': 'var b=2;\n',
            }
            for rel, text in files.items():
                os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
                with open(os.path.join(root, rel), 'w') as fh:
                    fh.write(text)
            project = sl.Project(root, root, read_config=False)
            got = project.unit_files('shop')
            self.assertIn('shop/static/src/tree/tree.js', got)
            self.assertIn('shop/static/tests/tree.test.js', got)
            self.assertIn('shop/models/order.py', got)
            for skipped in ('shop/static/src/lib/chart/chart.js', 'shop/static/src/vendor.min.js',
                            'shop/static/description/index.js'):
                self.assertNotIn(skipped, got)
            self.assertTrue(project.is_test('shop/static/tests/tree.test.js'))
            with open(os.path.join(root, 'shop/static/src/tree/tree.js')) as fh:
                keys = [s.key for s in sl.parse_source('shop/static/src/tree/tree.js', fh.read())]
            self.assertIn('shop/static/src/tree/tree.js::Tree.isOpen', keys)


class TestModelAnswer(unittest.TestCase):
    def test_text_after_the_json_is_ignored(self):
        """#59: a model wrote a word after its JSON."""
        self.assertEqual(sl._extract_json('{"a": 1}\n\nDone: one group.'), {'a': 1})
        self.assertEqual(sl._extract_json('Here:\n```json\n[1, 2]\n```\nok'), [1, 2])
