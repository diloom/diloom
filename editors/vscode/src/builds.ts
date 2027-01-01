// The Builds view: the tickets waiting for a build and the runs of the local agent,
// from `diloom agent queue|status --json`. A run is started in the background
// (`diloom agent run`), followed in the status bar and an output channel, then
// reviewed as a diff, submitted or discarded. The extension only shows and asks;
// diloom does the work, the developer's own assistant writes the code.
import * as cp from 'child_process';
import * as fs from 'fs';
import * as path from 'path';
import * as vscode from 'vscode';
import { configPath, Project } from './projects';
import { Model } from './views';
import { ask, confirm, count, fail, INSTALL_IT, info, MISSING, reason, sentence, warn } from './say';
import { Listing, Merged, NO_TRACKER, PLUG_ONE, Review, Run, STATES, Ticket, diffSides, groupLine, mergedBase, projectLines, refLabel, runLine,
  runReport, withReview } from './runs';

export type BuildItem =
  | { kind: 'project'; project: Project }
  | { kind: 'group'; project: Project; group: 'waiting' | 'runs'; count: number }
  | { kind: 'ticket'; project: Project; ticket: Ticket }
  | { kind: 'run'; project: Project; run: Run }
  | { kind: 'message'; project?: Project; text: string };

type Runner = (p: Project, args: string[]) => { command: string; args: string[] } | undefined;

function settings() {
  const c = vscode.workspace.getConfiguration('diloom.agent');
  return {
    command: (c.get<string>('command') || '').trim(),
    minutes: c.get<number>('minutes', 30),
    auto: c.get<boolean>('auto', false),
    interval: Math.max(1, c.get<number>('interval', 5)),
  };
}

/** The base version of a file of a run, for the left side of its diff. */
class BaseContent implements vscode.TextDocumentContentProvider {
  provideTextDocumentContent(uri: vscode.Uri): string {
    const q = new URLSearchParams(uri.query);
    if (q.get('empty')) { return ''; }
    try {
      return cp.execFileSync('git', ['-C', q.get('repo')!, 'show', `${q.get('sha')}:${q.get('file')}`],
        { encoding: 'utf8', maxBuffer: 32 << 20 });
    } catch { return ''; }   // a file the run created
  }
}

/** vscode.builds.008: the report of a run, served read-only under its name: never dirty,
 *  so it closes without asking to be saved. */
class ReportContent implements vscode.TextDocumentContentProvider {
  private reports = new Map<string, string>();
  private changed = new vscode.EventEmitter<vscode.Uri>();
  readonly onDidChange = this.changed.event;

  show(r: Run): vscode.Uri {
    const report = runReport(r);
    const uri = vscode.Uri.from({ scheme: 'diloom-run', path: '/' + report.name });
    this.reports.set(uri.toString(), report.content);
    this.changed.fire(uri);
    return uri;
  }

  provideTextDocumentContent(uri: vscode.Uri): string { return this.reports.get(uri.toString()) ?? ''; }
}

