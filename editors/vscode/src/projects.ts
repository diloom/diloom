// Spec projects of the workspace: each openspec/ folder with its code root and its graph.
//
// Found, in this order: the `diloom.specRoot` setting (relative to the first workspace
// folder); every workspace folder holding openspec/; else every openspec/ below them
// (an audit layout such as `_specs/<app>/openspec` next to `<app>/`). The code root is
// `code_root` of openspec/config.yaml, relative to the spec root, as the CLI reads it.
import * as fs from 'fs';
import * as os from 'os';
import * as path from 'path';
import * as vscode from 'vscode';
import { Graph } from './graph';

export class Project {
  graph: Graph | undefined;
  error: string | undefined;
  fresh = false;          // set up, nothing written yet: no graph to miss

  constructor(readonly specRoot: string, readonly codeRoot: string) {}

  get name(): string { return path.basename(this.codeRoot); }
  get graphFile(): string { return path.join(this.specRoot, 'openspec', 'graph.json'); }

  load() {
    try {
      this.graph = new Graph(this.graphFile, this.codeRoot);
      this.error = undefined;
      this.fresh = false;
    } catch (err) {
      this.graph = undefined;
      this.fresh = !fs.existsSync(this.graphFile) && !written(path.join(this.specRoot, 'openspec', 'specs'));
      this.error = this.fresh ? `No requirement written yet for ${this.name}: extract a unit in the Specs view.`
        : `The specs of ${this.name} cannot be shown: ${this.graphFile} ` +
          (fs.existsSync(this.graphFile) ? `is not readable (${(err as Error).message.split('\n')[0]})` : 'is missing') +
          '. Run "diloom: Rebuild the graph".';
    }
  }

  owns(file: string): boolean { return inside(file, this.codeRoot) || inside(file, this.specRoot); }
}

/** Whether a folder of specs holds one. */
function written(specs: string): boolean {
  try {
    return fs.readdirSync(specs, { withFileTypes: true }).some(d => d.isDirectory() ? written(path.join(specs, d.name)) : d.name === 'spec.md');
  } catch { return false; }
}

/** User-level links code folder -> specs folder (`diloom.projects`), so that specs kept
 *  outside a repository (code you do not own) need no file in that repository. */
export function linkedSpecRoots(): Record<string, string> {
  const raw = vscode.workspace.getConfiguration('diloom').get<Record<string, string>>('projects') ?? {};
  const out: Record<string, string> = {};
  for (const [code, spec] of Object.entries(raw)) {
    out[path.resolve(expandHome(code))] = path.resolve(expandHome(spec));
  }
  return out;
}

export async function linkSpecRoot(codeRoot: string, specRoot: string) {
  const conf = vscode.workspace.getConfiguration('diloom');
  const raw = { ...(conf.get<Record<string, string>>('projects') ?? {}) };
  raw[codeRoot] = specRoot;
  await conf.update('projects', raw, vscode.ConfigurationTarget.Global);
}

// openspec/config.yaml, the name OpenSpec reads; config.yml, diloom's earlier one, while only it exists.
export function configPath(specRoot: string): string {
  const yml = path.join(specRoot, 'openspec', 'config.yml');
  const yaml = path.join(specRoot, 'openspec', 'config.yaml');
  return !fs.existsSync(yaml) && fs.existsSync(yml) ? yml : yaml;
}

export function hasSpecs(dir: string): boolean {
  return ['config.yaml', 'config.yml', 'graph.json'].some(f => fs.existsSync(path.join(dir, 'openspec', f)));
}

export async function discoverProjects(): Promise<Project[]> {
  const folders = vscode.workspace.workspaceFolders?.map(f => f.uri.fsPath) ?? [];
  const setting = vscode.workspace.getConfiguration('diloom').get<string>('specRoot');
  if (setting && folders.length) {
    const specRoot = path.resolve(folders[0], setting);
    return [new Project(specRoot, codeRootOf(specRoot) ?? folders[0])];
  }
  const links = linkedSpecRoots();
  // the links of the folders opened, and of the applications below them
  const linked = Object.keys(links).filter(c => folders.some(f => c === f || inside(c, f)) && hasSpecs(links[c])).sort()
    .map(c => new Project(links[c], codeRootOf(links[c]) ?? c));
  const unlinked = folders.filter(f => !links[f] || !hasSpecs(links[f]));
  let specRoots = unlinked.filter(f => hasSpecs(f));   // an empty openspec/ folder is not a spec root
  if (!specRoots.length && !folders.some(f => links[f] && hasSpecs(links[f]))) {
    const found = await vscode.workspace.findFiles('**/openspec/{config.yaml,config.yml,graph.json}',
      '{**/node_modules/**,**/vendor/**,**/.git/**,**/.venv/**}', 100);
    specRoots = [...new Set(found.map(u => path.dirname(path.dirname(u.fsPath))))];
  }
  const seen = new Set(linked.map(p => p.specRoot));
  return [...linked, ...specRoots.filter(s => !seen.has(s)).sort().map(s => new Project(s, codeRootOf(s) ?? s))];
}

export function expandHome(p: string): string {
  return p.replace(/^~(?=$|[\\/])/, os.homedir());
}

export function codeRootOf(specRoot: string): string | undefined {
  try {
    const text = fs.readFileSync(configPath(specRoot), 'utf8');
    const m = /^code_root:\s*(.+?)\s*(?:#.*)?$/m.exec(text);
    if (!m) { return undefined; }
    const value = expandHome(m[1].replace(/^['"]|['"]$/g, ''));
    return path.resolve(specRoot, value);
  } catch {
    return undefined;
  }
}

export function inside(file: string, dir: string): boolean {
  const rel = path.relative(dir, file);
  return !!rel && !rel.startsWith('..') && !path.isAbsolute(rel);
}
