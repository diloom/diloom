"""Incremental extraction: unchanged requests are not asked again, hand-edited
spec.md files are not overwritten, delegated work is logged (no model)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import delegate  # noqa: E402
import pipeline  # noqa: E402
import spec_lib as sl  # noqa: E402

ANSWER = 'title: C\nrequirements:\n  - name: R\n    shall: do it\n'


class TestExtractionCache(unittest.TestCase):

    def setUp(self):
        self.previous = sl.PROJECT
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        self.log = os.path.join(self.repo, 'usage.jsonl')
        self.env = os.environ.get('SPEC_LLM_USAGE_LOG')
        os.environ['SPEC_LLM_USAGE_LOG'] = self.log
        os.makedirs(self.path('_bundle'))
        with open(os.path.join(self.repo, 'openspec', 'config.yml'), 'w') as fh:
            fh.write('profile: laravel\nunits:\n  u: [app]\n')
        with open(self.path('_bundle', 'c.map.json'), 'w') as fh:
            json.dump({'unit': 'u', 'cap': 'c', 'anchors': {}}, fh)
        self.request('code v1')
        self.project = sl.configure(self.repo)

    def tearDown(self):
        sl.PROJECT = self.previous
        if self.env is None:
            os.environ.pop('SPEC_LLM_USAGE_LOG', None)
        else:
            os.environ['SPEC_LLM_USAGE_LOG'] = self.env
        self.tmp.cleanup()

    def path(self, *parts):
        return os.path.join(self.repo, 'openspec', 'specs', 'u', *parts)

    def request(self, text):
        with open(self.path('_bundle', 'c.md'), 'w') as fh:
            fh.write(text)

    def read(self, *parts):
        with open(self.path(*parts)) as fh:
            return fh.read()

    def test_unchanged_request_is_not_asked_again(self):
        self.assertEqual(pipeline.stale(self.project, 'u', ['c']), ['c'])      # never answered
        pipeline.store_answer(self.project, 'u', 'c', '```yaml\n' + ANSWER + '```')
        self.assertEqual(pipeline.stale(self.project, 'u', ['c']), [])
        self.assertEqual(pipeline.stale(self.project, 'u', ['c'], force=True), ['c'])
        self.request('code v2')                                               # the code changed
        self.assertEqual(pipeline.stale(self.project, 'u', ['c']), ['c'])

    def test_hand_edited_spec_is_kept(self):
        pipeline.store_answer(self.project, 'u', 'c', ANSWER)
        done = pipeline.emit(self.project, 'u', ['c'])
        self.assertEqual(done[0][4], 'spec.md')
        self.assertIn('The system SHALL do it.', self.read('c', 'spec.md'))
        # emitted again unchanged: still ours, rewritten in place
        self.assertEqual(pipeline.emit(self.project, 'u', ['c'])[0][4], 'spec.md')
        with open(self.path('c', 'spec.md'), 'a') as fh:
            fh.write('- Tests: `tests/t.py::T.test_x`\n')                     # a reviewer's edit
        pipeline.store_answer(self.project, 'u', 'c', ANSWER.replace('do it', 'do it twice'))
        done = pipeline.emit(self.project, 'u', ['c'])
        self.assertEqual(done[0][4], pipeline.EXTRACTED)
        self.assertIn('test_x', self.read('c', 'spec.md'))
        self.assertIn('do it twice', self.read('c', pipeline.EXTRACTED))
        done = pipeline.emit(self.project, 'u', ['c'], overwrite=True)
        self.assertEqual(done[0][4], 'spec.md')
        self.assertNotIn('test_x', self.read('c', 'spec.md'))
        self.assertFalse(os.path.exists(self.path('c', pipeline.EXTRACTED)))

    def test_emit_limited_to_the_capabilities_asked(self):
        pipeline.store_answer(self.project, 'u', 'c', ANSWER)
        self.assertEqual(pipeline.emit(self.project, 'u', []), [])
        self.assertFalse(os.path.exists(self.path('c', 'spec.md')))

    def test_adopt_marks_old_answers_and_protects_spec(self):
        os.makedirs(self.path('c'))
        with open(self.path('c', 'spec.yml'), 'w') as fh:
            fh.write(ANSWER)                                                  # made before the cache
        with open(self.path('c', 'spec.md'), 'w') as fh:
            fh.write('# reviewed by hand\n')
        self.assertEqual(pipeline.adopt(self.project, 'u', ['c', 'missing']), ['c'])
        self.assertEqual(pipeline.stale(self.project, 'u', ['c']), [])
        self.assertEqual(pipeline.emit(self.project, 'u', ['c'])[0][4], pipeline.EXTRACTED)
        self.assertEqual(self.read('c', 'spec.md'), '# reviewed by hand\n')
        self.assertEqual(sl.load_yaml(pipeline.read_answer_file(self.path('c', 'spec.yml'))[1])['title'], 'C')

    def test_an_answer_with_a_quote_opening_a_plain_item_is_repaired(self):
        """A scenario item such as `"en cours" is displayed` breaks the YAML flow
        sequence: the answer is read once its quotes are made typographic."""
        broken = ANSWER + '    scenarios:\n      - [Status, an email in sending, "en cours" is displayed]\n'
        self.assertTrue(pipeline.store_answer(self.project, 'u', 'c', broken))
        self.assertEqual(pipeline.stale(self.project, 'u', ['c']), [])
        done = pipeline.emit(self.project, 'u', ['c'])
        self.assertEqual((done[0][1], done[0][4]), (1, 'spec.md'))
        self.assertIn('\u201cen cours\u201d is displayed', self.read('c', 'spec.md'))
        # an item quoted whole keeps its quotes, and its comma
        data, _raw = pipeline.parse_answer('s:\n  - ["a, b", "d" e, f]\n')
        self.assertEqual(data['s'][0], ['a, b', '\u201cd\u201d e', 'f'])

    def test_an_unreadable_answer_is_asked_again(self):
        """An answer YAML cannot read is never up to date: emit skips it, the next run asks again."""
        pipeline.store_answer(self.project, 'u', 'c', ANSWER)
        pipeline.emit(self.project, 'u', ['c'])
        self.assertFalse(pipeline.store_answer(self.project, 'u', 'c', 'title: C\nrequirements: [a: b: c\n'))
        self.assertEqual(pipeline.stale(self.project, 'u', ['c']), ['c'])
        done = pipeline.emit(self.project, 'u', ['c'])
        self.assertTrue(done[0][4].startswith('unreadable'), done)
        self.assertIn('The system SHALL do it.', self.read('c', 'spec.md'), 'the last good spec kept')
        # one stored unreadable by an older version, with its request mark: stale all the same
        marks, body = pipeline.read_answer_file(self.path('c', 'spec.yml'))
        marks['request'] = pipeline.request_hash(self.project, 'u', 'c')
        pipeline.write_answer_file(self.path('c', 'spec.yml'), marks, body)
        self.assertEqual(pipeline.stale(self.project, 'u', ['c']), ['c'])

    def test_suspect_lines_of_the_gate_are_not_an_edit_by_hand(self):
        """The Suspect lines merge_verified adds keep spec.md the tool's own: the next
        extraction rewrites it in place, not in spec.extracted.md."""
        with open(self.path('_bundle', 'c.map.json'), 'w') as fh:
            json.dump({'unit': 'u', 'cap': 'c', 'anchors': {'1': 'app/Http/C.php::C::store'}}, fh)
        pipeline.store_answer(self.project, 'u', 'c', ANSWER + '    code: [1]\n')
        pipeline.emit(self.project, 'u', ['c'])
        self.assertIn('- Code: `app/Http/C.php::C::store`', self.read('c', 'spec.md'))
        with open(self.path('_bundle', '_verify.map.json'), 'w') as fh:
            json.dump({'1': 'app/Http/C.php::C::store'}, fh)
        with open(self.path('_bundle', '_verify.yml'), 'w') as fh:
            fh.write('findings:\n  - entry: 1\n    issue: no access check\n')
        self.assertEqual(pipeline.merge_verified(self.project, 'u'), 1)
        self.assertIn('- Suspect: no access check', self.read('c', 'spec.md'))
        pipeline.store_answer(self.project, 'u', 'c', ANSWER.replace('do it', 'do it twice') + '    code: [1]\n')
        self.assertEqual(pipeline.emit(self.project, 'u', ['c'])[0][4], 'spec.md')
        self.assertIn('do it twice', self.read('c', 'spec.md'))

    def test_delegated_sizes_are_logged(self):
        item = delegate.write_request(self.project, 'extract-u', 'c', 'x' * 4000, 'yml', 'extract')
        with open(os.path.join(self.repo, item['answer']), 'w') as fh:
            fh.write('y' * 400)
        delegate.read_answer(self.project, item)
        with open(self.log) as fh:
            rows = [json.loads(line) for line in fh]
        self.assertEqual([r['provider'] for r in rows], ['delegate', 'delegate'])
        self.assertEqual(rows[0]['label'], 'extract-u:c')
        self.assertGreaterEqual(rows[0]['usage']['input_tokens'], 1000)
        self.assertEqual(rows[1]['usage']['output_tokens'], 100)


if __name__ == '__main__':
    unittest.main()
