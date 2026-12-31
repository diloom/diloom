"""`diloom edit`: one field changes, every other byte of the file is kept."""
import difflib
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import edit  # noqa: E402
from test_graph import FILES  # noqa: E402
from test_journeys import run  # noqa: E402

SPEC = """---
id: cap.m.integrity
module: m
title: Constraints   # kept as written
scope:
  in: [a, b]
  out: []
---
# Constraints

## Purpose

Constraints.

## Requirements

### Requirement: Positive quantity
`m.integrity.001` · **assumed** · constraints

The system SHALL refuse a negative quantity,
written on two lines.

- Code: `models/o.py::Offer._check_qty`
- Tests: `tests/test_o.py::TestO.test_neg`

#### Scenario: negative
- **WHEN** qty = -1
- **THEN** an error is raised

### Requirement: Second
`m.integrity.002` · **confirmed** · rules

The system SHALL do two.

- Code: `models/o.py::Offer._check_qty`
- Roles: `role.client`

#### Scenario: two
- **WHEN** asked
- **THEN** done
"""

PRODUCT = """---
id: product.p
type: product
title: P
status: draft
modules:
  - m
indicators: []   # none yet
---
# P

## Vision

Old vision.

## Objectives

- TODO
"""


def changed_lines(before, after):
    return sorted(l for l in difflib.ndiff(before.split("\n"), after.split("\n")) if l[:1] in "+-")


class TestEdit(unittest.TestCase):

    def test_status_title_statement_change_only_their_lines(self):
        after = edit.set_requirement(SPEC, 'm.integrity.001', status='confirmed', title='Quantity > 0',
                                     statement='The system SHALL refuse a quantity below one.')
        self.assertEqual(changed_lines(SPEC, after), sorted([
            '- ### Requirement: Positive quantity', '+ ### Requirement: Quantity > 0',
            '- `m.integrity.001` · **assumed** · constraints',
            '+ `m.integrity.001` · **confirmed** · constraints',
            '- The system SHALL refuse a negative quantity,', '- written on two lines.',
            '+ The system SHALL refuse a quantity below one.']))
        self.assertIn('`m.integrity.002` · **confirmed** · rules', after)

    def test_roles_and_parameters_lines(self):
        after = edit.set_requirement(SPEC, 'm.integrity.001', roles=['role.client', 'role.admin'],
                                     parameters=['m.max_qty'])
        self.assertEqual(changed_lines(SPEC, after), sorted([
            "+ - Roles: `role.client`, `role.admin`", "+ - Parameters: `m.max_qty`"]))
        self.assertLess(after.index('- Tests:'), after.index('- Roles:'))
        again = edit.set_requirement(after, 'm.integrity.002', roles=[])
        self.assertEqual(changed_lines(after, again), sorted(["- - Roles: `role.client`"]))
        with self.assertRaises(KeyError):
            edit.set_requirement(SPEC, 'm.integrity.009', status='assumed')
        with self.assertRaises(ValueError):
            edit.set_requirement(SPEC, 'm.integrity.001', status='great')

    def test_product_front_matter_and_sections(self):
        after = edit.set_front_matter(PRODUCT, 'title', 'Shop: front')
        after = edit.set_front_matter(after, 'modules', ['m', 'n'])
        after = edit.set_front_matter(after, 'owner', 'Marie')
        after = edit.set_section(after, 'Vision', 'New vision.\n\nSecond paragraph.')
        after = edit.set_section(after, 'Objectives', '- Sell\n- Keep')
        self.assertEqual(changed_lines(PRODUCT, after), sorted([
            '- title: P', '+ title: "Shop: front"',
            '- modules:', '-   - m', '+ modules: [m, n]',
            '+ owner: Marie',
            '- Old vision.', '+ New vision.', '+ ', '+ Second paragraph.',
            '- - TODO', '+ - Sell', '+ - Keep']))
        self.assertIn('indicators: []   # none yet', after)
        self.assertTrue(after.endswith('- Keep\n'))
        added = edit.set_section(PRODUCT, 'Risks', 'None.')
        self.assertTrue(added.endswith('- TODO\n\n## Risks\n\nNone.\n'))

    def test_cli_on_files(self):
        with tempfile.TemporaryDirectory() as repo:
            files = dict(FILES)
            for path, text in files.items():
                full = os.path.join(repo, path)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, 'w', encoding='utf-8') as fh:
                    fh.write(text)
            code, out = run(['edit', 'requirement', 'm.integrity.001', '--status', 'assumed',
                             '--repo', repo])
            self.assertEqual(code, 0, out)
            self.assertIn('changed', out)
            self.assertNotIn('ERROR', out)
            text = open(os.path.join(repo, 'openspec/specs/m/integrity/spec.md')).read()
            self.assertIn('`m.integrity.001` · **assumed** · constraints', text)
            code, out = run(['edit', 'product', 'product.p', '--vision', 'Better.', '--repo', repo])
            self.assertEqual(code, 0, out)
            self.assertIn('Better.', open(os.path.join(repo, 'openspec/product.md')).read())
            self.assertEqual(run(['edit', 'requirement', 'm.integrity.404', '--status', 'assumed',
                                  '--repo', repo])[0], 1)


