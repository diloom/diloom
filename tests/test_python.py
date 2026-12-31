"""Profile python: a Python project built on no framework the other profiles know (a
data pipeline, scripts, a command-line tool). Detection at init, units, code anchors and
entry points, tests linked to the functions they exercise (cap.profiles.python; no
model, no network)."""
import contextlib
import io
import os
import sys
import tempfile
import shutil
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import build_graph  # noqa: E402
import entries as en  # noqa: E402
import init_project  # noqa: E402
import python_profile  # noqa: E402
import spec_lib as sl  # noqa: E402

COLLECT = '''"""Collect the raw files of the day."""
import boto3


def collect(bucket):
    return boto3.client("s3").list_objects(Bucket=bucket)


class Collector:
    def run(self, bucket):
        return collect(bucket)


if __name__ == "__main__":
    collect("raw")
'''

SCORING = '''import pandas as pd


def rank(frame):
    return frame.sort_values("score", ascending=False)


def unused():
    return None
'''

SPEC = '''---
id: cap.collect.collect
type: capability
module: collect
title: "Collect"
---
# Collect

## Requirements

### Requirement: The raw files are collected
`collect.collect.001` · **assumed** · collect

The system SHALL collect the raw files of a bucket.

- Code: `src/collect.py::collect`, `src/collect.py::Collector.run`

#### Scenario: A bucket collected
- **WHEN** the pipeline runs
- **THEN** its raw files are listed
'''


def put(root, rel, text=''):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


