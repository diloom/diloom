// Plays journey.start-a-journey.
const fs = require('fs');
const path = require('path');

module.exports = {
  journey: 'journey.start-a-journey',
  async play(h) {
    const { page } = h;
    h.step(1, 'start');
    await h.showDiloom();
    await h.cmd('diloom: New journey…');
    const products = await h.pick('');
    h.expect(products.some(p => p.startsWith('Shop')), `the product Shop is not offered: ${products}`);

    h.step(2, 'role and title');
    const roles = await h.pick('Admin');
    h.expect(roles.some(r => r.includes('role.admin')), `role.admin is not offered: ${roles}`);
    await page.locator('.quick-input-widget input').waitFor({ state: 'visible' });
    await page.keyboard.press('Enter');
    await h.until(async () => (await h.text('.quick-input-widget .quick-input-message')).some(t => t.includes('Give it a title')),
      'an empty title is not refused');
    await page.keyboard.type('Cancel an order');
    await page.keyboard.press('Enter');

    h.step(3, 'file and view');
    await h.until(async () => (await h.activeTab()) === 'cancel-an-order.md', 'the journey file did not open');
    const text = fs.readFileSync(path.join(h.project, 'openspec/journeys/cancel-an-order.md'), 'utf8');
    h.expect(text.includes('role: role.admin') && text.includes('product: product.shop'), 'the journey lacks its role or product');
    await h.unfold('Journeys');
    await h.until(async () => (await h.rows('Journeys')).some(r => r.includes('2 journeys')),
      'the Journeys view does not count the new journey');
    await h.shot('journey');
  },
};
