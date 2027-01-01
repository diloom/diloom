// What the Changes view says of a route, above that route in its code: the same words, from
// the same comparison (changes.ts), one click from the file before and after.
//
// diloom reads the files on disk. While a file is being edited its lines are followed, and a
// route whose own lines are being edited says nothing until the file is saved and compared
// again: no line rather than one above the wrong route.
import * as vscode from 'vscode';
import { Change, ChangedRoute, ChangeItem, ChangesTree, Comparison, ICONS, IGNORED, linesOf, onDisk, Section } from './changes';

/** The sections that speak of routes still there. */
const OF_ROUTES = /^(opened|unsure|changed|closed|added|moved|responses-changed|responses-added)$/;
/** The titles count several routes; a line speaks of one. */
const ONE: Record<string, string> = { added: 'New route' };
const LONGEST = 140;

interface Said { line: number; text: string; section: Section; change: Change; routes: ChangedRoute[] }

/** What a comparison says of the routes of one file: one entry per line and sentence. */
export function saidOf(c: Comparison, folder: string, file: string): Said[] {
  const out = new Map<string, Said>();
  for (const section of c.sections.filter(s => OF_ROUTES.test(s.kind))) {
    for (const change of section.entries.filter(e => !e.gone)) {
      const said = section.kind.startsWith('responses-') ? change.label : change.detail;
      const text = [ONE[section.kind] ?? section.title, said].filter(Boolean).join(': ');
      for (const route of change.routes.length ? change.routes : [change]) {
        if (route.gone || onDisk(folder, c.top, route.file) !== file) { continue; }
        const key = `${route.line}\n${text}`;
        const same = out.get(key);
        if (same) { same.routes.push(route); } else { out.set(key, { line: route.line, text, section, change, routes: [route] }); }
      }
    }
  }
  return [...out.values()];
}

/** Where a line (from 0) of the text compared is now; undefined when it is among the lines being edited. */
export function follow(was: string[], now: string[], line: number): number | undefined {
  const most = Math.min(was.length, now.length);
  let head = 0;
  while (head < most && was[head] === now[head]) { head++; }
  if (line < head) { return line; }
  let tail = 0;
  while (tail < most - head && was[was.length - 1 - tail] === now[now.length - 1 - tail]) { tail++; }
  return line >= was.length - tail && line < was.length ? line + now.length - was.length : undefined;
}

/** The first of the decorators (`@`) or attributes (`#[`) written over a line, or the line itself. */
export function aboveDecorators(lines: string[], line: number): number {
  const indent = (l: string) => l.length - l.trimStart().length;
  let top = line;
  for (let i = line - 1; i >= 0; i--) {
    const l = lines[i];
    if (!l.trim() || indent(l) < indent(lines[line])) { break; }
    if (indent(l) > indent(lines[line])) { continue; }          // the arguments of a decorator over several lines
    if (/^\s*(@|#\[)/.test(l)) { top = i; } else if (!/^\s*([)\]}]|#|\/\/)/.test(l)) { break; }
  }
  return top;
}

export class ChangeLenses implements vscode.CodeLensProvider {
  private emitter = new vscode.EventEmitter<void>();
  readonly onDidChangeCodeLenses = this.emitter.event;

  constructor(private changes: ChangesTree, private on: () => boolean) {
    changes.onDidCompare(() => this.refresh());
  }

  refresh() { this.emitter.fire(); }

  provideCodeLenses(document: vscode.TextDocument): vscode.CodeLens[] {
    const file = document.uri.fsPath;
    const folder = vscode.workspace.getWorkspaceFolder(document.uri)?.uri.fsPath;
    if (!this.on() || !folder || IGNORED.test(file)) { return []; }
    const latest = this.changes.latest(folder);
    const was = latest?.texts.get(file);
    if (!latest || !was) { return []; }
    const now = linesOf(document.getText());
    return saidOf(latest.comparison, folder, file).flatMap(said => {
      const at = follow(was, now, said.line - 1);
      if (at === undefined) { return []; }
      const top = new vscode.Position(aboveDecorators(now, at), 0);
      const many = said.routes.length > 1 ? ` (${said.routes.length} routes)` : '';
      const text = said.text.length > LONGEST ? said.text.slice(0, LONGEST - 1) + '…' : said.text;
      const item: ChangeItem = { kind: 'route', folder, change: said.change, route: said.routes[0] };
      return [new vscode.CodeLens(new vscode.Range(top, top), {
        title: `$(${ICONS[said.section.kind]}) ${text}${many}`,
        tooltip: [...said.routes.map(r => r.label), said.text, 'Click to see the file before and after.'].join('\n'),
        command: 'diloom.changes.diff', arguments: [item],
      })];
    });
  }
}
