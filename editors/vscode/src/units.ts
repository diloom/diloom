// The Specs view: what can be specified in each project, how far it is, and what is written.
//
// A unit opens on its capabilities, then their requirements, code and tests (views.ts).
//
// One row per unit of openspec/config.yaml (`diloom estimate --json`): size, expected
// tokens of an extraction, requirements already written. A unit without requirements
// offers Extract; one too big for a single pass offers to split it first. Refreshed when
// a graph or openspec/config.yaml changes, or on demand.
import * as cp from 'child_process';
import * as vscode from 'vscode';
import { configPath, Project } from './projects';
import { count, FIRST_STEPS, MISSING, reason, why } from './say';
import { Item, Model, SpecTree } from './views';

export interface UnitInfo {
  unit: string;
  files: number;
  lines: number;
  symbols: number;
  tests: number;
  agent: number;
  bundle?: number;          // what an extraction from the editor takes; absent from an older diloom
  requirements: number;
  split: boolean;
  no_tests: boolean;
  product?: string | null;
}

export interface ProductInfo {
  id: string;
  title: string;
  path: string;
  vision: boolean;
}

interface Estimate {
  units: UnitInfo[];
  products: ProductInfo[];
  problems: string[];
}

export type UnitItem =
  | { kind: 'project'; project: Project }
  | { kind: 'product'; project: Project; product: ProductInfo | null; units: UnitInfo[] }
  | { kind: 'unit'; project: Project; info: UnitInfo }
  | { kind: 'message'; project?: Project; text: string; tooltip?: string; command?: vscode.Command };

/** A line of the view: a unit and what holds it, or what its specs hold. */
export type SpecItem = UnitItem | Exclude<Item, { kind: 'project' }>;

type Runner = (p: Project, args: string[]) => { command: string; args: string[] } | undefined;

/** The tokens an extraction takes. */
export function tokens(u: UnitInfo): string { return kilo(u.bundle ?? u.agent); }