class TestScenario(unittest.TestCase):
    """The scenarios change with the rule (seen on a real project: a rule reworded,
    its scenario still telling the former one)."""

    SPEC = SPEC.replace('- **WHEN** qty = -1\n', '- **GIVEN** an offer\n- **AND** a line\n- **WHEN** qty = -1\n'
                        ).replace('- **THEN** an error is raised\n',
                                  '- **THEN** an error is raised\n- Tests: `tests/test_o.py::TestO.test_neg`\n')

    def test_a_step_and_its_and_lines_are_replaced(self):
        after = edit.set_scenario(self.SPEC, 'm.integrity.001', 'negative', given='a confirmed offer',
                                  then='the line is refused')
        self.assertEqual(changed_lines(self.SPEC, after), sorted([
            '- - **GIVEN** an offer', '- - **AND** a line', '+ - **GIVEN** a confirmed offer',
            '- - **THEN** an error is raised', '+ - **THEN** the line is refused']))
        self.assertIn('- **THEN** the line is refused\n- Tests: `tests/test_o.py::TestO.test_neg`', after)

    def test_rename_remove_a_step_add_one(self):
        after = edit.set_scenario(SPEC, 'm.integrity.002', 'two', given='a client', when='', new_name='asked twice')
        self.assertIn('#### Scenario: asked twice\n- **GIVEN** a client\n- **THEN** done', after)
        self.assertNotIn('- **WHEN** asked', after)
        self.assertIn('#### Scenario: negative\n- **WHEN** qty = -1', after)    # the other one kept

    def test_add_then_drop_a_scenario(self):
        after = edit.set_scenario(SPEC, 'm.integrity.001', 'zero', when='qty = 0', then='an error is raised')
        self.assertIn('- **THEN** an error is raised\n\n#### Scenario: zero\n- **WHEN** qty = 0\n'
                      '- **THEN** an error is raised\n\n### Requirement: Second', after)
        self.assertEqual(edit.drop_scenario(after, 'm.integrity.001', 'zero'), SPEC)
        with self.assertRaises(KeyError):
            edit.drop_scenario(SPEC, 'm.integrity.001', 'ghost')
        with self.assertRaises(KeyError):
            edit.set_scenario(SPEC, 'm.integrity.001', 'ghost', new_name='x')

    def test_cli(self):
        with tempfile.TemporaryDirectory() as repo:
            for path, text in FILES.items():
                full = os.path.join(repo, path)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, 'w', encoding='utf-8') as fh:
                    fh.write(text)
            path = os.path.join(repo, 'openspec/specs/m/integrity/spec.md')
            text = open(path).read()
            scenario = next(l[len('#### Scenario: '):] for l in text.split('\n') if l.startswith('#### Scenario: '))
            code, out = run(['edit', 'requirement', 'm.integrity.001', '--scenario', scenario,
                             '--then', 'it is refused', '--repo', repo])
            self.assertEqual(code, 0, out)
            self.assertIn('- **THEN** it is refused', open(path).read())
            self.assertEqual(run(['edit', 'requirement', 'm.integrity.001', '--then', 'x', '--repo', repo])[0], 1)
            code, out = run(['edit', 'requirement', 'm.integrity.001', '--drop-scenario', 'ghost', '--repo', repo])
            self.assertEqual(code, 1, out)


