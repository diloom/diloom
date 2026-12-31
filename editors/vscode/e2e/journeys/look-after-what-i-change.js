// Plays journey.look-after-what-i-change: a change no route shows, in a project with specs.
const childProcess = require('child_process');
const fs = require('fs');
const path = require('path');

module.exports = {
  journey: 'journey.look-after-what-i-change',
  async prepare({ project }) {
    // the command of the test writes what it was given: which Python the machine has does not matter
    fs.mkdirSync(path.join(project, '.vscode'));
    fs.writeFileSync(path.join(project, '.vscode', 'settings.json'), JSON.stringify({ 'diloom.testCommand': 'echo {tests} > ran.txt' }));
    fs.writeFileSync(path.join(project, '.gitignore'), 'ran.txt\n');
    const git = (...a) => childProcess.execFileSync('git', ['-c', 'user.name=Dev', '-c', 'user.email=dev@example.com', ...a], { cwd: project });
    git('init', '-q', '-b', 'main'); git('add', '-A'); git('commit', '-qm', 'A small shop');
    return {};
  },
  async play(h) {
    const file = path.join(h.project, 'shop/orders.py');
    const pane = h.page.locator('.sidebar .pane:has(.title:text("Changes"))');
    const row = text => pane.locator('.monaco-list-row', { hasText: text }).first();

    h.step(1, 'a function changed, another added');
    await h.showDiloom();
    fs.writeFileSync(file, fs.readFileSync(file, 'utf8').replace('if quantity < 1:', 'if quantity < 2:')
      + '\n\ndef refund(order):\n    return order["quantity"]\n');
    const rows = await h.until(async () => {
      const r = await h.rows('Changes'); return r.some(x => x.includes('Requirements to keep true')) && r;
    }, 'the view does not list the requirements', 30000);
    h.expect(rows.some(r => r.includes('No test found')) && rows.some(r => r.startsWith('refund')), `refund is not said untested: ${rows}`);
    await h.shot('work');

    h.step(2, 'the sheet of a requirement');
    await pane.locator('.monaco-list-row', { hasText: 'check_quantity' }).first().click();
    const sheet = await h.sheet();
    h.expect((await sheet.locator('body').innerText()).length > 50, 'the sheet is empty');
    await h.shot('requirement');

    h.step(3, 'the tests of a function');
    await row('Functions with tests').scrollIntoViewIfNeeded(); await row('Functions with tests').click();
    await h.sleep(500);
    await pane.locator('.monaco-list-row', { hasText: '1 test' }).first().waitFor({ timeout: 5000 });
    await h.shot('tests');

    h.step(4, 'run them');
    await pane.hover();
    await pane.locator('.action-label[aria-label*="Run the tests"]').first().click();
    const ran = path.join(h.project, 'ran.txt');
    await h.until(async () => fs.existsSync(ran) && fs.readFileSync(ran, 'utf8').trim(), 'the tests were not run', 20000);
    h.expect(fs.readFileSync(ran, 'utf8').includes('TestOrders.test_refuses_zero'), `other tests were run: ${fs.readFileSync(ran, 'utf8')}`);
    await h.shot('run');
  },
};
