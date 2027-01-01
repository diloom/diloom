#!/usr/bin/env node
// Plays the user journeys of diloom in the real VS Code.
//
//   npm run e2e [-- journeys/find-a-requirement.js ...]     (default: every journeys/*.js)
//
// Each scenario plays one journey of diloom's own specs (openspec/journeys/<id>.md,
// whose `played_by:` names the scenario). For each one:
//   - a fresh copy of e2e/fixture/ (a tiny project with its specs) and its graph;
//   - an isolated VS Code (own profile, no other extension) running this extension
//     from its sources (compile first: npm run compile);
//   - the scenario marks its steps (h.step(n)), checks what the user sees
//     (h.expect), takes screenshots (h.shot) into e2e/out/<journey>/.
// The results go to openspec/journeys/_played.json of diloom: passed or failed,
// the failing step, the date, the versions, and the fingerprints of the code of
// the requirements each journey meets (`diloom proofs print`): `diloom graph`
// attaches them to the journeys and says when one was played on other code
// (review.proofs.002). Exit code 1 when a journey fails.
//
// Environment: VSCODE_PATH (the VS Code executable; default: the macOS app.
// On Linux, the file `code` at the root of its archive; without a screen, under xvfb-run),
// DILOOM (the diloom command; default: `diloom` on PATH), E2E_KEEP=1 (keep the copies),
// E2E_VSIX (a packaged extension: installed and played in place of the sources, what a user
// gets; nothing is written in _played.json, which is about the code of this repository).
const { _electron } = require('playwright-core');
const childProcess = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const E2E = __dirname;
const EXT = path.resolve(E2E, '..');
const SPEC_ROOT = path.resolve(EXT, '..', '..');            // diloom's own openspec/
const PLAYED = path.join(SPEC_ROOT, 'openspec', 'journeys', '_played.json');
const VSCODE = process.env.VSCODE_PATH || '/Applications/Visual Studio Code.app/Contents/MacOS/Code';
const VSIX = process.env.E2E_VSIX && path.resolve(process.env.E2E_VSIX);
const DILOOM = process.env.DILOOM || which('diloom')
  || [path.join(os.homedir(), '.local', 'bin', 'diloom'), '/opt/homebrew/bin/diloom', '/usr/local/bin/diloom']
    .find(p => fs.existsSync(p)) || 'diloom';   // uv / pipx installs, when not on PATH

function which(cmd) {
  try { return childProcess.execFileSync('/usr/bin/which', [cmd], { encoding: 'utf8' }).trim(); } catch { return ''; }
}

class Failure extends Error {}

// review.proofs.002: the fingerprints of the code each journey played, from diloom;
// a diloom too old to give them leaves the runs as they are (read as unbound).
function withPrints(results) {
  const ids = results.filter(r => r.journey).map(r => r.journey);
  if (!ids.length) { return results; }
  try {
    const out = childProcess.execFileSync(DILOOM, ['proofs', '--repo', SPEC_ROOT, 'print', '--json', ...ids],
      { encoding: 'utf8', cwd: SPEC_ROOT, stdio: ['ignore', 'pipe', 'pipe'] });
    const prints = JSON.parse(out);
    return results.map(r => (r.journey && prints[r.journey] ? { ...r, code: prints[r.journey] } : r));
  } catch (e) {
    console.log(`  (no code fingerprints: ${String(e.message || e).split('\n')[0]})`);
    return results;
  }
}

function fixture(tmp) {
  const project = path.join(tmp, 'project');
  fs.cpSync(path.join(E2E, 'fixture'), project, { recursive: true });
  childProcess.execFileSync(DILOOM, ['graph'], { cwd: project, stdio: 'pipe' });
  const user = path.join(tmp, 'user', 'User');
  fs.mkdirSync(user, { recursive: true });
  fs.writeFileSync(path.join(user, 'settings.json'), JSON.stringify({
    'diloom.path': DILOOM, 'diloom.assistant': 'clipboard',
    'workbench.startupEditor': 'none', 'security.workspace.trust.enabled': false,
    'update.mode': 'none', 'telemetry.telemetryLevel': 'off', 'extensions.autoUpdate': false,
    'window.restoreWindows': 'none', 'workbench.tips.enabled': false, 'chat.disableAIFeatures': true,
    'workbench.secondarySideBar.defaultVisibility': 'hidden',
  }, null, 1));
  return project;
}

/** The packaged extension, installed in the profile of a journey by the command of VS Code itself. */
function install(tmp) {
  const code = process.platform === 'darwin' ? path.resolve(VSCODE, '..', '..', 'Resources', 'app', 'bin', 'code')
    : path.join(path.dirname(VSCODE), 'bin', 'code');
  childProcess.execFileSync(code, [`--user-data-dir=${tmp}/user`, `--extensions-dir=${tmp}/exts`, '--install-extension', VSIX],
    { stdio: 'pipe' });
}