class TestPython(unittest.TestCase):

    def setUp(self):
        self.previous = sl.PROJECT
        self.cache = os.environ.get('DILOOM_CACHE')
        self.tmp = tempfile.TemporaryDirectory()
        os.environ['DILOOM_CACHE'] = os.path.join(self.tmp.name, 'cache')
        self.root = root = os.path.join(self.tmp.name, 'pipeline')
        put(root, 'requirements.txt', 'pandas>=2.2\nboto3>=1.34\n')
        put(root, 'README.md', '# Pipeline\n\nScores the files of the day.\n')
        put(root, 'src/collect.py', COLLECT)
        put(root, 'src/scoring.py', SCORING)
        for name in ('clean', 'enrich', 'export', 'notify', 'schedule'):
            put(root, 'src/%s.py' % name, 'def %s(frame):\n    return frame\n' % name)
        put(root, 'data/sample.csv', 'id,score\n1,2\n')
        put(root, 'data/make_sample.py', 'print("sample")\n')
        put(root, 'deploy/deploy.py', 'print("deploy")\n')
        put(root, 'docs/conf.py', 'project = "pipeline"\n')
        put(root, 'tests/test_scoring.py', 'import scoring\n\n\ndef test_rank_best_first():\n'
                                           '    assert scoring.rank(None) is None\n')

    def tearDown(self):
        sl.PROJECT = self.previous
        if self.cache is None:
            os.environ.pop('DILOOM_CACHE', None)
        else:
            os.environ['DILOOM_CACHE'] = self.cache
        self.tmp.cleanup()

    def init(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = init_project.main(['--repo', self.root, '--ci', 'none', '--tools', 'none'])
        return code, out.getvalue()

    def configure(self):
        self.assertEqual(self.init()[0], 0)
        return sl.configure(self.root)

    # profiles.python.001
    def test_a_data_pipeline_initialised(self):
        self.assertEqual(init_project.detect_profile(self.root), 'python')
        code, out = self.init()
        self.assertEqual(code, 0, out)
        self.assertIn('profile: python', out)
        with open(os.path.join(self.root, 'openspec', 'config.yaml'), encoding='utf-8') as fh:
            config = fh.read()
        self.assertIn('profile: python\n', config)
        for rel in ('roles.yml', 'products/pipeline.md'):
            self.assertTrue(os.path.exists(os.path.join(self.root, 'openspec', rel)), rel)
        # the other profiles keep their projects
        web = os.path.join(self.tmp.name, 'web')
        put(web, 'pyproject.toml', '[project]\ndependencies = ["flask>=3"]\n')
        put(web, 'app.py', 'print("x")\n')
        self.assertEqual(init_project.detect_profile(web), 'fastapi')
        # a code base without Python stays refused
        empty = os.path.join(self.tmp.name, 'empty')
        put(empty, 'README.md', '# Nothing\n')
        put(empty, 'docs/conf.py', 'project = "x"\n')
        self.assertIsNone(init_project.detect_profile(empty))

    # profiles.python.002
    def test_units_of_a_pipeline(self):
        units, sizes = python_profile.propose_units(self.root)
        self.assertEqual(list(units), ['clean', 'collect', 'enrich', 'export', 'notify', 'schedule', 'scoring'])
        self.assertEqual(units['clean'], ['src/clean.py', 'tests'])     # the tests no unit names
        self.assertEqual(units['scoring'], ['src/scoring.py', 'tests/test_scoring.py'])
        paths = [p for ps in units.values() for p in ps]
        self.assertFalse([p for p in paths if p.startswith(('data', 'deploy', 'docs'))], paths)
        self.assertEqual(sizes['scoring'], 1)
        project = self.configure()
        files = [f for u in project.all_units() for f in project.unit_files(u)]
        self.assertFalse([f for f in files if f.startswith(('data/', 'deploy/', 'docs/'))], files)
        self.assertIn('tests/test_scoring.py', project.unit_files('scoring'))
        self.assertTrue(project.is_test('tests/test_scoring.py'))
        # packages are units too, at the root without a src/ folder
        flat = os.path.join(self.tmp.name, 'flat')
        put(flat, 'setup.py', 'from setuptools import setup\nsetup(name="flat")\n')
        put(flat, 'etl/__init__.py', '')
        put(flat, 'etl/load.py', 'def load():\n    pass\n')
        put(flat, 'run.py', 'import etl\n')
        put(flat, 'docs/conf.py', '')
        put(flat, 'notebooks/explore.txt', '')
        self.assertEqual(dict(python_profile.propose_units(flat)[0]), {'etl': ['etl'], 'run': ['run.py']})

    # profiles.python.003
    def test_an_entry_point_found(self):
        project = self.configure()
        put(self.root, 'openspec/specs/collect/collect/spec.md', SPEC)
        graph, g = build_graph.build(self.root)
        self.assertEqual(g.errors, [])
        self.assertEqual(graph['index']['code']['src/collect.py::collect'], ['collect.collect.001'])
        self.assertEqual(graph['index']['code']['src/collect.py::Collector.run'], ['collect.collect.001'])
        symbols = {s.name: s for s in sl.module_symbols(project.code_root, 'collect')}
        self.assertEqual((symbols['collect'].kind, symbols['Collector'].kind, symbols['__main__'].kind),
                         ('function', 'class', 'main'))
        pack = en.load_pack('python')
        everything = [s for u in project.all_units() for s in sl.module_symbols(project.code_root, u)]
        analyzer = en.Analyzer(project, pack, everything)
        entries = analyzer.entries(list(symbols.values()))
        self.assertEqual([e.key for e in entries], ['src/collect.py::__main__'])
        self.assertIn('src/collect.py::collect', [c.key for c in analyzer.closure(entries[0])])
        # a console script declared in pyproject.toml is an entry point too
        put(self.root, 'pyproject.toml', '[project]\nname = "pipeline"\n\n[project.scripts]\n'
                                         'pipeline-score = "scoring:rank"\n')
        scoring = {s.name: s for s in sl.module_symbols(project.code_root, 'scoring')}
        self.assertEqual(scoring['rank'].kind, 'console_script')
        self.assertEqual(scoring['rank'].info['script'], 'pipeline-score')
        self.assertEqual([e.name for e in analyzer.entries(list(scoring.values()))], ['rank'])

    # profiles.python.004
    def test_a_pytest_test_linked(self):
        put(self.root, 'tests/test_collect.py',
            'import unittest\nfrom collect import Collector\n\n\nclass TestCollect(unittest.TestCase):\n'
            '    def test_run(self):\n        self.assertTrue(Collector().run("raw"))\n')
        project = self.configure()
        put(self.root, 'openspec/specs/collect/collect/spec.md', SPEC)
        graph, g = build_graph.build(self.root)
        self.assertEqual(g.errors, [])
        tests = graph['index']['exercises']
        self.assertEqual(tests['tests/test_scoring.py::test_rank_best_first'], ['src/scoring.py::rank'])
        self.assertEqual(tests['tests/test_collect.py::TestCollect.test_run'], ['src/collect.py::Collector'])
        kinds = {s.key: s.kind for u in project.all_units() for s in sl.module_symbols(project.code_root, u)}
        self.assertEqual(kinds['tests/test_scoring.py::test_rank_best_first'], 'test')
        self.assertEqual(kinds['tests/test_collect.py::TestCollect.test_run'], 'test')

    def test_existing_tests_prove_requirements(self):
        put(self.root, 'tests/test_collect.py',
            'import unittest\nfrom collect import Collector\n\n\nclass TestCollect(unittest.TestCase):\n'
            '    def test_run(self):\n        self.assertTrue(Collector().run("raw"))\n\n'
            '    def test_other(self):\n        self.assertTrue(Collector().run("x"))\n')
        project = self.configure()
        test = sl.module_symbols(project.code_root, 'scoring')
        self.assertIn('rank', next(s for s in test if s.kind == 'test').info['calls'],
                      'the names a test calls, for the inventory and the bundle')
        put(self.root, 'openspec/specs/collect/collect/spec.md', SPEC)
        put(self.root, 'answer.json', '{"tests": {"collect.collect.001": '
                                      '["tests/test_collect.py::TestCollect.test_run", "tests/test_x.py::ghost"]}}')
        import prove
        env = {'SPEC_LLM_PROVIDER': 'cmd', 'SPEC_LLM_CMD': 'cat %s' % os.path.join(self.root, 'answer.json')}
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()) as out:
            code = prove.main(['--repo', self.root])
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn('1 requirements proven in 1 capabilities', out.getvalue())
        text = open(os.path.join(self.root, 'openspec/specs/collect/collect/spec.md')).read()
        self.assertIn('`collect.collect.001` · **confirmed** · collect', text)
        self.assertIn('- Code: `src/collect.py::collect`, `src/collect.py::Collector.run`\n'
                      '- Tests: `tests/test_collect.py::TestCollect.test_run`\n', text)
        self.assertNotIn('ghost', text, 'only the tests calling its code')
        graph, g = build_graph.build(self.root)
        self.assertEqual(g.errors, [])

    def test_a_rule_written_in_the_code_or_inferred(self):
        project = self.configure()
        stated = SPEC.replace("- Code: `src/collect.py::collect`, `src/collect.py::Collector.run`\n",
                              "- Code: `src/collect.py::collect`, `src/collect.py::Collector.run`\n"
                              "- Stated: `src/collect.py::collect` · `list_objects( Bucket=bucket )`\n")
        put(self.root, 'openspec/specs/collect/collect/spec.md', stated)
        graph, g = build_graph.build(self.root)
        self.assertEqual(g.errors, [])
        node = next(n for n in graph['nodes'] if n['id'] == 'collect.collect.001')
        self.assertEqual(node['basis'], 'stated', 'the fragment is in the symbol, spaces ignored')
        self.assertEqual(node['stated'], [{'anchor': 'src/collect.py::collect', 'code': 'list_objects( Bucket=bucket )'}])
        put(self.root, 'src/collect.py', COLLECT.replace('list_objects(Bucket=bucket)', 'list_objects_v2(Bucket=bucket)'))
        import stated as stated_lib
        stated_lib._LINES.clear()
        graph, g = build_graph.build(self.root)
        node = next(n for n in graph['nodes'] if n['id'] == 'collect.collect.001')
        self.assertEqual(node['basis'], 'inferred', 'the code changed: the rule reads inferred again')
        self.assertTrue(any('no longer written as stated' in w for w in g.warnings), g.warnings)

    def test_stated_asks_and_keeps_only_what_the_code_holds(self):
        project = self.configure()
        two = SPEC + SPEC.split('## Requirements\n', 1)[1].replace('collect.collect.001', 'collect.collect.002') \
            .replace('The raw files are collected', 'A second rule')
        put(self.root, 'openspec/specs/collect/collect/spec.md', two)
        put(self.root, 'answer.json', '{"stated": {"collect.collect.001": {"symbol": "src/collect.py::collect", '
                                      '"code": "boto3.client(\\"s3\\").list_objects(Bucket=bucket)"}, '
                                      '"collect.collect.002": {"symbol": "src/collect.py::collect", '
                                      '"code": "lists the bucket"}}}')
        import stated as stated_lib
        env = {'SPEC_LLM_PROVIDER': 'cmd', 'SPEC_LLM_CMD': 'cat %s' % os.path.join(self.root, 'answer.json')}
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()) as out:
            code = stated_lib.main(['--repo', self.root])
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn('1 written in the code, 1 inferred', out.getvalue())
        with open(os.path.join(self.root, 'openspec/specs/collect/collect/spec.md'), encoding='utf-8') as fh:
            text = fh.read()
        self.assertIn('- Code: `src/collect.py::collect`, `src/collect.py::Collector.run`\n'
                      '- Stated: `src/collect.py::collect` · `boto3.client("s3").list_objects(Bucket=bucket)`\n', text)
        self.assertNotIn('lists the bucket', text, 'a paraphrase is not in the code: not written')
        graph, g = build_graph.build(self.root)
        self.assertEqual(g.errors, [])

    # #56: a test module added after the init joins the unit it is named after
    def test_a_test_added_after_the_init(self):
        shutil.rmtree(os.path.join(self.root, 'tests'))      # no tests at the init
        project = self.configure()
        self.assertNotIn('tests', sum(project.units.values(), []))
        put(self.root, 'tests/test_scoring_cli.py', 'def test_table():\n    assert True\n')
        put(self.root, 'tests/test_other.py', 'def test_x():\n    assert True\n')
        self.assertEqual(project.unit_of('tests/test_scoring_cli.py'), 'scoring')
        self.assertEqual(project.unit_of('tests/test_other.py'), next(iter(project.units)))
        self.assertIn('tests/test_scoring_cli.py', project.unit_files('scoring'))
        self.assertNotIn('tests/test_scoring_cli.py', project.unit_files('collect'))
        self.assertEqual(project.unit_of('data/make_sample.py'), '')

    # #55: the agent runs the tests of a python project without a command in its config
    def test_the_agent_runs_pytest(self):
        import agent
        self.configure()
        self.assertEqual(agent.tests_command(self.root), 'python3 -m pytest')
        with mock.patch.object(agent, '_claude', return_value='claude'):
            allowed = agent.command_of(self.root)
        self.assertIn('Bash(python3 -m pytest *)', allowed)
        with open(os.path.join(self.root, 'openspec', 'config.yaml'), 'a', encoding='utf-8') as fh:
            fh.write('agent:\n  tests: .venv/bin/pytest\n')
        self.assertEqual(agent.tests_command(self.root), '.venv/bin/pytest')


if __name__ == '__main__':
    unittest.main()
