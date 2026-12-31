"""`diloom features`: a feature groups several requirements; regrouping renames
the features of a capability, nothing else."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import edit  # noqa: E402
import features  # noqa: E402
from test_graph import FILES  # noqa: E402
from test_journeys import run  # noqa: E402

HEAD = """---
id: cap.m.ranking
type: capability
module: m
title: Ranking
status: draft
---
# Ranking

## Purpose

Ranks.

## Requirements
"""

REQ = """
### Requirement: Rule number {n}
`m.ranking.{n:03d}` · **assumed** · Topic {n}

The system SHALL apply rule {n}.

- Code: `models/o.py::Offer._check_qty`

#### Scenario: rule {n}
- **WHEN** asked
- **THEN** done
"""


def spec(count=6):
    return HEAD + ''.join(REQ.format(n=n) for n in range(1, count + 1))


class TestFeatures(unittest.TestCase):
    def test_the_feature_of_an_id_line_is_rewritten_alone(self):
        text = spec()
        after = edit.set_requirement(text, 'm.ranking.002', feature='Scores')
        self.assertIn('`m.ranking.002` · **assumed** · Scores\n', after)
        self.assertEqual(after.replace('· Scores', '· Topic 2'), text)
        none = edit.set_requirement(text, 'm.ranking.002', feature='')
        self.assertIn('`m.ranking.002` · **assumed**\n', none)

    def test_an_answer_must_group(self):
        reqs = [{'id': 'm.ranking.%03d' % n} for n in range(1, 7)]
        good = {'features': {r['id']: 'A' if i < 3 else 'B' for i, r in enumerate(reqs)}}
        self.assertEqual(set(features.check_answer(reqs, good).values()), {'A', 'B'})
        with self.assertRaisesRegex(ValueError, 'no feature for m.ranking.006'):
            features.check_answer(reqs, {'features': {r['id']: 'A' for r in reqs[:5]}})
        four = {'features': {r['id']: 'ABCD'[i % 4] for i, r in enumerate(reqs)}}
        self.assertEqual(len(set(features.check_answer(reqs, four).values())), 4,
                         'what the graph accepts is accepted')
        with self.assertRaisesRegex(ValueError, 'still not grouped'):
            features.check_answer(reqs, {'features': {r['id']: r['id'] for r in reqs}})

    def test_list_then_regroup(self):
        with tempfile.TemporaryDirectory() as repo:
            for path, text in dict(FILES, **{'openspec/specs/m/ranking/spec.md': spec()}).items():
                full = os.path.join(repo, path)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, 'w', encoding='utf-8') as fh:
                    fh.write(text)
            code, out = run(['features', 'm', '--repo', repo])
            self.assertEqual(code, 0, out)
            self.assertIn('cap.m.ranking · 6 requirements · 6 features · 6 features for 6 requirements', out)
            answer = os.path.join(repo, 'answer.json')
            with open(answer, 'w') as fh:
                json.dump({'features': {'m.ranking.%03d' % n: 'Scores' if n < 4 else 'Peer ranking'
                                        for n in range(1, 7)}}, fh)
            env = {'SPEC_LLM_PROVIDER': 'cmd', 'SPEC_LLM_CMD': 'cat %s' % answer}
            code, out = run(['features', 'm', '--regroup', '--repo', repo], env=env)
            self.assertEqual(code, 0, out)
            self.assertIn('Peer ranking', out)
            self.assertIn('1 capabilities regrouped, 0 not', out)
            text = open(os.path.join(repo, 'openspec/specs/m/ranking/spec.md')).read()
            self.assertIn('`m.ranking.001` · **assumed** · Scores\n', text)
            self.assertIn('`m.ranking.006` · **assumed** · Peer ranking\n', text)
            self.assertIn('The system SHALL apply rule 6.', text)
            code, out = run(['features', 'm', '--repo', repo])
            self.assertIn('cap.m.ranking · 6 requirements · 2 features\n', out)
            code, out = run(['features', 'm', '--regroup', '--repo', repo], env=env)
            self.assertIn('0 capabilities regrouped, 0 not', out, 'nothing flagged: no model call')


if __name__ == '__main__':
    unittest.main()
