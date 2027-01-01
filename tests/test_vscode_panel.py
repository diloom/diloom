"""The requirement sheet of the VS Code extension: what it opens, driven with node (which strips
the types) over editors/vscode/src/reveal.ts and a fake editor."""
import json
import os
import shutil
import subprocess
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
VSCODE = os.path.join(ROOT, 'editors', 'vscode')
NODE = shutil.which('node')

# A fake of the editor: open documents, the active text editor (none while a webview has the
# focus), its cursor, the status bar line that reads it, and the focus of the editor group.
# `steal` (ms after a file is shown, or -1 for at once) gives the focus back to the sheet once.
FAKE = r'''
import * as reveal from %(reveal)s;
const listeners = new Set(), tabs = new Set();
const on = (set, f) => { set.add(f); return { dispose: () => set.delete(f) }; };
const ed = { active: undefined, focused: 'sheet', shows: 0, steals: 0, shown: [] };
const activate = e => { ed.active = e; ed.focused = e ? e.document.uri.path : 'sheet'; ed.tab = e ? { uri: e.document.uri } : { viewType: 'mainThreadWebview-diloom.requirement' }; listeners.forEach(f => f(e)); };
// the window comes back to the front: the tab of the sheet is the active one, the text editor is still given
const sheetTabComesFirst = () => { ed.steals++; ed.focused = 'sheet'; ed.tab = { viewType: 'mainThreadWebview-diloom.requirement' }; tabs.forEach(f => f()); };
const sheetTakesFocus = () => { ed.steals++; activate(undefined); };
class Position { constructor(line, character) { this.line = line; this.character = character; } }
class Range { constructor(start, end) { this.start = start; this.end = end; } }
const code = {
  Uri: { file: p => ({ path: p }) }, Position, Range,
  workspace: { openTextDocument: async uri => ({ uri }) },
  commands: { executeCommand: async c => { if (c === 'workbench.action.focusActiveEditorGroup' && ed.active) { ed.focused = ed.active.document.uri.path; } } },
  window: {
    get activeTextEditor() { return ed.active; },
    onDidChangeActiveTextEditor: f => on(listeners, f),
    tabGroups: { get activeTabGroup() { return { activeTab: { input: ed.tab } }; }, onDidChangeTabGroups: f => on(tabs, f), onDidChangeTabs: f => on(tabs, f) },
    showTextDocument: async (document, opts) => {
      ed.shows++;
      ed.shown.push(document.uri.path);
      const e = { document, selection: opts.selection, viewColumn: opts.viewColumn };
      if (!opts.preserveFocus) { activate(e); }
      if (steal === -1 && ed.steals === 0) { sheetTakesFocus(); }
      else if (steal >= 0 && ed.steals === 0) { setTimeout(() => { if (ed.steals === 0) sheetTakesFocus(); }, steal); }
      return e;
    },
  },
};
const statusBar = () => ed.active ? `Ln ${ed.active.selection.start.line + 1}, Col ${ed.active.selection.start.character + 1}` : '';
const sleep = ms => new Promise(r => setTimeout(r, ms));
%(play)s
await sleep(%(after)s);
process.stdout.write(JSON.stringify({ active: ed.active?.document.uri.path ?? null, focused: ed.focused,
  status: statusBar(), shows: ed.shows, shown: ed.shown, steals: ed.steals, left: listeners.size + tabs.size, column: ed.active?.viewColumn ?? null }));
'''


def open_from_sheet(file, line, steal, hold=None, after=50):
    """Open `file` at `line` as the sheet does; the sheet takes the focus back `steal` ms after (None: never)."""
    hold = 'reveal.SHEET_HOLD_MS' if hold is None else json.dumps(hold)
    return play('await reveal.revealAt(code, %s, %s, 2, %s);' % (json.dumps(file), json.dumps(line), hold),
                steal, after)


# The journey find-a-requirement: a file opened from the sheet, then `gap` ms later a click on the
# sheet opens another; the click gives the focus to the sheet and its message comes `delay` ms after
# (None: the message first, the focus to the sheet once the file is shown).
TWO_OPENINGS = r'''
const first = reveal.revealAt(code, %(first)s, %(first_line)s, 2, reveal.SHEET_HOLD_MS);
await sleep(%(gap)s);
if (%(delay)s === null) {
  const second = reveal.revealAt(code, %(second)s, %(second_line)s, 2, reveal.SHEET_HOLD_MS);
  await sleep(10);
  sheetTakesFocus();
  await second;
} else {
  sheetTakesFocus();
  await sleep(%(delay)s);
  await reveal.revealAt(code, %(second)s, %(second_line)s, 2, reveal.SHEET_HOLD_MS);
}
await first;
'''


def open_twice_from_sheet(first, first_line, second, second_line, gap, delay, after=300):
    """Open `first`, then `second` from the sheet as the journey does (see TWO_OPENINGS)."""
    return play(TWO_OPENINGS % {
        'first': json.dumps(first), 'first_line': json.dumps(first_line), 'gap': gap,
        'second': json.dumps(second), 'second_line': json.dumps(second_line), 'delay': json.dumps(delay)},
        None, after)


