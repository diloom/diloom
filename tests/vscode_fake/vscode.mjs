// A fake of the `vscode` module: what the extension's code uses, its activation included.
// The test sets globalThis.vscodeState before importing the code under test:
//   config: { 'diloom.specRoot': ..., 'diloom.projects': {...} }   settings by section.key
//                             (update writes there too)
//   folders: [path, ...]      workspace folders
//   found: [path, ...]        what workspace.findFiles answers
//   extensions: [id, ...]     installed extensions; 'vscode.git' has its API, without a repository at first
//   failCommands: true        executeCommand of a command not registered throws
//   active: path              the file of the active text editor
//   answers: [...]            what the user answers, in order, to the dialogs that offer a
//                             choice: a quick pick (the item whose label or description holds
//                             the answer), an input box, an open dialog (a path), a message
//                             with buttons (the button); undefined dismisses
//   exits: [code, ...]        how the tasks started end, in order (none left: 0; null: the task goes on)
// and reads back globalThis.vscodeLog: clipboard, messages (every message shown), dialogs
// ([kind, text, labels of the choices or value offered, and the detail of a modal message]
// of each dialog offering a choice), status, commands (every command
// executed), updates, panels (webview panels: title, webview.html and send(message), which
// plays a message of the page), terminals (their options and sent text; a task is one, with its shellPath and shellArgs), watchers (pattern,
// fire(kind) and disposed), views (tree views by id: provider, badge, message), output, opened
// (URIs opened outside), shown (documents shown), bars (status bar items: text, tooltip, visible),
// lenses (code lens providers: selector, provider).
// globalThis.vscodeFire.config(keys) and .folders() play a change of settings or folders; .repository(head) a
// repository that git opens, and gives the function that moves its head.
import * as fs from 'node:fs';

const state = () => globalThis.vscodeState ?? (globalThis.vscodeState = {});
const log = () => globalThis.vscodeLog ?? (globalThis.vscodeLog = {
  clipboard: [], messages: [], dialogs: [], status: [], commands: [], updates: [], panels: [], terminals: [],
  watchers: [], views: {}, output: [], opened: [], shown: [], bars: [], lenses: [] });
const registered = new Map();
const disposable = { dispose() {} };

export class EventEmitter {
  constructor() { this.listeners = []; this.event = f => { this.listeners.push(f); return { dispose() {} }; }; }
  fire(v) { for (const f of this.listeners) { f(v); } }
  dispose() {}
}
const configChanged = new EventEmitter();
const foldersChanged = new EventEmitter();
const repositoryOpened = new EventEmitter();
globalThis.vscodeFire = {
  config: keys => configChanged.fire({ affectsConfiguration: k => keys.includes(k) }),
  folders: () => foldersChanged.fire({}),
  repository: HEAD => {
    const changed = new EventEmitter();
    const repo = { state: { HEAD, onDidChange: changed.event } };
    repositoryOpened.fire(repo);
    return to => { repo.state.HEAD = to; changed.fire(); };
  },
};

