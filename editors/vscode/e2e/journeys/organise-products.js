// Plays journey.organise-products.
const fs = require('fs');
const path = require('path');

module.exports = {
  journey: 'journey.organise-products',
  async play(h) {
    const { page } = h;
    h.step(1, 'new product');
    await h.showDiloom();
    await h.cmd('diloom: New product…');
    await page.keyboard.type('Back office');
    await page.keyboard.press('Enter');
    await h.until(async () => (await h.activeTab()) === 'back-office.md', 'the sheet of the new product did not open');
    h.expect(fs.existsSync(path.join(h.project, 'openspec/products/back-office.md')), 'no openspec/products/back-office.md');
    await h.shot('product');

    h.step(2, 'move a unit');
    await h.cmd('diloom: Move to product…');
    await page.locator('.quick-input-widget').waitFor({ state: 'visible' });
    await page.keyboard.type('shop');
    await h.sleep(500);
    await page.locator('.quick-input-widget .monaco-list-row', { hasText: 'shop' }).first()
      .locator('.quick-input-list-checkbox, input[type=checkbox], .monaco-custom-toggle').first().click();
    await page.locator('.quick-input-widget .monaco-button', { hasText: 'OK' }).click();
    await h.sleep(800);
    const targets = await h.pick('Back office');
    h.expect(targets.some(t => t.includes('Back office')), `Back office is not offered: ${targets}`);
    await h.until(async () => (await h.text('.notification-toast')).some(t => t.includes('shop is now in Back office')),
      'no message confirms the move');

    h.step(3, 'specs view');
    const rows = await h.until(async () => {
      const r = await h.rows('Specs');
      const at = r.findIndex(x => x.startsWith('Back office'));
      return at >= 0 && (r[at + 1] || '').startsWith('shop') && r;
    }, 'the Specs view does not show shop under Back office');
    await h.shot('moved');
  },
};
