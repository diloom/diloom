// Plays journey.describe-my-code: from a repository without specs to a first requirement read.
// The repository holds two applications. The model is played: `diloom bundle shop --run` writes
// the specs of the fixture; everything else (the look, init, estimate, graph) is the real command.
const childProcess = require('child_process');
const fs = require('fs');
const path = require('path');

module.exports = {
  journey: 'journey.describe-my-code',
  async prepare({ tmp, project, diloom }) {
    const back = path.join(project, 'back');
    const answer = path.join(tmp, 'answer');
    fs.mkdirSync(back);
    fs.mkdirSync(answer);
    for (const f of ['specs', 'roles.yml']) { fs.renameSync(path.join(project, 'openspec', f), path.join(answer, f)); }
    fs.rmSync(path.join(project, 'openspec'), { recursive: true });
    for (const d of ['shop', 'tests']) { fs.renameSync(path.join(project, d), path.join(back, d)); }
    fs.writeFileSync(path.join(back, 'requirements.txt'), '');
    fs.mkdirSync(path.join(project, 'web', 'app', 'orders'), { recursive: true });
    fs.writeFileSync(path.join(project, 'web', 'package.json'), '{"dependencies": {"next": "15"}}');
    fs.writeFileSync(path.join(project, 'web', 'app', 'orders', 'page.tsx'), 'export default function Page() { return null; }\n');
    const git = (...a) => childProcess.execFileSync('git', ['-c', 'user.name=e2e', '-c', 'user.email=e2e@example.com', ...a],
      { cwd: project, stdio: 'pipe' });
    git('init', '-q'); git('add', '.'); git('commit', '-qm', 'start');
    const bin = path.join(tmp, 'bin');
    fs.mkdirSync(bin);
    const script = (name, body) => { fs.writeFileSync(path.join(bin, name), `#!/bin/sh\n${body}\n`, { mode: 0o755 }); return path.join(bin, name); };
    script('claude', 'exit 1');
    const played = script('diloom', `if [ "$1" = bundle ]; then
  while [ $# -gt 0 ]; do [ "$1" = --spec-root ] && spec=$2; shift; done
  echo "reading the unit"; sleep 2; cp -R '${answer}/.' "$spec/openspec/"; exit
fi
exec '${diloom}' "$@"`);
    return { settings: { 'diloom.path': played, 'window.dialogStyle': 'custom' }, env: { PATH: `${bin}:${process.env.PATH}` } };
  },
  async play(h) {
    const { page } = h;
    const toast = (text) => h.until(async () => (await h.text('.notification-toast')).find(t => t.includes(text)), `no message says "${text}"`, 20000);
    const press = async (label) => { await page.locator('.notification-toast .monaco-button', { hasText: label }).first().click(); await h.sleep(600); };

    h.step(1, 'the application to describe');
    await h.showDiloom();
    await page.locator('.sidebar .monaco-button', { hasText: 'Set Up Specs' }).click();
    const apps = await h.until(async () => { const r = await h.quickItems(); return r.length === 2 && r; }, 'the two applications are not offered');
    h.expect(apps[0].includes('back') && apps[0].includes('Python') && apps[1].includes('web') && apps[1].includes('Next.js'), `offered: ${apps}`);
    await h.shot('applications');
    await page.keyboard.press('Enter');

    h.step(2, 'where the specs are kept');
    await h.until(async () => (await h.quickItems())[0]?.includes('With the code'), 'the place of the specs is not asked');
    await h.shot('place');
    await page.keyboard.press('Enter');
    await toast('back is ready, with 1 unit to describe. Start with shop');
    h.expect(fs.existsSync(path.join(h.project, 'back', 'openspec', 'config.yaml')), 'no back/openspec/config.yaml');
    h.expect(!(await h.text('.statusbar-item')).some(t => t === 'diloom'), 'the status bar warns about a project just set up');
    await h.shot('ready');

    h.step(3, 'a first unit extracted');
    await press('Extract shop');
    await page.locator('.monaco-dialog-box').waitFor({ state: 'visible', timeout: 10000 });
    await h.shot('extract');
    await page.locator('.monaco-dialog-box .monaco-button', { hasText: 'Extract with Claude Code' }).click();
    await h.sleep(1200);
    await h.shot('running');
    await toast('requirements written for shop');
    await h.shot('written');

    h.step(4, 'the requirements read');
    await press('Read Them');
    const sheet = await h.sheet();
    h.expect((await sheet.locator('body').innerText()).includes('Quantity between 1'), 'the sheet shows no requirement of shop');
    await h.until(async () => (await h.rows('Specs')).some(r => /^shop.*3 requirements/.test(r)), 'the Specs view does not count them');
    await h.shot('read');
    await h.cmd('diloom: First steps');       // what was done before the guide was opened is ticked
    const done = () => page.locator('[data-done-step-id][aria-checked=true]')
      .evaluateAll(all => all.map(x => x.getAttribute('data-done-step-id').split('#').pop()));
    const all = ['command', 'changes', 'setup', 'extract'];
    await h.until(async () => { const d = await done(); return all.every(s => d.includes(s)); }, 'what is done is not ticked in the guide');
    await h.shot('guide');
  },
};
