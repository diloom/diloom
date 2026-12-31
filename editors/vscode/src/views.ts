// Side bar views (spec tree, requirements of the open file, suspects) and the status bar item.
import * as path from 'path';
import * as vscode from 'vscode';
import { GNode, Graph, isSuspect, proofSays } from './graph';
import { Project } from './projects';

type Node =
  | { kind: 'project' }
  | { kind: 'module'; module: string }
  | { kind: 'capability'; node: GNode }
  | { kind: 'requirement'; node: GNode; context?: string }
  | { kind: 'group'; label: string; req: GNode; nodes: GNode[] }
  | { kind: 'artifact'; node: GNode; children: boolean };

/** A tree item: a node of one project's graph. */
export type Item = Node & { project: Project };

export class Model {
  projects: Project[] = [];
  private readonly emitter = new vscode.EventEmitter<void>();
  readonly onDidChange = this.emitter.event;

  setProjects(projects: Project[]) {
    this.projects = projects;
    for (const p of projects) { p.load(); }
    this.emitter.fire();
  }

  reload(project?: Project) {
    for (const p of project ? [project] : this.projects) { p.load(); }
    this.emitter.fire();
  }

  /** The project a file belongs to: the deepest code root (or spec root) holding it. */
  projectOf(file: string | undefined): Project | undefined {
    if (!file) { return undefined; }
    const depth = (p: Project) => (file.startsWith(p.codeRoot + path.sep) ? p.codeRoot : p.specRoot).length;
    return this.projects.filter(p => p.owns(file)).sort((a, b) => depth(b) - depth(a))[0];
  }

  get error(): string | undefined {
    if (!this.projects.length) {
      return 'No specs here yet: set them up in the Specs view.';
    }
    const errors = this.projects.map(p => p.error).filter(Boolean);
    return errors.length === this.projects.length ? errors.join('\n') : undefined;
  }

  get loaded(): Project[] { return this.projects.filter(p => p.graph); }
}

abstract class Base implements vscode.TreeDataProvider<Item> {
  protected readonly emitter = new vscode.EventEmitter<Item | undefined>();
  readonly onDidChangeTreeData = this.emitter.event;

  constructor(protected readonly model: Model) {
    model.onDidChange(() => this.emitter.fire(undefined));
  }

  refresh() { this.emitter.fire(undefined); }

  abstract getChildren(item?: Item): Item[];

