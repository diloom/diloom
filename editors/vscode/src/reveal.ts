// Opening a file at a line, the focus in its editor. The API comes as an argument (only its
// types are imported), so the tests drive this module with a fake editor.
import type * as vscode from 'vscode';

export type EditorApi = Pick<typeof vscode, 'workspace' | 'window' | 'commands' | 'Uri' | 'Position' | 'Range'>;

/** How long a file opened from the requirement sheet keeps the focus against the sheet (ms). */
export const SHEET_HOLD_MS = 1000;

/**
 * How long a file waits, once the sheet took its focus, before taking it back (ms): the click that
 * took it may be one opening another file, whose message reaches the extension after the focus.
 */
export const SHEET_SETTLE_MS = 150;

/**
 * How many times a file takes its focus back within its hold: one click may give it to the sheet
 * twice, when it is pressed and once the file is shown.
 */
const MAX_TAKEN = 3;

/** The last opening, and the end of its hold: a new opening ends the hold of the one before. */
let latest = 0;
let endHold: (() => void) | undefined;

/**
 * Open `file` at `line` (1-based) in `column`, cursor at the start of the line, its editor focused.
 * With `hold` (ms), the click that asked for it may give the focus back to its webview once the
 * file is shown (vscode.panel.012): each time the focus leaves for no text editor within `hold`,
 * the file is shown and focused again, unless another opening came within SHEET_SETTLE_MS.
 * A text editor chosen meanwhile ends the hold, and so does the next opening: the last file asked
 * is the one focused.
 */
export async function revealAt(code: EditorApi, file: string, line?: number, column?: vscode.ViewColumn,
  hold = 0): Promise<vscode.TextEditor> {
  const me = ++latest;
  endHold?.();
  const doc = await code.workspace.openTextDocument(code.Uri.file(file));
  const pos = new code.Position(Math.max((line ?? 1) - 1, 0), 0);
  const show = async () => {
    const editor = await code.window.showTextDocument(doc,
      { selection: new code.Range(pos, pos), preview: true, viewColumn: column, preserveFocus: false });
    if (hold > 0) { await code.commands.executeCommand('workbench.action.focusActiveEditorGroup'); }
    return editor;
  };
  let editor = await show();
  const end = Date.now() + hold;
  for (let taken = 0; taken < MAX_TAKEN && me === latest; taken++) {
    const left = end - Date.now();
    if (left <= 0 || !await stolen(code, doc, left)) { break; }
    await new Promise(resolve => setTimeout(resolve, SHEET_SETTLE_MS));
    if (me === latest) { editor = await show(); }
  }
  return editor;
}

/**
 * True when, within `ms`, the focus leaves `doc` for no text editor (a webview); false once another
 * file, the next opening or the time ends it. When the window comes back to the front after the click,
 * the tab of the webview becomes the active one and VS Code still gives `doc` as the active editor:
 * the active tab is read too.
 */
function stolen(code: EditorApi, doc: vscode.TextDocument, ms: number): Promise<boolean> {
  return new Promise(resolve => {
    let done = false;
    const end = (taken: boolean) => {
      if (done) { return; }
      done = true;
      if (endHold === stop) { endHold = undefined; }
      subs.forEach(s => s.dispose());
      clearTimeout(timer);
      resolve(taken);
    };
    const stop = () => end(false);
    const check = (e: vscode.TextEditor | undefined) => {
      if (!e || onWebview(code)) { end(true); } else if (e.document !== doc) { end(false); }
    };
    endHold = stop;
    const tab = () => check(code.window.activeTextEditor);
    const subs = [code.window.onDidChangeActiveTextEditor(check),
      code.window.tabGroups.onDidChangeTabGroups(tab), code.window.tabGroups.onDidChangeTabs(tab)];
    const timer = setTimeout(() => end(false), ms);
    check(code.window.activeTextEditor);
  });
}

/** The active tab is a webview (the only inputs with a viewType and no file). */
function onWebview(code: EditorApi): boolean {
  const input = code.window.tabGroups.activeTabGroup.activeTab?.input as { viewType?: string; uri?: unknown } | undefined;
  return !!input?.viewType && !input.uri;
}