function helpers(page, app, project, out, result) {
  let shots = 0;
  const h = {
    page, app, project,
    sleep: ms => page.waitForTimeout(ms),
    /** Mark the start of step n of the journey (1-based, as in its spec). */
    step: (n, label) => { result.step = n; console.log(`  step ${n}${label ? ': ' + label : ''}`); },
    expect: (ok, what) => { if (!ok) { throw new Failure(what); } },
    shot: async (name) => {
      const f = path.join(out, `${String(++shots).padStart(2, '0')}-${name}.png`);
      await page.screenshot({ path: f });
      result.shots.push(path.relative(SPEC_ROOT, f));
    },
    text: async (sel) => (await page.locator(sel).allInnerTexts()).map(t => t.replace(/\s+/g, ' ').trim()),
    /** Run a command by its title through the command palette. */
    cmd: async (title) => {
      // the palette does not offer a command of diloom before the extension has started: opened again until it does
      for (let i = 0; ; i++) {
        await page.keyboard.press('ControlOrMeta+Shift+P');
        const box = page.locator('.quick-input-widget input');
        await box.waitFor({ state: 'visible', timeout: 10000 });
        await box.fill('>' + title);
        await page.waitForTimeout(600);
        if ((await h.quickItems())[0]?.toLowerCase().includes(title.toLowerCase())) { break; }
        if (i === 15) { throw new Failure(`the command "${title}" is not offered`); }
        await page.keyboard.press('Escape');
        await page.waitForTimeout(400);
      }
      await page.keyboard.press('Enter');
      await page.waitForTimeout(800);
    },
    /** The messages shown at the bottom right. */
    notifications: async () => h.text('.notifications-toasts .notification-list-item'),
    quickItems: async () => h.text('.quick-input-widget .monaco-list-row'),
    /** Type a filter in the open quick pick and accept the first item. */
    pick: async (filter) => {
      await page.locator('.quick-input-widget').waitFor({ state: 'visible', timeout: 10000 });
      if (filter) { await page.keyboard.type(filter); await page.waitForTimeout(500); }
      const items = await h.quickItems();
      await page.keyboard.press('Enter');
      await page.waitForTimeout(800);
      return items;
    },
    /** The diloom container in the side bar, opened once. */
    showDiloom: async () => {
      if (!(await page.locator('.sidebar .pane-header .title', { hasText: 'Changes' }).isVisible().catch(() => false))) {
        await page.locator('.activitybar [aria-label^="diloom"]').first().click();
      }
      await page.waitForTimeout(1500);
    },
    /** Unfold a view of the side bar, by its title. */
    unfold: async (view) => {
      const header = page.locator('.sidebar .pane-header', { hasText: view }).first();
      if ((await header.getAttribute('aria-expanded')) !== 'true') { await header.click(); await page.waitForTimeout(800); }
    },
    rows: async (view) => h.text(`.sidebar .pane:has(.title:text("${view}")) .monaco-list-row`),
    /** The requirement sheet (webview) once it shows something. */
    sheet: async () => {
      for (let i = 0; i < 60; i++) {
        const f = page.frames().find(x => x.url().includes('fake.html'));
        if (f && await f.locator('nav').count().catch(() => 0)) { return f; }
        await page.waitForTimeout(250);
      }
      throw new Failure('the requirement sheet did not open');
    },
    clipboard: () => app.evaluate(({ clipboard }) => clipboard.readText()),
    activeTab: async () => (await h.text('.editor-group-container.active .tab.active'))[0] ?? '',
    cursor: async () => (await h.text('.statusbar-item')).join(' ').match(/Ln (\d+), Col (\d+)/)?.slice(1).map(Number),
    /** Open a file of the project in the editor, cursor at line (1-based). */
    open: async (rel, line) => {
      await page.keyboard.press('ControlOrMeta+P');
      await page.waitForTimeout(400);
      await page.keyboard.type(rel);
      const [name, dir] = [path.basename(rel), path.dirname(rel)];
      await h.until(async () => { const first = (await h.quickItems())[0]; return first?.includes(name) && (dir === '.' || first.includes(dir)); },
        `${rel} is not found`);
      await page.waitForTimeout(300);
      await page.keyboard.press('Enter');
      await page.waitForTimeout(2000);
      if (line) { await h.goto(line); }
    },
    goto: async (line, col) => {
      await page.keyboard.press('Control+G');
      await page.keyboard.type(col ? `${line}:${col}` : String(line));
      await page.keyboard.press('Enter');
      await page.waitForTimeout(300);
    },
    /** Replace the whole (logical) line n of the active editor. */
    replaceLine: async (n, text) => {
      await h.goto(n);
      await page.keyboard.press('ControlOrMeta+L');
      await page.keyboard.type(text + '\n');
    },
    save: async () => { await page.keyboard.press('ControlOrMeta+S'); await page.waitForTimeout(800); },
    problems: async () => {
      await h.cmd('View: Focus Problems (Errors, Warnings, Infos)');
      await page.waitForTimeout(1200);
      return h.text('.markers-panel [role=treeitem]');
    },
    /** Wait until fn() is truthy (polling), or fail with `what`. */
    until: async (fn, what, ms = 10000) => {
      const end = Date.now() + ms;
      let last;
      while (Date.now() < end) {
        last = await fn().catch(() => undefined);
        if (last) { return last; }
        await page.waitForTimeout(300);
      }
      throw new Failure(what);
    },
  };
  return h;
}

