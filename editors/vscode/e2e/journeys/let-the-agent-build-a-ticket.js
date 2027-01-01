// Plays journey.let-the-agent-build-a-ticket. The project is a git repository whose
// origin is a bare one; its tickets are on a GitHub in memory; the assistant is a
// small script playing Claude Code (it builds, or asks a question, as told).
const childProcess = require('child_process');
const fs = require('fs');
const path = require('path');
const github = require('../fake-github');

const AGENT = `
import os, subprocess, sys
sys.stdin.read()
mode = open(os.environ['FAKE_AGENT_MODE']).read().strip()
if mode == 'question':
    open('.diloom-agent/question.md', 'w').write('shop.orders.003: may an admin cancel a delivered order?')
    sys.exit(0)
with open('shop/orders.py', 'a') as fh:
    fh.write('\\n\\ndef delivery_date(order):\\n    return order.date\\n')
with open('tests/test_delivery.py', 'w') as fh:
    fh.write('def test_delivery_date():\\n    assert True\\n')
subprocess.run(['git', 'add', '-A', 'shop', 'tests'], check=True)
subprocess.run(['git', 'commit', '-qm', 'Delivery date', '--trailer', 'Diloom-Requirement: shop.orders.004'], check=True)
open('.diloom-agent/summary.md', 'w').write('shop.orders.004: delivery_date in shop/orders.py, tested by tests/test_delivery.py.')
`;

let gh;
const git = (cwd, ...args) => childProcess.execFileSync('git', ['-C', cwd, ...args], { encoding: 'utf8' }).trim();

async function row(h, text) {
  const r = h.page.locator('.sidebar .pane:has(.title:text("Builds")) .monaco-list-row', { hasText: text }).first();
  await r.waitFor({ timeout: 20000 });
  return r;
}

async function action(h, text, label) {
  const r = await row(h, text);
  await r.hover();
  await r.locator(`.action-label[aria-label^="${label}"]`).click();
}

async function dialog(h, button) {
  const b = h.page.locator('.monaco-dialog-box .monaco-button', { hasText: button });
  await b.waitFor({ timeout: 10000 });
  await b.click();
}