  getTreeItem(item: Item): vscode.TreeItem {
    const C = vscode.TreeItemCollapsibleState;
    const p = item.project;
    const g = p.graph!;
    switch (item.kind) {
      case 'project': {
        const t = new vscode.TreeItem(p.name, C.Expanded);
        t.iconPath = new vscode.ThemeIcon('repo');
        t.description = this.projectDescription(p);
        t.tooltip = `code: ${p.codeRoot}\nspecs: ${p.specRoot}`;
        return t;
      }
      case 'module': {
        const caps = g.capsByModule.get(item.module) ?? [];
        const reqs = caps.flatMap(c => g.reqsByCap.get(c.id) ?? []);
        const t = new vscode.TreeItem(item.module, C.Collapsed);
        t.iconPath = new vscode.ThemeIcon('package');
        t.description = counts(reqs);
        return t;
      }
      case 'capability': {
        const reqs = g.reqsByCap.get(item.node.id) ?? [];
        const t = new vscode.TreeItem(item.node.title ?? item.node.id, C.Collapsed);
        t.iconPath = new vscode.ThemeIcon('symbol-namespace');
        t.description = counts(reqs);
        t.tooltip = item.node.id;
        t.command = this.open(p, item.node);
        return t;
      }
      case 'requirement': {
        const n = item.node;
        const hasLinks = (g.codeByReq.get(n.id)?.length ?? 0) + (g.testsByReq.get(n.id)?.length ?? 0) > 0;
        const t = new vscode.TreeItem((n.title ?? n.id).replace(/`/g, ''), hasLinks ? C.Collapsed : C.None);   // a narrow side bar cuts the end
        t.description = n.title ? n.id : undefined;
        t.iconPath = requirementIcon(n);
        t.tooltip = requirementTooltip(n, g);
        t.command = { command: 'diloom.showRequirement', title: 'Show requirement', arguments: [p.specRoot, n.id, item.context] };
        t.contextValue = 'requirement';
        return t;
      }
      case 'group': {
        const t = new vscode.TreeItem(item.label, C.Collapsed);
        t.description = String(item.nodes.length);
        t.iconPath = new vscode.ThemeIcon(item.label === 'Tests' ? 'beaker' : 'code');
        return t;
      }
      case 'artifact': {
        const n = item.node;
        const t = new vscode.TreeItem(n.symbol ?? n.title ?? n.id, item.children ? C.Expanded : C.None);
        t.description = item.children ? `line ${n.lines?.[0] ?? '?'}` : `${n.path}${n.lines ? ':' + n.lines[0] : ''}`;
        t.iconPath = new vscode.ThemeIcon(n.kind === 'test' ? 'beaker' : n.kind === 'class' ? 'symbol-class' : 'symbol-method');
        t.tooltip = `${n.kind ?? 'artifact'} — ${n.path}${n.lines ? `:${n.lines[0]}-${n.lines[1]}` : ''}`;
        t.command = this.open(p, n);
        return t;
      }
    }
  }

  protected projectDescription(p: Project): string {
    return p.graph ? counts(p.graph.requirements) : 'no graph';
  }

  /** Top level: the project's own roots, or one node per project when there are several. */
  protected roots(top: (p: Project) => Item[]): Item[] {
    const loaded = this.model.loaded;
    if (loaded.length === 1) { return top(loaded[0]); }
    return loaded.map(project => ({ kind: 'project', project }));
  }

  protected common(item: Item): Item[] {
    const project = item.project;
    const g = project.graph!;
    switch (item.kind) {
      case 'capability':
        return (g.reqsByCap.get(item.node.id) ?? []).map(node => ({ kind: 'requirement', node, project }));
      case 'requirement': {
        const out: Item[] = [];
        const code = g.codeByReq.get(item.node.id) ?? [];
        const tests = g.testsByReq.get(item.node.id) ?? [];
        if (code.length) { out.push({ kind: 'group', label: 'Code', req: item.node, nodes: code, project }); }
        if (tests.length) { out.push({ kind: 'group', label: 'Tests', req: item.node, nodes: tests, project }); }
        return out;
      }
      case 'group': return item.nodes.map(node => ({ kind: 'artifact', node, children: false, project }));
      default: return [];
    }
  }

  private open(p: Project, n: GNode): vscode.Command | undefined {
    const loc = p.graph!.location(n);
    return loc && { command: 'diloom.openLocation', title: 'Open', arguments: [loc.file, loc.line] };
  }
}

/** Product modules → capabilities → requirements → code and tests. */
export class SpecTree extends Base {
  getChildren(item?: Item): Item[] {
    const modules = (project: Project): Item[] => project.graph!.modules().map(module => ({ kind: 'module', module, project }));
    if (!item) { return this.roots(modules); }
    if (item.kind === 'project') { return modules(item.project); }
    if (item.kind === 'module') {
      const project = item.project;
      return (project.graph!.capsByModule.get(item.module) ?? []).map(node => ({ kind: 'capability', node, project }));
    }
    return this.common(item);
  }
}

/** Requirements with a suspect, by module. */
export class SuspectTree extends Base {
  getChildren(item?: Item): Item[] {
    const modules = (project: Project): Item[] => {
      const g = project.graph!;
      const mods = new Set(g.suspects.map(r => r.module ?? '(none)'));
      return g.modules().filter(m => mods.has(m)).map(module => ({ kind: 'module', module, project }));
    };
    if (!item) { return this.roots(modules); }
    if (item.kind === 'project') { return modules(item.project); }
    if (item.kind === 'module') {
      const project = item.project;
      return project.graph!.suspects.filter(r => (r.module ?? '(none)') === item.module)
        .map(node => ({ kind: 'requirement', node, project }));
    }
    return this.common(item);
  }

  protected projectDescription(p: Project): string {
    return `${p.graph?.suspects.length ?? 0} to review`;
  }

  getTreeItem(item: Item): vscode.TreeItem {
    const t = super.getTreeItem(item);
    if (item.kind === 'module') {
      const n = item.project.graph!.suspects.filter(r => (r.module ?? '(none)') === item.module).length;
      t.description = `${n} to review`;
    }
    return t;
  }
}

/** Symbols of the active file that carry requirements, each with its requirements. */
export class FileTree extends Base {
  file: string | undefined;

  setFile(file: string | undefined) {
    if (file !== this.file) { this.file = file; this.refresh(); }
  }

  getChildren(item?: Item): Item[] {
    const project = this.model.projectOf(this.file);
    if (!item) {
      if (!project?.graph || !this.file) { return []; }
      return project.graph.linkedArtifacts(this.file).map(node => ({ kind: 'artifact', node, children: true, project }));
    }
    if (item.kind === 'artifact') {
      return (item.project.graph!.reqsByArtifact.get(item.node.id) ?? [])
        .map(node => ({ kind: 'requirement', node, context: item.node.id, project: item.project }));
    }
    return this.common(item);
  }

  /** What the view shows instead of an empty list. */
  message(): string | undefined {
    if (this.model.error) { return this.model.error; }
    if (!this.file) { return 'Open a code file.'; }
    const project = this.model.projectOf(this.file);
    if (!project) { return 'No specs describe this file: it is outside the code they were written for.'; }
    if (!project.graph) { return project.error; }
    return project.graph.linkedArtifacts(this.file).length ? undefined : `No requirement of ${project.name} is about this file.`;
  }
}

export class StatusBar {
  private readonly item = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 50);

  constructor(private readonly model: Model) {
    this.item.command = 'diloom.currentFile.focus';
    this.item.name = 'diloom';
  }

  update(file: string | undefined) {
    if (!this.model.projects.length) { this.item.hide(); return; }   // no specs here: nothing to say
    if (this.model.projects.every(p => p.fresh)) { this.item.hide(); return; }   // the Specs view says what to do
    if (this.model.error) {
      this.item.text = '$(warning) diloom';
      this.item.tooltip = this.model.error;
      this.item.show();
      return;
    }
    const project = this.model.projectOf(file);
    const g = project?.graph;
    if (!file || !g) { this.item.hide(); return; }
    const reqs = g.requirementsOfFile(file);
    const suspects = reqs.filter(isSuspect).length;
    if (!reqs.length) { this.item.hide(); return; }   // This file says why
    this.item.text = `$(checklist) ${n(reqs.length, 'requirement')}` + (suspects ? ` $(warning) ${suspects}` : '');
    this.item.tooltip = `diloom (${project!.name}): ${n(reqs.length, 'requirement')} linked to this file` +
      (suspects ? `, ${suspects} to review` : '') + '. Click to list them.';
    this.item.show();
  }

  dispose() { this.item.dispose(); }
}

function counts(reqs: GNode[]): string {
  const s = reqs.filter(isSuspect).length;
  return n(reqs.length, 'requirement') + (s ? ` · ${s} to review` : '');
}

function n(count: number, word: string): string { return `${count} ${word}${count === 1 ? '' : 's'}`; }

function requirementIcon(n: GNode): vscode.ThemeIcon {
  if (n.status === 'contradictory') { return new vscode.ThemeIcon('error', new vscode.ThemeColor('charts.red')); }
  if (isSuspect(n)) { return new vscode.ThemeIcon('warning', new vscode.ThemeColor('charts.yellow')); }
  if (n.status === 'confirmed') { return new vscode.ThemeIcon('pass', new vscode.ThemeColor('charts.green')); }
  if (n.status === 'proposed') { return new vscode.ThemeIcon('lightbulb'); }
  return new vscode.ThemeIcon('circle-outline');
}

function requirementTooltip(n: GNode, g: Graph): vscode.MarkdownString {
  const md = new vscode.MarkdownString();
  md.appendMarkdown(`**${esc(n.title ?? n.id)}** — \`${n.id}\`\n\n`);
  md.appendMarkdown(`*${n.status ?? 'unknown'}*${n.conformance ? ` · ${esc(n.conformance)}` : ''}` +
    ` · ${g.codeByReq.get(n.id)?.length ?? 0} code · ${g.testsByReq.get(n.id)?.length ?? 0} tests\n\n`);
  if (n.proof_level) { md.appendMarkdown(`Proof: ${esc(proofSays(n))}\n\n`); }
  if (n.statement) { md.appendMarkdown(`${esc(n.statement)}\n\n`); }
  if (n.contradiction?.length) {
    md.appendMarkdown('**Contradiction**\n\n' + n.contradiction.map(s => `- ${esc(s)}`).join('\n') + '\n\n');
  }
  if (Array.isArray(n.suspect) && n.suspect.length) {
    md.appendMarkdown('**Suspect**\n\n' + n.suspect.map(s => `- ${esc(s)}`).join('\n'));
  }
  return md;
}

// Statements and suspects already use backticks for code; only neutralise HTML.
function esc(s: string): string {
  return s.replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
