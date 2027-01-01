// Plays journey.find-a-requirement (openspec/journeys/find-a-requirement.md).
const fs = require('fs');
const path = require('path');

const lineOf = (file, needle) => fs.readFileSync(file, 'utf8').split('\n').findIndex(l => l.includes(needle)) + 1;

module.exports = {
  journey: 'journey.find-a-requirement',
  async play(h) {
    h.step(1, 'side bar');
    await h.showDiloom();
    const units = await h.until(async () => { const r = await h.rows('Specs'); return r.length > 1 && r; }, 'the Specs view lists nothing');
    h.expect(units.some(r => r.startsWith('Shop')), `no product Shop in Specs: ${units}`);
    h.expect(units.some(r => r.startsWith('shop') && r.includes('3 requirements')), `unit shop without its 3 requirements: ${units}`);
    await h.unfold('Journeys');
    await h.until(async () => (await h.rows('Journeys')).some(r => r.includes('1 journey')), 'Journeys does not count the journey');
    await h.shot('side-bar');

    h.step(2, 'search');
    await h.cmd('diloom: Find a requirement');
    await h.page.keyboard.type('orders.003');
    await h.sleep(600);
    const items = await h.quickItems();
    h.expect(items.length === 1 && items[0].includes('shop.orders.003'), `search orders.003 found: ${items}`);
    await h.page.keyboard.press('Enter');

    h.step(3, 'sheet');
    let sheet = await h.sheet();
    const body = (await sheet.locator('body').innerText()).replace(/\s+/g, ' ');
    for (const want of ['Cancelled by its author or an admin', 'let only the author of an order', 'Another customer', 'cancel_order']) {
      h.expect(body.includes(want), `the sheet does not show "${want}"`);
    }
    await h.shot('sheet');

    h.step(4, 'code link');
    await sheet.locator('a', { hasText: 'cancel_order' }).first().click();
    await h.until(async () => (await h.activeTab()) === 'orders.py', 'orders.py is not the active tab');
    const def = lineOf(path.join(h.project, 'shop/orders.py'), 'def cancel_order');
    await h.until(async () => (await h.cursor())?.[0] === def, `the cursor is not on line ${def} of cancel_order`);
    await h.shot('code');

    h.step(5, 'open in spec');
    sheet = await h.sheet();
    await sheet.locator('button', { hasText: 'Open in spec' }).click();
    await h.until(async () => (await h.activeTab()) === 'spec.md', 'the spec is not the active tab');
    const spec = path.join(h.project, 'openspec/specs/shop/orders/spec.md');
    const heading = lineOf(spec, 'Requirement: Cancelled by its author');
    const cur = await h.until(async () => { const c = await h.cursor(); return c && [heading, heading + 1].includes(c[0]) && c; },
      `the spec did not open at the requirement (line ${heading})`);
    // vscode.panel.012: the spec's editor has the focus, not the sheet
    await h.until(async () => h.page.locator('.editor-group-container.active .monaco-editor.focused').count(),
      'the sheet kept the focus');
    await h.shot('spec');

    h.step(6, 'copy id');
    sheet = await h.sheet();
    await sheet.locator('button', { hasText: 'Copy id' }).click();
    await h.until(async () => (await h.clipboard()) === 'shop.orders.003', 'the id is not in the clipboard');
  },
};
