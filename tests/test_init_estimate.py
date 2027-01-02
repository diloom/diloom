"""`diloom init` and `diloom estimate` on tiny synthetic code bases."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import cli  # noqa: E402
import init_project  # noqa: E402
import spec_lib as sl  # noqa: E402

try:
    import tree_sitter_php  # noqa: F401
    HAVE_PHP = True
except ImportError:
    HAVE_PHP = False


def put(root, rel, text=''):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(argv)
    return code, out.getvalue()


class TestInitOdoo(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        put(self.root, 'shop/__manifest__.py', "{'name': 'Shop'}")
        put(self.root, 'shop/models/order.py',
            'from odoo import models\n\nclass Order(models.Model):\n    _name = "shop.order"\n\n'
            '    def confirm(self):\n        return True\n')
        put(self.root, 'README.md', '# Shop\n\nSells things online.\n')

    def tearDown(self):
        self.tmp.cleanup()

    def test_detects_profile_writes_config_and_never_overwrites(self):
        self.assertEqual(init_project.detect_profile(self.root), 'odoo')
        code, out = run(['init', '--repo', self.root, '--ci', 'none'])
        self.assertEqual(code, 0, out)
        conf = open(os.path.join(self.root, 'openspec', 'config.yaml'), encoding='utf-8').read()
        self.assertIn('profile: odoo', conf)
        self.assertTrue(os.path.exists(os.path.join(self.root, 'openspec', 'roles.yml')))
        products = os.listdir(os.path.join(self.root, 'openspec', 'products'))
        self.assertEqual(len(products), 1)
        with open(os.path.join(self.root, 'openspec', 'config.yaml'), 'a', encoding='utf-8') as fh:
            fh.write('# mine\n')
        run(['init', '--repo', self.root, '--ci', 'none'])
        self.assertIn('# mine', open(os.path.join(self.root, 'openspec', 'config.yaml'),
                                     encoding='utf-8').read())

    def test_estimate_lists_the_module(self):
        run(['init', '--repo', self.root, '--ci', 'none'])
        code, out = run(['estimate', '--repo', self.root])
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r'\nshop\s+\d')

    def test_the_tokens_of_an_extraction_and_the_unit_to_start_with(self):
        import json
        run(['init', '--repo', self.root, '--ci', 'none'])
        unit = json.loads(run(['estimate', '--repo', self.root, '--json'])[1])['units'][0]
        self.assertEqual(unit['bundle'], 2500 + 375 * unit['symbols'])
        self.assertIn('Start with a small one: diloom bundle shop --run --repo %s' % self.root,
                      run(['estimate', '--repo', self.root])[1])
        put(self.root, 'openspec/specs/shop/orders/spec.md', '# Orders\n\n### Requirement: Confirm\n')
        self.assertNotIn('small one', run(['estimate', '--repo', self.root])[1])

    def test_the_smallest_unit_worth_reading_comes_first(self):
        import estimate
        def unit(name, symbols):
            return {'unit': name, 'symbols': symbols}
        rows = [unit('huge', 5000), unit('big', 90), unit('small', 12), unit('tiny', 3), unit('empty', 0)]
        self.assertEqual(estimate.first_unit(rows)['unit'], 'small')
        self.assertEqual(estimate.first_unit(rows[3:])['unit'], 'tiny')
        self.assertIsNone(estimate.first_unit(rows[4:]))

    def test_what_to_do_after_init_can_be_pasted(self):
        with tempfile.TemporaryDirectory() as other:
            specs = os.path.join(other, 'my specs')
            code, out = run(['init', '--repo', self.root, '--spec-root', specs, '--ci', 'none'])
        self.assertEqual(code, 0, out)
        self.assertIn("diloom bundle <unit> --run --repo %s --spec-root '%s'" % (self.root, specs), out)

    def test_estimate_json_counts_written_requirements(self):
        import json
        run(['init', '--repo', self.root, '--ci', 'none'])
        code, out = run(['estimate', '--repo', self.root, '--json'])
        self.assertEqual(code, 0, out)
        unit = json.loads(out)['units'][0]
        self.assertEqual((unit['unit'], unit['requirements'], unit['split']), ('shop', 0, False))
        put(self.root, 'openspec/specs/shop/orders/spec.md',
            '# Orders\n\n### Requirement: Confirm\n\n### Requirement: Cancel\n')
        unit = json.loads(run(['estimate', '--repo', self.root, '--json'])[1])['units'][0]
        self.assertEqual((unit['requirements'], unit['spec_files']), (2, 1))

    def test_far_spec_root_gets_absolute_code_root(self):
        with tempfile.TemporaryDirectory() as other:
            spec_root = os.path.join(other, 'a', 'b', 'c', 'd')
            run(['init', '--repo', self.root, '--spec-root', spec_root, '--ci', 'none'])
            conf = open(os.path.join(spec_root, 'openspec', 'config.yaml'), encoding='utf-8').read()
            line = [l for l in conf.splitlines() if l.startswith('code_root:')][0]
            self.assertNotIn('../../..', line)


@unittest.skipUnless(HAVE_PHP, 'tree-sitter-php not installed')
class TestInitLaravel(unittest.TestCase):

    def test_units_from_livewire_and_catch_alls(self):
        with tempfile.TemporaryDirectory() as root:
            put(root, 'composer.json', '{"require": {"laravel/framework": "^11"}}')
            put(root, 'app/Livewire/Offres/ListOffres.php',
                '<?php\nnamespace App\\Livewire\\Offres;\nclass ListOffres {\n'
                '    public function save() { return 1; }\n}\n')
            put(root, 'app/Models/Offre.php', '<?php\nclass Offre {}\n')
            put(root, 'routes/web.php', "<?php\nRoute::get('/offres', [X::class, 'index']);\n")
            self.assertEqual(init_project.detect_profile(root), 'laravel')
            units, counts = init_project.propose_laravel_units(root)
            names = list(units)
            self.assertIn('offres', names)
            self.assertIn('donnees', names)
            self.assertEqual(names[-1], 'socle')
            self.assertEqual(units['offres'], ['app/Livewire/Offres'])



class TestRolesOnceEach(unittest.TestCase):

    def test_a_role_of_the_code_named_as_one_of_diloom(self):
        text = '# Roles\n- id: role.user\n  title: Signed-in user\n- id: role.admin\n  title: admin\n# Areas: x (1)\n' \
               '- id: role.admin\n  title: Administrator'
        self.assertEqual(init_project.once_each(text),
                         '# Roles\n- id: role.user\n  title: Signed-in user\n- id: role.admin\n  title: admin\n# Areas: x (1)')

    def test_a_laravel_application_with_an_admin_role(self):
        with tempfile.TemporaryDirectory() as root:
            put(root, 'composer.json', '{"require": {"laravel/framework": "^11"}}')
            put(root, 'artisan', '')
            put(root, 'app/Models/User.php', '<?php\nclass User {}\n')
            put(root, 'routes/web.php', "<?php\nRoute::get('/a', [A::class, 'b'])->middleware('role:admin');\n")
            with contextlib.redirect_stdout(io.StringIO()):
                init_project.main(['--repo', root, '--ci', 'none'])
            with open(os.path.join(root, 'openspec', 'roles.yml'), encoding='utf-8') as fh:
                self.assertEqual(fh.read().count('- id: role.admin\n'), 1)


class TestTheCommand(unittest.TestCase):

    def test_its_version(self):
        for word in ('--version', '-V', 'version'):
            code, out = run([word])
            self.assertEqual(code, 0)
            self.assertRegex(out, r'^diloom (\d|\(run from its sources)')

    def test_a_word_that_is_no_command(self):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            self.assertEqual(run(['estmate'])[0], 2)
            self.assertEqual(run(['xyz'])[0], 2)
        self.assertEqual(errors.getvalue().splitlines(), [
            "diloom: no command 'estmate'. Did you mean `diloom estimate`? `diloom help` lists them.",
            "diloom: no command 'xyz'. `diloom help` lists them."])


class TestLookBeforeInit(unittest.TestCase):
    """connectors.init: what is said before anything is written."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def fastapi(self, folder):
        put(self.root, os.path.join(folder, 'requirements.txt'), 'fastapi\n')
        put(self.root, os.path.join(folder, 'app/__init__.py'))
        put(self.root, os.path.join(folder, 'app/main.py'), 'def home():\n    return 1\n')

    def look(self, *more):
        code, out = run(['init', '--repo', self.root, '--dry-run', '--json', *more])
        return code, json.loads(out)

    def test_a_dry_run_writes_nothing(self):
        self.fastapi('.')
        before = sorted(os.listdir(self.root))
        code, seen = self.look()
        self.assertEqual((code, seen['profile'], seen['label'], seen['units'], seen['below']),
                         (0, 'fastapi', 'Python web application', ['app'], []))
        code, out = run(['init', '--repo', self.root, '--dry-run'])
        self.assertEqual((code, out), (0, 'Python web application: 1 unit (app)\n'))
        self.assertEqual(sorted(os.listdir(self.root)), before)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            run(['init', '--repo', self.root, '--json'])

    def test_applications_side_by_side(self):
        self.fastapi('back')
        put(self.root, 'web/front/package.json', '{"dependencies": {"next": "15"}}')
        put(self.root, 'web/front/app/orders/page.tsx', 'export default function Page() {}\n')
        put(self.root, 'web/front/node_modules/x/package.json', '{"dependencies": {"next": "15"}}')
        put(self.root, 'odoo/addons/shop/__manifest__.py', "{'name': 'Shop'}")
        put(self.root, 'tests/requirements.txt', 'fastapi\n')
        code, seen = self.look()
        self.assertEqual((code, seen['units']), (2, []))
        self.assertEqual([(b['path'], b['label'], b['units']) for b in seen['below']],
                         [('back', 'Python web application', ['app']), ('odoo/addons', 'Odoo', ['shop']),
                          ('web/front', 'Next.js', ['orders', 'socle'])])
        code, out = run(['init', '--repo', self.root])
        self.assertEqual(code, 2)
        self.assertIn('diloom init --repo %s   # Next.js, 2 units (orders, socle)' % os.path.join(self.root, 'web/front'), out)
        self.assertFalse(os.path.exists(os.path.join(self.root, 'openspec')))

    def test_nothing_to_describe(self):
        put(self.root, 'main.go', 'package main\n')
        apart = os.path.join(self.root, 'specs')
        code, out = run(['init', '--repo', self.root, '--spec-root', apart])
        self.assertEqual(code, 2)
        self.assertIn('Could not detect the profile: no code diloom can describe in ' + self.root, out)
        self.assertFalse(os.path.exists(apart))
        self.assertEqual(self.look()[1], {'code_root': self.root, 'profile': None, 'label': '', 'units': [], 'below': []})
        code, out = run(['init', '--repo', os.path.join(self.root, 'gone')])
        self.assertEqual((code, out), (2, 'No folder %s.\n' % os.path.join(self.root, 'gone')))

    def test_a_small_web_application_without_packages(self):
        put(self.root, 'requirements.txt', 'flask\n')
        put(self.root, 'main.py', 'def home():\n    return 1\n')
        put(self.root, 'test_main.py', 'def test_home():\n    pass\n')
        put(self.root, 'routers/items.py', 'def items():\n    return []\n')
        put(self.root, 'tests/test_items.py', 'def test_items():\n    pass\n')
        code, out = run(['init', '--repo', self.root, '--ci', 'none'])
        self.assertEqual(code, 0, out)
        code, out = run(['estimate', '--json', '--repo', self.root])
        self.assertEqual(sorted(u['unit'] for u in json.loads(out)['units']), ['main', 'routers'])


