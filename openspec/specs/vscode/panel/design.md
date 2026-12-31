# Requirement sheet panel: design notes

How the rules of `spec.md` are built. Not rules themselves.

## The focus of what the sheet opens (`editors/vscode/src/reveal.ts`)

- The sheet is a webview: a click in it may give the focus back to the sheet
  after its file was shown, so that one time in a few the file opened but the
  sheet kept the focus (found by the journey find-a-requirement).
- A file opened from the sheet (Open in spec, a linked code, test, scenario,
  capability, journey or role) goes through `diloom.openLocation` with a hold
  of `SHEET_HOLD_MS` (1 s): it is shown with the focus, its editor group is
  focused, and the first time within the hold the focus leaves it for no text
  editor (the sheet), it is shown and focused again, cursor on the line opened
  (vscode.panel.012). Another file chosen meanwhile ends the hold; past it, a
  click on the sheet keeps the focus there.
- A new opening ends the hold of the one before: the last file asked is the
  one focused (vscode.panel.012). In the journey find-a-requirement, Open in
  spec comes less than a second after the code (orders.py): its click gives the
  focus to the sheet before its message reaches the extension, and the hold of
  orders.py showed orders.py again over the spec. So a file whose focus the
  sheet took waits `SHEET_SETTLE_MS` (150 ms) before taking it back, and does
  not if another opening came meanwhile.
- The other callers of `diloom.openLocation` (side bar, hovers, commands) pass
  no hold: unchanged.
- `reveal.ts` takes the editor API as an argument and imports only its types:
  `tests/test_vscode_panel.py` runs it with node over a fake editor whose
  sheet takes the focus back at once, or after the file is shown.