def play(body, steal, after):
    script = 'const steal = %s;\n' % json.dumps(-2 if steal is None else steal) + FAKE % {
        'reveal': json.dumps('file://' + os.path.join(VSCODE, 'src', 'reveal.ts')),
        'play': body, 'after': after}
    out = subprocess.run([NODE, '--experimental-strip-types', '--no-warnings', '--input-type=module', '-e', script],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(NODE, 'node is not installed')
class WhatTheSheetOpensTakesTheFocus(unittest.TestCase):
    """vscode.panel.012"""

    SPEC = '/project/openspec/specs/shop/orders/spec.md'

    def test_open_in_spec(self):
        # the heading of the requirement is line 31 of its spec; whether the sheet keeps the
        # focus or takes it back (at once, or after the spec is shown), every time the spec
        # ends the active editor, focused, its cursor and the status bar on line 31
        for steal in (None, -1, 0, 100, 400):
            with self.subTest(steal=steal):
                seen = open_from_sheet(self.SPEC, 31, steal, after=500)
                self.assertEqual(seen['active'], self.SPEC)
                self.assertEqual(seen['focused'], self.SPEC)
                self.assertEqual(seen['status'], 'Ln 31, Col 1')
                self.assertEqual(seen['column'], 2)
                self.assertEqual(seen['shows'], 1 if steal is None else 2)

    def test_the_focus_taken_twice(self):
        # seen in VS Code: the click gives the focus to the sheet when it is pressed, and again
        # once the spec was shown a second time
        seen = play('setTimeout(sheetTakesFocus, 30); setTimeout(sheetTakesFocus, 330); '
                    'await reveal.revealAt(code, %s, 31, 2, reveal.SHEET_HOLD_MS);' % json.dumps(self.SPEC), None, 100)
        self.assertEqual((seen['active'], seen['focused'], seen['steals'], seen['shows']), (self.SPEC, self.SPEC, 2, 3))

    def test_the_window_back_in_front(self):
        # seen in VS Code: the window comes back to the front after the click, the tab of the sheet
        # becomes the active one, and no change of the active text editor is said
        seen = play('setTimeout(sheetTabComesFirst, 300); '
                    'await reveal.revealAt(code, %s, 31, 2, reveal.SHEET_HOLD_MS);' % json.dumps(self.SPEC), None, 100)
        self.assertEqual((seen['active'], seen['focused'], seen['steals'], seen['shows']), (self.SPEC, self.SPEC, 1, 2))
        self.assertEqual(seen['left'], 0, 'nothing is listened to once the hold is over')

    def test_open_in_spec_after_the_code(self):
        # the journey find-a-requirement: the code opened from the sheet (orders.py), then Open in
        # spec less than a second later, while the code still holds the focus. The new opening
        # ends that hold: whenever its message comes (before the sheet takes the focus, at once,
        # within the settle, or after it), the spec ends the active editor, focused, on line 31,
        # and orders.py never comes back in front once the spec is asked
        code = '/project/shop/orders.py'
        for gap in (50, 300):
            for delay in (None, 0, 20, 100, 300):
                with self.subTest(gap=gap, delay=delay):
                    seen = open_twice_from_sheet(code, 12, self.SPEC, 31, gap, delay)
                    self.assertEqual(seen['active'], self.SPEC)
                    self.assertEqual(seen['focused'], self.SPEC)
                    self.assertEqual(seen['status'], 'Ln 31, Col 1')
                    if delay is None or delay < 150:
                        # the spec asked within the settle: the code is not shown again
                        self.assertEqual(seen['shown'].count(code), 1, seen['shown'])
                    self.assertEqual(seen['shown'][-1], self.SPEC)

    def test_the_sheet_asks_for_the_focus(self):
        # the sheet's links and Open in spec go through diloom.openLocation with the hold
        with open(os.path.join(VSCODE, 'src', 'panel.ts'), encoding='utf8') as fh:
            panel = fh.read()
        self.assertIn("executeCommand('diloom.openLocation', m.file, m.line, col, SHEET_HOLD_MS)", panel)
        with open(os.path.join(VSCODE, 'src', 'extension.ts'), encoding='utf8') as fh:
            extension = fh.read()
        self.assertIn('openLocation(file, line, column, hold)', extension)

    def test_hold_ends(self):
        # past the hold, a click back on the sheet is the developer's: the focus stays there
        seen = open_from_sheet(self.SPEC, 31, 300, hold=100, after=500)
        self.assertEqual((seen['active'], seen['focused'], seen['shows']), (None, 'sheet', 1))

    def test_without_hold(self):
        # elsewhere (side bar, hovers) opening a file is unchanged: shown once, no hold
        seen = open_from_sheet(self.SPEC, 31, -1, hold=0)
        self.assertEqual((seen['shows'], seen['steals']), (1, 1))


if __name__ == '__main__':
    unittest.main()
