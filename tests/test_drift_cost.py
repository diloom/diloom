"""Cost controls of the drift check: verdict cache and open-review gate."""
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import forge  # noqa: E402
import spec_drift  # noqa: E402

CLEAN = {k: v for k, v in os.environ.items()
         if not k.startswith(('GITLAB_', 'GITHUB_', 'CI_', 'SPEC_'))}


def change(key, old, new):
    return SimpleNamespace(key=key,
                           old=SimpleNamespace(norm=old) if old is not None else None,
                           new=SimpleNamespace(norm=new) if new is not None else None)


class TestVerdictCache(unittest.TestCase):

    def test_same_change_same_key_other_change_other_key(self):
        a = [change('m/x.py::A.f', 'old', 'new')]
        key = spec_drift.VerdictCache.key('m.c.001', 'text', a)
        self.assertEqual(key, spec_drift.VerdictCache.key('m.c.001', 'text', list(a)))
        self.assertNotEqual(key, spec_drift.VerdictCache.key(
            'm.c.001', 'text', [change('m/x.py::A.f', 'old', 'newer')]))
        self.assertNotEqual(key, spec_drift.VerdictCache.key('m.c.001', 'amended text', a))

    def test_round_trip_and_uncertain_is_not_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'c', 'verdicts.json')
            cache = spec_drift.VerdictCache(path)
            cache.put('k1', {'verdict': 'drift', 'nature': 'violation'})
            cache.put('k2', {'verdict': 'uncertain'})
            cache.save()
            again = spec_drift.VerdictCache(path)
            self.assertEqual(again.get('k1')['verdict'], 'drift')
            self.assertIsNone(again.get('k2'))
            self.assertEqual(again.hits, 1)


class TestFindReview(unittest.TestCase):

    def test_unknown_without_token(self):
        with mock.patch.dict(os.environ, dict(CLEAN, GITLAB_CI='1'), clear=True):
            self.assertIsNone(forge.find_review('.'))

    def test_gitlab_open_mr_or_none(self):
        env = dict(CLEAN, GITLAB_CI='1', SPEC_DRIFT_GITLAB_TOKEN='t',
                   CI_API_V4_URL='https://gl/api/v4', CI_PROJECT_ID='1',
                   CI_COMMIT_BRANCH='19.0-x')
        with mock.patch.dict(os.environ, env, clear=True):
            with mock.patch.object(forge, '_call', return_value=[{'iid': 7}]):
                self.assertEqual(forge.find_review('.'), '!7')
            with mock.patch.object(forge, '_call', return_value=[]):
                self.assertEqual(forge.find_review('.'), '')
            with mock.patch.object(forge, '_call', side_effect=OSError('down')):
                self.assertIsNone(forge.find_review('.'))


if __name__ == '__main__':
    unittest.main()
