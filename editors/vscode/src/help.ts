// Where a user finds help: the documentation, and a report that names versions, never code.
import * as cp from 'child_process';
import * as os from 'os';
import * as vscode from 'vscode';

const DOCS = 'https://diloom.dev/docs/';
const ISSUES = 'https://github.com/diloom/diloom/issues/new';

export function openDocs(page = ''): Thenable<boolean> {
  return vscode.env.openExternal(vscode.Uri.parse(DOCS + page));
}

/** The version of the command, asked to it; undefined when it does not answer. */
function commandVersion(command: string, prefix: string[]): Promise<string | undefined> {
  return new Promise(resolve => cp.execFile(command, [...prefix, '--version'], { timeout: 10_000 },
    (err, out) => resolve(err ? undefined : out.trim().split('\n')[0].replace(/^diloom /, '') || undefined)));
}

/** A new issue in the browser, for the user to complete and send: nothing leaves before they submit it.
 *  Written without # nor &, which an editor may not keep in the address. */
export async function reportProblem(extension: string, c: { command: string; found: boolean; prefix: string[] }): Promise<void> {
  const version = c.found ? await commandVersion(c.command, c.prefix) ?? 'does not answer' : 'not found';
  const body = ['**What I did**', '', '', '**What I expected**', '', '', '**What I got**', '', '',
    '**Versions**', '', `- extension: ${extension}`, `- diloom command: ${version}`,
    `- editor: ${vscode.env.appName} ${vscode.version}`, `- system: ${process.platform} ${os.release()} ${process.arch}`, ''].join('\n');
  await vscode.env.openExternal(vscode.Uri.parse(`${ISSUES}?body=${encodeURIComponent(body)}`));
}