class TestAddRequirement(unittest.TestCase):

    def test_appended_with_the_next_id(self):
        after, rid = edit.add_requirement(SPEC + '\n## Notes\n\nKept.\n', 'm.integrity', 'Discount cap',
                                          'The system SHALL cap a discount at 20 %.', roles=['role.client'],
                                          feature='pricing', scenario={'name': 'too much', 'when': 'a 30 % discount',
                                                                       'then': 'it is refused'})
        self.assertEqual(rid, 'm.integrity.003')
        self.assertIn('### Requirement: Discount cap\n`m.integrity.003` · **proposed** · pricing\n\n'
                      'The system SHALL cap a discount at 20 %.\n\n- Roles: `role.client`\n\n'
                      '#### Scenario: too much\n- **WHEN** a 30 % discount\n- **THEN** it is refused\n\n## Notes', after)
        self.assertTrue(after.startswith(SPEC.rstrip('\n') + '\n\n### Requirement: Discount cap'))
        self.assertTrue(after.endswith('## Notes\n\nKept.\n'))

    def test_at_the_end_of_the_file(self):
        after, rid = edit.add_requirement(SPEC, 'm.integrity', 'Third', 'The system SHALL do three.')
        self.assertEqual(rid, 'm.integrity.003')
        self.assertTrue(after.endswith('- **THEN** done\n\n### Requirement: Third\n'
                                       '`m.integrity.003` · **proposed**\n\nThe system SHALL do three.\n'))
        with self.assertRaises(ValueError):
            edit.add_requirement(SPEC, 'm.integrity', ' ', 'x')

    def test_cli_then_graph(self):
        with tempfile.TemporaryDirectory() as repo:
            for path, text in FILES.items():
                full = os.path.join(repo, path)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, 'w', encoding='utf-8') as fh:
                    fh.write(text)
            code, out = run(['add', 'requirement', 'cap.m.integrity', '--title', 'Discount cap',
                             '--statement', 'The system SHALL cap a discount at 20 %.', '--repo', repo])
            self.assertEqual(code, 0, out)
            self.assertIn('m.integrity.002 added (proposed)', out)
            self.assertNotIn('ERROR', out)
            # proposed: no code anchor, no scenario, and the graph still builds
            code, out = run(['graph', '--repo', repo])
            self.assertEqual(code, 0, out)
            self.assertIn('m.integrity.002 has no scenario', out)
            self.assertEqual(run(['add', 'requirement', 'cap.m.nothing', '--title', 'x', '--statement', 'y',
                                  '--repo', repo])[0], 1)
            # code written: proposed is said to be stale
            edit.edit_requirement(__import__('spec_lib').configure(repo), 'm.integrity.002', status='proposed')
            path = os.path.join(repo, 'openspec/specs/m/integrity/spec.md')
            text = open(path).read().replace('The system SHALL cap a discount at 20 %.',
                                             'The system SHALL cap a discount at 20 %.\n\n- Code: `models/o.py::Offer._check_qty`')
            open(path, 'w').write(text)
            code, out = run(['graph', '--repo', repo])
            self.assertIn('m.integrity.002 is proposed but has code', out)


if __name__ == '__main__':
    unittest.main()


JOURNEY = """---
id: journey.consult
type: journey
title: "Consult a deed"
role: role.client
goal: "The user reads a deed."
capabilities:
- cap.m.declared
steps:
- text: "I sign in."
  requirements: [m.declared.001]
- text: "I open the deed."
  requirements: []
---
# Consult a deed

The user reads a deed.

Notes kept.
"""


