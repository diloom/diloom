// The Changes view: what the work in progress does to the routes, their guards, the declared
// rules and the responses, from `diloom diff --json`.
//
// It needs a git repository and nothing else: no specs, no configuration, no model. The
// sentences come from diloom (its `sections`), so the view, the terminal and the change
// request say the same. Compared again when a file read by diloom changes, by whoever.
// `--work` adds what the developer has to look after: the requirements written on the functions
// changed, the functions no test was found for, and the tests to run (cap.review.work).
import * as cp from 'child_process';
import * as fs from 'fs';
import * as path from 'path';
import * as vscode from 'vscode';
import { sendToAssistant } from './prompts';
import { fail, INSTALL_IT, INSTALL, info, MISSING, reason, sentence } from './say';

/** `alert`: the name diloom accepts it by; an older command gives none, and nothing is offered. */
export interface ChangedRoute { label: string; file: string; line: number; gone?: boolean; alert?: string }
export interface Change extends ChangedRoute { detail: string; was: string; gone: boolean; routes: ChangedRoute[];
  requirement?: string; spec?: string; accepted?: string }
export interface Section { kind: string; title: string; tone: 'alert' | 'warn' | 'good' | ''; count: number; entries: Change[]; note?: string }
export interface Comparison { base: string; top: string; headline: string; note: string; sections: Section[];
  run?: { tests: string; command: string } }

export type ChangeItem =
  | { kind: 'folder'; folder: string }
  | { kind: 'section'; folder: string; section: Section }
  | { kind: 'change'; folder: string; section: Section; change: Change }
  | { kind: 'route'; folder: string; change: Change; route: ChangedRoute }
  | { kind: 'message'; text: string; tooltip?: string; icon?: string; command?: vscode.Command };

/** A comparison, and the files it speaks of as they were then: a file edited since is followed from there (lenses.ts). */
export interface Latest { comparison: Comparison; texts: Map<string, string[]> }

type Problem = Extract<ChangeItem, { kind: 'message' }>;
type Runner = (args: string[]) => { command: string; args: string[] } | undefined;

/** The files whose change can change what diloom says. */
/** The code, what coverage.py recorded of the tests, and the alerts accepted. No braces within braces: VS Code watches nothing then. */
export const READ = '**/{*.py,*.php,*.ts,*.tsx,*.js,*.jsx,*.mjs,*.cjs,*.mts,*.cts,*.xml,*.csv,.coverage,.diloom-accepted.yml}';
export const IGNORED = /[\\/](node_modules|\.venv|venv|vendor|dist|\.git|__pycache__|site-packages|\.next|\.diloom)[\\/]/;
/** A comparison longer than this is not started again by itself. */
export const SLOW_MS = 8000;

export const ICONS: Record<string, string> = {
  opened: 'unlock', unsure: 'question', 'rules-widened': 'warning', changed: 'shield', closed: 'lock',
  'responses-changed': 'reply', added: 'add', removed: 'remove', moved: 'arrow-right', 'responses-added': 'reply',
  'work-requirements': 'checklist', 'work-untested': 'question', 'work-tested': 'pass', 'work-other': 'symbol-field',
  'work-removed': 'remove', 'work-tests': 'beaker', accepted: 'pass',
};
const COLORS: Record<string, string> = { alert: 'charts.red', warn: 'charts.yellow', good: 'charts.green' };

const TOO_OLD: Problem = { kind: 'message', text: 'The diloom command is too old for this view', icon: 'warning',
  tooltip: 'Update the diloom command, for instance with `uv tool upgrade diloom`.', command: { command: 'diloom.install', title: 'Update' } };

/** What went wrong, in words that say what to do. */
export function problem(stderr: string, base?: string): Problem {
  const last = stderr.trim().split('\n').pop()?.replace(/^diloom diff: /, '') || 'no answer';
  if (/not a git repository/i.test(last)) {
    return { kind: 'message', text: 'This folder is not in a git repository', icon: 'info',
      tooltip: 'Changes are found by comparing your files with an earlier version, kept by git. Click to start a repository here.',
      command: { command: 'git.init', title: 'Initialize Repository' } };
  }
  if (/unrecognized arguments: .*--work/.test(last)) { return TOO_OLD; }
  if (!base && /Needed a single revision/i.test(last)) {
    return { kind: 'message', text: 'This repository has no commit yet', icon: 'info',
      tooltip: 'Changes are found by comparing your files with an earlier version: make a first commit. Click to open Source Control.',
      command: { command: 'workbench.view.scm', title: 'Open Source Control' } };
  }
  if (/unknown revision|Needed a single revision|bad revision|not a revision/i.test(last)) {
    return { kind: 'message', text: 'Nothing to compare with', icon: 'info',
      tooltip: `The version to compare with does not exist here (${last}). Click to choose another.`,
      command: { command: 'diloom.changes.base', title: 'Compare with…' } };
  }
  return { kind: 'message', text: 'The comparison failed', icon: 'error', tooltip: last,
    command: { command: 'diloom.changes.refresh', title: 'Compare again' } };
}

