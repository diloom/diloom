// Plays journey.open-diloom-for-the-first-time: no diloom command on the computer. The one installed is
// the command of PyPI, by the real uv: what a new user gets today. Needs the network, and uv.
const childProcess = require('child_process');
const fs = require('fs');
const path = require('path');

const MAIN = `from fastapi import Depends, FastAPI

app = FastAPI()


def get_admin_user(): ...


@app.post("/refund")
def refund(user=Depends(get_admin_user)):
    return {}
`;

/** The file of a tool of this computer, by the PATH. */
function tool(name) {
  const file = (process.env.PATH || '').split(path.delimiter).map(d => path.join(d, name)).find(f => fs.existsSync(f));
  if (!file) { throw new Error(`${name} is not on this computer`); }
  return fs.realpathSync(file);
}

module.exports = {
  journey: 'journey.open-diloom-for-the-first-time',
  async prepare({ tmp, project }) {
    const found = ['/opt/homebrew/bin/diloom', '/usr/local/bin/diloom'].find(f => fs.existsSync(f));
    if (found) { throw new Error(`${found} is there: the extension finds it, and this computer is not a new one`); }
    fs.rmSync(project, { recursive: true, force: true });       // the copy of the fixture: no specs here
    fs.mkdirSync(project);
    fs.writeFileSync(path.join(project, 'requirements.txt'), 'fastapi\n');
    fs.writeFileSync(path.join(project, 'main.py'), MAIN);
    const git = (...a) => childProcess.execFileSync('git', ['-c', 'user.name=Dev', '-c', 'user.email=dev@example.com', ...a], { cwd: project });
    git('init', '-q', '-b', 'main'); git('add', '-A'); git('commit', '-qm', 'Start');
    fs.writeFileSync(path.join(project, 'main.py'), MAIN.replace('user=Depends(get_admin_user)', ''));
    const home = path.join(tmp, 'home'), bin = path.join(tmp, 'bin');
    fs.mkdirSync(home); fs.mkdirSync(bin);
    fs.symlinkSync(tool('uv'), path.join(bin, 'uv'));
    // a new home, a PATH with uv alone, and no shell of the user asked for its own (VSCODE_CLI)
    const env = { HOME: home, PATH: `${bin}:/usr/bin:/bin`, VSCODE_CLI: '1' };
    for (const name of Object.keys(process.env)) { if (/^(UV|PIPX|XDG|PIP)_/.test(name)) { env[name] = undefined; } }
    return { settings: { 'diloom.path': undefined, 'window.dialogStyle': 'custom', 'workbench.startupEditor': undefined }, env };
  },
  async play(h) {
    const done = () => h.page.locator('[data-done-step-id][aria-checked=true]')
      .evaluateAll(all => all.map(x => x.getAttribute('data-done-step-id').split('#').pop()));

    h.step(1, 'the command is missing, and said so');
    await h.showDiloom();
    const line = h.page.locator('.sidebar .pane:has(.title:text("Changes")) .monaco-list-row', { hasText: 'Install the diloom command' });
    await h.until(() => line.isVisible(), 'the Changes view does not offer to install the command', 20000);
    await h.shot('missing');

    h.step(2, 'the first steps');
    await h.page.locator('.sidebar a', { hasText: 'First steps' }).click();
    const button = h.page.locator('.getting-started-step .monaco-button, .gettingStartedContainer .monaco-button', { hasText: 'Install It' });
    await h.until(() => button.isVisible(), 'the guide does not open on the installation of the command');
    h.expect(!(await done()).includes('command'), 'the command is missing, and its step is ticked');
    await h.shot('first-steps');

    h.step(3, 'what will run, before it runs');
    await button.click();
    const dialog = h.page.locator('.monaco-dialog-box');
    await h.until(() => dialog.isVisible(), 'nothing is asked before the installation');
    const asked = (await dialog.innerText()).replace(/\s+/g, ' ');
    h.expect(asked.includes('uv tool install diloom[lsp]'), `the question does not show what will run: ${asked}`);
    await h.shot('question');
    await dialog.locator('.monaco-button', { hasText: /^Install$/ }).click();

    h.step(4, 'installed, and my change is read');
    await h.until(async () => (await h.notifications()).some(t => t.includes('its command is installed')),
      'the command was not installed', 240000);
    const rows = await h.until(async () => { const r = await h.rows('Changes'); return r.some(t => t.includes('/refund')) && r; },
      'installed, and the view does not read the code', 30000);
    h.expect(rows.some(t => t.includes('Lost every guard')), `the route that lost its guard is not said: ${rows}`);
    await h.until(async () => (await done()).includes('command'), 'the command is installed, and its step is not ticked');
    await h.shot('read');
  },
};
