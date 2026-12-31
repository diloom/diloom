"""bundle --emit skips the gate's _verify.map.json (it maps no capability)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))


class TestEmit(unittest.TestCase):
    def test_verify_map_is_skipped(self):
        import pipeline
        import spec_lib as sl
        previous = sl.PROJECT
        with tempfile.TemporaryDirectory() as repo:
            os.makedirs(os.path.join(repo, 'openspec', 'specs', 'u', '_bundle'))
            with open(os.path.join(repo, 'openspec', 'config.yml'), 'w') as fh:
                fh.write('profile: laravel\nunits:\n  u: [app]\n')
            bundle = os.path.join(repo, 'openspec', 'specs', 'u', '_bundle')
            with open(os.path.join(bundle, '_verify.map.json'), 'w') as fh:
                json.dump([], fh)
            with open(os.path.join(bundle, 'c.map.json'), 'w') as fh:
                json.dump({'unit': 'u', 'cap': 'c', 'anchors': {}, 'product': 'product.p'}, fh)
            os.makedirs(os.path.join(repo, 'openspec', 'specs', 'u', 'c'))
            with open(os.path.join(repo, 'openspec', 'specs', 'u', 'c', 'spec.yml'), 'w') as fh:
                fh.write('title: C\nrequirements:\n  - name: R\n    shall: do it\n')
            try:
                project = sl.configure(repo)
                done = pipeline.emit(project, 'u')
            finally:
                sl.PROJECT = previous
        self.assertEqual([d[0] for d in done], ['c'])


if __name__ == '__main__':
    unittest.main()