export class ChangesTree implements vscode.TreeDataProvider<ChangeItem> {
  private emitter = new vscode.EventEmitter<ChangeItem | undefined>();
  readonly onDidChangeTreeData = this.emitter.event;
  private cache = new Map<string, Comparison | Problem>();
  /** The last comparison that succeeded, kept while the next one runs. */
  private last = new Map<string, Latest>();
  private compared = new vscode.EventEmitter<void>();
  /** A comparison ended, or has to be made again. */
  readonly onDidCompare = this.compared.event;
  private running = new Map<string, Promise<void>>();
  private generation = 0;
  private timer: NodeJS.Timeout | undefined;
  private took = 0;
  private outdated = false;

  /** `tell`: what stands above the list, beside its title and on the diloom icon. */
  constructor(private runner: Runner, private base: () => string | undefined,
    private tell: (said: Pick<vscode.TreeView<unknown>, 'message' | 'description' | 'badge'>) => void = () => undefined,
    private specs: (folder: string) => string | undefined = () => undefined) {}

  private folders(): string[] { return vscode.workspace.workspaceFolders?.map(f => f.uri.fsPath) ?? []; }

  refresh() {
    clearTimeout(this.timer);
    this.generation += 1;
    this.outdated = false;
    this.cache.clear();
    this.emitter.fire(undefined);
    this.compared.fire();
  }

  /** What is known now, a comparison being started when it is due: `onDidCompare` says when it ends. */
  latest(folder: string): Latest | undefined {
    if (!this.cache.has(folder) && !this.running.has(folder)) { this.load(folder).then(() => this.say()); }
    return this.last.get(folder);
  }

  /** A file changed: compared again once the changes settle, unless it takes long. */
  touched(file?: string) {
    if (file && IGNORED.test(file)) { return; }
    clearTimeout(this.timer);
    this.timer = setTimeout(() => {
      if (this.took > SLOW_MS) { this.outdated = true; this.say(); } else { this.refresh(); }
    }, 1000);
  }

  /** A repository was started, or its first commit made: what could not be compared may be now. */
  retry() {
    if (this.folders().some(f => { const got = this.cache.get(f); return got && !('sections' in got); })) { this.touched(); }
  }

  dispose() { clearTimeout(this.timer); }

  /** One comparison at a time per folder: files changed meanwhile, it is made again. */
  private load(folder: string): Promise<void> {
    const pending = this.running.get(folder);
    if (pending) { return pending; }
    const job = (async () => {
      let generation: number;
      do {
        generation = this.generation;
        const got = await this.compare(folder);
        this.cache.set(folder, got);
        if ('sections' in got) { this.last.set(folder, { comparison: got, texts: texts(folder, got) }); } else { this.last.delete(folder); }
      } while (generation !== this.generation);
    })().finally(() => { this.running.delete(folder); this.compared.fire(); });
    this.running.set(folder, job);
    return job;
  }

  private compare(folder: string): Promise<Comparison | Problem> {
    const base = this.base();
    const specs = this.specs(folder);
    const run = this.runner(['diff', ...(base ? [base] : []), '--json', '--work', '--repo', folder,
      ...(specs ? ['--spec-root', specs] : [])]);
    if (!run) {
      return Promise.resolve({ kind: 'message', text: MISSING, icon: 'warning',
        tooltip: `This view shows what the diloom command reads, and it is not installed. Click to install it, or run \`${INSTALL}\`: it is then found by itself.`,
        command: INSTALL_IT });
    }
    const started = Date.now();
    return new Promise(resolve => {
      cp.execFile(run.command, run.args, { cwd: folder, maxBuffer: 64 << 20, timeout: 300_000 }, (err, out, errOut) => {
        this.took = Date.now() - started;
        if (err) { return resolve(problem(errOut || err.message, base)); }
        try {
          const got = JSON.parse(out) as Comparison;
          resolve(Array.isArray(got.sections) ? got : TOO_OLD);
        } catch (e) { resolve(problem((e as Error).message)); }
      });
    });
  }

