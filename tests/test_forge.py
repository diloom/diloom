"""Forge adapters: detection, base of the diff, line anchors, and the
capabilities each adapter has (none with no forge)."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import forge  # noqa: E402

CLEAN = {k: v for k, v in os.environ.items()
         if not k.startswith(('GITLAB_', 'GITHUB_', 'GITEA_', 'FORGEJO_', 'BITBUCKET_', 'CI_', 'SPEC_'))}


class TestForge(unittest.TestCase):

    def test_detection_from_ci(self):
        with mock.patch.dict(os.environ, dict(CLEAN, GITHUB_ACTIONS='true'), clear=True):
            self.assertEqual(forge.detect(), 'github')
        with mock.patch.dict(os.environ, dict(CLEAN, GITLAB_CI='true'), clear=True):
            self.assertEqual(forge.detect(), 'gitlab')
        with mock.patch.dict(os.environ, dict(CLEAN, SPEC_FORGE='github', GITLAB_CI='1'),
                             clear=True):
            self.assertEqual(forge.detect(), 'github')

    def test_line_anchors(self):
        self.assertEqual(forge.line_anchor('gitlab', 12, 34), '#L12-34')
        self.assertEqual(forge.line_anchor('github', 12, 34), '#L12-L34')
        self.assertEqual(forge.line_anchor('github', 7, 7), '#L7')

    def test_github_pull_request_base(self):
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as fh:
            json.dump({'pull_request': {'number': 4, 'base': {'sha': 'abc123'}}}, fh)
        try:
            env = dict(CLEAN, GITHUB_ACTIONS='true', GITHUB_EVENT_PATH=fh.name,
                       GITHUB_HEAD_REF='feature')
            with mock.patch.dict(os.environ, env, clear=True):
                self.assertEqual(forge.base_ref('.'), 'abc123')
                self.assertEqual(forge.current_branch('.'), 'feature')
        finally:
            os.unlink(fh.name)

    def test_gitlab_branch_pipeline_base(self):
        env = dict(CLEAN, GITLAB_CI='true', CI_COMMIT_BRANCH='19.0-foo')
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(forge.base_ref('.'), 'origin/19.0')

    def test_posting_without_token_says_so(self):
        with mock.patch.dict(os.environ, dict(CLEAN, GITHUB_ACTIONS='true'), clear=True):
            self.assertIn('GitHub', forge.post_report('r', '<!-- m -->'))
        with mock.patch.dict(os.environ, dict(CLEAN, GITLAB_CI='true'), clear=True):
            self.assertIn('GitLab', forge.post_report('r', '<!-- m -->'))

    def test_detection_of_every_forge(self):
        for env, name in (({'GITEA_ACTIONS': 'true', 'GITHUB_ACTIONS': 'true'}, 'gitea'),
                          ({'BITBUCKET_BUILD_NUMBER': '3'}, 'bitbucket'),
                          ({'SPEC_FORGE': 'none', 'GITLAB_CI': '1'}, 'none')):
            with mock.patch.dict(os.environ, dict(CLEAN, **env), clear=True):
                self.assertEqual(forge.detect(), name)
        for url, name in (('git@github.com:a/b.git', 'github'),
                          ('https://gitlab.example.com/a/b.git', 'gitlab'),
                          ('https://codeberg.org/a/b', 'gitea'),
                          ('git@bitbucket.org:a/b.git', 'bitbucket'),
                          ('ssh://git@git.acme.local:2222/a/b.git', 'none'),
                          ('', 'none')):
            with mock.patch.dict(os.environ, CLEAN, clear=True), \
                    mock.patch.object(forge, '_origin_url', return_value=url):
                self.assertEqual(forge.detect(), name, url)

    def test_remote_parsing(self):
        for url, want in (('git@github.com:a/b.git', ('github.com', 'a/b')),
                          ('https://user@gitlab.com/g/sub/p.git', ('gitlab.com', 'g/sub/p')),
                          ('ssh://git@host:2222/a/b.git', ('host', 'a/b')),
                          ('https://codeberg.org/a/b/', ('codeberg.org', 'a/b'))):
            with mock.patch.object(forge, '_origin_url', return_value=url):
                self.assertEqual(forge.remote(), want, url)

    def test_no_forge_degrades(self):
        f = forge.get('.', 'none')
        self.assertFalse(f.can('review_comment'))
        self.assertEqual(f.line_anchor(1, 2), '')
        self.assertIsNone(f.find_review())
        self.assertIn('not posted', f.post_report('r', 'm'))
        self.assertIn('pushed', f.open_review('feature/x', 'main', 't'))
        self.assertEqual(forge.line_anchor('none', 3, 4), '')
        self.assertEqual(forge.line_anchor('unknown', 3, 4), '')

    def test_capabilities_and_anchors(self):
        for name in ('github', 'gitlab', 'gitea', 'bitbucket'):
            self.assertTrue(all(forge.get('.', name).can(c) for c in forge.CAPABILITIES), name)
        self.assertEqual(forge.line_anchor('gitea', 12, 34), '#L12-L34')
        self.assertEqual(forge.line_anchor('bitbucket', 12, 34), '#lines-12:34')
        self.assertEqual(forge.line_anchor('bitbucket', 5, 5), '#lines-5')

    def test_gitea_posts_through_its_own_api(self):
        env = dict(CLEAN, GITEA_ACTIONS='true', GITHUB_ACTIONS='true', GITEA_TOKEN='t',
                   GITHUB_REPOSITORY='a/b', GITHUB_SERVER_URL='https://git.acme.local',
                   GITHUB_HEAD_REF='feature')
        calls = []

        def fake(method, url, headers, data=None, form=False):
            calls.append((method, url, headers))
            if url.endswith('limit=50'):
                return [{'number': 9, 'head': {'ref': 'feature'}}]
            return []
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(forge, '_call', fake):
            self.assertEqual(forge.post_report('r', '<!-- m -->'), 'comment posted on #9')
        self.assertTrue(all(u.startswith('https://git.acme.local/api/v1/repos/a/b/') for _m, u, _h in calls))
        self.assertEqual(calls[0][2]['Authorization'], 'token t')

    def test_bitbucket_pull_request_comment(self):
        env = dict(CLEAN, BITBUCKET_BUILD_NUMBER='1', BITBUCKET_REPO_FULL_NAME='a/b',
                   BITBUCKET_PR_ID='5', SPEC_FORGE_TOKEN='t')
        calls = []

        def fake(method, url, headers, data=None, form=False):
            calls.append((method, url, data))
            return {'values': []} if method == 'GET' else {}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(forge, '_call', fake):
            self.assertEqual(forge.find_review(), '#5')
            self.assertEqual(forge.post_report('r', 'm'), 'comment posted on #5')
        self.assertEqual(calls[-1], ('POST', 'https://api.bitbucket.org/2.0/repositories/a/b/pullrequests/5/comments',
                                     {'content': {'raw': 'r'}}))

    def test_open_review_and_issue_on_github(self):
        env = dict(CLEAN, SPEC_FORGE='github', GITHUB_TOKEN='t', GITHUB_REPOSITORY='a/b')
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(forge, '_call', return_value={'number': 3}) as call:
            self.assertEqual(forge.open_review('spec/x', 'main', 'Spec update'), 'PR #3 opened')
            self.assertEqual(call.call_args[0][3]['head'], 'spec/x')
            self.assertEqual(forge.open_issue('To implement'), 'issue #3 opened')


if __name__ == '__main__':
    unittest.main()
