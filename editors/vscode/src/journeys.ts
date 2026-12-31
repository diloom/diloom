// The Journeys view: the user journeys of each product, from `diloom journeys list --json`.
//
// Product → journeys → steps. A product says how many of its requirements a journey
// meets; it offers Draft journeys (a model writes the missing ones) and New journey.
// Refreshed when a journey file or the graph changes, or on demand.
import * as cp from 'child_process';
import * as vscode from 'vscode';
import { Project } from './projects';
import { FIRST_STEPS, MISSING, reason, why } from './say';
import { Model } from './views';

export interface JourneyStepInfo { text: string; requirements: string[]; line: number }
export interface JourneyInfo {
  id: string; title: string; role: string | null; product: string | null; status: string | null;
  goal: string | null; path: string; requirements: string[]; steps: JourneyStepInfo[];
}
export interface JourneyProduct {
  id: string; title: string; path: string; requirements: number; met: number; technical?: number; journeys: JourneyInfo[];
}
export interface RoleInfo { id: string; title?: string; description?: string }
interface Inventory { products: JourneyProduct[]; orphans: JourneyInfo[]; roles: RoleInfo[]; problems: string[] }

export type JourneyItem =
  | { kind: 'project'; project: Project }
  | { kind: 'product'; project: Project; product: JourneyProduct | null; journeys: JourneyInfo[] }
  | { kind: 'journey'; project: Project; journey: JourneyInfo }
  | { kind: 'step'; project: Project; journey: JourneyInfo; step: JourneyStepInfo; n: number }
  | { kind: 'message'; project?: Project; text: string };

type Runner = (p: Project, args: string[]) => { command: string; args: string[] } | undefined;

export class JourneysTree implements vscode.TreeDataProvider<JourneyItem> {
  private emitter = new vscode.EventEmitter<JourneyItem | undefined>();
  readonly onDidChangeTreeData = this.emitter.event;
  private cache = new Map<string, Inventory | string>();

  constructor(private model: Model, private runner: Runner) {
    model.onDidChange(() => this.refresh());
  }

  refresh() {
    this.cache.clear();
    this.emitter.fire(undefined);
  }

  inventory(p: Project): Inventory | undefined {
    const got = this.cache.get(p.specRoot);
    return typeof got === 'object' ? got : undefined;
  }

  async ensure(p: Project): Promise<Inventory | undefined> {
    if (!this.cache.has(p.specRoot)) { await this.load(p); }
    return this.inventory(p);
  }

  private running = new Map<string, Promise<void>>();

  private load(p: Project): Promise<void> {
    const pending = this.running.get(p.specRoot);
    if (pending) { return pending; }    // one diloom process per project, however many callers
    const run = this.runner(p, ['journeys', 'list', '--json']);
    const job = new Promise<void>(resolve => {
      if (!run) {
        this.cache.set(p.specRoot, MISSING);
        return resolve();
      }
      cp.execFile(run.command, run.args, { cwd: p.codeRoot, maxBuffer: 32 << 20, timeout: 120_000 }, (err, out, errOut) => {
        try {
          if (err) { throw new Error(reason(err, out, errOut)); }
          this.cache.set(p.specRoot, JSON.parse(out) as Inventory);
        } catch (e) {
          this.cache.set(p.specRoot, `The journeys could not be read: ${why(e)}`);
        }
        resolve();
      });
    }).finally(() => this.running.delete(p.specRoot));
    this.running.set(p.specRoot, job);
    return job;
  }

  async getChildren(item?: JourneyItem): Promise<JourneyItem[]> {
    const projects = this.model.projects;
    if (!item) {
      if (projects.length === 1) { return this.productsOf(projects[0]); }
      return projects.map(project => ({ kind: 'project', project }) as JourneyItem);
    }
    switch (item.kind) {
      case 'project': return this.productsOf(item.project);
      case 'product': return item.journeys.map(journey => ({ kind: 'journey', project: item.project, journey }) as JourneyItem);
      case 'journey': return item.journey.steps.map((step, i) =>
        ({ kind: 'step', project: item.project, journey: item.journey, step, n: i + 1 }) as JourneyItem);
      default: return [];
    }
  }

