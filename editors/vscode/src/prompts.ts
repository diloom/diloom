// Requests handed to the coding assistant from a requirement sheet.
import * as path from 'path';
import * as vscode from 'vscode';
import { GNode, Graph } from './graph';
import { info } from './say';

export type Action = 'suspect' | 'test' | 'confirm' | 'explain';

export const ACTIONS: { id: Action; label: string; title: string; when: (g: Graph, r: GNode) => boolean }[] = [
  {
    id: 'suspect', label: 'Fix the suspect', title: 'Ask the assistant to check the suspect in the code and fix it',
    when: (_g, r) => Array.isArray(r.suspect) && r.suspect.length > 0,
  },
  {
    id: 'test', label: 'Write a test', title: 'Ask the assistant for a test that verifies this requirement',
    when: (g, r) => !(g.testsByReq.get(r.id)?.length),
  },
  {
    id: 'confirm', label: 'Confirm against the code', title: 'Ask the assistant to check the statement against the code',
    when: (_g, r) => r.status !== 'confirmed',
  },
  {
    id: 'explain', label: 'Explain', title: 'Ask the assistant to walk through how the code meets this requirement',
    when: () => true,
  },
];

export function buildPrompt(action: Action, g: Graph, r: GNode, rebuild: string): string {
  const rel = (file: string) => path.relative(g.root, file).split(path.sep).join('/') || file;
  const spec = g.location(r);
  const code = (g.codeByReq.get(r.id) ?? []).map(n => `- ${n.path}${n.lines ? `:${n.lines[0]}-${n.lines[1]}` : ''} (${n.symbol ?? n.title}, ${n.kind})`);
  const tests = (g.testsByReq.get(r.id) ?? []).map(n => `- ${n.path}${n.lines ? `:${n.lines[0]}` : ''} (${n.symbol ?? n.title})`);
  const scenarios = (g.scenariosByReq.get(r.id) ?? []).map(s =>
    `- ${s.title}: ` + (s.steps ?? []).map(st => `${st.keyword} ${st.text}`).join(' / '));
  const suspects = Array.isArray(r.suspect) ? r.suspect.map(s => `- ${s}`) : [];
  const contradictions = (r.contradiction ?? []).map(s => `- ${s}`);

  const context = [
    `Requirement \`${r.id}\` — ${r.title} (status: ${r.status ?? 'unknown'})`,
    spec ? `Spec: ${rel(spec.file)}:${spec.line}` : '',
    '',
    `Statement: ${r.statement ?? '(none)'}`,
    contradictions.length ? `\nContradiction (code, tests and docs disagree):\n${contradictions.join('\n')}` : '',
    suspects.length ? `\nSuspect:\n${suspects.join('\n')}` : '',
    scenarios.length ? `\nScenarios:\n${scenarios.join('\n')}` : '',
    code.length ? `\nCode linked to it:\n${code.join('\n')}` : '\nNo code is linked to it yet.',
    tests.length ? `\nTests linked to it:\n${tests.join('\n')}` : '\nNo test verifies it yet.',
  ].filter(l => l !== '').join('\n');

  const specUpdate = spec
    ? `Then update the requirement block in ${rel(spec.file)} (line ${spec.line}) so it matches the code, ` +
      `and rebuild the graph with \`${rebuild}\`.`
    : `Then rebuild the graph with \`${rebuild}\`.`;

  const ask: Record<Action, string> = {
    suspect:
      'Check each suspect line above against the code. For each one, say whether it is a real defect. ' +
      'For a real one, propose the smallest fix and a test that fails before it and passes after; ' +
      'show me the plan before editing. For a false alarm, explain why. ' + specUpdate +
      ' Remove only the suspect lines that are settled.',
    test:
      'Write a test that verifies this requirement, following the scenarios above and the conventions of the ' +
      'existing tests of this code base. Run it. If the code does not meet the requirement, stop and tell me ' +
      'instead of changing the code. ' + specUpdate + ' Add the test to the requirement\'s links.',
    confirm:
      'Read the linked code and tell me, point by point, whether the statement and the scenarios describe what ' +
      'the code really does. Quote the lines. If they do, change the status to **confirmed**; if not, correct the ' +
      'statement or add a Suspect line. When code, tests or docs disagree, keep the status **contradictory** ' +
      'and say what each one says on a `- Contradiction:` line, not on a Suspect line. ' + specUpdate,
    explain:
      'Walk me through how the linked code meets this requirement: entry point, checks, data written, and the ' +
      'cases the statement does not cover. Do not edit anything.',
  };
  return `${context}\n\n${ask[action]}`;
}

/** Hands a request to the coding assistant: Claude Code takes an initial prompt as the 2nd
 *  argument of claude-vscode.editor.open; any other assistant gets it through the clipboard. */
export async function sendToAssistant(prompt: string): Promise<void> {
  await vscode.env.clipboard.writeText(prompt);
  const assistant = vscode.workspace.getConfiguration('diloom').get<string>('assistant', 'claude-code');
  if (assistant === 'claude-code' && vscode.extensions.getExtension('anthropic.claude-code')) {
    try {
      await vscode.commands.executeCommand('claude-vscode.editor.open', undefined, prompt);
      vscode.window.setStatusBarMessage('diloom: request sent to Claude Code (also in the clipboard)', 4000);
      return;
    } catch { /* fall back to the clipboard */ }
  }
  info('the request is copied: paste it into your coding assistant.');
}

/** The request for the drift check of staged changes: answer diloom's judge requests,
 *  collect them into the report, summarise it. Nothing is edited. */
export function buildDriftPrompt(specRoot: string, items: { request: string; answer: string }[], collect: string): string {
  return [
    `diloom drift check of the staged changes. ${items.length} request(s) to answer; paths are relative to ${specRoot}:`,
    ...items.map(i => `- read ${i.request} and write ONLY its answer to ${i.answer}`),
    '',
    'Each request file says what to judge and the exact JSON to write; read the linked code when the request ' +
    'is not enough to decide. When every answer is written, run:',
    '',
    `    ${collect}`,
    '',
    'Then tell me, in a short table, which requirements drift and why. For a violation, point to the line to ' +
    'fix; for an evolution, show the proposed amendment. Do not edit the code or the specs.',
  ].join('\n');
}
