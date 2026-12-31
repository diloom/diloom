// Requirement sheet: one webview tab beside the editor, reused from one requirement to the next.
import * as crypto from 'crypto';
import * as vscode from 'vscode';
import { GNode, Graph, isSuspect, proofSays, proofWeak } from './graph';
import { Action, ACTIONS, buildPrompt, sendToAssistant } from './prompts';
import { Project } from './projects';
import { SHEET_HOLD_MS } from './reveal';
import { Model } from './views';

export interface PanelHooks {
  /** The command line that rebuilds graph.json, for the assistant. */
  rebuild(project: Project): string;
  /** Paths (relative to the code root) with uncommitted or staged changes. */
  changed(project: Project): Promise<Set<string>>;
}

type Msg =
  | { type: 'open'; file: string; line: number }
  | { type: 'req'; id: string }
  | { type: 'back' }
  | { type: 'copy'; text: string }
  | { type: 'ask'; action: Action }
  | { type: 'drift' };

export class RequirementPanel {
  private panel: vscode.WebviewPanel | undefined;
  // Entries name their project by spec root, which survives a re-discovery of the projects.
  private history: { spec: string; id: string; context?: string }[] = [];
  private renders = 0;

  constructor(private readonly model: Model, private readonly hooks: PanelHooks) {
    model.onDidChange(() => this.render());
  }

  /** Show a requirement; `context` is the artifact it was reached from, whose other requirements are listed as tabs. */
  show(spec: string, id: string, context?: string) {
    const cur = this.history[this.history.length - 1];
    if (!cur || cur.spec !== spec || cur.id !== id || cur.context !== context) { this.history.push({ spec, id, context }); }
    if (this.history.length > 50) { this.history.shift(); }
    if (!this.panel) {
      this.panel = vscode.window.createWebviewPanel('diloom.requirement', 'diloom',
        { viewColumn: vscode.ViewColumn.Beside, preserveFocus: true }, { enableScripts: true, enableFindWidget: true });
      this.panel.iconPath = new vscode.ThemeIcon('checklist');
      this.panel.onDidDispose(() => { this.panel = undefined; this.history = []; });
      this.panel.webview.onDidReceiveMessage((m: Msg) => this.receive(m));
    } else {
      this.panel.reveal(undefined, true);
    }
    this.render();
  }

  private receive(m: Msg) {
    switch (m.type) {
      case 'open': {
        // never over the sheet: alone in the first column, the code opens beside it;
        // focused, even when the click gives the focus back to the sheet (vscode.panel.012)
        const col = this.panel?.viewColumn === vscode.ViewColumn.One ? vscode.ViewColumn.Two : vscode.ViewColumn.One;
        vscode.commands.executeCommand('diloom.openLocation', m.file, m.line, col, SHEET_HOLD_MS);
        break;
      }
      case 'req': {
        const { cur, g } = this.current();
        if (!cur) { break; }
        const keep = cur.context && g?.reqsByArtifact.get(cur.context)?.some(r => r.id === m.id);
        this.show(cur.spec, m.id, keep ? cur.context : undefined);
        break;
      }
      case 'back':
        if (this.history.length > 1) { this.history.pop(); this.render(); }
        break;
      case 'copy':
        vscode.env.clipboard.writeText(m.text);
        vscode.window.setStatusBarMessage(`Copied ${m.text}`, 2000);
        break;
      case 'ask':
        this.ask(m.action);
        break;
      case 'drift':
        vscode.commands.executeCommand('diloom.driftStaged', this.current().project);
        break;
    }
  }

  private current() {
    const cur = this.history[this.history.length - 1];
    const project = cur && this.model.projects.find(p => p.specRoot === cur.spec);
    const g = project?.graph;
    return { cur, project, g, req: cur && g?.nodes.get(cur.id) };
  }

  private async ask(action: Action) {
    const { project, g, req: r } = this.current();
    if (!project || !g || !r) { return; }
    await sendToAssistant(buildPrompt(action, g, r, this.hooks.rebuild(project)));
  }

  private async render() {
    if (!this.panel) { return; }
    const ticket = ++this.renders;
    const { cur, project, g, req } = this.current();
    const changed = project ? await this.hooks.changed(project).catch(() => new Set<string>()) : new Set<string>();
    if (!this.panel || ticket !== this.renders) { return; }
    this.panel.title = req ? req.id : 'diloom';
    const nonce = crypto.randomBytes(16).toString('base64');
    const body = !g ? `<p>${h(project?.error ?? this.model.error ?? 'No graph loaded.')}</p>`
      : !req ? `<p>Requirement <code>${h(cur?.id ?? '')}</code> is not in the graph any more.</p>`
      : sheet(g, req, cur.context, this.history.length > 1, changed);
    this.panel.webview.html = page(this.panel.webview.cspSource, nonce, body);
  }
}

