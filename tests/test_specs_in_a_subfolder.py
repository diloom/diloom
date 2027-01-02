"""An application in a folder of its git repository (`backend/`), its specs beside it: drift, the hooks and the CI."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom')
sys.path.insert(0, TOOL)
import hooks  # noqa: E402
import init_project  # noqa: E402
import spec_drift  # noqa: E402
import spec_lib as sl  # noqa: E402

CODE = '''from fastapi import APIRouter, Depends

router = APIRouter()


def current_user():
    return 1


@router.post("/orders/{order}/cancel")
def cancel(order, user=Depends(current_user)):
    if order.shipped:
        raise ValueError
    order.delete()
'''
BROKEN = CODE.replace('    if order.shipped:\n        raise ValueError\n', '')
SPEC = '''---
id: cap.main.orders
type: capability
module: main
title: Orders
---
# Orders

## Requirements

### Requirement: A shipped order cannot be cancelled
`main.orders.001` · **assumed** · Orders

The system SHALL refuse to cancel an order that has shipped.

- Code: `main.py::cancel`

#### Scenario: Shipped
- **GIVEN** a shipped order
- **WHEN** it is cancelled
- **THEN** it is refused
'''


class InBackend(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # neither the pipeline nor the hook that runs this test says where the repository is
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(('GIT_', 'SPEC_', 'GITHUB_', 'GITLAB_', 'GITEA_', 'BITBUCKET_', 'CI_'))}
        patch = mock.patch.dict(os.environ, dict(env, SPEC_LLM_USAGE_LOG=os.devnull), clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.top = os.path.realpath(tmp.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 't')
        self.git('config', 'user.email', 't@t')
        self.write('README.md', 'Two applications\n')
        self.application('backend')
        self.git('add', '-A')
        self.git('commit', '-qm', 'shop')

    def application(self, folder):
        self.write(folder + '/main.py', CODE)
        self.write(folder + '/openspec/config.yaml', 'schema: spec-driven\nprofile: fastapi\ncode_root: .\nunits:\n  main: [main.py]\n')
        self.write(folder + '/openspec/roles.yml', '- id: role.visitor\n  title: Visitor\n')
        self.write(folder + '/openspec/products/shop.md',
                   '---\nid: product.shop\ntype: product\ntitle: Shop\nmodules: [main]\n---\n# Shop\n')
        self.write(folder + '/openspec/specs/main/orders/spec.md', SPEC)
        built = subprocess.run([sys.executable, os.path.join(TOOL, 'cli.py'), 'graph', '--repo', os.path.join(self.top, folder)],
                               capture_output=True, text=True)
        self.assertTrue(os.path.exists(os.path.join(self.top, folder, 'openspec', 'graph.json')), built.stdout + built.stderr)

    def write(self, path, text):
        path = os.path.join(self.top, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text)

    def read(self, path):
        with open(os.path.join(self.top, path), encoding='utf-8') as fh:
            return fh.read()

    def git(self, *args, at=''):
        res = subprocess.run(['git', '-C', os.path.join(self.top, at), *args], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        return res.stdout + res.stderr


class TestDrift(InBackend):

    def drift(self, *args):
        """(what the changes are, the requirements touched, the report)"""
        report, data = os.path.join(self.top, '.git', 'r.md'), os.path.join(self.top, '.git', 'r.json')
        with contextlib.redirect_stdout(io.StringIO()):
            spec_drift.main(['--repo', os.path.join(self.top, 'backend'), '--no-llm', '--report', report, '--json', data, *args])
        with open(data, encoding='utf-8') as fh:
            found = json.load(fh)
        return ([(c['key'], c['status']) for c in found['changes']], [r['id'] for r in found['requirements']],
                self.read('.git/r.md'))

    def test_a_staged_change_and_a_commit_reach_their_requirement(self):
        self.write('backend/main.py', BROKEN)
        self.git('add', '-A')
        expected = ([('main.py::cancel', 'modified')], ['main.orders.001'])
        self.assertEqual(self.drift('--staged')[:2], expected)
        self.git('commit', '-qm', 'cancel')
        self.write('backend/main.py', CODE)   # the commit is read, not the file as it is now
        self.assertEqual(self.drift('--base', 'HEAD~1')[:2], expected)

    def test_what_the_judge_reads_shows_the_lines_taken_out(self):
        self.write('backend/main.py', BROKEN)
        self.git('add', '-A')
        prompts = os.path.join(self.top, '.git', 'prompts')
        self.drift('--staged', '--dump-prompts', prompts)
        name, = os.listdir(prompts)
        self.assertIn('-    if order.shipped:', self.read('.git/prompts/' + name))

    def test_a_file_removed(self):
        self.git('rm', '-q', 'backend/main.py')
        changes, touched, _report = self.drift('--staged')
        self.assertIn(('main.py::cancel', 'removed'), changes)
        self.assertEqual(touched, ['main.orders.001'])

    def test_a_change_outside_the_folder_is_said(self):
        self.write('README.md', 'One application\n')
        self.git('add', '-A')
        changes, touched, report = self.drift('--staged')
        self.assertEqual((changes, touched), ([], []))
        self.assertIn('The 1 changed file(s) are all outside `backend`, the folder whose specs were read.', report)


class TestHooks(InBackend):

    def install(self, folder):
        with contextlib.redirect_stdout(io.StringIO()):
            hooks.install(sl.configure(os.path.join(self.top, folder), None), strict=True)

    def setUp(self):
        super().setUp()
        self.write('.git/bin/diloom', '#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, os.path.join(TOOL, 'cli.py')))
        os.chmod(os.path.join(self.top, '.git', 'bin', 'diloom'), 0o755)
        os.environ['PATH'] = os.path.join(self.top, '.git', 'bin') + os.pathsep + os.environ['PATH']
        self.install('backend')

    @unittest.skipIf(os.name == 'nt', 'a shell script stands for the command')
    def test_a_commit_is_checked_in_the_folder(self):
        opened = CODE.replace(', user=Depends(current_user)', '')
        self.write('backend/main.py', opened)
        self.assertIn('guard server -> none', self.git('commit', '-qam', 'opened'))      # -a: an index of its own
        self.git('worktree', 'add', '-q', '-b', 'other', '.git/other')
        self.write('.git/other/backend/main.py', opened.replace('def cancel', 'def stop'))
        res = subprocess.run(['git', '-C', os.path.join(self.top, '.git', 'other'), 'commit', '-qam', 'renamed'],
                             capture_output=True, text=True)
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)                    # --strict: a broken anchor
        self.assertIn('main.orders.001 cites `main.py::cancel`', res.stdout + res.stderr)

    def test_each_application_keeps_its_check(self):
        self.application('billing')
        self.install('billing')
        self.install('backend')
        lines = [x for x in self.read('.git/hooks/pre-commit').splitlines() if x.startswith('diloom ')]
        self.assertEqual(lines, ['diloom precommit --strict --repo "$(git rev-parse --show-toplevel)/%s" || exit $?' % name
                                 for name in ('backend', 'billing')])

    def test_the_hook_of_an_earlier_diloom_is_replaced(self):
        self.write('.git/hooks/pre-commit', '#!/bin/sh\n%s\nexec diloom precommit --repo "$(git rev-parse --show-toplevel)"\n' % hooks.MARK)
        self.install('backend')
        self.assertEqual(self.read('.git/hooks/pre-commit').count('diloom precommit'), 1)


class TestContinuousIntegration(InBackend):

    def init(self, folder, ci):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            init_project.main(['--repo', os.path.join(self.top, folder), '--ci', ci])
        return out.getvalue()

    def test_a_github_workflow_is_written_where_github_reads_it(self):
        self.init('backend', 'github')
        text = self.read('.github/workflows/spec-drift-backend.yml')
        self.assertIn('        working-directory: backend\n', text)
        self.assertIn('            backend/spec-drift-report.md\n', text)
        self.assertFalse(os.path.exists(os.path.join(self.top, 'backend', '.github')))

    def test_a_gitlab_job_runs_in_the_folder(self):
        self.assertIn('include backend/openspec/ci/gitlab-spec-drift.yml', self.init('backend', 'gitlab'))
        text = self.read('backend/openspec/ci/gitlab-spec-drift.yml')
        self.assertIn('\nspec-drift-backend:\n', text)
        self.assertIn('  script:\n    - cd backend\n', text)
        self.assertIn('paths: [backend/public/index.html, backend/spec-drift-report.md,', text)

    def test_at_the_top_the_files_are_the_ones_of_before(self):
        self.write('main.py', CODE)
        self.init('', 'github')
        with open(os.path.join(TOOL, 'templates', 'github-workflow.yml'), encoding='utf-8') as fh:
            self.assertEqual(self.read('.github/workflows/spec-drift.yml'), fh.read())


if __name__ == '__main__':
    unittest.main()
