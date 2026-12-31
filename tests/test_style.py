import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'diloom'))
import pipeline  # noqa: E402
import extract_specs  # noqa: E402
import style  # noqa: E402


class TestStyle(unittest.TestCase):
    def test_a_short_rule_passes(self):
        self.assertEqual(style.problems('When a rejection has no note, the system SHALL refuse it.'), [])
        self.assertEqual(style.problems('The system SHALL publish the changes; a failure SHALL NOT stop the others.'),
                         [], 'a SHALL NOT of the same rule is not a second rule')

    def test_what_drifts_is_said(self):
        long = 'The system SHALL ' + ' '.join(['word'] * 45) + ' (with an aside) so that it is clear, and SHALL log it.'
        said = ' | '.join(style.problems(long))
        for part in ('words', '2 SHALL', 'parentheses', '"so that"'):
            self.assertIn(part, said)

    def test_statement_of_a_block(self):
        block = ('### Requirement: A rejection says why\n`u.c.001` · **assumed** · reject\n\n'
                 'The system SHALL refuse a rejection\nwithout a note.\n\n- Code: `x::y`\n\n'
                 '#### Scenario: no note\n- **WHEN** x\n- **THEN** y')
        self.assertEqual(style.statement_of(block), 'The system SHALL refuse a rejection without a note.')

    def test_the_rules_are_given_to_the_models(self):
        self.assertIn('One observable rule', extract_specs.system_extract())
        self.assertIn('One observable rule', pipeline.RULES.format(language='English', unit='u', cap='c', roles='r'))

    def test_a_statement_with_its_condition_is_kept_whole(self):
        self.assertEqual(pipeline.statement('When a sync fails, the system SHALL keep the last import'),
                         'When a sync fails, the system SHALL keep the last import.')
        self.assertEqual(pipeline.statement('refuse a quantity of 0'), 'The system SHALL refuse a quantity of 0.')

    def test_features_group_requirements(self):
        self.assertIn('2 to 8 features', extract_specs.system_extract())
        self.assertIsNone(style.feature_problem(['Ranking', 'Ranking', 'Scores', 'Scores', 'Scores', 'Ranking']))
        self.assertIsNone(style.feature_problem(['A', 'B', 'C']), 'too few requirements to judge')
        self.assertIsNone(style.feature_problem([''] * 8), 'no feature named: nothing to group')
        said = style.feature_problem(['a', 'b', 'c', 'd', 'e', 'F', 'f'])
        self.assertIn('6 features for 7 requirements', said)


if __name__ == '__main__':
    unittest.main()
