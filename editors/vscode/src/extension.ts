// diloom for VS Code and its forks (Cursor, Windsurf, VSCodium). The language features
// come from the diloom CLI (`diloom lsp`, one server per spec project); the side bar,
// status bar and requirement sheet read openspec/graph.json directly. The extension itself
// calls no server; extracting, checking drift, drafting journeys and building tickets hand
// code to the assistant the user chose, when they ask for it.
import * as cp from 'child_process';
import * as crypto from 'crypto';
import * as fs from 'fs';
import * as os from 'os';
import * as path from 'path';
import * as vscode from 'vscode';
import { LanguageClient, LanguageClientOptions, ServerOptions } from 'vscode-languageclient/node';
import { GNode, isSuspect } from './graph';
import { openDocs, reportProblem } from './help';
import { RequirementPanel } from './panel';
import { configPath, discoverProjects, hasSpecs, linkSpecRoot, Project } from './projects';
import { BuildItem, BuildsTree } from './builds';
import { ChangeItem, ChangesTree, pickBase, READ, testCommand } from './changes';
import { ChangeLenses } from './lenses';
import { install, ownBin } from './install';
import { JourneyItem, JourneysTree } from './journeys';
import { buildDriftPrompt, sendToAssistant } from './prompts';
import { revealAt } from './reveal';
import { ask, count, fail, info, INSTALL, reason, short, warn } from './say';
import { firstUnit, sameCode, setUpSpecs } from './setup';
import { ProductInfo, SpecItem, tokens, UnitInfo, UnitsTree } from './units';
import { FileTree, Item, Model, StatusBar, SuspectTree } from './views';

const LANGUAGES = ['python', 'php', 'typescript', 'typescriptreact', 'javascript', 'javascriptreact', 'xml'];
const clients = new Map<string, LanguageClient>();   // by spec root
let warnedMissing = false;
let own = '';        // where the extension installs the command when neither uv nor pipx is there (install.ts)

/** A file, not a folder: a folder named diloom (a checkout, the package) is no command. */
function isFile(p: string): boolean {
  try { return fs.statSync(p).isFile(); } catch { return false; }
}

/** Where Homebrew and installers for every user put commands. */
export const SHARED = ['/opt/homebrew/bin', '/usr/local/bin'];

// Editors started from the Dock or a launcher do not get the shell PATH, so a
// bare `diloom` is also looked for where pip, pipx and uv put user commands.
function findCommand(command: string): string | undefined {
  if (command.includes('/') || command.includes('\\')) {
    return isFile(command) ? command : undefined;
  }
  return everywhere(command)[0];
}

/** The files a command name stands for, the first one being the one that runs. */
function everywhere(command: string): string[] {
  const home = os.homedir();
  const names = process.platform === 'win32' ? [command + '.exe', command + '.cmd', command] : [command];
  const dirs = [
    ...(process.env.PATH || '').split(path.delimiter),
    path.join(home, '.local', 'bin'),
    ...SHARED,
    ...(command === 'diloom' && own ? [ownBin(own)] : []),
  ];
  return dirs.filter(Boolean).flatMap(dir => names.map(name => path.join(dir, name))).filter(isFile);
}

/** Claude Code, where diloom itself looks for it. */
function hasClaude(): boolean {
  return findCommand('claude') !== undefined || isFile(path.join(os.homedir(), '.claude', 'local', 'claude'));
}

function setPath(): string { return (vscode.workspace.getConfiguration('diloom').get<string>('path') || 'diloom').trim(); }

function cli() {
  const setting = setPath();
  // a full path may hold spaces (Program Files, a folder with a space): taken whole when it exists
  if (isFile(setting)) { return { command: setting, found: true, prefix: [] as string[] }; }
  const parts = setting.split(/\s+/).filter(Boolean);
  const found = findCommand(parts[0]);
  return { command: found ?? parts[0], found: found !== undefined, prefix: parts.slice(1) };
}

function cliArgs(p: Project, args: string[]): string[] {
  return [...cli().prefix, ...args, '--repo', p.codeRoot, '--spec-root', p.specRoot];
}

/** One argument for the shell the terminal runs: quoted so that nothing in it
 *  (a path, a unit or journey id) is ever read by the shell. */
export function quoteArg(a: string, win = process.platform === 'win32'): string {
  if (/^[\w@%+=:,./\\-]+$/.test(a) && !(win && a.includes('%'))) { return a; }
  if (win) { return `"${a.replace(/"/g, '""').replace(/%/g, '"^%"')}"`; }
  return `'${a.replace(/'/g, `'\\''`)}'`;
}

function commandLine(p: Project, args: string[]): string {
  return [cli().command, ...cliArgs(p, args)].map(a => quoteArg(a)).join(' ');
}

function glob(dir: string, rest: string): string {
  return dir.split(path.sep).join('/').replace(/[[\]{}*?]/g, '[$&]') + '/' + rest;
}

/** The command is not there: how to get it, or where it is. True once the user chose its file. */
async function commandMissing(): Promise<boolean> {
  const set = setPath();
  const first = set === 'diloom' ? 'Install' : 'How to Install';
  const choose = 'Choose the File…';
  const help = 'Troubleshooting';
  const choice = await warn((set === 'diloom' ? 'the command that reads your code is not installed. '
    : `the command that reads your code is not at ${set}, where the setting diloom.path says. `) +
    `Install it ${set === 'diloom' ? 'here, or ' : ''}with \`${INSTALL}\`: it is then found by itself.`, first, choose, help);
  if (choice === 'Install') { await vscode.commands.executeCommand('diloom.install'); return cli().found; }
  if (choice === first) { await vscode.commands.executeCommand('diloom.firstSteps'); }
  if (choice === help) { await openDocs('troubleshooting/#diloom-command-not-found'); }
  if (choice !== choose) { return false; }
  const picked = await vscode.window.showOpenDialog({ canSelectFiles: true, canSelectFolders: false, canSelectMany: false,
    openLabel: 'Use This File', title: 'The diloom command' });
  if (!picked?.length) { return false; }
  await vscode.workspace.getConfiguration('diloom').update('path', picked[0].fsPath, vscode.ConfigurationTarget.Global);
  return cli().found;
}

let warnedServer = false;
let session = 0;      // one more each time the servers are all stopped

/** Whether the language server can start: without its packages the client would only say, three
 *  times, that a connection was closed. A diloom too old to answer is let through. */
function serverReady(p: Project): Promise<boolean> {
  const c = cli();
  return new Promise(resolve => cp.execFile(c.command, [...c.prefix, 'lsp', '--check'], { cwd: p.codeRoot, timeout: 20_000 },
    (err, _out, errOut) => {
      if (!err || !/packages of the editor features are missing/.test(errOut)) { return resolve(true); }
      if (!warnedServer) {
        warnedServer = true;
        info(`requirements are not shown in the code itself (hovers, links): diloom was installed without its editor packages. Run \`${INSTALL}\` to add them. ` +
          'Everything else works.');
      }
      resolve(false);
    }));
}

