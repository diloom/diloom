// Setting up the specs of a project, from the Specs view: what the folder holds is looked at first
// (`diloom init --dry-run --json`), so that the user chooses knowing what will be described, and
// nothing is written for a folder diloom can describe nothing of.
import * as cp from 'child_process';
import * as fs from 'fs';
import * as os from 'os';
import * as path from 'path';
import * as vscode from 'vscode';
import { codeRootOf, expandHome, hasSpecs, inside, linkSpecRoot } from './projects';
import { ask, confirm, count, fail, info, reason, short, warn } from './say';
import { UnitInfo } from './units';

export interface Command { command: string; prefix: string[] }
interface Application { label: string; units: string[] }
interface Seen extends Application { profile: string | null; below: (Application & { path: string })[] }

/** What `diloom init` would propose for a folder; undefined for a diloom too old to say. */
export function look(c: Command, folder: string, log: (text: string) => void): Promise<Seen | undefined> {
  const args = [...c.prefix, 'init', '--dry-run', '--json', '--repo', folder];
  return new Promise(resolve => {
    cp.execFile(c.command, args, { cwd: folder, maxBuffer: 8 << 20, timeout: 60_000 }, (_err, out, errOut) => {
      try {
        const got = JSON.parse(out) as Seen;
        resolve(Array.isArray(got.units) && Array.isArray(got.below) ? got : undefined);
      } catch { log(errOut || out); resolve(undefined); }
    });
  });
}

/** The unit to start with: small enough to be read through, big enough to say something. */
export function firstUnit(units: UnitInfo[]): UnitInfo | undefined {
  const left = units.filter(u => !u.requirements && !u.split && u.symbols > 0).sort((a, b) => a.symbols - b.symbols);
  return left.find(u => u.symbols >= 10) ?? left.pop();
}

/** The folder holding the code to describe: the one opened, or an application below it. */
async function application(folder: string, seen: Seen | undefined, taken: string[]): Promise<{ code: string; found?: Application } | undefined> {
  if (!seen || seen.units.length) { return { code: folder, found: seen }; }
  const name = path.basename(folder);
  if (seen.below.length) {
    const left = seen.below.filter(b => !taken.includes(path.join(folder, b.path)));
    if (!left.length) {
      info(`every application of ${name} already has its specs.`);
      return undefined;
    }
    const pick = await vscode.window.showQuickPick(left.map(b => ({
      label: b.path, description: `${b.label} · ${count(b.units.length, 'unit')}`, detail: b.units.join(', '), b })),
      { title: `${name} holds several applications`, placeHolder: 'Which one to describe first? The others can follow.', matchOnDescription: true });
    return pick && { code: path.join(folder, ...pick.b.path.split('/')), found: pick.b };
  }
  if (!seen.profile) {
    warn(`found no code to describe in ${name}. Specs are written for Odoo, Laravel, Next.js, Django, FastAPI, Flask and ` +
      'other Python code. The Changes view works without them.');
    return undefined;
  }
  return { code: folder, found: seen };       // a framework, its units to be named by hand
}

/** Specs that describe another folder are not taken without asking. */
export async function sameCode(specRoot: string, code: string): Promise<boolean> {
  const declared = codeRootOf(specRoot);
  if (!declared || path.resolve(declared) === path.resolve(code)) { return true; }
  const use = 'Use Them Anyway';
  return await confirm(`These specs describe another folder: ${path.basename(declared)}.`,
    `They were written for ${declared}, not for ${code}. Requirements would point at code that is not there.`, use) === use;
}

/** Where the specs go: the folder that will hold openspec/. */
async function place(code: string, found: Application | undefined): Promise<string | undefined> {
  const name = path.basename(code);
  const apart = path.join(path.dirname(code), '_specs', name);
  const where = await vscode.window.showQuickPick([
    { label: '$(repo) With the code', description: 'openspec/', separate: false,
      detail: 'For your own code: versioned and reviewed with it. Only adds files, changes none.' },
    { label: '$(folder) In a separate folder', description: short(apart, os.homedir()), separate: true,
      detail: 'For code you do not own (a client, an audit): nothing is written in the repository.' },
  ], { title: `Specs of ${name}` + (found?.units.length ? ` · ${found.label}, ${count(found.units.length, 'unit')} found` : ''),
    placeHolder: 'Where should the specs be kept?' });
  if (!where) { return undefined; }
  if (!where.separate) { return code; }
  const absolute = (v: string) => path.resolve(path.dirname(code), expandHome(v.trim()));
  const input = await vscode.window.showInputBox({ title: `Specs of ${name}`, prompt: 'Folder of the specs, created if missing', value: apart,
    validateInput: v => {
      if (!v.trim()) { return 'A folder, please'; }
      const full = absolute(v);
      if (full === code || inside(full, code)) { return 'This folder is in the repository: choose one outside it, or go back and keep the specs with the code.'; }
      try { return fs.statSync(full).isDirectory() ? undefined : 'This is a file: choose a folder.'; } catch { return undefined; }
    } });
  return input?.trim() ? absolute(input) : undefined;
}

export interface Host {
  command(): Promise<Command | undefined>;      // the diloom command, asked for when missing
  folder(): Promise<string | undefined>;        // the code folder opened
  taken(): string[];                            // the code folders that already have specs
  output: vscode.OutputChannel;
}

/** Runs the whole setup; the code and spec folders once ready, undefined when nothing was set up. */
export async function setUpSpecs(host: Host): Promise<{ code: string; specRoot: string } | undefined> {
  const folder = await host.folder();
  if (!folder) { return undefined; }
  const c = await host.command();
  if (!c) { return undefined; }
  const seen = await vscode.window.withProgress(
    { location: vscode.ProgressLocation.Notification, title: `diloom: looking at ${path.basename(folder)}…` },
    () => look(c, folder, t => host.output.append(t)));
  const app = await application(folder, seen, host.taken());
  if (!app) { return undefined; }
  const { code } = app;
  const name = path.basename(code);
  const specRoot = await place(code, app.found);
  if (!specRoot) { return undefined; }
  if (hasSpecs(specRoot)) {
    const use = 'Use Them';
    if (await ask(`There are already specs in ${path.basename(specRoot)}.`, `${specRoot} is used as it is: nothing in it is changed.`,
      use) !== use || !await sameCode(specRoot, code)) { return undefined; }
  } else {
    const args = [...c.prefix, 'init', '--repo', code, '--spec-root', specRoot, '--ci', 'none'];
    host.output.appendLine(`$ ${c.command} ${args.join(' ')}`);
    const why = await vscode.window.withProgress(
      { location: vscode.ProgressLocation.Notification, title: `diloom: setting up the specs of ${name}…` },
      () => new Promise<string | undefined>(resolve => cp.execFile(c.command, args, { cwd: code, maxBuffer: 8 << 20, timeout: 300_000 },
        (err, out, errOut) => { host.output.append(out); host.output.append(errOut); resolve(err ? reason(err, out, errOut) : undefined); })));
    if (why !== undefined) {
      const details = 'Show Details';
      Promise.resolve(fail(`the specs of ${name} were not set up: ${why}.`, details))
        .then(choice => { if (choice === details) { host.output.show(); } });
      return undefined;
    }
  }
  if (specRoot !== code) { await linkSpecRoot(code, specRoot); }
  return { code, specRoot };
}