  private async productsOf(p: Project): Promise<JourneyItem[]> {
    if (!this.cache.has(p.specRoot)) { await this.load(p); }
    const got = this.cache.get(p.specRoot);
    if (typeof got === 'string') { return [{ kind: 'message', project: p, text: got }]; }
    if (!got || (!got.products.length && !got.orphans.length)) {
      return [{ kind: 'message', project: p, text: 'No product yet: create one in the Specs view.' }];
    }
    const items: JourneyItem[] = got.products.map(product =>
      ({ kind: 'product', project: p, product, journeys: product.journeys }));
    if (got.orphans.length) { items.push({ kind: 'product', project: p, product: null, journeys: got.orphans }); }
    return items;
  }

  getTreeItem(item: JourneyItem): vscode.TreeItem {
    switch (item.kind) {
      case 'project': {
        const t = new vscode.TreeItem(item.project.name, vscode.TreeItemCollapsibleState.Expanded);
        t.iconPath = new vscode.ThemeIcon('folder-library');
        return t;
      }
      case 'message': {
        const t = new vscode.TreeItem(item.text);
        t.tooltip = item.text;
        t.iconPath = new vscode.ThemeIcon('info');
        t.command = item.text === MISSING ? FIRST_STEPS : undefined;
        return t;
      }
      case 'product': {
        const pr = item.product;
        const t = new vscode.TreeItem(pr ? pr.title : 'In no product',
          item.journeys.length ? vscode.TreeItemCollapsibleState.Collapsed : vscode.TreeItemCollapsibleState.None);
        const n = item.journeys.length;
        t.description = pr ? `${n} journey${n === 1 ? '' : 's'} · ${pr.met}/${pr.requirements} requirements met` +
          (pr.technical ? ` · ${pr.technical} technical` : '')
          : `${n} journey${n === 1 ? '' : 's'}`;
        const share = pr && pr.requirements ? pr.met / pr.requirements : 1;
        t.iconPath = new vscode.ThemeIcon(pr ? 'package' : 'question',
          pr && pr.requirements && share < 0.5 ? new vscode.ThemeColor('charts.yellow') : undefined);
        t.contextValue = pr ? 'journey-product' : 'journey-orphans';
        t.tooltip = pr
          ? `${pr.met} of the ${pr.requirements} requirements of ${pr.title} are met by a journey.` +
            (pr.technical ? `\n${pr.technical} technical requirement(s) (only journey-free roles, such as the system) are left out.` : '') +
            (pr.requirements ? '' : '\nExtract its units first: a journey cites requirements.')
          : 'Journeys whose product is unknown: set `product:` in their front matter.';
        return t;
      }
      case 'journey': {
        const j = item.journey;
        const t = new vscode.TreeItem(j.title, vscode.TreeItemCollapsibleState.Collapsed);
        t.description = `${j.role ?? 'no role'} · ${j.steps.length} step${j.steps.length === 1 ? '' : 's'}` +
          (j.status === 'draft' ? ' · draft' : '');
        t.iconPath = new vscode.ThemeIcon('debug-step-over');
        t.tooltip = new vscode.MarkdownString(`**${j.title}** · \`${j.id}\`\n\n${j.goal ?? ''}`);
        t.contextValue = 'journey';
        t.command = { command: 'diloom.openLocation', title: 'Open', arguments: [j.path, 1] };
        return t;
      }
      case 'step': {
        const t = new vscode.TreeItem(`${item.n}. ${item.step.text}`);
        const r = item.step.requirements.length;
        t.description = r ? `${r} requirement${r === 1 ? '' : 's'}` : 'no requirement';
        t.tooltip = item.step.requirements.join('\n') || 'This step cites no requirement.';
        t.command = { command: 'diloom.openLocation', title: 'Open', arguments: [item.journey.path, item.step.line] };
        return t;
      }
    }
  }
}