module.exports = {
  journey: 'journey.let-the-agent-build-a-ticket',
  async prepare({ tmp, project }) {
    gh = await github.start();
    gh.add(12, '[Shop] Delivery date', ['shop.orders.004']);
    gh.add(13, '[Shop] Cancel a delivered order', ['shop.orders.003']);
    fs.appendFileSync(path.join(project, 'openspec', 'config.yaml'),
      `connectors:\n  code_host: github\n  code_host_url: ${gh.url}\n  code_host_repo: team/shop\n`);
    const env = { GIT_AUTHOR_NAME: 'Robin Dev', GIT_AUTHOR_EMAIL: 'dev@example.com',
      GIT_COMMITTER_NAME: 'Robin Dev', GIT_COMMITTER_EMAIL: 'dev@example.com' };
    const run = (...args) => childProcess.execFileSync('git', args, { cwd: project, env: { ...process.env, ...env } });
    run('init', '-q', '-b', 'main');
    fs.writeFileSync(path.join(project, '.gitignore'), 'openspec/graph.json\n.diloom/\n__pycache__/\n');
    run('add', '-A'); run('commit', '-qm', 'shop');
    const bare = path.join(tmp, 'shop.git');
    childProcess.execFileSync('git', ['clone', '-q', '--bare', project, bare]);
    run('remote', 'add', 'origin', bare); run('fetch', '-q', 'origin');
    run('branch', '-q', '-u', 'origin/main'); run('remote', 'set-head', 'origin', 'main');
    run('config', 'user.name', 'Robin Dev'); run('config', 'user.email', 'dev@example.com');
    const script = path.join(tmp, 'fake_agent.py');
    fs.writeFileSync(script, AGENT);
    const mode = path.join(tmp, 'agent-mode');
    fs.writeFileSync(mode, 'build');
    this.tmp = tmp; this.bare = bare; this.mode = mode;
    return {
      settings: { 'diloom.agent.command': `python3 ${script}`, 'diloom.agent.minutes': 5, 'window.dialogStyle': 'custom' },
      env: { ...env, DILOOM_CODE_HOST_TOKEN: 'ghp-e2e', DILOOM_CODE_HOST_URL: gh.url, DILOOM_AGENT_WORKTREES: path.join(tmp, 'worktrees'),
        FAKE_AGENT_MODE: mode, GITHUB_TOKEN: '', GH_TOKEN: '' },
      cleanup: () => gh.stop(),
    };
  },
  async play(h) {
    const self = module.exports;
    h.step(1, 'the tickets waiting');
    await h.showDiloom();
    await h.unfold('Builds');
    await h.until(async () => (await h.rows('Builds')).some(r => r.includes('#12 [Shop] Delivery date') && r.includes('shop.orders.004')),
      'ticket 12 is not listed as waiting');
    h.expect((await h.rows('Builds')).some(r => r.includes('#13')), 'ticket 13 is not listed');
    await h.shot('waiting');

    h.step(2, 'the agent builds #12');
    fs.writeFileSync(path.join(h.project, 'README.md'), 'my work in progress\n');
    await action(h, '#12 [Shop] Delivery date', 'Build with the agent');
    await h.until(async () => (await h.text('.notification-toast')).some(t => t.includes('#12 is built, ready for your review')),
      'no notification says #12 is ready', 60000);
    h.expect(gh.issues[12].assignees[0]?.login === 'dev-robin', 'the ticket is not taken in my name');
    h.expect(/Taken by the diloom agent of Robin Dev/.test(gh.issues[12].comments[0] || ''), 'the ticket does not say the agent took it');
    h.expect(git(h.project, 'status', '--porcelain').includes('?? README.md'), 'my work in progress was touched');
    h.expect(git(h.project, 'rev-parse', '--abbrev-ref', 'HEAD') === 'main', 'my checkout left main');
    await h.shot('ready');

    h.step(3, 'review');
    await h.page.locator('.notification-toast .monaco-button', { hasText: 'Review' }).first().click();
    await h.until(async () => (await h.quickItems()).some(i => i.includes('shop/orders.py')), 'the changed files are not offered');
    const tabs = await h.text('.tabs-container .tab');
    h.expect(tabs.some(t => t.includes('#12 [Shop] Delivery date')), `the summary did not open: ${tabs}`);
    // without the spaces: a small window cuts the line in two
    await h.until(async () => (await h.text('.editor-group-container .view-lines')).join('').replace(/\s+/g, '').includes('testedbytests/test_delivery.py'),
      'the summary is not shown');
    await h.pick('shop/orders.py');
    await h.until(async () => (await h.activeTab()).includes('base ↔ agent'), 'the diff did not open');
    await h.until(async () => (await h.text('.editor-group-container.active .modified-in-monaco-diff-editor .view-lines, .editor-group-container.active .editor.modified .view-lines'))
      .join(' ').includes('def delivery_date'), 'the diff does not show the agent\'s code');
    await h.shot('diff');

    h.step(4, 'submit');
    await action(h, '#12 [Shop] Delivery date', 'Submit');
    await dialog(h, 'Push and open');
    await h.until(async () => (await h.text('.notification-toast')).some(t => t.includes('the change request of #12 is open')),
      'no notification says the change request was opened', 30000);
    h.expect(gh.pulls.length === 1 && /Closes #12/.test(gh.pulls[0].body), `the pull request does not close #12: ${JSON.stringify(gh.pulls)}`);
    h.expect(git(self.bare, 'branch', '--list', 'build/12-*').includes('build/12-shop-delivery-date'), 'the branch was not pushed');
    await h.until(async () => (await h.rows('Builds')).some(r => r.includes('#12') && r.includes('#1 · submitted')),
      'the run is not shown submitted, its change request first');
    await h.shot('submitted');

    h.step(5, 'a question, then discarded');
    fs.writeFileSync(self.mode, 'question');
    await action(h, '#13 [Shop] Cancel a delivered order', 'Build with the agent');
    await h.until(async () => (await h.text('.notification-toast')).some(t => t.includes('the agent has a question on #13')), 'no notification of the question', 60000);
    h.expect(/may an admin cancel a delivered order/.test(gh.issues[13].comments.slice(-1)[0] || ''), 'the question is not on the ticket');
    await h.until(async () => (await h.rows('Builds')).some(r => r.includes('#13') && r.includes('asks a question')), 'the run is not shown asking');
    await h.shot('question');
    await action(h, '#13 [Shop] Cancel a delivered order', 'Discard');
    await dialog(h, 'Discard');
    await h.until(async () => gh.issues[13].assignees.length === 0, 'the ticket was not given back');
    // the comment comes after the ticket is given back
    await h.until(async () => /discarded/.test(gh.issues[13].comments.slice(-1)[0] || ''), 'the ticket does not say the run was discarded');
    await h.until(async () => (await h.rows('Builds')).some(r => r.includes('#13 [Shop] Cancel a delivered order') && r.includes('shop.orders.003')),
      'ticket 13 is not waiting again');
  },
};