export function kilo(n: number): string {
  // 999,500 rounds to 1000k: that is already 1.0M
  return n >= 999_500 ? `${(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `${Math.round(n / 1e3)}k` : `${n}`;
}

export class UnitsTree implements vscode.TreeDataProvider<SpecItem> {
  private emitter = new vscode.EventEmitter<SpecItem | undefined>();
  private specs: SpecTree;   // below a unit: what the graph holds of it
  readonly onDidChangeTreeData = this.emitter.event;
  private cache = new Map<string, Estimate | string>();   // by spec root: units and products, or an error
  private running = new Map<string, Promise<void>>();
  private generation = 0;   // a run started before a refresh does not fill the fresh cache

  /** `tell`: what stands above the list. */
  constructor(private model: Model, private runner: Runner, private tell: (message: string | undefined) => void = () => undefined) {
    this.specs = new SpecTree(model);
    model.onDidChange(() => this.refresh());
  }

  refresh() {
    this.generation += 1;
    this.cache.clear();
    this.running.clear();
    this.emitter.fire(undefined);
  }

  units(p: Project): UnitInfo[] {
    const got = this.cache.get(p.specRoot);
    return typeof got === 'object' ? got.units : [];
  }

  products(p: Project): ProductInfo[] {
    const got = this.cache.get(p.specRoot);
    return typeof got === 'object' ? got.products : [];
  }

  /** Loads the units of a project if needed (for commands run before the view opened). */
  async ensure(p: Project): Promise<void> {
    // a refresh while the units are read throws what was read away: read again
    for (let i = 0; i < 5 && !this.cache.has(p.specRoot); i++) { await this.load(p); }
  }

  /** What to do of a project where nothing is written yet. */
  private advice(): string | undefined {
    const all = this.model.projects.flatMap(p => this.units(p));
    return all.length && !all.some(u => u.requirements) && !this.model.loaded.some(p => p.graph!.requirements.length)
      ? 'Nothing is written yet. Extract a unit: a model reads its code and writes its requirements, then you check them.' : undefined;
  }

  private load(p: Project): Promise<void> {
    const pending = this.running.get(p.specRoot);
    if (pending) { return pending; }
    const run = this.runner(p, ['estimate', '--json']);
    const generation = this.generation;
    const job = new Promise<void>(resolve => {
      if (!run) {
        this.cache.set(p.specRoot, MISSING);
        return resolve();
      }
      cp.execFile(run.command, run.args, { cwd: p.codeRoot, maxBuffer: 16 << 20, timeout: 180_000 }, (err, out, errOut) => {
        if (generation !== this.generation) { return resolve(); }   // refreshed meanwhile: stale
        try {
          if (err) { throw new Error(reason(err, out, errOut)); }
          const data = JSON.parse(out);
          this.cache.set(p.specRoot, {
            units: (data.units as UnitInfo[]).sort((a, b) =>
              (b.requirements > 0 ? 1 : 0) - (a.requirements > 0 ? 1 : 0) || b.symbols - a.symbols),
            products: (data.products ?? []) as ProductInfo[],
            problems: (data.product_problems ?? []) as string[],
          });
        } catch (e) {
          this.cache.set(p.specRoot, `The units could not be read: ${why(e)}`);
        }
        resolve();
      });
    }).finally(() => { if (this.running.get(p.specRoot) === job) { this.running.delete(p.specRoot); } });
    this.running.set(p.specRoot, job);
    return job;
  }

  async getChildren(item?: SpecItem): Promise<SpecItem[]> {
    const projects = this.model.projects;
    if (!item) {
      await Promise.all(projects.map(p => this.ensure(p)));
      this.tell(this.advice());
      if (projects.length === 1) { return this.unitsOf(projects[0]); }
      return projects.map(project => ({ kind: 'project', project }) as UnitItem);
    }
    if (item.kind === 'project') { return this.unitsOf(item.project); }
    if (item.kind === 'product') {
      return item.units.map(info => ({ kind: 'unit', project: item.project, info }) as UnitItem);
    }
    if (item.kind === 'message') { return []; }
    return this.specs.getChildren(item.kind === 'unit'
      ? { kind: 'module', module: item.info.unit, project: item.project } : item) as SpecItem[];
  }

  /** Units by product when the project has products: one group each, then the units in none. */
  private async unitsOf(p: Project): Promise<SpecItem[]> {
    await this.ensure(p);
    const got = this.cache.get(p.specRoot);
    // the specs written stay readable when no unit is known: no command, no configuration
    if (typeof got === 'string') { return [{ kind: 'message', project: p, text: got, ...(got === MISSING ? { command: FIRST_STEPS } : {}) }, ...this.written(p, [])]; }
    if (!got || !got.units.length) {
      return [{ kind: 'message', project: p, text: 'No unit yet: name the folders to describe',
        tooltip: 'Click to open openspec/config.yaml and add them under `units:`.',
        command: { command: 'diloom.openLocation', title: 'Open', arguments: [configPath(p.specRoot)] } }, ...this.written(p, [])];
    }
    if (got.products.length) {
      const groups: UnitItem[] = got.products.map(product => ({
        kind: 'product', project: p, product, units: got.units.filter(u => u.product === product.id) }));
      const none = got.units.filter(u => !u.product || !got.products.some(x => x.id === u.product));
      if (none.length) { groups.push({ kind: 'product', project: p, product: null, units: none }); }
      return [...groups, ...this.written(p, got.units)];
    }
    return [...this.flat(p, got.units), ...this.written(p, got.units)];
  }

  /** The modules with specs that no unit of the configuration names. */
  private written(p: Project, units: UnitInfo[]): SpecItem[] {
    return (p.graph?.modules() ?? []).filter(m => !units.some(u => u.unit === m))
      .map(module => ({ kind: 'module', module, project: p }) as SpecItem);
  }

  private flat(p: Project, got: UnitInfo[]): UnitItem[] {
    return got.map(info => ({ kind: 'unit', project: p, info }) as UnitItem);
  }

  getTreeItem(item: SpecItem): vscode.TreeItem {
    if (item.kind === 'product') {
      const pr = item.product;
      const done = item.units.filter(u => u.requirements).length;
      const t = new vscode.TreeItem(pr ? pr.title : 'No product',
        pr ? vscode.TreeItemCollapsibleState.Expanded : vscode.TreeItemCollapsibleState.Collapsed);
      t.description = `${item.units.length} unit${item.units.length === 1 ? '' : 's'}` +
        (done ? ` · ${done} extracted` : '') + (pr && !pr.vision ? ' · vision to write' : '');
      t.iconPath = new vscode.ThemeIcon(pr ? 'package' : 'question',
        pr && !pr.vision ? new vscode.ThemeColor('charts.yellow') : undefined);
      t.contextValue = pr ? 'product' : 'no-product';
      t.tooltip = pr ? `${pr.id} · ${pr.path}\nClick to open the product page.`
        : 'Units no product lists in its modules: they appear on no map. Move them to a product.';
      if (pr) { t.command = { command: 'diloom.openLocation', title: 'Open', arguments: [pr.path, 1] }; }
      return t;
    }
    if (item.kind === 'project') {
      const t = new vscode.TreeItem(item.project.name, vscode.TreeItemCollapsibleState.Expanded);
      t.description = item.project.specRoot;
      t.iconPath = new vscode.ThemeIcon('folder-library');
      t.contextValue = 'project';
      return t;
    }
    if (item.kind === 'message') {
      const t = new vscode.TreeItem(item.text);
      t.tooltip = item.tooltip ?? item.text;
      t.command = item.command;
      t.iconPath = new vscode.ThemeIcon('info');
      return t;
    }
    if (item.kind !== 'unit') { return this.specs.getTreeItem(item); }
    const u = item.info;
    const written = item.project.graph?.capsByModule.has(u.unit);
    const t = new vscode.TreeItem(u.unit, written ? vscode.TreeItemCollapsibleState.Collapsed : vscode.TreeItemCollapsibleState.None);
    const suspects = item.project.graph?.suspects.filter(r => r.module === u.unit).length ?? 0;
    if (u.requirements) {
      t.description = `${u.requirements} requirement${u.requirements > 1 ? 's' : ''}` + (suspects ? ` · ${suspects} to review` : '');
      t.iconPath = new vscode.ThemeIcon('pass', new vscode.ThemeColor('charts.green'));
      t.contextValue = 'unit-done';
    } else if (u.split) {
      t.description = 'to split, then extract';
      t.iconPath = new vscode.ThemeIcon('warning', new vscode.ThemeColor('charts.yellow'));
      t.contextValue = 'unit-split';
    } else {
      t.description = `to extract · ~${tokens(u)} tokens`;
      t.iconPath = new vscode.ThemeIcon('circle-outline');
      t.contextValue = 'unit-todo';
    }
    const md = new vscode.MarkdownString();
    md.appendMarkdown(`**${u.unit}** · ${count(u.files, 'file')}, ${count(u.lines, 'line')}, ${count(u.symbols, 'symbol')}, ${count(u.tests, 'test')}\n\n`);
    md.appendMarkdown(u.requirements ? `${count(u.requirements, 'requirement')} written.\n\n`
      : `Not extracted yet. An extraction takes about ${tokens(u)} tokens.\n\n`);
    if (u.split) { md.appendMarkdown('More than 2,000 symbols: split it into parts first (Extract offers it).\n\n'); }
    if (u.no_tests) { md.appendMarkdown('No tests: its requirements will be "assumed" rather than "confirmed".\n\n'); }
    t.tooltip = md;
    return t;
  }
}