class TestReadmeSummary(unittest.TestCase):

    def test_the_whole_first_paragraph(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, 'README.md'), 'w') as fh:
                fh.write('# tool\n\nVersioned specs for a code base, kept in step with\nthe code.\n\n'
                         '- **Extract**: more\n')
            self.assertEqual(init_project.readme_summary(root),
                             ('tool', 'Versioned specs for a code base, kept in step with the code.'))


class TestInitOnOpenSpec(unittest.TestCase):
    """A project that used OpenSpec before diloom."""
    CONFIG = 'schema: spec-driven\n\n# ours\ncontext: |\n  Python, a small shop\nlanguage: French\n'

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        put(self.root, 'requirements.txt', 'fastapi\n')
        put(self.root, 'main.py', 'from fastapi import FastAPI\n\napp = FastAPI()\n\n\n'
                                  '@app.get("/orders")\ndef orders():\n    return []\n')
        put(self.root, 'openspec/config.yaml', self.CONFIG)
        put(self.root, 'openspec/specs/orders/spec.md',
            '# orders Specification\n\n## Requirements\n\n### Requirement: Order list\nThe system SHALL list orders.\n')

    def read(self, rel):
        with open(os.path.join(self.root, rel), encoding='utf-8') as fh:
            return fh.read()

    def init(self):
        code, out = run(['init', '--repo', self.root, '--ci', 'none', '--tools', 'none'])
        self.assertEqual(code, 0, out)
        return out

    def test_its_configuration_completed(self):
        """connectors.init.008"""
        out = self.init()
        text = self.read('openspec/config.yaml')
        self.assertTrue(text.startswith(self.CONFIG), text)
        conf = sl.load_yaml(text)
        self.assertEqual((conf['schema'], conf['language'], conf['profile'], list(conf['units'])),
                         ('spec-driven', 'French', 'fastapi', ['main']))
        self.assertIn('diloom link --delegate', conf['operations']['archive']['guidance'][0])
        self.assertIn('updated  openspec/config.yaml', out)
        self.assertIn('1 spec of OpenSpec already here (orders)', out)
        _code, told = run(['estimate', '--repo', self.root])
        self.assertIn('profile fastapi · 1 unit(s)', told)

    def test_its_own_guidance_kept(self):
        """connectors.init.008"""
        put(self.root, 'openspec/config.yaml', self.CONFIG + 'operations:\n  apply:\n    guidance: [Ours]\n')
        self.init()
        self.assertEqual(sl.load_yaml(self.read('openspec/config.yaml'))['operations'], {'apply': {'guidance': ['Ours']}})

    def test_a_configuration_of_diloom_untouched(self):
        """connectors.init.008"""
        self.init()
        before = self.read('openspec/config.yaml')
        self.assertIn('kept     openspec/config.yaml', self.init())
        self.assertEqual(self.read('openspec/config.yaml'), before)

    def test_its_changes_stay_in_git(self):
        """connectors.init.009"""
        import doctor
        import subprocess
        put(self.root, 'openspec/.gitignore', '# Generated, regenerable\n/changes/\nspecs/*/_facts.json\n# mine\nnotes/\n')
        put(self.root, 'openspec/changes/add-refunds/proposal.md', '# Refunds\n')
        subprocess.run(['git', 'init', '-q', self.root], check=True)

        def hidden():
            return subprocess.run(['git', '-C', self.root, 'check-ignore', '-q',
                                   'openspec/changes/add-refunds/proposal.md']).returncode == 0
        self.assertTrue(hidden())
        self.assertEqual(doctor.check_specs(sl.Project(self.root))['state'], 'fail', 'no profile yet')
        put(self.root, 'openspec/config.yaml', 'profile: fastapi\nunits:\n  main: [main.py]\n')
        self.assertIn('/changes/', doctor.check_specs(sl.Project(self.root))['fix'])
        self.assertIn('no longer hidden', self.init())
        self.assertFalse(hidden())
        self.assertEqual(self.read('openspec/.gitignore'),
                         '# Generated, regenerable\nspecs/*/_facts.json\n# mine\nnotes/\n')
        self.assertEqual(doctor.check_specs(sl.Project(self.root))['state'], 'ok')
        os.remove(os.path.join(self.root, 'openspec/.gitignore'))
        self.init()
        self.assertFalse(hidden(), 'nor by a new one')


if __name__ == '__main__':
    unittest.main()