async function startClient(p: Project) {
  const c = cli();
  if (!c.found) {
    if (!warnedMissing) { warnedMissing = true; commandMissing(); }
    return;
  }
  const mine = session;
  if (!await serverReady(p) || mine !== session) { return; }     // set up again meanwhile: another start is under way
  const serverOptions: ServerOptions = { command: c.command, args: cliArgs(p, ['lsp']), options: { cwd: p.codeRoot } };
  const clientOptions: LanguageClientOptions = {
    // Each server only sees the files of its own project.
    documentSelector: [
      ...LANGUAGES.map(language => ({ scheme: 'file', language, pattern: glob(p.codeRoot, '**') })),
      { scheme: 'file', pattern: glob(p.specRoot, 'openspec/specs/**/spec.md') },
      { scheme: 'file', pattern: glob(p.specRoot, 'openspec/journeys/*.md') },
    ],
  };
  const client = new LanguageClient(`diloom-${p.name}`, `diloom (${p.name})`, serverOptions, clientOptions);
  clients.set(p.specRoot, client);
  try {
    await client.start();
  } catch (err) {
    const details = 'Show Details';
    Promise.resolve(warn(`hovers and links are off in ${p.name}: its language server did not start (${reason(err as Error)}). ` +
      `Install its packages with \`${INSTALL}\`, then run "diloom: Restart the language server".`, details))
      .then(choice => { if (choice === details) { client.outputChannel?.show(); } });
  }
}

async function stopClient(p: Project) {
  const client = clients.get(p.specRoot);
  clients.delete(p.specRoot);
  if (client) { await client.stop().catch(() => undefined); }
}

async function stopAll() {
  session += 1;
  const all = [...clients.values()];
  clients.clear();
  await Promise.all(all.map(c => c.stop().catch(() => undefined)));
}

/** Runs diloom where the user can follow it: a task, whose panel keeps what was printed once it is
 *  over (a terminal closes with its command and takes the reason of a failure away). Resolves with
 *  the exit code, undefined when the task was stopped or could not start. */
async function runInTerminal(p: Project, title: string, args: string[], then?: string[], env?: Record<string, string>): Promise<number | undefined> {
  const line = commandLine(p, args) + (then ? ' && ' + commandLine(p, then) : '');
  const win = process.platform === 'win32';
  const task = new vscode.Task({ type: 'diloom', command: line }, vscode.TaskScope.Workspace, `${title} (${p.name})`, 'diloom',
    new vscode.ProcessExecution(win ? (process.env.ComSpec || 'cmd.exe') : '/bin/sh',
      win ? ['/d', '/s', '/c', `"${line}"`] : ['-c', line], { cwd: p.codeRoot, env }));
  task.presentationOptions = { reveal: vscode.TaskRevealKind.Always, panel: vscode.TaskPanelKind.Dedicated,
    echo: false, focus: false, clear: true, showReuseMessage: false };
  let running: vscode.TaskExecution | undefined;
  return new Promise(resolve => {
    // the end may be told before executeTask answers: matched by the command line, unique while it runs
    const mine = (e: { execution: vscode.TaskExecution }) => e.execution === running || e.execution.task.definition.command === line;
    const over = (code?: number) => { ends.forEach(d => d.dispose()); resolve(code); };
    const ends = [
      vscode.tasks.onDidEndTaskProcess(e => { if (mine(e)) { over(e.exitCode); } }),
      vscode.tasks.onDidEndTask(e => { if (mine(e)) { setTimeout(over, 500); } }),      // no process: never started
    ];
    vscode.tasks.executeTask(task).then(e => { running = e; }, e => { fail(`${title} did not start: ${reason(e)}.`); over(); });
  });
}

/** What a command run in a terminal says when it ends on an error: the terminal, still open, says why. */
function stopped(code: number | undefined, what: string): boolean {
  if (code) { fail(`${what} stopped on an error. The terminal below says why.`); }
  return code !== 0;
}

/** Runs diloom without a terminal; resolves with its output, rejects with its last error line. */
function runQuiet(p: Project, args: string[]): Promise<string> {
  const c = cli();
  return new Promise((resolve, reject) => {
    if (!c.found) { return reject(new Error('the diloom command is not installed')); }
    cp.execFile(c.command, cliArgs(p, args), { cwd: p.codeRoot, timeout: 120_000 }, (err, out, errOut) => {
      if (err) { return reject(new Error(reason(err, out, errOut))); }
      resolve(out);
    });
  });
}

/** Opens the site at a page: file URLs lose their #fragment when handed to the browser,
 *  so go through a one-line redirect page in the temp folder. */
async function openSiteAt(p: Project, fragment: string): Promise<boolean> {
  const site = path.join(p.specRoot, 'public', 'index.html');
  if (!fs.existsSync(site)) { return false; }
  const target = vscode.Uri.file(site).with({ fragment }).toString();
  const hop = path.join(os.tmpdir(), `diloom-open-${process.pid}.html`);
  fs.writeFileSync(hop, `<!doctype html><meta http-equiv="refresh" content="0;url=${target.replace(/"/g, '&quot;')}">`);
  await vscode.env.openExternal(vscode.Uri.file(hop));
  return true;
}

function kilo(n: number): string {
  return n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `${Math.round(n / 1e3)}k` : `${n}`;
}

/** The code folder to set up or link: the only workspace folder, else ask. */
async function pickCodeFolder(): Promise<string | undefined> {
  const folders = vscode.workspace.workspaceFolders?.map(f => f.uri.fsPath) ?? [];
  if (!folders.length) {
    const open = 'Open Folder';
    if (await info('open the folder of your code first.', open) === open) { await vscode.commands.executeCommand('vscode.openFolder'); }
    return undefined;
  }
  if (folders.length === 1) { return folders[0]; }
  const pick = await vscode.window.showQuickPick(folders.map(f => ({ label: path.basename(f), description: f, f })),
    { placeHolder: 'Which folder?' });
  return pick?.f;
}

// Files with staged or unstaged changes, relative to the code root (empty outside git).
function gitChanged(root: string): Promise<Set<string>> {
  return new Promise(resolve => {
    cp.execFile('git', ['status', '--porcelain', '--no-renames', '-z', '--', '.'], { cwd: root, maxBuffer: 8 << 20 },
      (err, out) => {
        if (err) { return resolve(new Set()); }
        cp.execFile('git', ['rev-parse', '--show-prefix'], { cwd: root }, (err2, prefix) => {
          const pre = err2 ? '' : prefix.trim();
          resolve(new Set(out.split('\0').filter(Boolean).map(l => l.slice(3))
            .map(f => (pre && f.startsWith(pre) ? f.slice(pre.length) : f))));
        });
      });
  });
}