class TestJourney(unittest.TestCase):
    """`diloom edit journey`: title, goal and steps, the rest of the file kept."""

    def test_steps_replaced_in_the_indentation_of_the_file(self):
        after = edit.set_steps(JOURNEY, [{'text': 'I sign in.', 'requirements': ['m.declared.001']},
                                         {'text': 'I open the deed.', 'requirements': ['m.integrity.002']},
                                         {'text': 'I read its pages.'}], ['cap.m.declared', 'cap.m.integrity'])
        self.assertIn('steps:\n- text: "I sign in."\n  requirements: [m.declared.001]\n'
                      '- text: "I open the deed."\n  requirements: [m.integrity.002]\n'
                      '- text: "I read its pages."\n  requirements: []\n---', after)
        self.assertIn('capabilities: [cap.m.declared, cap.m.integrity]', after)
        self.assertTrue(after.endswith('# Consult a deed\n\nThe user reads a deed.\n\nNotes kept.\n'))
        with self.assertRaises(ValueError):
            edit.set_steps(JOURNEY, [{'text': ' '}])

    def test_indented_steps_stay_indented(self):
        text = JOURNEY.replace('- text: "I sign in."\n  requirements', '  - text: "I sign in."\n    requirements') \
                      .replace('- text: "I open the deed."\n  requirements', '  - text: "I open the deed."\n    requirements')
        after = edit.set_steps(text, [{'text': 'Only step', 'requirements': []}])
        self.assertIn('steps:\n  - text: "Only step"\n    requirements: []\n---', after)

    def test_title_and_goal_follow_in_the_body(self):
        after = edit.set_heading_and_lead(JOURNEY, 'Consult a deed', 'Read a deed', 'The user reads a deed.',
                                          'The notary reads a deed.')
        self.assertIn('# Read a deed\n\nThe notary reads a deed.\n\nNotes kept.', after)

    def test_cli_on_a_repository(self):
        with tempfile.TemporaryDirectory() as repo:
            for path, text in FILES.items():
                full = os.path.join(repo, path)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, 'w', encoding='utf-8') as fh:
                    fh.write(text)
            steps = '[{"text": "Enter the quantity.", "requirements": ["m.integrity.001"]}, {"text": "Confirm."}]'
            code, out = run(['edit', 'journey', 'journey.order', '--title', 'Place an order', '--goal',
                             'I order items.', '--steps-json', steps, '--repo', repo])
            self.assertEqual(code, 0, out)
            text = open(os.path.join(repo, 'openspec/journeys/order.md'), encoding='utf-8').read()
            self.assertIn('title: Place an order', text)
            self.assertIn('goal: I order items.', text)
            self.assertIn('- text: "Confirm."\n    requirements: []', text)
            self.assertIn('# Place an order', text)
            code, out = run(['graph', '--repo', repo])
            self.assertEqual(code, 0, out)
            self.assertEqual(run(['edit', 'journey', 'journey.order', '--steps-json',
                                  '[{"text": "x", "requirements": ["m.nothing.009"]}]', '--repo', repo])[0], 1)
            self.assertEqual(run(['edit', 'journey', 'journey.none', '--title', 'x', '--repo', repo])[0], 1)