  private say() {
    const got = this.folders().map(f => this.cache.get(f)).filter((c): c is Comparison => !!c && 'sections' in c);
    const base = this.base();
    const alerts = got.flatMap(c => c.sections).filter(s => s.tone === 'alert').reduce((n, s) => n + s.count, 0);
    this.tell({
      message: got.length === 1 && this.folders().length === 1 ? got[0].headline : undefined,
      description: this.outdated ? 'out of date: refresh' : !got.length ? undefined : base ? `since ${base}` : 'on this branch',
      badge: alerts ? { value: alerts,
        tooltip: `${alerts} change${alerts === 1 ? ' lets' : 's let'} more people in: see Changes` } : undefined,
    });
  }

  async getChildren(item?: ChangeItem): Promise<ChangeItem[]> {
    if (!item) {
      const folders = this.folders();
      await Promise.all(folders.filter(f => !this.cache.has(f)).map(f => this.load(f)));
      this.say();
      return folders.length === 1 ? this.of(folders[0]) : folders.map(folder => ({ kind: 'folder', folder }));
    }
    switch (item.kind) {
      case 'folder': return this.of(item.folder);
      case 'section': return item.section.entries.map(change => ({ kind: 'change', folder: item.folder, section: item.section, change }));
      case 'change': return item.change.routes.map(route => ({ kind: 'route', folder: item.folder, change: item.change, route }));
      default: return [];
    }
  }

  private of(folder: string): ChangeItem[] {
    const got = this.cache.get(folder);
    if (!got) { return []; }
    if ('kind' in got) { return [got]; }
    return got.sections.map(section => ({ kind: 'section', folder, section }));
  }

  private comparison(folder: string): Comparison | undefined {
    const got = this.cache.get(folder);
    return got && 'sections' in got ? got : undefined;
  }

  getTreeItem(item: ChangeItem): vscode.TreeItem {
    const C = vscode.TreeItemCollapsibleState;
    switch (item.kind) {
      case 'folder': {
        const t = new vscode.TreeItem(path.basename(item.folder), C.Expanded);
        t.description = this.comparison(item.folder)?.headline;
        t.tooltip = t.description;
        t.iconPath = new vscode.ThemeIcon('repo');
        return t;
      }
      case 'message': {
        const t = new vscode.TreeItem(item.text);
        t.iconPath = new vscode.ThemeIcon(item.icon ?? 'info');
        t.tooltip = item.tooltip;
        t.command = item.command;
        return t;
      }
      case 'section': {
        const s = item.section;
        const t = new vscode.TreeItem(s.title, s.tone ? C.Expanded : C.Collapsed);   // what matters is open
        t.id = `${item.folder}:${s.kind}`;
        t.description = String(s.count);
        t.iconPath = new vscode.ThemeIcon(ICONS[s.kind] ?? 'law', s.tone ? new vscode.ThemeColor(COLORS[s.tone]) : undefined);
        t.tooltip = s.note ? s.note : /^(opened|unsure|changed)$/.test(s.kind) ? this.comparison(item.folder)?.note : undefined;
        return t;
      }
      case 'change': {
        const c = item.change;
        const t = new vscode.TreeItem(c.label, c.routes.length > 1 ? C.Collapsed : C.None);
        t.description = c.detail || (c.routes.length === 1 ? c.routes[0].label : c.routes.length ? `${c.routes.length} routes`
          : c.was ? `was: ${c.was}` : '');
        t.tooltip = [c.label, c.detail, c.was && `was: ${c.was}`, c.file && (c.routes.length > 1 ? '' : where(c))]
          .filter(Boolean).join('\n');
        if (c.requirement && c.spec) {
          t.command = { command: 'diloom.showRequirement', title: 'Show requirement', arguments: [c.spec, c.requirement] };
          t.contextValue = 'change-requirement';
        } else if (c.routes.length < 2 || item.section.kind === 'work-tested') { this.opens(t, item.folder, c, c.gone); }
        if (c.accepted) { t.contextValue = 'change-accepted'; } else if (alertsOf(item).length) { t.contextValue = c.alert ? 'change-alert' : 'change-alerts'; }
        return t;
      }
      case 'route': {
        const t = new vscode.TreeItem(item.route.label);
        t.description = path.basename(item.route.file);
        t.tooltip = `${item.route.label}\n${where(item.route)}`;
        this.opens(t, item.folder, item.route, item.route.gone ?? item.change.gone);
        if (item.route.alert) { t.contextValue = 'change-alert'; }
        return t;
      }
    }
  }