export function sheet(g: Graph, r: GNode, context: string | undefined, canGoBack: boolean,
  changed: Set<string> = new Set()): string {
  const out: string[] = [];
  const nav: string[] = [];
  if (canGoBack) { nav.push('<button data-back title="Back">← Back</button>'); }
  const src = g.location(r);
  if (src) { nav.push(`<button ${openAttrs(src.file, src.line)}>Open in spec</button>`); }
  nav.push(`<button data-copy="${h(r.id)}">Copy id</button>`);
  out.push(`<nav>${nav.join('')}</nav>`);

  const ctx = context ? g.nodes.get(context) : undefined;
  const siblings = context ? g.reqsByArtifact.get(context) ?? [] : [];
  if (ctx && siblings.length > 1) {
    out.push(`<div class="ctx">${h(ctx.symbol ?? ctx.title ?? ctx.id)} implements ${siblings.length} requirements</div>`);
    out.push('<div class="tabs">' + siblings.map(s =>
      `<a class="tab${s.id === r.id ? ' on' : ''}" data-req="${h(s.id)}">${statusDot(s)}${h(s.id)}</a>`).join('') + '</div>');
  }

  const cap = r.capability ? g.nodes.get(r.capability) : undefined;
  out.push(`<div class="crumbs">${h(r.module ?? '')}${cap ? ' › ' + link(g, cap, cap.title ?? cap.id) : ''}</div>`);
  out.push(`<h1>${md(r.title ?? r.id)}</h1>`);
  out.push('<div class="badges">' +
    `<span class="badge ${h(r.status ?? '')}">${h(r.status ?? 'unknown')}</span>` +
    (r.conformance ? `<span class="badge">${h(r.conformance)}</span>` : '') +
    (r.feature ? `<span class="badge">${h(r.feature)}</span>` : '') +
    (r.proof_level ? `<span class="badge proof${proofWeak(r) ? ' weak' : ''}" title="${h(proofSays(r))}">proof: ${h(r.proof_level)}${proofWeak(r) ? ' ⚠' : ''}</span>` : '') +
    (isSuspect(r) ? '<span class="badge suspect">suspect</span>' : '') + '</div>');

  const actions = ACTIONS.filter(a => a.when(g, r));
  out.push('<div class="actions"><span class="muted">Ask the assistant:</span>' + actions.map((a, i) =>
    `<button${i ? '' : ' class="primary"'} data-ask="${a.id}" title="${h(a.title)}">${h(a.label)}</button>`).join('') + '</div>');

  const touched = [...new Set([...(g.codeByReq.get(r.id) ?? []), ...(g.testsByReq.get(r.id) ?? [])]
    .map(n => n.path ?? '').filter(p => changed.has(p)))];
  if (touched.length) {
    out.push(`<section class="info">${touched.length} linked file${touched.length > 1 ? 's have' : ' has'} uncommitted changes: ` +
      touched.map(p => `<code>${h(p)}</code>`).join(', ') +
      ` <button data-drift title="Judge the staged changes against the specs with your coding assistant">Check staged changes</button></section>`);
  }

  const statement = r.statement_filled || r.statement;
  if (statement) { out.push(`<p class="statement">${md(statement)}</p>`); }
  const byProduct = Object.entries(r.statement_by_product ?? {});
  if (byProduct.length > 1) {
    out.push('<ul class="plain">' + byProduct.map(([p, s]) =>
      `<li><b>${h(g.nodes.get(p)?.title ?? p)}</b>: ${md(s)}</li>`).join('') + '</ul>');
  }
  for (const [p, why] of Object.entries(r.not_applicable ?? {})) {
    out.push(`<section class="warn"><h2>Not applicable in ${h(g.nodes.get(p)?.title ?? p)}</h2><p>${md(why)}</p></section>`);
  }
  const validations = Object.entries(r.validation ?? {});
  if (validations.length) {
    out.push('<div class="badges">' + validations.map(([p, s]) =>
      `<span class="badge">${h(g.nodes.get(p)?.title ?? p)}: ${h(s)}</span>`).join('') + '</div>');
  }

  if (r.contradiction?.length) {
    out.push('<section class="bad"><h2>Contradiction</h2><ul>' + r.contradiction.map(s => `<li>${md(s)}</li>`).join('') + '</ul></section>');
  }
  if (Array.isArray(r.suspect) && r.suspect.length) {
    out.push('<section class="warn"><h2>Suspect</h2><ul>' + r.suspect.map(s => `<li>${md(s)}</li>`).join('') + '</ul></section>');
  }

  const scenarios = g.scenariosByReq.get(r.id) ?? [];
  if (scenarios.length) {
    out.push(`<h2>Scenarios <span class="n">${scenarios.length}</span></h2>`);
    for (const s of scenarios) {
      out.push(`<div class="scenario"><div class="stitle">${link(g, s, s.title ?? s.id)}</div>` +
        (s.steps ?? []).map(st => `<div class="step"><b>${h(st.keyword ?? '')}</b> ${md(st.text)}</div>`).join('') + '</div>');
    }
  }

  const code = g.codeByReq.get(r.id) ?? [];
  out.push(`<h2>Code <span class="n">${code.length}</span></h2>`);
  out.push(code.length ? artifacts(g, code, changed) : '<p class="muted">No code linked.</p>');

  const tests = g.testsByReq.get(r.id) ?? [];
  out.push(`<h2>Tests <span class="n">${tests.length}</span></h2>`);
  out.push(tests.length ? artifacts(g, tests, changed) : '<p class="warn-text">No test verifies this requirement.</p>');

  const journeys = g.journeysByReq.get(r.id) ?? [];
  if (journeys.length) {
    out.push(`<h2>Journeys <span class="n">${journeys.length}</span></h2><ul class="plain">`);
    for (const j of journeys) {
      const role = g.roleOfJourney.get(j.journey.id);
      const step = j.step !== undefined ? j.journey.steps?.[j.step - 1] : undefined;
      out.push(`<li>${link(g, j.journey, j.journey.title ?? j.journey.id)}` +
        (role ? ` <span class="muted">· ${h(role.title ?? role.id)}</span>` : '') +
        (step ? `<div class="muted">step ${j.step}: ${md(step.text)}</div>` : '') + '</li>');
    }
    out.push('</ul>');
  }

  const roles = g.rolesByReq.get(r.id) ?? [];
  if (roles.length) {
    out.push('<h2>Roles</h2><div class="badges">' +
      roles.map(x => `<span class="badge">${link(g, x, x.title ?? x.id)}</span>`).join('') + '</div>');
  }
  return out.join('\n');
}