class TestCreateAndRemove(unittest.TestCase):
    """add journey / add product / remove requirement|journey|product, committed,
    and the graph still without errors after each one."""

    def setUp(self):
        import subprocess
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        for path, text in FILES.items():
            full = os.path.join(self.repo, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, 'w', encoding='utf-8') as fh:
                fh.write(text)
        self.git = lambda *a: subprocess.run(['git', '-C', self.repo, *a], check=True, capture_output=True,
                                             text=True).stdout
        self.git('init', '-q', '-b', 'main')
        self.git('-c', 'user.name=t', '-c', 'user.email=t@x', 'add', '-A')
        self.git('-c', 'user.name=t', '-c', 'user.email=t@x', 'commit', '-qm', 'init')
        self.author = ['--commit', '--author', 'Ann Owner <ann@example.com>', '--repo', self.repo]

    def tearDown(self):
        self.tmp.cleanup()

    def graph_ok(self):
        code, out = run(['graph', '--repo', self.repo])
        self.assertEqual(code, 0, out)
        self.assertIn('0 error(s)', out)

    def read(self, rel):
        with open(os.path.join(self.repo, rel), encoding='utf-8') as fh:
            return fh.read()

    def test_product_then_journey_then_removed(self):
        code, out = run(['add', 'product', '--title', 'Back office', '--vision', 'For the staff.',
                         '--units', 'm'] + self.author)
        self.assertEqual(code, 0, out)
        self.assertIn('product.back-office added', out)
        text = self.read('openspec/products/back-office.md')
        self.assertIn('modules: [m]', text)
        self.assertIn('## Vision\n\nFor the staff.', text)
        self.assertIn('Ann Owner|Product product.back-office added: Back office', self.git('log', '--format=%an|%s', '-1'))
        self.graph_ok()
        code, out = run(['add', 'journey', 'product.back-office', '--role', 'client', '--title', 'Check orders',
                         '--goal', 'I check the orders of the day.'] + self.author)
        self.assertEqual(code, 0, out)
        self.assertIn('goal: "I check the orders of the day."', self.read('openspec/journeys/check-orders.md'))
        self.graph_ok()
        # twice the same title, an unknown role or product: refused, nothing written
        self.assertEqual(run(['add', 'journey', 'product.back-office', '--role', 'client', '--title',
                              'Check orders'] + self.author)[0], 1)
        self.assertEqual(run(['add', 'journey', 'product.back-office', '--role', 'nobody', '--title', 'X'])[0], 1)
        self.assertEqual(run(['add', 'journey', 'product.none', '--role', 'client', '--title', 'X'])[0], 1)
        # a product with journeys stays
        self.assertEqual(run(['remove', 'product', 'product.back-office'] + self.author)[0], 1)
        code, out = run(['remove', 'journey', 'journey.check-orders'] + self.author)
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(os.path.join(self.repo, 'openspec/journeys/check-orders.md')))
        self.assertIn('Journey journey.check-orders removed', self.git('log', '--format=%s', '-1'))
        self.assertEqual(self.git('status', '--porcelain', '--', 'openspec/journeys'), '')
        code, out = run(['remove', 'product', 'product.back-office'] + self.author)
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(os.path.join(self.repo, 'openspec/products/back-office.md')))
        self.graph_ok()

    def test_requirement_removed_from_its_journeys_and_validations(self):
        code, out = run(['validate', 'product.p', 'm.integrity.001', '--status', 'validated', '--by', 'Ann',
                         '--repo', self.repo])
        self.assertEqual(code, 0, out)
        self.git('-c', 'user.name=t', '-c', 'user.email=t@x', 'add', '-A')
        self.git('-c', 'user.name=t', '-c', 'user.email=t@x', 'commit', '-qm', 'validated')
        # the last requirement of a capability stays: the graph would lose its capability
        code, out = run(['remove', 'requirement', 'm.integrity.001'] + self.author)
        self.assertEqual(code, 1, out)
        self.assertIn('last requirement of its capability', out)
        self.assertEqual(run(['add', 'requirement', 'cap.m.integrity', '--title', 'Cap', '--statement',
                              'The system SHALL cap.'] + self.author)[0], 0)
        code, out = run(['remove', 'requirement', 'm.integrity.001'] + self.author)
        self.assertEqual(code, 0, out)
        self.assertNotIn('m.integrity.001', self.read('openspec/specs/m/integrity/spec.md'))
        self.assertIn('requirements: []', self.read('openspec/journeys/order.md'))
        self.assertNotIn('m.integrity.001', self.read('openspec/validations/p.yml'))
        self.assertEqual(self.git('status', '--porcelain', '--', 'openspec/specs', 'openspec/journeys',
                                  'openspec/validations'), '')     # every file in the one commit
        self.graph_ok()
        self.assertEqual(run(['remove', 'requirement', 'm.integrity.001'] + self.author)[0], 1)

    def test_commit_subjects_say_what_happened(self):
        args = ['--commit', '--author', 'Ann <a@x>', '--repo', self.repo]
        log = lambda: self.git('log', '--format=%s', '-1').strip()
        self.assertEqual(run(['edit', 'requirement', 'm.integrity.001', '--scenario', 'zero', '--when', 'qty = 0',
                              '--then', 'refused'] + args)[0], 0)
        self.assertEqual(log(), 'Requirement m.integrity.001: scenario zero added')
        self.assertEqual(run(['edit', 'requirement', 'm.integrity.001', '--scenario', 'zero', '--then',
                              'an error is shown'] + args)[0], 0)
        self.assertEqual(log(), 'Requirement m.integrity.001: scenario zero changed')
        self.assertEqual(run(['edit', 'requirement', 'm.integrity.001', '--drop-scenario', 'zero'] + args)[0], 0)
        self.assertEqual(log(), 'Requirement m.integrity.001: scenario zero removed')
        self.assertEqual(run(['edit', 'requirement', 'm.integrity.001', '--title', 'Quantity above 0'] + args)[0], 0)
        self.assertEqual(log(), 'Requirement m.integrity.001: title changed')

