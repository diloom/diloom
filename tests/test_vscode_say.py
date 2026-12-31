"""The messages of the VS Code extension (editors/vscode/src/say.ts), run under node (tests/vscode_ts.py)."""
import os
import re
import unittest

import vscode_ts


class TheVoiceOfTheExtension(unittest.TestCase):

    def test_every_message_goes_through_one_module(self):
        """vscode.extension.018"""
        for name in sorted(os.listdir(vscode_ts.SRC)):
            with open(os.path.join(vscode_ts.SRC, name), encoding='utf-8') as fh:
                text = fh.read()
            if name != 'say.ts':
                self.assertFalse(re.search(r'show(Information|Warning|Error)Message', text), name)
            self.assertFalse(re.findall(r'\b(?:info|warn|fail)\(([\'"`])diloom: ', text), 'the prefix is added once: ' + name)

    @unittest.skipUnless(vscode_ts.READY, 'node or the TypeScript of the extension is missing')
    def test_the_reason_of_a_failure(self):
        """vscode.extension.018"""
        got = vscode_ts.run('''
say.info('ready.'); say.warn('look.'); say.fail('no.');
out({ said: vscodeLog.messages, reasons: [
  say.reason({ message: 'x' }, '', 'Traceback\\n  File\\nPermissionError: no right to write here.\\n'),
  say.reason({ message: 'x' }, 'diloom diff: no commit yet\\nmore', ''), say.reason({ message: 'x' }, 'ERROR unknown role', ''),
  say.reason({ killed: true, message: 'x' }, 'half', ''), say.reason({ message: 'spawn failed\\nmore' }), say.reason(null)],
  why: [say.why(new SyntaxError('Unexpected token')), say.why(new Error('refused'))],
  sentences: [say.sentence('no model. '), say.sentence(undefined)], count: [say.count(1, 'unit'), say.count(3, 'unit')],
  short: [say.short('/home/me/specs', '/home/me'), say.short('/home/mean/specs', '/home/me')] });''',
                            imports=[('say', 'say')])
        self.assertEqual(got['said'], ['diloom: ready.', 'diloom: look.', 'diloom: no.'])
        self.assertEqual(got['reasons'], ['no right to write here', 'no commit yet', 'unknown role',
                                          'it took too long and was stopped', 'spawn failed', 'it gave no reason'])
        self.assertEqual(got['why'], ['the diloom command gave an answer this extension does not understand. Is it up to date?', 'refused'])
        self.assertEqual(got['sentences'], ['no model.', '.'])
        self.assertEqual(got['count'], ['1 unit', '3 units'])
        self.assertEqual(got['short'], ['~/specs', '/home/mean/specs'])


if __name__ == '__main__':
    unittest.main()
