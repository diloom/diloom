// What the Builds view shows of a run: its line and its report. No vscode here, so the
// tests of diloom read it as it is (tests/test_vscode_builds.py, with node).

export interface Run {
  ref: string; title: string; url: string; tracker: string; state: 'running' | 'ready' | 'question' | 'failed' | 'submitted';
  branch: string; base: string; base_sha: string; worktree: string; reason: string; commits: string[]; files: string[];
  summary: string; product?: string; question: string; change_url: string; started: string; ended: string;
  specs?: { repo: string; worktree: string; branch: string; base: string; base_sha: string; change_url: string };
  code_closed?: boolean;    // agent.local.043: from the queue, its code closed while it waits for its specs
  held_by_base?: string[];  // vscode.builds.013: ready, not submitted, these files conflicting with its base
}

/** What `diloom agent queue` says of a submitted run still in review. */
export interface Review { ref: string; waiting: string; change_url: string; specs_change_url: string; code_closed?: boolean }

/** agent.local.043: the runs as the queue sees them, a run whose code was closed while it
 *  waits for its specs saying so. */
export function withReview(runs: Run[], review: Review[]): Run[] {
  const closed = new Set(review.filter(v => v.code_closed).map(v => v.ref));
  return runs.map(r => closed.has(r.ref) ? { ...r, code_closed: true } : r);
}

export const STATES: Record<Run['state'], { label: string; icon: string; color?: string }> = {
  running: { label: 'building…', icon: 'sync~spin' },
  ready: { label: 'ready for review', icon: 'pass', color: 'testing.iconPassed' },
  question: { label: 'asks a question', icon: 'question', color: 'charts.yellow' },
  failed: { label: 'failed', icon: 'error', color: 'testing.iconFailed' },
  submitted: { label: 'submitted', icon: 'git-pull-request' },
};

/** A ticket waiting for a build, from `diloom agent queue`. */
export interface Ticket { ref: string; title: string; url: string; requirements: string[]; product: string; resume?: boolean; why?: 'answer' | 'changes' | '' }

/** What the view knows of a project: its tickets waiting, its runs and why the queue could
 *  not be read, if so; a string when even the runs could not be read. */
export interface Listing { tickets: Ticket[]; runs: Run[]; error?: string }

export type ProjectLine = { kind: 'group'; group: 'waiting' | 'runs'; count: number } | { kind: 'message'; text: string };

export const NO_TRACKER = 'No ticket tracker connected';
export const PLUG_ONE = 'Name your tracker under connectors: in openspec/config.yaml: its tickets marked ready are then '
  + 'listed here, for your assistant to build. Click to open the file.';

/** vscode.builds.001: the lines of a project in the Builds view: Waiting and Runs, or what
 *  went wrong; with no tracker, how to plug one, the runs still listed if there are some. */
export function projectLines(got: Listing | string): ProjectLine[] {
  if (typeof got === 'string') { return [{ kind: 'message', text: got }]; }
  const lines: ProjectLine[] = got.error
    ? [{ kind: 'message', text: /no tracker/.test(got.error) ? NO_TRACKER : got.error }]
    : [{ kind: 'group', group: 'waiting', count: got.tickets.length }];
  if (got.runs.length || !got.error) { lines.push({ kind: 'group', group: 'runs', count: got.runs.length }); }
  return lines;
}

/** vscode.builds.001: the label of a group and, empty, what it says instead of a count. */
export function groupLine(group: 'waiting' | 'runs', count: number): { label: string; description: string } {
  return {
    label: group === 'waiting' ? 'Waiting' : 'Runs',
    description: count ? String(count) : group === 'waiting' ? 'no ticket waits' : 'none',
  };
}

/** #12 on a forge, SHOP-12 on Jira. */
export function refLabel(ref: string): string { return /^\d+$/.test(ref) ? '#' + ref : ref; }

/** vscode.builds.007: a change request by its reference on its code host, from its url:
 *  !9 for a merge request of GitLab, #9 for a pull request of GitHub, Gitea or Bitbucket. */