async function play(script) {
  const scenario = require(path.resolve(script));
  const version = JSON.parse(fs.readFileSync(path.join(EXT, 'package.json'), 'utf8')).version;
  const result = { journey: scenario.journey, script: path.relative(SPEC_ROOT, path.resolve(script)),
    result: 'failed', step: 0, error: '', date: new Date().toISOString().slice(0, 19) + 'Z',
    extension: version, vscode: '', shots: [] };
  const out = path.join(E2E, 'out', (scenario.journey || path.basename(script)).replace(/^journey\./, ''));
  fs.rmSync(out, { recursive: true, force: true });
  fs.mkdirSync(out, { recursive: true });
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'diloom-e2e-'));
  console.log(`${scenario.journey}  (${result.script})`);
  let app, cleanup;
  try {
    const project = fixture(tmp);
    if (VSIX) { install(tmp); }
    // A journey may prepare more: a git repository, a fake server, settings, environment.
    const extra = scenario.prepare ? await scenario.prepare({ tmp, project, diloom: DILOOM }) : {};
    if (extra.settings) {
      const file = path.join(tmp, 'user', 'User', 'settings.json');
      fs.writeFileSync(file, JSON.stringify({ ...JSON.parse(fs.readFileSync(file, 'utf8')), ...extra.settings }, null, 1));
    }
    cleanup = extra.cleanup;
    app = await _electron.launch({
      // VSCODE_CLI: the PATH is the one given here, VS Code does not ask the login shell for its own
      env: { ...process.env, VSCODE_CLI: '1', ...(extra.env || {}) },
      executablePath: VSCODE,
      args: [...(VSIX ? [] : [`--extensionDevelopmentPath=${EXT}`]), `--user-data-dir=${tmp}/user`,
        '--use-mock-keychain', '--password-store=basic',      // no window of the system asking for a password
        `--extensions-dir=${tmp}/exts`, '--disable-workspace-trust', '--skip-welcome',
        '--skip-release-notes', '--disable-telemetry', '--no-sandbox', '--new-window', project],
      timeout: 60000,
    });
    const page = await app.firstWindow();
    result.vscode = await app.evaluate(({ app: a }) => a.getVersion()).catch(() => '');
    await page.waitForSelector('.monaco-workbench', { timeout: 60000 });
    await page.waitForTimeout(3000);
    const h = helpers(page, app, project, out, result);
    await scenario.play(h);
    result.result = 'passed';
    await h.shot('end');
  } catch (err) {
    result.error = err instanceof Failure ? err.message : String(err.message || err).split('\n')[0];
    console.log(`  FAILED at step ${result.step}: ${result.error}`);
    if (app) {
      const page = await app.firstWindow().catch(() => null);
      if (page) {
        const f = path.join(out, 'failure.png');
        await page.screenshot({ path: f }).catch(() => {});
        result.shots.push(path.relative(SPEC_ROOT, f));
      }
    }
  } finally {
    if (app) { await app.close().catch(() => {}); }
    if (cleanup) { await Promise.resolve(cleanup()).catch(() => {}); }
    if (!process.env.E2E_KEEP) { fs.rmSync(tmp, { recursive: true, force: true }); }
  }
  console.log(`  ${result.result}`);
  return result;
}

(async () => {
  const scripts = process.argv.slice(2).length ? process.argv.slice(2)
    : fs.readdirSync(path.join(E2E, 'journeys')).filter(f => f.endsWith('.js')).sort()
        .map(f => path.join(E2E, 'journeys', f));
  let failed = 0;
  const results = [];
  for (const script of scripts) {
    const r = await play(script);
    results.push(r);
    if (r.result !== 'passed') { failed++; }
  }
  if (VSIX) {
    console.log(`\n${scripts.length - failed}/${scripts.length} journeys passed · ${path.basename(VSIX)}`);
    process.exit(failed ? 1 : 0);
  }
  // read at the end: several runs side by side each add their own results
  const played = fs.existsSync(PLAYED) ? JSON.parse(fs.readFileSync(PLAYED, 'utf8')) : {};
  for (const r of withPrints(results)) {
    if (r.journey) { played[r.journey] = r; }
  }
  fs.mkdirSync(path.dirname(PLAYED), { recursive: true });
  fs.writeFileSync(PLAYED, JSON.stringify(Object.fromEntries(Object.entries(played).sort()), null, 1) + '\n');
  console.log(`\n${scripts.length - failed}/${scripts.length} journeys passed · ${path.relative(process.cwd(), PLAYED)}`);
  process.exit(failed ? 1 : 0);
})();