/** Paths staged in the git index of the code root (empty outside git). */
function gitStaged(root: string): Promise<string[]> {
  return new Promise(resolve => {
    cp.execFile('git', ['diff', '--cached', '--name-only', '--relative', '-z', '--', '.'], { cwd: root },
      (err, out) => resolve(err ? [] : out.split('\0').filter(Boolean)));
  });
}

/** A fingerprint of the staged diff: the drift check is due again when it changes. */
function stagedFingerprint(root: string): Promise<string> {
  return new Promise(resolve => {
    cp.execFile('git', ['diff', '--cached', '--relative', '--', '.'], { cwd: root, maxBuffer: 64 << 20 },
      (err, out) => resolve(err ? '' : crypto.createHash('sha1').update(out).digest('hex')));
  });
}

/** Requirements whose code or tests sit in the staged files: the check's likely scope
 *  (by file; the CLI then narrows it to the changed symbols and drops cosmetic changes). */
async function stagedRequirements(p: Project): Promise<Set<string>> {
  const g = p.graph;
  const reqs = new Set<string>();
  if (!g) { return reqs; }
  for (const file of await gitStaged(p.codeRoot)) {
    for (const a of g.linkedArtifacts(path.join(p.codeRoot, file))) {
      for (const r of g.reqsByArtifact.get(a.id) ?? []) { reqs.add(r.id); }
    }
  }
  return reqs;
}

const stagedReport = (p: Project) => path.join(p.specRoot, '.diloom', 'drift-staged-report.md');
function writtenAt(file: string): number { try { return fs.statSync(file).mtimeMs; } catch { return 0; } }

/** Drift check of the staged changes in one go: diloom writes the judge requests, the coding
 *  assistant answers them and runs the collect step, which writes the report. When no
 *  requirement is touched, the report is opened straight away. */
async function checkDrift(p: Project, checked: (p: Project, fingerprint: string) => void, asked: (p: Project, fingerprint: string) => void) {
  if (!(await gitStaged(p.codeRoot)).length) {
    info('nothing is staged. Stage the changes to check in the Source Control view (or `git add`), then check again.');
    return;
  }
  const report = stagedReport(p);
  let pending: { request: string; answer: string }[] = [];
  let fingerprint = '';
  try {
    fingerprint = await stagedFingerprint(p.codeRoot);
    // The notification, plus the progress bar of the side bar (it animates the diloom icon).
    await vscode.window.withProgress({ location: { viewId: 'diloom.currentFile' } }, () =>
    vscode.window.withProgress(
      { location: vscode.ProgressLocation.Notification, title: 'diloom: comparing the staged changes with the specs…' },
      async () => {
        const out = await runQuiet(p, ['drift', '--staged', '--delegate', '--report', report]);
        // An earlier run may have left its own requests: only this run's count.
        if (!/request\(s\) written/.test(out)) { return; }
        const steps = JSON.parse(await runQuiet(p, ['next', '--json'])) as { step: string; pending: { request: string; answer: string }[] }[];
        pending = steps.find(s => s.step === 'drift-staged')?.pending ?? [];
      }));
  } catch (e) {
    fail(`the staged changes were not checked: ${(e as Error).message}.`);
    return;
  }
  if (!pending.length) {
    checked(p, fingerprint);
    await vscode.commands.executeCommand('markdown.showPreview', vscode.Uri.file(report));
    info('nothing to ask your assistant: no staged change touches what a requirement says, or it was already judged. The report is open.');
    return;
  }
  asked(p, fingerprint);       // checked once the assistant has answered, not before
  await sendToAssistant(buildDriftPrompt(p.specRoot, pending,
    commandLine(p, ['drift', '--collect', '--staged', '--report', report])));
}

/** `hold`: the focus is kept against the webview that asked (ms), see revealAt. */
async function openLocation(file: string, line?: number, column?: vscode.ViewColumn, hold?: number) {
  await revealAt(vscode, file, line, column, hold);
}

function activeFile(): string | undefined {
  const doc = vscode.window.activeTextEditor?.document;
  return doc?.uri.scheme === 'file' ? doc.uri.fsPath : undefined;
}

