// The diloom command installed from the editor, when the user asks for it: with uv, else pipx, else a
// Python of this computer, in a folder of the extension that `cli()` also looks in. What will run is
// shown before; nothing runs from the open folder, whose files could configure an installer.
import * as cp from 'child_process';
import * as fs from 'fs';
import * as os from 'os';
import * as path from 'path';
import * as vscode from 'vscode';
import { ask, fail, INSTALL, reason, warn } from './say';

const PACKAGE = 'diloom[lsp]';
const PYTHON = '>=3.10';      // uv finds it, or downloads it; without this it stops at the first Python, too old or not
const TIMEOUT_MS = 600_000;
const UV = 'https://docs.astral.sh/uv/getting-started/installation/';
/** The Python versions diloom runs on, and what a folder of its own needs: Debian leaves ensurepip apart. */
const PYTHON_CHECK = 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 10))';
const VERSION_CHECK = 'import sys; sys.exit(sys.version_info < (3, 10))';

export interface Way {
  tool: 'uv' | 'pipx' | 'Python';
  /** The commands, one after the other. */
  steps: string[][];
  /** Asks the tool in which folder it puts its commands. */
  bin?: string[];
}

/** Where the command stands in the folder of the extension. */
export function ownBin(own: string): string { return path.join(own, process.platform === 'win32' ? 'Scripts' : 'bin'); }

function run(line: string[], log: (text: string) => void, token?: vscode.CancellationToken): Promise<{ failed?: string; out: string }> {
  return new Promise(resolve => {
    log(`> ${line.join(' ')}\n`);
    const child = cp.execFile(line[0], line.slice(1), { cwd: os.homedir(), timeout: TIMEOUT_MS, maxBuffer: 64 << 20 }, (err, out, errOut) => {
      log(out + errOut);
      // uv and pip say what went wrong first, then its causes
      const first = /^error: (.+)$/im.exec(errOut)?.[1].replace(/[.\s]+$/, '');
      resolve({ out, failed: err ? (!err.killed && first) || reason(err, out, errOut) : undefined });
    });
    token?.onCancellationRequested(() => child.kill());
  });
}

/** A command as it is typed in a terminal, where > and [ mean something else without quotes. */
const shown = (line: string[]) => line.map(a => /^[\w./:\\-]+$/.test(a) ? a : `"${a}"`).join(' ');

/** Whether pipx installs with a Python too old for diloom. A pipx that does not tell its Python is left to try. */
async function tooOld(pipx: string): Promise<boolean> {
  const python = (await run([pipx, 'environment', '--value', 'PIPX_DEFAULT_PYTHON'], () => undefined)).out.trim();
  return path.isAbsolute(python) && fs.existsSync(python) &&
    (await run([python, '-c', VERSION_CHECK], () => undefined)).failed !== undefined;
}

/** A Python of this computer that diloom runs on. */
async function recentPython(everywhere: (name: string) => string[]): Promise<string | undefined> {
  const names = ['python3', 'python3.13', 'python3.12', 'python3.11', 'python3.10', 'python'];
  // the python3 of macOS is too old, and asks to install developer tools when it is run without them
  for (const python of new Set(names.flatMap(everywhere).filter(p => p !== '/usr/bin/python3' || process.platform !== 'darwin'))) {
    if ((await run([python, '-c', PYTHON_CHECK], () => undefined)).failed === undefined) { return python; }
  }
  return undefined;
}

/** How to install on this computer: `everywhere` gives the files a command name stands for. */
export async function findWay(everywhere: (name: string) => string[], own: string): Promise<Way | undefined> {
  const [uv] = everywhere('uv');
  if (uv) { return { tool: 'uv', steps: [[uv, 'tool', 'install', '--python', PYTHON, PACKAGE]], bin: [uv, 'tool', 'dir', '--bin'] }; }
  const [pipx] = everywhere('pipx');
  const old = pipx !== undefined && await tooOld(pipx);
  const recent = !pipx || old ? await recentPython(everywhere) : undefined;
  if (pipx && (!old || recent)) {
    const python = recent ? ['--python', recent] : [];
    return { tool: 'pipx', steps: [[pipx, 'install', ...python, PACKAGE]], bin: [pipx, 'environment', '--value', 'PIPX_BIN_DIR'] };
  }
  const mine = path.join(ownBin(own), process.platform === 'win32' ? 'python.exe' : 'python');
  const pip = [mine, '-m', 'pip', 'install', '--upgrade', '--disable-pip-version-check', PACKAGE];
  if (fs.existsSync(mine) && (await run([mine, '-c', PYTHON_CHECK], () => undefined)).failed === undefined) {
    return { tool: 'Python', steps: [pip] };          // brought up to date: what works is not thrown away first
  }
  if (recent) { return { tool: 'Python', steps: [[recent, '-m', 'venv', '--clear', own], pip] }; }
  return undefined;
}

/** Installs the command once the user agreed. The file to use when it is not where the extension looks, ''
 *  when it is; undefined when nothing was installed, which has been said. */
export async function install(everywhere: (name: string) => string[], own: string, found: () => boolean,
  output: vscode.OutputChannel): Promise<string | undefined> {
  const way = await findWay(everywhere, own);
  if (!way) {
    const get = 'Get uv';
    const choice = await warn('installing its command needs uv, pipx, or Python 3.10 or later, and none was found. ' +
      'Install uv, one file that needs nothing else, then click Install again.', get);
    if (choice === get) { await vscode.env.openExternal(vscode.Uri.parse(UV)); }
    return undefined;
  }
  const yes = 'Install';
  const where = way.tool === 'Python' ? `With the Python of this computer, in a folder of the extension (${own}): ` +
    'it serves the editor, a terminal does not find it.' : `With ${way.tool}, for you only: ${shown(way.steps[0])}`;
  if (await ask('Install the diloom command?', `It reads your code on this computer. ${where}\n\nIt is downloaded from PyPI; nothing of your code is sent.`, yes) !== yes) {
    return undefined;
  }
  const failed = await vscode.window.withProgress(
    { location: vscode.ProgressLocation.Notification, title: `diloom: installing its command with ${way.tool}…`, cancellable: true },
    async (_progress, token) => {
      for (const step of way.steps) {
        const got = await run(step, t => output.append(t), token);
        if (token.isCancellationRequested) { return ''; }
        if (got.failed !== undefined) { return got.failed; }
      }
      return undefined;
    });
  if (failed !== undefined && way.tool === 'Python' && way.steps.length > 1) { fs.rmSync(own, { recursive: true, force: true }); }    // half a folder
  if (failed === '') { return undefined; }
  if (failed === undefined) {
    if (found()) { return ''; }
    const name = process.platform === 'win32' ? 'diloom.exe' : 'diloom';
    const file = way.bin && path.join((await run(way.bin, t => output.append(t))).out.trim(), name);
    if (file && path.isAbsolute(file) && fs.existsSync(file)) { return file; }
  }
  const details = 'Show Details';
  const copy = 'Copy the Command';
  const choice = await fail(`its command was not installed: ${failed ?? `${way.tool} ended well, but the command is not where it puts them`}.`, details, copy);
  if (choice === details) { output.show(); }
  if (choice === copy) { await vscode.env.clipboard.writeText(INSTALL); }
  return undefined;
}
