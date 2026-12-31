// Read-only model of openspec/graph.json for the views and the status bar.
// Paths in the graph (artifact paths, `source` fields) are relative to the code root.
import * as fs from 'fs';
import * as path from 'path';

export interface GNode {
  id: string;
  type: string;
  title?: string;
  source?: string;
  status?: string;
  module?: string;
  modules?: string[];
  capability?: string;
  statement?: string;
  statement_filled?: string;                       // {parameters} replaced by the values
  statement_by_product?: Record<string, string>;  // when products set different values
  not_applicable?: Record<string, string>;        // product id -> reason
  validation?: Record<string, string>;            // product id -> validated | rejected | to_review
  conformance?: string;
  proof_level?: string;                           // none | anchored | stated | tested | passed | played
  proof?: { result?: string; date?: string; state?: string; changed?: string[] };
  suspect?: string[] | boolean;
  contradiction?: string[];
  path?: string;
  symbol?: string;
  kind?: string;
  lines?: [number, number];
  feature?: string;
  goal?: string;
  requirement?: string;
  steps?: { keyword?: string; text: string; requirements?: string[] }[];
}

interface GEdge { from: string; to: string; type: string; step?: number }

export interface JourneyStep { journey: GNode; step: number | undefined }

export interface Location { file: string; line: number }

export class Graph {
  readonly nodes = new Map<string, GNode>();
  readonly products: GNode[] = [];
  readonly capsByModule = new Map<string, GNode[]>();
  readonly reqsByCap = new Map<string, GNode[]>();
  readonly codeByReq = new Map<string, GNode[]>();
  readonly testsByReq = new Map<string, GNode[]>();
  readonly reqsByArtifact = new Map<string, GNode[]>();
  readonly artifactsByPath = new Map<string, GNode[]>();
  readonly suspects: GNode[] = [];
  readonly scenariosByReq = new Map<string, GNode[]>();
  readonly rolesByReq = new Map<string, GNode[]>();
  readonly journeysByReq = new Map<string, JourneyStep[]>();
  readonly roleOfJourney = new Map<string, GNode>();
  readonly requirements: GNode[] = [];

  constructor(readonly file: string, readonly root: string) {
    const raw = JSON.parse(fs.readFileSync(file, 'utf8')) as { nodes: GNode[]; edges: GEdge[] };
    for (const n of raw.nodes) {
      this.nodes.set(n.id, n);
      if (n.type === 'product') { this.products.push(n); }
      if (n.type === 'capability') { push(this.capsByModule, n.module ?? '(none)', n); }
      if (n.type === 'artifact' && n.path) { push(this.artifactsByPath, n.path, n); }
      if (n.type === 'requirement') { this.requirements.push(n); if (isSuspect(n)) { this.suspects.push(n); } }
    }
    for (const e of raw.edges) {
      const from = this.nodes.get(e.from);
      const to = this.nodes.get(e.to);
      if (!from || !to) { continue; }
      if (e.type === 'contains') { push(this.reqsByCap, e.from, to); }
      if (e.type === 'implements') { push(this.codeByReq, e.to, from); push(this.reqsByArtifact, e.from, to); }
      if (e.type === 'verifies') { push(this.testsByReq, e.to, from); push(this.reqsByArtifact, e.from, to); }
      if (e.type === 'has_scenario') { push(this.scenariosByReq, e.from, to); }
      if (e.type === 'concerns') { push(this.rolesByReq, e.from, to); }
      if (e.type === 'performed_by') { this.roleOfJourney.set(e.from, to); }
      if (e.type === 'encounters') {
        const list = this.journeysByReq.get(e.to) ?? [];
        list.push({ journey: from, step: e.step });
        this.journeysByReq.set(e.to, list);
      }
    }
    const byId = (a: GNode, b: GNode) => a.id.localeCompare(b.id, undefined, { numeric: true });
    for (const list of [...this.capsByModule.values(), ...this.reqsByCap.values()]) { list.sort(byId); }
    for (const list of this.artifactsByPath.values()) { list.sort((a, b) => (a.lines?.[0] ?? 0) - (b.lines?.[0] ?? 0)); }
    this.suspects.sort(byId);
    this.requirements.sort(byId);
  }

  /** The requirement whose `source` points at this spec file and line, if any. */
  requirementAt(file: string, line: number): GNode | undefined {
    return this.requirements.find(r => {
      const loc = this.location(r);
      return loc && loc.file === file && loc.line === line;
    });
  }

  modules(): string[] {
    const declared = this.products.flatMap(p => p.modules ?? []);
    const rest = [...this.capsByModule.keys()].filter(m => !declared.includes(m)).sort();
    return [...new Set([...declared, ...rest])].filter(m => this.capsByModule.has(m));
  }

  /** `source` is "path" or "path:line", relative to the code root. */
  location(n: GNode): Location | undefined {
    if (n.type === 'artifact' && n.path) {
      return { file: path.resolve(this.root, n.path), line: n.lines?.[0] ?? 1 };
    }
    if (!n.source) { return undefined; }
    const m = /^(.*?)(?::(\d+))?$/.exec(n.source)!;
    return { file: path.resolve(this.root, m[1]), line: m[2] ? Number(m[2]) : 1 };
  }

  /** Artifacts of a file (absolute path) that are linked to at least one requirement or test. */
  linkedArtifacts(file: string): GNode[] {
    const rel = path.relative(this.root, file).split(path.sep).join('/');
    return (this.artifactsByPath.get(rel) ?? []).filter(a => this.reqsByArtifact.has(a.id));
  }

  requirementsOfFile(file: string): GNode[] {
    const seen = new Map<string, GNode>();
    for (const a of this.linkedArtifacts(file)) {
      for (const r of this.reqsByArtifact.get(a.id) ?? []) { seen.set(r.id, r); }
    }
    return [...seen.values()];
  }
}

/** How a requirement is proved, in words (review.proofs.009; diloom/proofs.py says the same). */
export function proofSays(n: GNode): string {
  const date = n.proof?.date ?? '?';
  const says: Record<string, string> = {
    played: 'played in a journey on the current code',
    passed: `its tests passed on ${date}`,
    tested: 'tests linked, no run recorded on this code',
    stated: 'rule written in the code, no test',
    anchored: 'code anchored, no test',
    none: 'no code yet',
  };
  let text = says[n.proof_level ?? 'none'] ?? (n.proof_level ?? 'none');
  if (n.proof?.state === 'stale') {
    text += `; the proof of ${date} no longer holds: its ${(n.proof.changed ?? []).join(' and ')} changed`;
  } else if (n.proof?.result === 'failed') {
    text += `; its tests failed on ${date}`;
  }
  return text;
}

/** A proof that no longer holds, or a failed run: worth a look. */
export function proofWeak(n: GNode): boolean {
  return n.proof?.state === 'stale' || n.proof?.result === 'failed';
}

export function isSuspect(n: GNode): boolean {
  return Array.isArray(n.suspect) ? n.suspect.length > 0 : !!n.suspect;
}

function push<K, V>(map: Map<K, V[]>, key: K, value: V) {
  const list = map.get(key);
  if (list) { if (!list.includes(value)) { list.push(value); } } else { map.set(key, [value]); }
}