function artifacts(g: Graph, nodes: GNode[], changed: Set<string>): string {
  return '<ul class="plain code">' + nodes.map(n => {
    const loc = g.location(n);
    const where = `${n.path ?? ''}${n.lines ? ':' + n.lines[0] : ''}`;
    const others = (g.reqsByArtifact.get(n.id) ?? []).length - 1;
    return `<li><a ${loc ? openAttrs(loc.file, loc.line) : ''}>${h(n.symbol ?? n.title ?? n.id)}</a>` +
      ` <span class="muted">${h(n.kind ?? '')} · ${h(where)}${others > 0 ? ` · +${others} other req` : ''}</span>` +
      (n.path && changed.has(n.path) ? ' <span class="badge modified">modified</span>' : '') + '</li>';
  }).join('') + '</ul>';
}

function link(g: Graph, n: GNode, label: string): string {
  const loc = g.location(n);
  return loc ? `<a ${openAttrs(loc.file, loc.line)}>${h(label)}</a>` : h(label);
}

function openAttrs(file: string, line: number): string {
  return `data-file="${h(file)}" data-line="${line}" title="${h(file)}:${line}"`;
}

function statusDot(r: GNode): string {
  const cls = r.status === 'contradictory' ? 'red' : isSuspect(r) ? 'yellow' : r.status === 'confirmed' ? 'green' : 'grey';
  return `<span class="dot ${cls}"></span>`;
}

