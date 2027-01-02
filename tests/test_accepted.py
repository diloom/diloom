"""The alerts of `diloom diff` a person said are meant (diloom/accepted.py), through the command."""
import json
import os
import unittest

from test_behaviour import ORDERS, Repo

OPENED = ORDERS.replace('user=Depends(get_admin_user), ', '')
LABEL = 'DELETE /api/orders/{id}'
FILE = '.diloom-accepted.yml'


class AcceptedTest(Repo):
    """review.behaviour.020"""

    def setUp(self):
        super().setUp()
        self.git('config', 'user.name', 'Robin')
        self.write({'app/routers/orders.py': OPENED})

    def ok(self, *argv):
        code, out, err = self.run_cli(*argv)
        self.assertEqual((code, err), (0, ''), out)
        return out

    def section(self, kind):
        return next((s for s in json.loads(self.ok('--json'))['sections'] if s['kind'] == kind), None)

    def test_a_route_opened_on_purpose(self):
        self.assertEqual(self.run_cli('--fail-on-opened')[0], 1)
        self.assertIn('is to commit', self.ok('--accept', LABEL, '--reason', 'Anyone may cancel\n with the link'))
        out = self.ok('--fail-on-opened')
        self.assertIn('1 accepted with a reason', out)
        self.assertNotIn('lost every guard', out)
        self.assertRegex(out, r'DELETE /api/orders/\{id\}   get_admin_user → no guard\n +Anyone may cancel with the link \(Robin, \d{4}-')
        self.assertIsNone(self.section('opened'))
        entry = self.section('accepted')['entries'][0]
        self.assertEqual((entry['label'], entry['was'], entry['file']), (LABEL, 'get_admin_user → no guard', 'app/routers/orders.py'))
        # the same once committed, and in the change request
        self.git('add', '-A')
        self.git('commit', '-qm', 'opened')
        said = self.ok('HEAD~1..HEAD', '--markdown', '--fail-on-opened')
        self.assertIn('Accepted, with a reason', said)
        self.assertIn('`Anyone may cancel with the link (Robin, ', said)
        # it was not meant, after all
        self.ok('HEAD~1', '--withdraw', entry['accepted'])
        self.assertEqual(self.run_cli('HEAD~1', '--fail-on-opened')[0], 1)
        self.assertFalse(os.path.exists(os.path.join(self.repo, FILE)), 'nothing accepted: no file')

    def test_another_change_is_an_alert_again(self):
        # accepted: the admin guard replaced; then that one goes too
        self.write({'app/routers/orders.py': ORDERS.replace('get_admin_user)', 'get_current_user)')})
        self.ok('--accept', LABEL, '--reason', 'each one their own')
        self.assertIsNone(self.section('changed'))
        self.write({'app/routers/orders.py': OPENED})
        self.assertEqual(self.section('opened')['entries'][0]['label'], LABEL)

    def test_what_is_refused(self):
        for argv, said in ((['--accept', LABEL], 'say why'), (['--accept', LABEL, '--reason', ' '], 'say why'),
                           (['--accept', 'GET /nothing', '--reason', 'x'], 'no alert named'),
                           (['--withdraw', LABEL], 'no alert named'),
                           (['HEAD..HEAD', '--accept', LABEL, '--reason', 'x'], 'speak of the working copy')):
            code, _out, err = self.run_cli(*argv)
            self.assertEqual(code, 2, argv)
            self.assertIn(said, err)
        self.assertFalse(os.path.exists(os.path.join(self.repo, FILE)))

    def test_a_file_written_by_hand(self):
        # what it says counts only when it can be read, and says why
        for text, said in (('- route: [', 'cannot be read'), ('route: x', 'a list of entries'), ('- reason: x', 'names no route'),
                           ('- route: "%s"\n  before: [get_admin_user]' % LABEL, 'gives no reason')):
            self.write({FILE: text})
            code, _out, err = self.run_cli()
            self.assertEqual(code, 2, text)
            self.assertIn(said, err)
        self.write({FILE: '- route: "%s"\n  before: [get_admin_user]\n  reason: a public page\n' % LABEL})
        self.assertIn('a public page', self.ok())

    def test_a_file_that_leads_out_of_the_repository(self):
        outside = os.path.join(os.path.dirname(self.repo), os.path.basename(self.repo) + '-outside')
        os.symlink(outside, os.path.join(self.repo, FILE))
        code, _out, err = self.run_cli('--accept', LABEL, '--reason', 'x')
        self.assertEqual(code, 2)
        self.assertIn('is a link', err)
        self.assertFalse(os.path.exists(outside))

    def test_a_reason_is_text_in_the_change_request(self):
        self.ok('--accept', LABEL, '--reason', 'x | <img src=x> `a` @someone')
        line = next(x for x in self.ok('--markdown').split('\n') if '<img' in x)
        self.assertIn('``x \\| <img src=x> `a` @someone', line)


if __name__ == '__main__':
    unittest.main()
