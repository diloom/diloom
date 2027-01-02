// Plays journey.get-past-what-blocks-me: what stops diloom is said where I look, with the way out.
const childProcess = require('child_process');
const fs = require('fs');
const path = require('path');

module.exports = {
  journey: 'journey.get-past-what-blocks-me',
  async play(h) {
    const at = (...p) => path.join(h.project, ...p);
    const pane = name => h.page.locator(`.sidebar .pane:has(.title:text("${name}"))`);
    const said = async name => (await pane(name).innerText()).replace(/\s+/g, ' ');
    const git = (...a) => childProcess.execFileSync('git', ['-c', 'user.name=Dev', '-c', 'user.email=dev@example.com', ...a], { cwd: h.project });

    h.step(1, 'a folder without git');
    await h.showDiloom();
    await h.until(async () => (await said('Changes')).includes('This folder is not in a git repository'),
      'the view does not say that git is missing', 20000);
    await h.shot('no-git');
    await pane('Changes').locator('.monaco-list-row', { hasText: 'not in a git repository' }).click();
    await h.until(async () => (await h.quickItems()).some(t => t.startsWith('project')), 'the editor does not offer to start a repository');
    await h.page.keyboard.press('Enter');
    await h.until(async () => fs.existsSync(at('.git')), 'no repository was started');
    await h.until(async () => (await said('Changes')).includes('This repository has no commit yet'),
      'the repository is there, and the view does not know it', 20000);
    git('add', '-A'); git('commit', '-qm', 'Start');
    fs.appendFileSync(at('shop', 'orders.py'), '\n\ndef refund(order):\n    return order\n');
    await h.until(async () => (await said('Changes')).includes('refund'), 'the repository is there, and the view does not read the change', 20000);

    h.step(2, 'a setting that names a file that is gone');
    const settings = at('..', 'user', 'User', 'settings.json');
    const before = fs.readFileSync(settings, 'utf8');
    fs.writeFileSync(settings, JSON.stringify({ ...JSON.parse(before), 'diloom.path': '/nowhere/diloom' }));
    await h.until(async () => (await h.notifications()).some(t => t.includes('/nowhere/diloom') && t.includes('diloom.path')),
      'the file that is gone, and its setting, are not named', 20000);
    h.expect((await h.notifications()).some(t => t.includes('How to Install') && t.includes('Choose the File')), 'no way out is offered');
    await h.shot('command-gone');
    fs.writeFileSync(settings, before);
    await h.until(async () => (await said('Changes')).includes('refund'), 'the setting is right again, and the view does not read the code', 20000);

    h.step(3, 'a graph that cannot be read');
    const graph = at('openspec', 'graph.json');
    fs.writeFileSync(graph, fs.readFileSync(graph, 'utf8').slice(0, 200));
    await h.open('orders.py');
    await h.unfold('This file');
    await h.until(async () => /is not readable .*Rebuild the graph/.test(await said('This file')), 'the view does not say that the graph cannot be read');
    await h.shot('graph');
    await h.cmd('diloom: Rebuild the graph');
    await h.until(async () => (await said('This file')).includes('Quantity between 1 and'), 'the graph is rebuilt, and the view does not show the file', 20000);

    h.step(4, 'a spec that names a function that is gone');
    const spec = at('openspec', 'specs', 'shop', 'orders', 'spec.md');
    const right = fs.readFileSync(spec, 'utf8');
    fs.writeFileSync(spec, right.replace('::check_quantity`', '::check_quantities`'));
    await h.cmd('diloom: Rebuild the graph');
    await h.until(async () => (await h.notifications()).some(t => t.includes('Rebuilding the graph stopped on an error')),
      'the error of the spec is not said', 20000);
    await h.shot('spec');
    fs.writeFileSync(spec, right);
    fs.rmSync(graph);
    await h.cmd('diloom: Rebuild the graph');
    await h.until(async () => fs.existsSync(graph) && (await said('This file')).includes('Quantity between 1 and'),
      'the spec is corrected, and the graph is not rebuilt', 20000);
  },
};