export function changeRef(url: string): string {
  const m = /\/(-\/merge_requests|pulls?|pull-requests)\/(\d+)\/?(?:[?#].*)?$/.exec(url || '');
  if (!m) { return ''; }
  return (m[1] === '-/merge_requests' ? '!' : '#') + m[2];
}

/** The line of a run in the Builds view: its label, its description, its context and,
 *  once submitted, the change request its action opens (vscode.builds.007). The reference
 *  comes before the state: a narrow side bar cuts the end of the description. On specs
 *  apart, the reference of the specs' change request follows the code's, and both are
 *  offered to open, the code's first (vscode.builds.012). A ready run held back because its
 *  base conflicts with it says it waits for a merge of its base, its tooltip naming the
 *  files (vscode.builds.013). */
export function runLine(r: Run): {
  label: string; description: string; context: string; open: string; tooltip: string;
  changes: { of: 'code' | 'specs'; ref: string; url: string }[];
} {
  const s = STATES[r.state] ?? STATES.failed;
  const changes = r.state !== 'submitted' ? []
    : ([['code', r.change_url], ['specs', r.specs?.change_url || '']] as const)
      .filter(([, url]) => url).map(([of, url]) => ({ of, ref: changeRef(url), url }));
  const change = changes.map(c => c.ref).filter(Boolean).join(' ');
  const held = r.state === 'ready' && r.held_by_base?.length ? r.held_by_base : [];
  return {
    changes,
    label: `${refLabel(r.ref)} ${r.title}`,
    description: held.length ? `waits for a merge of its base ${r.base}`
      : r.state === 'ready' ? `${s.label} · ${r.files.length} file${r.files.length === 1 ? '' : 's'}`
      : r.state === 'submitted' && r.code_closed   // agent.local.043
        ? `${change ? `${change} · ` : ''}code closed without merge, its specs still open`
      : change ? `${change} · ${s.label}` : s.label,
    context: `build-run-${r.state}`,
    open: changes[0]?.url || '',
    tooltip: [`**${r.title}** · \`${r.branch}\``,
      held.length ? `Waits for a merge of its base \`${r.base}\`, which conflicts with it on:\n${held.map(f => `- ${f}`).join('\n')}`
        : r.reason,
      r.question && `Question: ${r.question}`, r.summary, r.change_url, r.specs?.change_url].filter(Boolean).join('\n\n'),
  };
}

/** What `diloom agent merge-base` answers: the files left in conflict, on disk. */
export interface Merged { ref: string; message: string; conflicts: { path: string; file: string; of: 'code' | 'specs' }[] }

/** vscode.builds.014: the base merged in the worktree of a held run, the files in conflict
 *  to open for the developer to resolve, and what to tell them. */
export function mergedBase(r: Run, m: Merged): { open: string[]; message: string } {
  const open = m.conflicts.map(c => c.file);
  return {
    open,
    message: open.length
      ? `${r.base} is merged in the work on ${refLabel(r.ref)}, ${open.length} file${open.length === 1 ? '' : 's'} `
        + `in conflict: ${m.conflicts.map(c => c.path).join(', ')}. Resolve them, then submit the run again.`
      : `${r.base} is merged in the work on ${refLabel(r.ref)}, without conflict. Submit the run again.`,
  };
}

/** vscode.builds.003, 009: what a changed file of a run is diffed between, both sides read
 *  from git: a file of the specs apart (`specs:` before its path) between the base of the
 *  specs and the branch of their worktree, in the specs repository; any other between the
 *  base of the code and the run's branch, in `codeRoot`. */
export function diffSides(r: Run, file: string, codeRoot: string): { repo: string; file: string; base: string; head: string } {
  if (file.startsWith('specs:') && r.specs) {
    return { repo: r.specs.repo, file: file.slice('specs:'.length), base: r.specs.base_sha, head: r.specs.branch };
  }
  return { repo: codeRoot, file, base: r.base_sha, head: r.branch };
}

/** vscode.builds.008: the report of a run, named after it (no slash: the name is a path);
 *  once submitted, its change request by its reference, linked to it (vscode.builds.010). */
export function runReport(r: Run): { name: string; content: string } {
  const link = (url: string) => `[${changeRef(url) || url}](${url})`;
  const specs = r.specs?.change_url;    // vscode.builds.011: the one of the specs apart, beside the code's
  const change = r.state === 'submitted' && r.change_url
    ? `Change request: ${link(r.change_url)}${specs ? ` for the code, ${link(specs)} for the specs` : ''}  \n` : '';
  return {
    name: `${refLabel(r.ref)} ${r.title}`.replace(/[\\/]/g, '∕'),
    content: [
      `# ${refLabel(r.ref)} ${r.title}`,
      `State: ${STATES[r.state]?.label ?? r.state}${r.reason ? ` (${r.reason})` : ''}  \n` + change +
        `Branch: \`${r.branch}\` from \`${r.base}\`  \nWorktree: ${r.worktree}`,
      r.question && `## Question\n\n${r.question}`, r.product && `## For the product owner\n\n${r.product}`,
      r.summary && `## For the technical review\n\n${r.summary}`,
      r.commits.length && `## Commits\n\n${r.commits.map(c => `- ${c}`).join('\n')}`,
      r.files.length && `## Files\n\n${r.files.map(f => `- ${f}`).join('\n')}`,
    ].filter(Boolean).join('\n\n') + '\n',
  };
}