export class Disposable { constructor(f) { this.dispose = f ?? (() => {}); } }
export class ThemeColor { constructor(id) { this.id = id; } }
export class ThemeIcon { constructor(id, color) { this.id = id; this.color = color; } }
export const TreeItemCollapsibleState = { None: 0, Collapsed: 1, Expanded: 2 };
export class TreeItem { constructor(label, collapsibleState) { this.label = label; this.collapsibleState = collapsibleState; } }
export class MarkdownString {
  constructor(value = '') { this.value = value; }
  appendMarkdown(text) { this.value += text; return this; }
  appendText(text) { this.value += text; return this; }
}
const uri = (scheme, p, fragment = '', query = '') => ({
  scheme, fsPath: p, path: p, fragment, query,
  with: c => uri(c.scheme ?? scheme, c.path ?? p, c.fragment ?? fragment, c.query ?? query),
  toString: () => `${scheme}://${p}${query ? '?' + query : ''}${fragment ? '#' + fragment : ''}`,
});
export const Uri = {
  file: p => uri('file', p),
  parse: s => { const m = /^(\w[\w+.-]*):(?:\/\/)?([^?#]*)(?:\?([^#]*))?(?:#(.*))?$/.exec(s); return m ? uri(m[1], m[2], m[4] ?? '', m[3] ?? '') : uri('file', s); },
  from: c => uri(c.scheme, c.path ?? '', c.fragment ?? '', c.query ?? ''),
};
export class Position { constructor(line, character) { this.line = line; this.character = character; } }
export class Range { constructor(start, end) { this.start = start; this.end = end; } }
export class CodeLens { constructor(range, command) { this.range = range; this.command = command; } }
export class RelativePattern { constructor(base, pattern) { this.base = base.fsPath ?? base; this.pattern = pattern; } }
export const ViewColumn = { Active: -1, Beside: -2, One: 1, Two: 2 };
export const StatusBarAlignment = { Left: 1, Right: 2 };
export const ConfigurationTarget = { Global: 1, Workspace: 2, WorkspaceFolder: 3 };
export const ProgressLocation = { SourceControl: 1, Window: 10, Notification: 15 };

/** The next answer of the user, for a dialog of `kind` showing `text` with `choices`. */
function answer(kind, text, choices, value, detail) {
  log().dialogs.push([kind, text, choices ? choices.map(c => typeof c === 'string' ? c : c.label) : value,
    ...(detail === undefined ? [] : [detail])]);
  const queue = state().answers ?? [];
  const a = queue.length ? queue.shift() : undefined;
  if (a === undefined || !choices) { return a; }
  return choices.find(c => typeof c === 'string' ? c === a
    : [c.label, c.description].some(s => typeof s === 'string' && s.includes(a)));
}
function message(m, ...rest) {
  log().messages.push(m);
  const items = rest.filter(x => typeof x === 'string');
  const options = rest.find(x => x && typeof x === 'object') ?? {};
  return Promise.resolve(items.length ? answer('message', m, items, undefined, options.detail) : undefined);
}

export const workspace = {
  getConfiguration(section) {
    return {
      get: (key, fallback) => {
        const v = (state().config ?? {})[`${section}.${key}`];
        return v === undefined ? fallback : v;
      },
      update: async (key, value, target) => {
        log().updates.push([`${section}.${key}`, value, target]);
        (state().config ?? (state().config = {}))[`${section}.${key}`] = value;
      },
    };
  },
  get workspaceFolders() {
    const folders = state().folders;
    return folders ? folders.map(p => ({ uri: Uri.file(p), name: p.split('/').pop() })) : undefined;
  },
  getWorkspaceFolder: u => (workspace.workspaceFolders ?? []).find(f => u.fsPath.startsWith(f.uri.fsPath + '/')),
  findFiles: async () => (state().found ?? []).map(p => Uri.file(p)),
  createFileSystemWatcher: pattern => {
    const on = { change: new EventEmitter(), create: new EventEmitter(), delete: new EventEmitter() };
    const w = {
      base: pattern.base ?? '', pattern: pattern.pattern ?? pattern, disposed: false,
      onDidChange: on.change.event, onDidCreate: on.create.event, onDidDelete: on.delete.event,
      fire: (kind, file) => on[kind].fire(Uri.file(file ?? pattern.base)),
      dispose() { w.disposed = true; },
    };
    log().watchers.push(w);
    return w;
  },
  onDidSaveTextDocument: () => disposable,
  onDidChangeConfiguration: configChanged.event,
  onDidChangeWorkspaceFolders: foldersChanged.event,
  registerTextDocumentContentProvider: () => disposable,
  openTextDocument: async u => ({ uri: u }),
  fs: { stat: async u => fs.promises.stat(u.fsPath) },
};
export const languages = {
  setTextDocumentLanguage: async d => d,
  registerCodeLensProvider: (selector, provider) => { log().lenses.push({ selector, provider }); return disposable; },
};
export const window = {
  showInformationMessage: message,
  showWarningMessage: message,
  showErrorMessage: message,
  showQuickPick: async (items, opts) => answer('quickPick', opts?.placeHolder, await items),
  showInputBox: async opts => answer('inputBox', opts?.prompt, undefined, opts?.value),
  showOpenDialog: async opts => { const p = answer('openDialog', opts?.title); return p === undefined ? undefined : [Uri.file(p)]; },
  withProgress: async (opts, task) => task({ report() {} }, { isCancellationRequested: false, onCancellationRequested: () => disposable }),
  setStatusBarMessage: (m, ms) => { log().status.push([m, ms]); return { dispose() {} }; },
  createStatusBarItem: () => { const i = { visible: false, show() { i.visible = true; }, hide() { i.visible = false; }, dispose() {} }; log().bars.push(i); return i; },
  createOutputChannel: name => ({
    name, append: t => log().output.push(t), appendLine: t => log().output.push(t + '\n'),
    show() { log().output.push('<shown>'); }, clear() {}, dispose() {},
  }),
  createTerminal: opts => {
    const t = { ...opts, shown: false, sent: [], show() { t.shown = true; }, sendText(s) { t.sent.push(s); }, dispose() {} };
    log().terminals.push(t);
    return t;
  },
  createTreeView: (id, opts) => {
    const v = { id, options: opts, provider: opts?.treeDataProvider, badge: undefined, message: undefined, dispose() {} };
    log().views[id] = v;
    return v;
  },
  registerTreeDataProvider: (id, provider) => { log().views[id] = { id, provider, dispose() {} }; return disposable; },
  onDidChangeWindowState: () => disposable,
  onDidChangeActiveTextEditor: () => disposable,
  get activeTextEditor() {
    const p = state().active;
    return p ? { document: { uri: Uri.file(p) } } : undefined;
  },
  showTextDocument: async (document, opts) => { log().shown.push(document.uri?.fsPath ?? document.fsPath); return { document, opts }; },
  createWebviewPanel: (viewType, title, show, options) => {
    const receivers = [];
    const disposers = [];
    const panel = {
      viewType, title, options, viewColumn: ViewColumn.Two, reveals: 0,
      webview: { html: '', cspSource: 'vscode-webview:', onDidReceiveMessage: f => { receivers.push(f); return { dispose() {} }; } },
      reveal() { panel.reveals++; },
      onDidDispose: f => { disposers.push(f); return { dispose() {} }; },
      dispose() { disposers.forEach(f => f()); },
      send: m => receivers.forEach(f => f(m)),
    };
    log().panels.push(panel);
    return panel;
  },
};
export class Task {
  constructor(definition, scope, name, source, execution) { Object.assign(this, { definition, scope, name, source, execution }); }
}
export class ProcessExecution { constructor(process, args, options) { Object.assign(this, { process, args, options }); } }
export const TaskScope = { Global: 1, Workspace: 2 };
export const TaskRevealKind = { Always: 1, Silent: 2, Never: 3 };
export const TaskPanelKind = { Shared: 1, Dedicated: 2, New: 3 };
const processEnded = new EventEmitter();
const taskEnded = new EventEmitter();
export const tasks = {
  executeTask: async task => {
    const { process: shellPath, args: shellArgs, options } = task.execution;
    log().terminals.push({ name: task.name, cwd: options.cwd, env: options.env, shellPath, shellArgs, sent: [],
      shown: task.presentationOptions?.reveal === TaskRevealKind.Always });
    const execution = { task, terminate() {} };
    const exits = state().exits ?? [];
    const exitCode = exits.length ? exits.shift() : 0;
    if (exitCode !== null) {
      setTimeout(() => { processEnded.fire({ execution, exitCode }); taskEnded.fire({ execution }); }, 5);
    }
    return execution;
  },
  onDidEndTaskProcess: f => { processEnded.event(f); return { dispose() { processEnded.listeners = processEnded.listeners.filter(x => x !== f); } }; },
  onDidEndTask: f => { taskEnded.event(f); return { dispose() { taskEnded.listeners = taskEnded.listeners.filter(x => x !== f); } }; },
};
export const commands = {
  registerCommand: (id, f) => { registered.set(id, f); return { dispose() { registered.delete(id); } }; },
  executeCommand: async (...args) => {
    log().commands.push(args);
    const f = registered.get(args[0]);
    if (f) { return f(...args.slice(1)); }
    if (state().failCommands) { throw new Error('command failed'); }
  },
};
export const extensions = { getExtension: id => ((state().extensions ?? []).includes(id)
  ? { id, isActive: true, exports: { getAPI: () => ({ repositories: [], onDidOpenRepository: repositoryOpened.event }) } } : undefined) };
export const version = '1.99.0';
export const env = {
  appName: 'Cursor',
  clipboard: { writeText: async t => { log().clipboard.push(t); } },
  openExternal: async u => { log().opened.push(u.toString()); return true; },
};
