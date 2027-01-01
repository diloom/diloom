// What the extension tells the user, in one voice: a sentence that says what happened,
// then what to do, and a button that does it. Every notification starts with "diloom: ".
import * as vscode from 'vscode';

/** How the diloom command is installed: said the same everywhere. With the Python asked for: uv takes the first one it
 *  finds, on a Mac the 3.9 of Apple, and then says that no solution is found. */
export const INSTALL = 'uv tool install --python ">=3.10" "diloom[lsp]"';

/** Said in every view that needs the command, a click away from its installation. */
export const MISSING = 'Install the diloom command';
export const INSTALL_IT: vscode.Command = { command: 'diloom.install', title: MISSING };

const said = (text: string) => 'diloom: ' + text;

export function info(text: string, ...buttons: string[]): Thenable<string | undefined> {
  return vscode.window.showInformationMessage(said(text), ...buttons);
}
export function warn(text: string, ...buttons: string[]): Thenable<string | undefined> {
  return vscode.window.showWarningMessage(said(text), ...buttons);
}
export function fail(text: string, ...buttons: string[]): Thenable<string | undefined> {
  return vscode.window.showErrorMessage(said(text), ...buttons);
}

/** A question that waits for its answer: Cancel is always offered by the editor. */
export function ask(text: string, detail: string, ...buttons: string[]): Thenable<string | undefined> {
  return vscode.window.showInformationMessage(text, { modal: true, detail }, ...buttons);
}
/** The same for what may be regretted. */
export function confirm(text: string, detail: string, ...buttons: string[]): Thenable<string | undefined> {
  return vscode.window.showWarningMessage(text, { modal: true, detail }, ...buttons);
}

/** What a command that failed said, in one line that ends without a full stop: the last line of
 *  its errors (a Python traceback ends on the reason), else the first of what it printed. */
export function reason(err: { message?: string; killed?: boolean } | null, out = '', errOut = ''): string {
  if (err?.killed) { return 'it took too long and was stopped'; }
  const errors = errOut.trim().split('\n').map(l => l.trim()).filter(Boolean);
  const printed = out.trim().split('\n').map(l => l.trim()).filter(Boolean);
  const line = errors.pop() ?? printed[0] ?? (err?.message ?? '').split('\n')[0];
  return line.replace(/^diloom( \w+)?: /, '').replace(/^(ERROR |\w*(Error|Exception): )/, '').replace(/[.\s]+$/, '') || 'it gave no reason';
}

/** Why an answer of the command could not be used. */
export function why(e: unknown): string {
  return e instanceof SyntaxError ? 'the diloom command gave an answer this extension does not understand. Is it up to date?' : (e as Error).message;
}

/** A reason written by diloom, closed by one full stop. */
export function sentence(text: unknown): string { return String(text ?? '').trim().replace(/[.\s]+$/, '') + '.'; }

export function count(n: number, word: string): string { return `${n} ${word}${n === 1 ? '' : 's'}`; }

/** A path as a person writes it: from the home folder, `~`. */
export function short(p: string, home: string): string {
  return home && (p === home || p.startsWith(home + '/') || p.startsWith(home + '\\')) ? '~' + p.slice(home.length) : p;
}