  private opens(t: vscode.TreeItem, folder: string, at: { file: string; line: number }, gone: boolean) {
    const c = this.comparison(folder);
    if (!c || !at.file) { return; }
    t.command = gone
      ? { command: 'vscode.open', title: 'Open as it was', arguments: [this.before(c, at.file)] }
      : { command: 'diloom.openLocation', title: 'Open', arguments: [onDisk(folder, c.top, at.file), at.line] };
    t.contextValue = gone ? 'change-gone' : 'change';
  }

  private before(c: Comparison, file: string): vscode.Uri {
    return vscode.Uri.from({ scheme: 'diloom-base', path: '/' + file,
      query: new URLSearchParams({ repo: c.top, sha: c.base, file }).toString() });
  }

  /** The tests that exercise the changes: one entry per folder that has some. */
  toRun(): { top: string; tests: string; command: string }[] {
    return this.folders().map(f => this.comparison(f)).filter((c): c is Comparison => !!c?.run?.tests)
      .map(c => ({ top: c.top, ...c.run! }));
  }

  /** vscode.changes.011: these alerts are meant. The reason is asked, diloom keeps it in the repository. */
  async accept(item?: ChangeItem) {
    const alerts = alertsOf(item);
    if (!alerts.length || !item || !('folder' in item)) { return; }
    const what = alerts.length === 1 ? alerts[0].label : `these ${alerts.length} routes`;
    const why = (await vscode.window.showInputBox({ title: `Why is it meant? ${what}`, ignoreFocusOut: true,
      prompt: 'Kept with your name in .diloom-accepted.yml, for your team and the change request.', placeHolder: 'The page is public since…',
      validateInput: v => v.trim() ? v.trim().length > 300 ? 'At most 300 characters' : undefined : 'A reason is needed' }))?.trim();
    if (!why) { return; }
    await this.answer(item.folder, [...alerts.map(a => `--accept=${a.alert}`), `--reason=${why}`],
      `${what} ${alerts.length === 1 ? 'is' : 'are'} accepted. Commit .diloom-accepted.yml with your change.`);
  }

  /** An alert accepted is one again. */
  async withdraw(item?: ChangeItem) {
    if (item?.kind !== 'change' || !item.change.accepted) { return; }
    await this.answer(item.folder, [`--withdraw=${item.change.accepted}`], `${item.change.label} is an alert again.`);
  }

  private async answer(folder: string, args: string[], done: string) {
    const base = this.base();
    const run = this.runner(['diff', ...(base ? [base] : []), '--repo', folder, ...args]);
    if (!run) { return; }
    const error = await vscode.window.withProgress({ location: { viewId: 'diloom.changes' } }, () => new Promise<string>(resolve => {
      cp.execFile(run.command, run.args, { cwd: folder, timeout: 300_000 }, (err, out, errOut) => resolve(err ? reason(err, out, errOut) : ''));
    }));
    if (error) { fail(`your answer was not kept: ${sentence(error)}`); return; }
    this.refresh();
    info(done);
  }

  /** vscode.changes.012: the alert handed to the coding assistant, with where to look. */
  async ask(item?: ChangeItem) {
    const alerts = alertsOf(item);
    if (!alerts.length || (item?.kind !== 'change' && item?.kind !== 'route')) { return; }
    const c = this.comparison(item.folder) ?? this.last.get(item.folder)?.comparison;
    if (c) { await sendToAssistant(alertPrompt(c, item.change, alerts)); }
  }

  /** The file of a line, before and after. */
  async diff(item?: ChangeItem) {
    if (item?.kind !== 'change' && item?.kind !== 'route') { return; }
    const c = this.comparison(item.folder) ?? this.last.get(item.folder)?.comparison;
    const file = item.kind === 'route' ? item.route.file : item.change.file;
    if (!c || !file) { return; }
    const line = item.kind === 'route' ? item.route.line : item.change.line;
    const at = new vscode.Position(Math.max(line - 1, 0), 0);
    await vscode.commands.executeCommand('vscode.diff', this.before(c, file), vscode.Uri.file(onDisk(item.folder, c.top, file)),
      `${path.basename(file)} (before ↔ now)`, line > 1 ? { selection: new vscode.Range(at, at) } : undefined);
  }
}

/** What a line lets one answer: its own alert, or those of the routes it groups. */
function alertsOf(item?: ChangeItem): ChangedRoute[] {
  const all = item?.kind === 'route' ? [item.route] : item?.kind === 'change' ? [item.change, ...item.change.routes] : [];
  return all.filter(a => a.alert);
}

const MOST = 20;