function h(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

/** Escaped text with `code` spans and **bold** (a parameter's value), the only markup of statements. */
function md(s: string): string {
  return h(s).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>');
}

function page(csp: string, nonce: string, body: string): string {
  return `<!DOCTYPE html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src ${csp} 'unsafe-inline'; script-src 'nonce-${nonce}';">
<style>
body { font-family: var(--vscode-font-family); font-size: var(--vscode-font-size); color: var(--vscode-foreground); padding: 0 20px 40px; line-height: 1.5; max-width: 900px; }
nav { position: sticky; top: 0; background: var(--vscode-editor-background); padding: 10px 0; display: flex; gap: 6px; border-bottom: 1px solid var(--vscode-panel-border); z-index: 1; }
button { background: var(--vscode-button-secondaryBackground); color: var(--vscode-button-secondaryForeground); border: none; padding: 3px 10px; border-radius: 2px; cursor: pointer; font: inherit; }
button:hover { background: var(--vscode-button-secondaryHoverBackground); }
.badge a { color: inherit; text-decoration: underline; }
a { color: var(--vscode-textLink-foreground); cursor: pointer; text-decoration: none; }
a:hover { text-decoration: underline; }
h1 { font-size: 1.5em; margin: 4px 0 8px; }
h1 code { font-size: .8em; font-weight: normal; }
h2 { font-size: 1.05em; margin: 22px 0 6px; text-transform: uppercase; letter-spacing: .04em; color: var(--vscode-descriptionForeground); }
.n { font-weight: normal; opacity: .7; }
code { font-family: var(--vscode-editor-font-family); background: var(--vscode-textCodeBlock-background); padding: 0 3px; border-radius: 3px; }
.crumbs, .ctx, .muted { color: var(--vscode-descriptionForeground); }
.crumbs { margin-top: 12px; }
.ctx { margin-top: 10px; font-size: .9em; }
.tabs { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; }
.tab { padding: 2px 8px; border: 1px solid var(--vscode-panel-border); border-radius: 10px; color: var(--vscode-foreground); }
.tab.on { background: var(--vscode-list-activeSelectionBackground); color: var(--vscode-list-activeSelectionForeground); }
.badges { display: flex; flex-wrap: wrap; gap: 6px; }
.badge { padding: 1px 8px; border-radius: 10px; background: var(--vscode-badge-background); color: var(--vscode-badge-foreground); font-size: .85em; }
.badge.confirmed { background: var(--vscode-charts-green); color: #000; }
.badge.contradictory { background: var(--vscode-charts-red); color: #fff; }
.badge.proof.weak { background: var(--vscode-charts-orange); color: #000; }
.badge.proposed { background: transparent; color: var(--vscode-descriptionForeground); border: 1px dashed var(--vscode-descriptionForeground); }
.badge.suspect { background: var(--vscode-charts-yellow); color: #000; }
.statement { font-size: 1.05em; margin: 14px 0; }
.warn { border-left: 3px solid var(--vscode-charts-yellow); background: var(--vscode-inputValidation-warningBackground); padding: 2px 14px; margin: 14px 0; }
.warn h2, .bad h2 { margin-top: 10px; }
.bad { border-left: 3px solid var(--vscode-charts-red); background: var(--vscode-inputValidation-errorBackground); padding: 2px 14px; margin: 14px 0; }
.warn-text { color: var(--vscode-charts-yellow); }
.scenario { border-left: 2px solid var(--vscode-panel-border); padding: 2px 12px; margin: 8px 0; }
.stitle { font-weight: 600; }
.step b { display: inline-block; min-width: 50px; color: var(--vscode-descriptionForeground); font-size: .85em; }
ul.plain { list-style: none; padding: 0; margin: 0; }
ul.plain li { padding: 3px 0; }
ul.code a { font-family: var(--vscode-editor-font-family); }
.actions { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 14px 0 4px; }
button.primary { background: var(--vscode-button-background); color: var(--vscode-button-foreground); }
button.primary:hover { background: var(--vscode-button-hoverBackground); }
.info { border-left: 3px solid var(--vscode-charts-blue); background: var(--vscode-inputValidation-infoBackground); padding: 8px 14px; margin: 12px 0; }
.badge.modified { background: var(--vscode-charts-blue); color: #fff; }
.dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 5px; }
.dot.green { background: var(--vscode-charts-green); } .dot.yellow { background: var(--vscode-charts-yellow); }
.dot.red { background: var(--vscode-charts-red); } .dot.grey { background: var(--vscode-descriptionForeground); }
</style></head><body>
${body}
<script nonce="${nonce}">
const vscode = acquireVsCodeApi();
document.addEventListener('click', e => {
  const el = e.target.closest('[data-file],[data-req],[data-back],[data-copy],[data-ask],[data-drift]');
  if (!el) return;
  e.preventDefault();
  if (el.dataset.file) vscode.postMessage({ type: 'open', file: el.dataset.file, line: Number(el.dataset.line) });
  else if (el.dataset.req) vscode.postMessage({ type: 'req', id: el.dataset.req });
  else if (el.dataset.copy) vscode.postMessage({ type: 'copy', text: el.dataset.copy });
  else if (el.dataset.ask) vscode.postMessage({ type: 'ask', action: el.dataset.ask });
  else if (el.dataset.drift !== undefined) vscode.postMessage({ type: 'drift' });
  else vscode.postMessage({ type: 'back' });
});
</script></body></html>`;
}