export async function activate(context: vscode.ExtensionContext) {
  own = path.join(context.globalStorageUri.fsPath, 'command');
  const model = new Model();

  /** The project of the active file; else the only one; else ask. */
  const pickProject = async (given?: Project): Promise<Project | undefined> => {
    if (given instanceof Project) { return given; }
    const own = model.projectOf(activeFile());
    if (own) { return own; }
    if (model.projects.length <= 1) { return model.projects[0]; }
    const pick = await vscode.window.showQuickPick(
      model.projects.map(p => ({ label: p.name, description: p.specRoot, p })), { placeHolder: 'Which project?' });
    return pick?.p;
  };

  const panel = new RequirementPanel(model, {
    rebuild: p => commandLine(p, ['graph']),
    changed: p => gitChanged(p.codeRoot),
  });
  const fileTree = new FileTree(model);
  const status = new StatusBar(model);
  const fileView = vscode.window.createTreeView('diloom.currentFile', { treeDataProvider: fileTree, showCollapseAll: true });
  const update = () => {
    const file = activeFile();
    fileTree.setFile(file);
    status.update(file);
    fileView.message = fileTree.message();
  };
  model.onDidChange(update);
  model.onDidChange(() => vscode.commands.executeCommand('setContext', 'diloom.hasRequirements',
    model.loaded.some(p => p.graph!.requirements.length > 0)));
  model.onDidChange(() => vscode.commands.executeCommand('setContext', 'diloom.hasSuspects',
    model.loaded.some(p => p.graph!.suspects.length > 0)));

  // Badge on the diloom icon: staged changes touch specified code and were not checked yet.
  const checkedKey = (p: Project) => `diloom.driftChecked:${p.specRoot}`;
  const markChecked = (p: Project, fingerprint: string) => {
    context.workspaceState.update(checkedKey(p), fingerprint);
    refreshBadge();
  };
  // Handed to the assistant: judged once its answers are collected, which writes the report again.
  const askedKey = (p: Project) => `diloom.driftAsked:${p.specRoot}`;
  type Asked = { fingerprint: string; report: number };
  const markAsked = (p: Project, fingerprint: string) => {
    context.workspaceState.update(askedKey(p), { fingerprint, report: writtenAt(stagedReport(p)) } as Asked);
    refreshBadge();
  };
  const readVerdicts = (p: Project) => {
    const asked = context.workspaceState.get<Asked>(askedKey(p));
    if (!asked || writtenAt(stagedReport(p)) <= asked.report) { return; }
    context.workspaceState.update(askedKey(p), undefined);
    context.workspaceState.update(checkedKey(p), asked.fingerprint);
    const open = 'Open the Report';
    Promise.resolve(info(`your assistant has judged the staged changes of ${p.name}.`, open)).then(choice => {
      if (choice === open) { vscode.commands.executeCommand('markdown.showPreview', vscode.Uri.file(stagedReport(p))); }
    });
  };
  let badgeTimer: NodeJS.Timeout | undefined;
  const refreshBadge = () => {
    clearTimeout(badgeTimer);
    badgeTimer = setTimeout(async () => {
      let n = 0;
      let waiting = true;
      for (const p of model.projects) {
        readVerdicts(p);
        const reqs = await stagedRequirements(p);
        const now = reqs.size ? await stagedFingerprint(p.codeRoot) : '';
        if (reqs.size && now !== context.workspaceState.get(checkedKey(p))) {
          n += reqs.size;
          waiting &&= context.workspaceState.get<Asked>(askedKey(p))?.fingerprint === now;
        }
      }
      fileView.badge = n ? {
        value: n,
        tooltip: `Staged changes touch the code of ${n} requirement${n === 1 ? '' : 's'}, ` +
          (waiting ? 'being judged by your assistant' : 'not checked yet: run Check staged changes against the specs'),
      } : undefined;
    }, 700);
  };
  model.onDidChange(refreshBadge);
  context.subscriptions.push(
    vscode.window.onDidChangeWindowState(w => { if (w.focused) { refreshBadge(); } }),
    vscode.workspace.onDidSaveTextDocument(refreshBadge),
  );
  // git add / reset done in the Source Control view or a terminal: the git extension sees the index change.
  const gitExt = vscode.extensions.getExtension('vscode.git');
  if (gitExt) {
    Promise.resolve(gitExt.isActive ? gitExt.exports : gitExt.activate()).then((ext: any) => {
      const api = ext?.getAPI?.(1);
      if (!api) { return; }
      const watch = (repo: any) => {
        let head = '';
        context.subscriptions.push(repo.state.onDidChange(() => {
          refreshBadge();
          const now = `${repo.state.HEAD?.name}@${repo.state.HEAD?.commit}`;   // a commit, another branch
          if (now !== head) { head ? changes.touched() : changes.retry(); }
          head = now;
        }));
      };
      api.repositories.forEach(watch);
      context.subscriptions.push(api.onDidOpenRepository((repo: any) => { watch(repo); changes.retry(); }));
      refreshBadge();
    }, () => undefined);
  }

  // Graph rebuilds reload the views and restart that project's server (it loads the graph once).
  const timers = new Map<string, NodeJS.Timeout>();
  const reload = (p: Project, restartServer: boolean) => {
    clearTimeout(timers.get(p.specRoot));
    timers.set(p.specRoot, setTimeout(async () => {
      model.reload(p);
      if (restartServer && clients.has(p.specRoot)) { await stopClient(p); await startClient(p); }
    }, 500));
  };
  let unitsView: vscode.TreeView<SpecItem> | undefined;
  const units = new UnitsTree(model, (p, args) => {
    const c = cli();
    return c.found ? { command: c.command, args: cliArgs(p, args) } : undefined;
  }, message => { if (unitsView) { unitsView.message = message; } });
  unitsView = vscode.window.createTreeView('diloom.units', { treeDataProvider: units, canSelectMany: true });
  const journeys = new JourneysTree(model, (p, args) => {
    const c = cli();
    return c.found ? { command: c.command, args: cliArgs(p, args) } : undefined;
  });
  const builds = new BuildsTree(model, (p, args) => {
    const c = cli();
    return c.found ? { command: c.command, args: cliArgs(p, args) } : undefined;
  });
  const output = vscode.window.createOutputChannel('diloom');

  // -- changes: what the work in progress does, in any git repository ----------------------
  const baseKey = 'diloom.changes.base';
  let changesView: vscode.TreeView<ChangeItem> | undefined;
  const changes = new ChangesTree(args => {
    const c = cli();
    return c.found ? { command: c.command, args: [...c.prefix, ...args] } : undefined;
  }, () => context.workspaceState.get<string>(baseKey) || undefined,
  said => {
    if (changesView) { Object.assign(changesView, said); }
    vscode.commands.executeCommand('setContext', 'diloom.hasTestsToRun', changes.toRun().length > 0);
  },
  folder => model.projects.find(p => p.codeRoot === folder && p.specRoot !== folder)?.specRoot);
  const runTests = async () => {
    const all = changes.toRun();
    if (!all.length) { info('no test was found for what you changed.'); return; }
    for (const run of all) {
      const line = testCommand(run, vscode.workspace.getConfiguration('diloom').get<string>('testCommand') ?? '');
      if (line) {
        const terminal = vscode.window.createTerminal({ name: 'diloom: tests of my changes', cwd: run.top });
        terminal.show(true);
        terminal.sendText(line);
        continue;
      }
      await vscode.env.clipboard.writeText(run.tests);
      const set = 'Set the Command';
      const choice = await info('the tests to run are copied: diloom does not know how this project runs its tests. ' +
        'Give the command once, with {tests} where they go.', set);
      if (choice === set) { await vscode.commands.executeCommand('workbench.action.openSettings', 'diloom.testCommand'); }
    }
  };
  changesView = vscode.window.createTreeView('diloom.changes', { treeDataProvider: changes, showCollapseAll: true });
  const compareWith = async () => {
    const base = await pickBase(vscode.workspace.workspaceFolders?.[0]?.uri.fsPath);
    if (base === undefined) { return; }
    await context.workspaceState.update(baseKey, base);
    changes.refresh();
  };

  // The command installed while the editor is open is found by itself, without a reload.
  let waiting: NodeJS.Timeout | undefined;
  const awaitCommand = () => {
    clearInterval(waiting);
    tellGuide();
    if (cli().found) { return; }
    waiting = setInterval(() => {
      if (installing || !cli().found) { return; }
      clearInterval(waiting);
      info('the command is found: the views now read your code.');
      setup();
    }, 3000);
    waiting.unref?.();
  };
  context.subscriptions.push({ dispose: () => clearInterval(waiting) });

  // What the guide ticks. VS Code loads a guide when it is first opened, and never ticks a step whose context was
  // already true then: each one is taken back before, and told again after.
  const tellGuide = async (opening = false) => {
    const done = {
      'diloom.done.command': cli().found,
      'diloom.done.changes': !!changesView?.visible,
      'diloom.done.project': model.projects.length > 0,
      'diloom.done.requirements': model.loaded.some(p => p.graph!.requirements.length > 0),
    };
    for (const [step, yes] of Object.entries(done)) { await vscode.commands.executeCommand('setContext', step, yes && !opening); }
  };
  model.onDidChange(() => tellGuide());
  const firstSteps = async () => {
    await tellGuide(true);
    await vscode.commands.executeCommand('workbench.action.openWalkthrough', `${context.extension.id}#first-steps`, false);
    await tellGuide();
  };

  let installing = false;
  const installCommand = async () => {
    if (installing) { return; }
    const now = cli();
    const mine = now.found && now.command.startsWith(ownBin(own));
    if (now.found && !mine) {
      info(`its command is already installed: ${short(now.command, os.homedir())}. To update it: \`uv tool upgrade diloom\`, or the way you installed it.`);
      return;
    }
    if (setPath() !== 'diloom') { await commandMissing(); return; }
    installing = true;
    try {
      const file = await install(everywhere, own, () => cli().found, output);
      if (file === undefined) { return; }
      if (file) { await vscode.workspace.getConfiguration('diloom').update('path', file, vscode.ConfigurationTarget.Global); }
      await setup();
      info('its command is installed: the views now read your code.');
    } finally { installing = false; }
  };

  let watchers: vscode.Disposable[] = [];
  const setup = async () => {
    watchers.forEach(w => w.dispose());
    await stopAll();
    model.setProjects(await discoverProjects());
    await vscode.commands.executeCommand('setContext', 'diloom.hasProject', model.projects.length > 0);
    changes.refresh();
    watchers = model.projects.map(p => {
      const w = vscode.workspace.createFileSystemWatcher(
        new vscode.RelativePattern(vscode.Uri.file(path.dirname(p.graphFile)), path.basename(p.graphFile)));
      w.onDidChange(() => reload(p, true));
      w.onDidCreate(() => reload(p, true));
      w.onDidDelete(() => reload(p, false));
      return w;
    });
    // A split rewrites the units, a product page moves them: refresh the Units view.
    watchers.push(...model.projects.map(p => {
      const w = vscode.workspace.createFileSystemWatcher(
        new vscode.RelativePattern(vscode.Uri.file(path.join(p.specRoot, 'openspec')), '{config.yaml,config.yml,products/*.md}'));
      w.onDidChange(() => { units.refresh(); journeys.refresh(); });
      w.onDidCreate(() => { units.refresh(); journeys.refresh(); });
      w.onDidDelete(() => { units.refresh(); journeys.refresh(); });
      return w;
    }));
    watchers.push(...model.projects.map(p => {
      const w = vscode.workspace.createFileSystemWatcher(
        new vscode.RelativePattern(vscode.Uri.file(path.join(p.specRoot, 'openspec', 'journeys')), '*.md'));
      w.onDidChange(() => journeys.refresh());
      w.onDidCreate(() => journeys.refresh());
      w.onDidDelete(() => journeys.refresh());
      return w;
    }));
    watchers.push(...model.projects.map(p => {      // the assistant collects its verdicts: the report is written again
      const w = vscode.workspace.createFileSystemWatcher(
        new vscode.RelativePattern(vscode.Uri.file(path.dirname(stagedReport(p))), path.basename(stagedReport(p))));
      w.onDidChange(refreshBadge);
      w.onDidCreate(refreshBadge);
      return w;
    }));
    builds.refresh();
    awaitCommand();
    Promise.all(model.projects.map(startClient));     // not waited for: nothing below needs it, and it may never answer
  };

  // -- first run: set up a project, or link the code to a specs folder ---------------
  const setUpProject = async () => {
    const done = await setUpSpecs({
      command: async () => (cli().found || await commandMissing()) ? cli() : undefined,
      folder: pickCodeFolder,
      taken: () => model.projects.map(p => p.codeRoot),
      output,
    });
    if (!done) { return; }
    await setup();
    vscode.commands.executeCommand('diloom.units.focus');
    const project = model.projects.find(p => p.specRoot === done.specRoot);
    if (project) { await nextStep(project); }
  };

  /** Once the specs are set up: the unit to start with, one click away. */
  const nextStep = async (project: Project) => {
    if (project.graph?.requirements.length) {
      info(`the specs of ${project.name} are open: ${count(project.graph.requirements.length, 'requirement')}.`);
      return;
    }
    await units.ensure(project);
    const all = units.units(project);
    const change = all.length ? 'Change the Units' : 'Name the Units';
    const first = firstUnit(all);
    const extract = first && `Extract ${first.unit}`;
    const choice = await (first
      ? info(`${project.name} is ready, with ${count(all.length, 'unit')} to describe. Start with ${first.unit} ` +
        `(${count(first.lines, 'line')}): a model writes its requirements, then you check them.`, extract!, change)
      : info(all.length ? `${project.name} is ready, with ${count(all.length, 'unit')} listed in the Specs view.`
        : `${project.name} is ready, but diloom found no unit to describe: name the folders of the code under \`units:\`.`, change));
    if (first && choice === extract) { await extractUnit({ kind: 'unit', project, info: first }); }
    if (choice === change) { openLocation(configPath(project.specRoot)); }
  };

  const linkProject = async () => {
    const code = await pickCodeFolder();
    if (!code) { return; }
    const name = path.basename(code);
    const apart = path.join(path.dirname(code), '_specs');
    const picked = await vscode.window.showOpenDialog({
      canSelectFolders: true, canSelectFiles: false, canSelectMany: false,
      defaultUri: vscode.Uri.file(fs.existsSync(apart) ? apart : path.dirname(code)),
      openLabel: 'Use These Specs', title: `Specs of ${name}: the folder that holds openspec/`,
    });
    if (!picked?.length) { return; }
    let specRoot = picked[0].fsPath;
    if (path.basename(specRoot) === 'openspec') { specRoot = path.dirname(specRoot); }
    if (!hasSpecs(specRoot)) {
      const again = 'Choose Another';
      if (await fail(`there are no specs in ${path.basename(specRoot)}. Choose the folder that holds openspec/, with its config.yaml.`,
        again) === again) { await linkProject(); }
      return;
    }
    if (!await sameCode(specRoot, code)) { return; }
    await linkSpecRoot(code, specRoot);
    await setup();
    info(`${name} now shows the specs of ${short(specRoot, os.homedir())}.`);
  };

  // -- products: create one, move units between them, open a product's map ---------------
  const askNewProduct = async (project: Project): Promise<string | undefined> => {
    const title = await vscode.window.showInputBox({
      prompt: 'Title of the new product', placeHolder: 'e.g. Reservation files',
      validateInput: v => v.trim() ? undefined : 'Give it a title' });
    if (!title) { return undefined; }
    try {
      const out = await runQuiet(project, ['product', 'new', title.trim()]);
      const written = /written (.+)$/m.exec(out)?.[1];
      if (!written) {
        fail(`the product was not created: ${reason(null, out)}.`);
        return undefined;
      }
      await openLocation(written, 1);
      return 'product.' + path.basename(written, '.md');
    } catch (e) {
      fail(`the product was not created: ${(e as Error).message}.`);
      return undefined;
    }
  };

  const newProduct = async (item?: SpecItem) => {
    const project = item?.project ?? await pickProject();
    if (!project) { return; }
    if (await askNewProduct(project)) { units.refresh(); }
  };

  const moveToProduct = async (item?: SpecItem, selected?: SpecItem[]) => {
    const picked = (selected?.length ? selected : item ? [item] : []).filter(i => i.kind === 'unit');
    const project = picked[0]?.project ?? await pickProject();
    if (!project) { return; }
    await units.ensure(project);
    let names = picked.filter(i => i.project === project).map(i => (i as unknown as { info: UnitInfo }).info.unit);
    if (!names.length) {
      const choice = await vscode.window.showQuickPick(
        units.units(project).map(u => ({ label: u.unit, description: u.product ?? 'no product' })),
        { canPickMany: true, placeHolder: 'Units to move' });
      names = (choice ?? []).map(c => c.label);
      if (!names.length) { return; }
    }
    type Choice = vscode.QuickPickItem & { id?: string | null };
    const products: ProductInfo[] = units.products(project);
    const choices: Choice[] = [
      ...products.map(pr => ({ label: '$(package) ' + pr.title, description: pr.id, id: pr.id })),
      { label: '$(add) New product…', id: undefined },
      { label: '$(circle-slash) No product', description: 'on no map', id: null },
    ];
    const choice = await vscode.window.showQuickPick(choices,
      { placeHolder: `Move ${names.length > 1 ? names.length + ' units' : names[0]} to…` });
    if (!choice) { return; }
    let target = choice.id;
    if (target === undefined) {
      target = await askNewProduct(project);
      if (!target) { return; }
    }
    try {
      await runQuiet(project, target ? ['product', 'assign', target, ...names] : ['product', 'assign', '--none', ...names]);
      units.refresh();
      const rebuild = 'Build the Site';
      const to = target ? `are now in ${products.find(x => x.id === target)?.title ?? target}` : 'are in no product now';
      const answer = await info(`${names.join(', ')} ${names.length === 1 ? to.replace(/^are/, 'is') : to}. ` +
        'The maps of the site show it once it is built again.', rebuild);
      if (answer === rebuild) { await vscode.commands.executeCommand('diloom.buildSite', project); }
    } catch (e) {
      fail(`${names.join(', ')} did not move: ${(e as Error).message}.`);
    }
  };

  const openProductMap = async (item?: SpecItem) => {
    if (item?.kind !== 'product' || !item.product) { return; }
    if (!await openSiteAt(item.project, `/graph?product=${encodeURIComponent(item.product.id)}`)) {
      await vscode.commands.executeCommand('diloom.openSite', item.project);
    }
  };

  // -- journeys: draft the missing ones with a model, or start one by hand -----------------
  const productOf = async (item?: JourneyItem): Promise<{ project: Project; id: string; title: string } | undefined> => {
    if (item?.kind === 'product' && item.product) {
      return { project: item.project, id: item.product.id, title: item.product.title };
    }
    const project = item?.project ?? await pickProject();
    if (!project) { return undefined; }
    const inv = await journeys.ensure(project);
    const pick = await vscode.window.showQuickPick((inv?.products ?? []).map(pr => ({
      label: pr.title, description: `${pr.met}/${pr.requirements} requirements met`, id: pr.id })),
      { placeHolder: 'Product' });
    return pick ? { project, id: pick.id, title: pick.label } : undefined;
  };

  const draftJourneys = async (item?: JourneyItem) => {
    const target = await productOf(item);
    if (!target) { return; }
    const { project, id, title } = target;
    const pr = (await journeys.ensure(project))?.products.find(x => x.id === id);
    if (pr && !pr.requirements) {
      warn(`${title} has no requirement yet, and a journey tells which ones it meets. Extract one of its units first, in the Specs view.`);
      return;
    }
    const now = 'Draft with Claude Code';
    const later = 'Ask My Assistant';
    const collect = 'Read Its Answer';
    const buttons = [...(hasClaude() ? [now] : []), later, collect];
    const choice = await ask(`Draft the missing journeys of ${title}?`,
      'A model reads its roles, requirements, existing journeys and what the code offers (routes, menus). ' +
      'The journeys you have are kept, and a requirement it makes up is refused.\n\n' +
      (buttons.includes(now) ? `${now}: runs in a terminal, on your own Claude Code.\n` : '') +
      `${later}: writes the request and hands it over; once answered, come back here and choose ${collect}.`, ...buttons);
    if (choice === now || choice === collect) {
      const code = await runInTerminal(project, 'diloom journeys',
        choice === now ? ['journeys', 'draft', id, '--run'] : ['journeys', 'draft', id, '--collect'], ['graph']);
      if (!stopped(code, `Drafting the journeys of ${title}`)) { journeys.refresh(); info(`the journeys of ${title} are in the Journeys view: check them.`); }
    } else if (choice === later) {
      const code = await runInTerminal(project, 'diloom journeys', ['journeys', 'draft', id, '--delegate']);
      if (!stopped(code, 'Writing the request')) {
        await sendToAssistant(`Answer the pending diloom requests (run \`${commandLine(project, ['next'])}\`), then tell me when they are all answered.`);
      }
    }
  };

  const newJourney = async (item?: JourneyItem) => {
    const target = await productOf(item);
    if (!target) { return; }
    const { project, id } = target;
    const inv = await journeys.ensure(project);
    const role = await vscode.window.showQuickPick((inv?.roles ?? []).map(r => ({
      label: r.title || r.id, description: r.id, detail: r.description, id: r.id })),
      { placeHolder: 'Who does it?' });
    if (!role) { return; }
    const title = await vscode.window.showInputBox({
      prompt: 'The task, as the user says it', placeHolder: 'e.g. Review a reservation file',
      validateInput: v => v.trim() ? undefined : 'Give it a title' });
    if (!title) { return; }
    try {
      const out = await runQuiet(project, ['journeys', 'new', id, role.id, title.trim()]);
      const written = /written (.+)$/m.exec(out)?.[1];
      if (written) { await openLocation(written, 1); }
      journeys.refresh();
    } catch (e) {
      fail(`the journey was not created: ${(e as Error).message}.`);
    }
  };

  // -- extraction of one unit -----------------------------------------------------------
  const extractUnit = async (item?: SpecItem) => {
    let project: Project | undefined;
    let unit: UnitInfo | undefined;
    if (item?.kind === 'unit') {
      ({ project, info: unit } = item);
    } else {
      await Promise.all(model.projects.map(p => units.ensure(p)));      // the view may not have been opened
      const choices = model.projects.flatMap(p => units.units(p).filter(u => !u.requirements && !u.split)
        .map(u => ({ label: u.unit, description: `${kilo(u.lines)} lines · ~${tokens(u)} tokens` +
          (model.projects.length > 1 ? ` · ${p.name}` : ''), p, u })));
      if (!choices.length) {
        info('every unit already has requirements, or is too big and has to be split first (see the Specs view).');
        return;
      }
      const pick = await vscode.window.showQuickPick(choices, { placeHolder: 'Unit to extract' });
      if (!pick) { return; }
      project = pick.p;
      unit = pick.u;
    }
    if (!project || !unit) { return; }
    if (unit.split) {
      const config = configPath(project.specRoot);
      let text = '';
      try { text = fs.readFileSync(config, 'utf8'); } catch { /* no config: Odoo profile */ }
      if (/^profile:\s*['"]?(laravel|nextjs)/m.test(text)) {
        openLocation(config);
        warn(`${unit.unit} is too big to be read at once (${unit.symbols} symbols). Split it into smaller units in this file, then extract them.`);
        return;
      }
      const split = 'Split It';
      const choice = await warn(`${unit.unit} is too big to be read at once (${unit.symbols} symbols). diloom can split it into parts ` +
        'that belong together, written in openspec/config.yaml for you to check.', split);
      if (choice === split && !stopped(await runInTerminal(project, 'diloom split', ['split', unit.unit, '--write']), `Splitting ${unit.unit}`)) {
        units.refresh();
        const review = 'Check the Parts';
        if (await info(`${unit.unit} is split: its parts are in the Specs view.`, review) === review) { openLocation(config); }
      }
      return;
    }
    const now = 'Extract with Claude Code';
    const later = 'Ask My Assistant';
    const claude = hasClaude();
    const choice = await ask(`Write the requirements of ${unit.unit}?`,
      `A model reads its code (${count(unit.files, 'file')}, ${count(unit.lines, 'line')}, about ${tokens(unit)} tokens) and writes ` +
      'what it does. You then check each requirement. This code is sent to the provider of the model.\n\n' +
      (claude ? `${now}: runs in a terminal, on your own Claude Code.\n` : '') +
      `${later}: writes the requests and hands them to the assistant you use.`, ...(claude ? [now, later] : [later]));
    if (choice === now) {
      const code = await runInTerminal(project, `diloom extract ${unit.unit}`, ['bundle', unit.unit, '--run'], undefined,
        { SPEC_LLM_PROVIDER: 'claude-code' });
      await extracted(project, unit, code);
    } else if (choice === later) {
      const code = await runInTerminal(project, `diloom extract ${unit.unit}`, ['bundle', unit.unit, '--delegate']);
      if (stopped(code, 'Writing the requests')) { return; }
      await sendToAssistant(`Answer the pending diloom requests (run \`${commandLine(project, ['next'])}\`), then run ` +
        `\`${commandLine(project, ['bundle', unit.unit, '--collect'])}\` until nothing is pending, then \`${commandLine(project, ['graph'])}\`.`);
    }
  };

  /** An extraction is over: what it wrote, and the first thing to read. */
  const extracted = async (project: Project, unit: UnitInfo, code: number | undefined) => {
    if (code === undefined) { return; }       // stopped by the user
    if (code) {
      const again = 'Extract Again';
      if (await fail(`the extraction of ${unit.unit} stopped before its end: the terminal below says why. What was written is kept.`,
        again) === again) { await extractUnit({ kind: 'unit', project, info: unit }); }
      return;
    }
    try {
      await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title: `diloom: checking the requirements of ${unit.unit}…` },
        () => runQuiet(project, ['graph']));
    } catch (e) {
      const fix = 'Ask My Assistant', see = 'See the Errors';
      const choice = await fail(`the requirements of ${unit.unit} are written, but cannot be shown before they are corrected: ${(e as Error).message}.`, fix, see);
      if (choice === see) { await vscode.commands.executeCommand('diloom.rebuild', project); }
      if (choice === fix) {
        await sendToAssistant(`Run \`${commandLine(project, ['graph'])}\`. It refuses the requirements just written in ` +
          `${path.join(project.specRoot, 'openspec', 'specs', unit.unit)}. Correct each line that starts with ERROR in the specs, not in the code, ` +
          'and run it again until there are none.');
      }
      return;
    }
    model.reload(project);
    const written = project.graph?.requirements.filter(r => r.module === unit.unit) ?? [];
    if (!written.length) {
      warn(`no requirement was written for ${unit.unit}: the terminal below says what was read.`);
      return;
    }
    const doubts = written.filter(isSuspect).length;
    const read = 'Read Them';
    const choice = await info(`${count(written.length, 'requirement')} written for ${unit.unit}` +
      (doubts ? `, ${doubts} with something to check in the code.` : '. Check that they say what the code should do.'), read);
    if (choice === read) { panel.show(project.specRoot, (written.find(isSuspect) ?? written[0]).id); }
  };

  context.subscriptions.push(
    status,
    fileView,
    changesView,
    changes,
    vscode.commands.registerCommand('diloom.changes.refresh', () => changes.refresh()),
    vscode.commands.registerCommand('diloom.changes.runTests', () => runTests()),
    vscode.commands.registerCommand('diloom.changes.base', () => compareWith()),
    vscode.commands.registerCommand('diloom.changes.diff', (item?: ChangeItem) => changes.diff(item)),
    vscode.commands.registerCommand('diloom.changes.accept', (item?: ChangeItem) => changes.accept(item)),
    vscode.commands.registerCommand('diloom.changes.withdraw', (item?: ChangeItem) => changes.withdraw(item)),
    vscode.commands.registerCommand('diloom.changes.ask', (item?: ChangeItem) => changes.ask(item)),
    { dispose: () => watchers.forEach(w => w.dispose()) },
    vscode.window.registerTreeDataProvider('diloom.suspects', new SuspectTree(model)),
    unitsView,
    vscode.window.registerTreeDataProvider('diloom.journeys', journeys),
    vscode.window.registerTreeDataProvider('diloom.builds', builds),
    builds,
    vscode.commands.registerCommand('diloom.builds.refresh', () => builds.refresh()),
    vscode.commands.registerCommand('diloom.builds.build', (item?: BuildItem) => builds.build(item)),
    vscode.commands.registerCommand('diloom.builds.review', (item?: BuildItem) => builds.review(item)),
    vscode.commands.registerCommand('diloom.builds.submit', (item?: BuildItem) => builds.submit(item)),
    vscode.commands.registerCommand('diloom.builds.discard', (item?: BuildItem) => builds.discard(item)),
    vscode.commands.registerCommand('diloom.builds.mergeBase', (item?: BuildItem) => builds.mergeBase(item)),
    vscode.commands.registerCommand('diloom.builds.openTicket', (item?: BuildItem) => builds.openTicket(item)),
    vscode.commands.registerCommand('diloom.builds.openChange', (item?: BuildItem) => builds.openChange(item)),
    vscode.commands.registerCommand('diloom.builds.showLog', () => builds.showLog()),
    vscode.commands.registerCommand('diloom.builds.autoOn', () => builds.setAuto(true)),
    vscode.commands.registerCommand('diloom.builds.autoOff', () => builds.setAuto(false)),
    output,
    vscode.window.onDidChangeActiveTextEditor(update),
    vscode.workspace.onDidChangeWorkspaceFolders(() => setup()),
    vscode.workspace.onDidChangeConfiguration(e => {
      if (['diloom.specRoot', 'diloom.path', 'diloom.projects'].some(k => e.affectsConfiguration(k))) { setup(); }
    }),
    vscode.commands.registerCommand('diloom.refreshViews', () => setup()),
    vscode.commands.registerCommand('diloom.setup', () => setUpProject()),
    vscode.commands.registerCommand('diloom.firstSteps', () => firstSteps()),
    vscode.commands.registerCommand('diloom.install', () => installCommand()),
    vscode.commands.registerCommand('diloom.openDocs', () => openDocs()),
    vscode.commands.registerCommand('diloom.reportProblem', () => reportProblem(context.extension.packageJSON.version, cli())),
    vscode.commands.registerCommand('diloom.linkSpecs', () => linkProject()),
    vscode.commands.registerCommand('diloom.extractUnit', (item?: SpecItem) => extractUnit(item)),
    vscode.commands.registerCommand('diloom.refreshUnits', () => units.refresh()),
    vscode.commands.registerCommand('diloom.newProduct', (item?: SpecItem) => newProduct(item)),
    vscode.commands.registerCommand('diloom.moveToProduct',
      (item?: SpecItem, selected?: SpecItem[]) => moveToProduct(item, selected)),
    vscode.commands.registerCommand('diloom.openProductMap', (item?: SpecItem) => openProductMap(item)),
    vscode.commands.registerCommand('diloom.draftJourneys', (item?: JourneyItem) => draftJourneys(item)),
    vscode.commands.registerCommand('diloom.newJourney', (item?: JourneyItem) => newJourney(item)),
    vscode.commands.registerCommand('diloom.refreshJourneys', () => journeys.refresh()),
    vscode.commands.registerCommand('diloom.openLocation',
      (file: string, line?: number, column?: vscode.ViewColumn, hold?: number) => openLocation(file, line, column, hold)),
    vscode.commands.registerCommand('diloom.showRequirement',
      (spec: string, id: string, ctx?: string) => panel.show(spec, id, ctx)),
    vscode.commands.registerCommand('diloom.openSpec', (item?: Item) => {
      const loc = item && 'node' in item ? item.project.graph?.location(item.node) : undefined;
      if (loc) { openLocation(loc.file, loc.line); }
    }),
    vscode.commands.registerCommand('diloom.findRequirement', async () => {
      const loaded = model.loaded;
      if (!loaded.length) { info(model.error ?? 'no specs are open.'); return; }
      const icon = (r: GNode) => r.status === 'contradictory' ? '$(error)'
        : isSuspect(r) ? '$(warning)' : r.status === 'confirmed' ? '$(pass)' : '$(circle-outline)';
      const pick = await vscode.window.showQuickPick(loaded.flatMap(p => p.graph!.requirements.map(r => ({
        label: `${icon(r)} ${r.title ?? r.id}`,
        description: loaded.length > 1 ? `${r.id} · ${p.name}` : r.id,
        detail: r.statement, spec: p.specRoot, id: r.id,
      }))), { placeHolder: 'Find a requirement by its words or its id', matchOnDescription: true, matchOnDetail: true });
      if (pick) { panel.show(pick.spec, pick.id); }
    }),
    // Code lenses of a language server point at the spec line of the symbol's first
    // requirement: show its sheet, with the symbol's other requirements as tabs.
    vscode.commands.registerCommand('diloom.openRequirement', async (uri?: string, line?: number) => {
      if (!uri) { return; }
      const file = vscode.Uri.parse(uri).fsPath;
      const p = model.projectOf(file);
      const req = p?.graph?.requirementAt(file, line ?? 1);
      if (!p || !req) { return openLocation(file, line); }
      const code = activeFile();
      const ctx = code ? p.graph!.linkedArtifacts(code)
        .find(a => p.graph!.reqsByArtifact.get(a.id)?.some(r => r.id === req.id)) : undefined;
      panel.show(p.specRoot, req.id, ctx?.id);
    }),
    vscode.commands.registerCommand('diloom.next', async (p?: Project) => {
      const project = await pickProject(p);
      if (project) { runInTerminal(project, 'diloom next', ['next']); }
    }),
    vscode.commands.registerCommand('diloom.driftStaged', async (p?: Project) => {
      const project = await pickProject(p);
      if (!project) { return; }
      context.workspaceState.update(askedKey(project), undefined);       // asked again: the report is about to be written
      await checkDrift(project, markChecked, markAsked);
    }),
    vscode.commands.registerCommand('diloom.precommit', async (p?: Project) => {
      const project = await pickProject(p);
      if (project) { stopped(await runInTerminal(project, 'diloom precommit', ['precommit']), 'The pre-commit check'); }
    }),
    vscode.commands.registerCommand('diloom.rebuild', async (p?: Project) => {
      const project = await pickProject(p);
      if (project) { stopped(await runInTerminal(project, 'diloom graph', ['graph']), 'Rebuilding the graph'); }
    }),
    // Rebuilds the graph from the spec files, then public/index.html from the
    // graph and the cached narrative: no model call (texts missing from the
    // cache stay empty until the next `diloom render --delegate` or a run with
    // a provider). Also rewrites docs/.
    vscode.commands.registerCommand('diloom.buildSite', async (p?: Project) => {
      const project = await pickProject(p);
      if (!project || stopped(await runInTerminal(project, 'diloom site', ['graph'], ['render', '--site', 'public', '--no-llm']),
        'Building the site')) { return; }
      const open = 'Open It';
      if (await info(`the site of ${project.name} is built.`, open) === open) { await vscode.commands.executeCommand('diloom.openSite', project); }
    }),
    vscode.commands.registerCommand('diloom.openSite', async (p?: Project) => {
      const project = await pickProject(p);
      if (!project) { return; }
      const site = vscode.Uri.file(path.join(project.specRoot, 'public', 'index.html'));
      try {
        await vscode.workspace.fs.stat(site);
        await vscode.env.openExternal(site);
      } catch {
        const build = 'Build the Site';
        const choice = await info(`${project.name} has no site yet. Building it calls no model; it also writes the pages of docs/.`, build);
        if (choice === build) { await vscode.commands.executeCommand('diloom.buildSite', project); }
      }
    }),
    vscode.commands.registerCommand('diloom.restart', () => setup()),
  );

  await setup();
  update();
  const readFiles = vscode.workspace.createFileSystemWatcher(READ);
  readFiles.onDidChange(u => changes.touched(u.fsPath));
  readFiles.onDidCreate(u => changes.touched(u.fsPath));
  readFiles.onDidDelete(u => changes.touched(u.fsPath));
  const inCode = new ChangeLenses(changes, () => vscode.workspace.getConfiguration('diloom').get<boolean>('changesInCode') ?? true);
  context.subscriptions.push(readFiles,
    vscode.languages.registerCodeLensProvider({ scheme: 'file', pattern: READ }, inCode),
    vscode.workspace.onDidChangeConfiguration(e => { if (e.affectsConfiguration('diloom.changesInCode')) { inCode.refresh(); } }));
}

export async function deactivate() {
  await stopAll();
}