/** The request for an alert: what was seen, where, and to look before touching anything. */
export function alertPrompt(c: Comparison, change: Change, alerts: ChangedRoute[]): string {
  const files = [...new Set(alerts.map(a => a.file).filter(Boolean))];
  return [
    'diloom compared my work in progress with an earlier version, and says that this may let more people in:',
    '',
    ...alerts.slice(0, MOST).map(a => `- ${a.label}${a.file ? ` (${where(a)})` : ''}`),
    ...(alerts.length > MOST ? [`- and ${alerts.length - MOST} more`] : []),
    '',
    ...(change.detail ? [`What changed: ${change.detail}`] : []),
    ...(change.was ? [`Before: ${change.was}`] : []),
    ...(files.length ? [`The code before: \`git show ${c.base}:${files[0]}\`${files.length > 1 ? ', and the other files the same way' : ''}`] : []),
    '',
    'diloom reads what the framework declares, not what a handler checks in its own code, and it can be wrong. First read the code and ' +
    'tell me who can reach this now, and what still checks them, quoting the lines. If nothing does, propose the smallest change that ' +
    'puts the check back, and a test that fails without it; show me the plan before editing. If it looks meant, tell me why: ' +
    'accepting the alert is my decision, do not edit `.diloom-accepted.yml`.',
  ].join('\n');
}

/**
 * The command that runs some tests: the one of the settings, `{tests}` replaced, else diloom's own guess.
 * `{modules}` are the addons of Odoo test tags: most Odoo tests only run when their addon is updated.
 */
export function testCommand(run: { tests: string; command: string }, setting: string): string {
  if (!setting.trim()) { return run.command; }
  const modules = [...new Set(run.tests.split(',').map(t => /^\/([^:/]+)/.exec(t.trim())?.[1]).filter(m => m))].join(',');
  const line = setting.trim().split('{modules}').join(modules);
  return line.includes('{tests}') ? line.split('{tests}').join(run.tests) : `${line} ${run.tests}`;
}

/** A file of the repository by the path the workspace knows: git resolves the links of its own
 *  (a folder opened through one), and a file opened by another path is outside the workspace. */
export function onDisk(folder: string, top: string, file: string): string {
  const full = path.join(top, file);
  try {
    const inside = path.relative(fs.realpathSync(folder), path.join(fs.realpathSync(top), file));
    return inside.startsWith('..') || path.isAbsolute(inside) ? full : path.join(folder, inside);
  } catch { return full; }
}

/** The files that hold what a comparison says, as they are on disk. */
function texts(folder: string, c: Comparison): Map<string, string[]> {
  const files = new Set(c.sections.flatMap(s => s.entries).flatMap(e => [e, ...e.routes])
    .filter(e => e.file && !e.gone).map(e => onDisk(folder, c.top, e.file)));
  return new Map([...files].flatMap(f => {
    try { return [[f, linesOf(fs.readFileSync(f, 'utf8').replace(/^\uFEFF/, ''))] as [string, string[]]]; } catch { return []; }
  }));
}

export function linesOf(text: string): string[] { return text.split(/\r\n|\r|\n/); }

function where(at: { file: string; line: number }): string { return at.line > 1 ? `${at.file}:${at.line}` : at.file; }

/** The version to compare with: undefined when dismissed, '' for the start of the branch. */
export async function pickBase(folder: string | undefined): Promise<string | undefined> {
  const names = await new Promise<string[]>(resolve => {
    if (!folder) { return resolve([]); }
    cp.execFile('git', ['for-each-ref', '--sort=-committerdate', '--count=30', '--format=%(refname:short)',
      'refs/heads', 'refs/remotes', 'refs/tags'], { cwd: folder },
      (err, out) => resolve(err ? [] : out.split('\n').filter(n => n && !n.endsWith('/HEAD'))));
  });
  type Choice = vscode.QuickPickItem & { base?: string };
  const pick = await vscode.window.showQuickPick<Choice>([
    { label: '$(git-branch) The start of this branch', description: 'everything it does, committed or not', base: '' },
    { label: '$(git-commit) The last commit', description: 'what is not committed yet', base: 'HEAD' },
    ...names.map(n => ({ label: n, base: n })),
    { label: '$(edit) Another version…', description: 'a commit, HEAD~3' },
  ], { placeHolder: 'Compare my files with' });
  if (!pick) { return undefined; }
  if (pick.base !== undefined) { return pick.base; }
  return (await vscode.window.showInputBox({ prompt: 'A commit, a tag or a branch', value: 'HEAD~1' }))?.trim() || undefined;
}