export class BuildsTree implements vscode.TreeDataProvider<BuildItem>, vscode.Disposable {
  private changed = new vscode.EventEmitter<BuildItem | undefined>();
  readonly onDidChangeTreeData = this.changed.event;
  /** What is read, or being read: a refresh forgets it, so that an answer asked before never stands for one asked after. */
  private cache = new Map<string, Promise<Listing | string>>();
  private active = new Map<string, cp.ChildProcess>();    // by spec root: one run at a time
  private status = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 50);
  private output = vscode.window.createOutputChannel('diloom agent');
  private timer: NodeJS.Timeout | undefined;
  private disposables: vscode.Disposable[] = [];
  private reports = new ReportContent();

  constructor(private model: Model, private runner: Runner) {
    this.disposables.push(
      vscode.workspace.registerTextDocumentContentProvider('diloom-base', new BaseContent()),
      vscode.workspace.registerTextDocumentContentProvider('diloom-run', this.reports),
      vscode.workspace.onDidChangeConfiguration(e => { if (e.affectsConfiguration('diloom.agent')) { this.schedule(); } }),
    );
    this.schedule();
  }

  dispose() {
    clearInterval(this.timer);
    this.active.forEach(p => p.kill());
    this.status.dispose();
    this.output.dispose();
    this.disposables.forEach(d => d.dispose());
  }

  private shown = false;      // the lines were asked since the last redraw: the view is open
  private refreshes = 0;

  /** The new lines are read first, then the view redrawn: while VS Code waits for the lines of a
   *  view, it gives nothing to the command of a line clicked, and the click is lost. A hidden view
   *  reads nothing until it is opened. */
  async refresh() {
    const me = ++this.refreshes;
    this.cache.clear();
    if (this.shown) {
      await vscode.window.withProgress({ location: { viewId: 'diloom.builds' } },
        () => Promise.all(this.model.projects.map(p => this.listing(p))));
      if (me !== this.refreshes) { return; }      // a later refresh redraws
    }
    this.shown = false;
    this.changed.fire(undefined);
  }

  // -- reading ---------------------------------------------------------------------

  private exec(p: Project, args: string[], timeout = 120_000): Promise<any> {
    const run = this.runner(p, ['agent', ...args, '--json']);
    if (!run) { return Promise.reject(new Error(MISSING)); }
    return new Promise((resolve, reject) => {
      cp.execFile(run.command, run.args, { cwd: p.codeRoot, maxBuffer: 32 << 20, timeout }, (err, out, errOut) => {
        let answer: any;
        try { answer = JSON.parse(out.trim().split('\n').pop() || ''); } catch {
          return reject(new Error(reason(err, out, errOut)));
        }
        return answer.ok === false ? reject(new Error(answer.error)) : resolve(answer);
      });
    });
  }

  private listing(p: Project): Promise<Listing | string> {
    let got = this.cache.get(p.specRoot);
    if (!got) { this.cache.set(p.specRoot, got = this.read(p)); }
    return got;
  }

  private async read(p: Project): Promise<Listing | string> {
    let got: Listing | string;
    try {
      const status = await this.exec(p, ['status']);
      let tickets: Ticket[] = [], review: Review[] = [];
      let error: string | undefined;
      try { ({ tickets, review = [] } = await this.exec(p, ['queue'])); } catch (e) { error = (e as Error).message; }
      got = { tickets, runs: withReview(status.runs, review), error };    // agent.local.043
    } catch (e) {
      got = (e as Error).message;
    }
    return got;
  }

  async getChildren(item?: BuildItem): Promise<BuildItem[]> {
    const projects = this.model.projects;
    this.shown = true;
    if (!item) {
      if (projects.length === 1) { return this.ofProject(projects[0]); }
      return projects.map(project => ({ kind: 'project', project }) as BuildItem);
    }
    if (item.kind === 'project') { return this.ofProject(item.project); }
    if (item.kind === 'group') {
      const got = await this.listing(item.project);
      if (typeof got === 'string') { return []; }
      return item.group === 'waiting'
        ? got.tickets.map(ticket => ({ kind: 'ticket', project: item.project, ticket }) as BuildItem)
        : got.runs.map(run => ({ kind: 'run', project: item.project, run }) as BuildItem);
    }
    return [];
  }

  private async ofProject(p: Project): Promise<BuildItem[]> {
    return projectLines(await this.listing(p)).map(line => ({ ...line, project: p }) as BuildItem);
  }

  getTreeItem(item: BuildItem): vscode.TreeItem {
    switch (item.kind) {
      case 'project': {
        const t = new vscode.TreeItem(item.project.name, vscode.TreeItemCollapsibleState.Expanded);
        t.iconPath = new vscode.ThemeIcon('folder-library');
        return t;
      }
      case 'message': {
        const t = new vscode.TreeItem(item.text);
        t.iconPath = new vscode.ThemeIcon('info');
        t.tooltip = item.text;
        if (item.text === MISSING) { t.command = INSTALL_IT; }
        if (item.text === NO_TRACKER && item.project) {
          t.tooltip = PLUG_ONE;
          t.command = { command: 'diloom.openLocation', title: 'Open the configuration', arguments: [configPath(item.project.specRoot), 1] };
        }
        return t;
      }
      case 'group': {
        const g = groupLine(item.group, item.count);
        const t = new vscode.TreeItem(g.label,
          item.count ? vscode.TreeItemCollapsibleState.Expanded : vscode.TreeItemCollapsibleState.None);
        t.description = g.description;
        t.iconPath = new vscode.ThemeIcon(item.group === 'waiting' ? 'inbox' : 'robot');
        // a new id when it fills, so that it opens instead of keeping the state it had empty
        t.id = `${item.project.specRoot}:${item.group}:${item.count ? 'some' : 'none'}`;
        return t;
      }
      case 'ticket': {
        const k = item.ticket;
        const t = new vscode.TreeItem(`${/^\d+$/.test(k.ref) ? '#' : ''}${k.ref} ${k.title}`);
        t.description = k.resume ? (k.why === 'changes' ? 'changes asked: build them' : 'answered: resume it') : k.requirements.join(', ');
        t.iconPath = k.resume ? new vscode.ThemeIcon('comment-discussion', new vscode.ThemeColor('charts.green'))
          : new vscode.ThemeIcon('issues');
        t.tooltip = new vscode.MarkdownString(`**${k.title}**\n\n${k.requirements.map(r => `- \`${r}\``).join('\n')}\n\n${k.url}`);
        t.contextValue = 'build-ticket';
        return t;
      }
      case 'run': {
        const r = item.run;
        const s = STATES[r.state] ?? STATES.failed;
        const line = runLine(r);
        const t = new vscode.TreeItem(line.label);
        t.description = line.description;
        t.iconPath = new vscode.ThemeIcon(s.icon, s.color ? new vscode.ThemeColor(s.color) : undefined);
        t.tooltip = new vscode.MarkdownString(line.tooltip);
        // vscode.builds.014: a held run is still a ready one, offered to merge its base besides
        t.contextValue = r.state === 'ready' && r.held_by_base?.length ? `${line.context}.held` : line.context;
        t.command = line.open   // vscode.builds.007: a submitted run opens its change request
          ? { command: 'diloom.builds.openChange', title: 'Open the change request', arguments: [item] }
          : { command: 'diloom.builds.review', title: 'Review', arguments: [item] };
        return t;
      }
    }
  }

  // -- acting ----------------------------------------------------------------------

  /** vscode.builds.002: one run in the background, followed until it ends. */
  async build(item?: BuildItem) {
    if (!item || item.kind !== 'ticket') { return; }
    const p = item.project;
    if (this.active.has(p.specRoot)) {
      info('the agent is already building a ticket of this project: it builds one at a time.');
      return;
    }
    const conf = settings();
    const args = ['agent', 'run', item.ticket.ref, '--json', '--minutes', String(conf.minutes)];
    if (conf.command) { args.push('--command', conf.command); }
    const run = this.runner(p, args);
    if (!run) {
      const how = 'How to Install';
      if (await warn('the diloom command is not installed.', how) === how) { await vscode.commands.executeCommand(INSTALL_IT.command); }
      return;
    }
    const label = `${/^\d+$/.test(item.ticket.ref) ? '#' : ''}${item.ticket.ref}`;
    this.output.appendLine(`── ${new Date().toLocaleTimeString()} the agent builds ${label} ${item.ticket.title}`);
    this.status.text = `$(sync~spin) diloom agent: building ${label}`;
    this.status.tooltip = item.ticket.title;
    this.status.command = 'diloom.builds.showLog';
    this.status.show();
    const child = cp.spawn(run.command, run.args, { cwd: p.codeRoot });
    this.active.set(p.specRoot, child);
    let out = '';
    child.stdout.on('data', d => { out += d; });
    let errors = '';
    child.stderr.on('data', d => { errors += d; this.output.append(String(d)); });
    child.on('error', e => { errors += e.message; });      // no process: close follows
    const log = path.join(p.specRoot, '.diloom', 'agent', item.ticket.ref.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, ''), 'agent.log');
    const tail = this.follow(log);
    setTimeout(() => this.refresh(), 1500);
    child.on('close', async () => {
      clearInterval(tail);
      this.readLog(log);
      this.active.delete(p.specRoot);
      this.status.hide();
      this.refresh();
      let answer: any;
      try { answer = JSON.parse(out.trim().split('\n').pop() || ''); } catch { answer = { ok: false, error: reason(null, out, errors) }; }
      const review = 'Review', log2 = 'Show the Log', open = 'Open the Change Request';
      if (answer.ok === false) {
        if (await fail(`${label} was not built: ${sentence(answer.error)}`, log2) === log2) { this.output.show(true); }
        return;
      }
      const r = answer as Run;
      if (r.state === 'submitted') {   // agent.submit: auto, reviewed on the change request
        const go = await info(r.change_url ? `${label} is built, its change request is open for review.`
          : `${label} is built and pushed. Open its change request on your code host.`, ...(r.change_url ? [open] : []));
        if (go === open) { vscode.env.openExternal(vscode.Uri.parse(r.change_url)); }
        this.tick();
        return;
      }
      const pick = r.state === 'ready'
        ? await info(`${label} is built, ready for your review: ${count(r.files.length, 'file')} changed` + (r.reason ? `, ${r.reason}.` : '.'), review)
        : r.state === 'question'
          ? await warn(`the agent has a question on ${label}: ${r.question}`, review)
          : await fail(`${label} was not built: ${sentence(r.reason)}`, log2);
      if (pick === review) { await this.review({ kind: 'run', project: p, run: r }); }
      if (pick === log2) { this.output.show(true); }
      this.tick();
    });
  }

  private offsets = new Map<string, number>();

  private readLog(file: string) {
    try {
      const size = fs.statSync(file).size;
      const from = this.offsets.get(file) ?? 0;
      if (size <= from) { return; }
      const fd = fs.openSync(file, 'r');
      const buf = Buffer.alloc(size - from);
      fs.readSync(fd, buf, 0, buf.length, from);
      fs.closeSync(fd);
      this.offsets.set(file, size);
      for (const line of buf.toString('utf8').split('\n')) { const text = line && readable(line); if (text) { this.output.appendLine(text); } }
    } catch { /* not written yet */ }
  }

  private follow(file: string): NodeJS.Timeout {
    this.offsets.set(file, 0);
    return setInterval(() => this.readLog(file), 2000);
  }

  showLog() { this.output.show(true); }

  /** vscode.builds.003: the summary, then each changed file as a diff against the base. */
  async review(item?: BuildItem) {
    if (!item || item.kind !== 'run') { return; }
    const r = item.run;
    const doc = await vscode.languages.setTextDocumentLanguage(
      await vscode.workspace.openTextDocument(this.reports.show(r)), 'markdown');
    await vscode.window.showTextDocument(doc, { preview: true });
    if (!r.files.length) { return; }
    const pick = await vscode.window.showQuickPick(r.files.map(f => ({ label: f })),
      { placeHolder: `Changed by the agent in ${refLabel(r.ref)}: open a file as a diff`, canPickMany: false });
    if (pick) { await this.diff(item.project, r, pick.label); }
  }

  /** Both sides read from git (the base, the run's branch): read-only, still there once
   *  submitted, and no folder outside the workspace opened in the editor. vscode.builds.009:
   *  a file of the specs apart, from the specs repository. */
  async diff(p: Project, r: Run, file: string) {
    const d = diffSides(r, file, p.codeRoot);
    const side = (sha: string) => vscode.Uri.from({ scheme: 'diloom-base', path: '/' + d.file,
      query: new URLSearchParams({ repo: d.repo, sha, file: d.file }).toString() });
    await vscode.commands.executeCommand('vscode.diff', side(d.base), side(d.head),
      `${file} (${refLabel(r.ref)}: base ↔ agent)`);
  }

  /** vscode.builds.004 */
  async submit(item?: BuildItem) {
    if (!item || item.kind !== 'run') { return; }
    const ok = 'Push and Open';
    const choice = await ask(`Submit the work on ${refLabel(item.run.ref)}?`,
      `Its branch ${item.run.branch} is pushed and its change request opened, for your team to review.`, ok);
    if (choice !== ok) { return; }
    try {
      const out = await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification,
        title: `diloom: submitting ${refLabel(item.run.ref)}…` }, () => this.exec(item.project, ['submit', item.run.ref]));
      this.refresh();
      if (out.change_url) {
        const open = 'Open';
        if (await info(`the change request of ${refLabel(item.run.ref)} is open.`, open) === open) {
          await vscode.env.openExternal(vscode.Uri.parse(out.change_url));
        }
      } else {
        info(`${item.run.branch} is pushed. ${out.message || ''}`.trim());
      }
    } catch (e) {
      fail(`${refLabel(item.run.ref)} was not submitted: ${sentence((e as Error).message)}`);
    }
  }

  /** vscode.builds.014: the base merged in the worktree of a run held by it, the files in
   *  conflict opened for the developer to resolve; then the run is submitted again. */
  async mergeBase(item?: BuildItem) {
    if (!item || item.kind !== 'run') { return; }
    const r = item.run;
    try {
      const out: Merged = await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification,
        title: `diloom: merging ${r.base} in the work on ${refLabel(r.ref)}…` },
      () => this.exec(item.project, ['merge-base', r.ref]));
      const merged = mergedBase(r, out);
      for (const file of merged.open) {
        await vscode.window.showTextDocument(vscode.Uri.file(file), { preview: false });
      }
      info(merged.message);
    } catch (e) {
      fail(`${r.base} was not merged in the work on ${refLabel(r.ref)}: ${sentence((e as Error).message)}`);
    }
  }

  async discard(item?: BuildItem) {
    if (!item || item.kind !== 'run') { return; }
    const ok = 'Discard';
    const choice = await confirm(`Discard the work of the agent on ${refLabel(item.run.ref)}?`,
      'Its copy of the code and its branch are deleted, and the ticket is free again. This cannot be undone.', ok);
    if (choice !== ok) { return; }
    try {
      await this.exec(item.project, ['discard', item.run.ref]);
      this.refresh();
      info(`the work on ${refLabel(item.run.ref)} is discarded, the ticket is free again.`);
    } catch (e) {
      fail(`${refLabel(item.run.ref)} was not discarded: ${sentence((e as Error).message)}`);
    }
  }

  /** vscode.builds.007: the change request of a submitted run, in the browser.
   *  vscode.builds.012: on specs apart with two, the developer picks the code's or the specs'. */
  async openChange(item?: BuildItem) {
    const changes = item?.kind === 'run' ? runLine(item.run).changes : [];
    const picked = changes.length > 1
      ? await vscode.window.showQuickPick(changes.map(c => ({ label: c.ref || c.url, description: `the ${c.of}`, url: c.url })),
        { placeHolder: 'Open the change request of the code or of the specs' })
      : changes[0];
    if (picked?.url) { await vscode.env.openExternal(vscode.Uri.parse(picked.url)); }
  }

  async openTicket(item?: BuildItem) {
    const url = item?.kind === 'ticket' ? item.ticket.url : item?.kind === 'run' ? item.run.url : '';
    if (url) { await vscode.env.openExternal(vscode.Uri.parse(url)); }
  }

  // -- automatic mode (vscode.builds.005) --------------------------------------------

  /** vscode.builds.015: the switch of the view's toolbar turns the automatic mode on or off
   *  for every window; turned on, it looks for a ticket at once rather than at the interval. */
  async setAuto(on: boolean) {
    await vscode.workspace.getConfiguration('diloom.agent').update('auto', on, vscode.ConfigurationTarget.Global);
    vscode.window.setStatusBarMessage(on ? 'diloom: automatic mode on' : 'diloom: automatic mode off', 4000);
    if (on) { await this.tick(); }
  }

  private schedule() {
    clearInterval(this.timer);
    const conf = settings();
    if (conf.auto) { this.timer = setInterval(() => this.tick(), conf.interval * 60_000); }
  }

  /** vscode.builds.005: when the automatic mode is on and no run is going on, a run whose
   *  question was answered (listed first), else the oldest ticket waiting. */
  async tick() {
    if (!settings().auto) { return; }
    for (const p of this.model.projects) {
      if (this.active.has(p.specRoot)) { continue; }
      this.cache.delete(p.specRoot);
      const got = await this.listing(p);
      if (typeof got === 'string' || got.runs.some(r => r.state === 'running')) { continue; }
      const next = got.tickets.find(t => t.resume || !got.runs.some(r => r.ref === t.ref && r.state !== 'submitted'));
      if (next) { await this.build({ kind: 'ticket', project: p, ticket: next }); }
    }
  }
}

/** A line of the assistant's stream (Claude Code stream-json) as text; other lines as they are. */
function readable(line: string): string {
  try {
    const ev = JSON.parse(line);
    if (ev.type === 'assistant') {
      return (ev.message?.content ?? []).map((c: any) => c.type === 'text' ? c.text
        : c.type === 'tool_use' ? `  ▸ ${c.name} ${JSON.stringify(c.input).slice(0, 160)}` : '').filter(Boolean).join('\n');
    }
    if (ev.type === 'result') { return `── ${ev.subtype ?? 'done'}${ev.result ? ': ' + String(ev.result).slice(0, 400) : ''}`; }
    return '';
  } catch { return line; }
}
