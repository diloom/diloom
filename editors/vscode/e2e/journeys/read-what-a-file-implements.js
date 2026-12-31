// Plays journey.read-what-a-file-implements.
module.exports = {
  journey: 'journey.read-what-a-file-implements',
  async play(h) {
    h.step(1, 'open a code file');
    await h.showDiloom();
    await h.open('shop/orders.py');
    await h.until(async () => (await h.text('.statusbar-item')).some(t => /\b3 requirements\b/.test(t)),
      'the status bar does not count the 3 requirements of orders.py');

    h.step(2, 'This file');
    await h.unfold('This File');
    const rows = await h.until(async () => {
      const r = await h.rows('This File'); return r.some(x => x.includes('shop.orders.003')) && r;
    }, 'This file does not list the requirements of orders.py');
    for (const fn of ['check_quantity', 'place_order', 'cancel_order']) {
      h.expect(rows.some(r => r.startsWith(fn)), `This file does not list ${fn}: ${rows}`);
    }
    await h.shot('this-file');

    h.step(3, 'open one');
    await h.page.locator('.sidebar .pane:has(.title:text("This File")) .monaco-list-row', { hasText: 'shop.orders.002' }).first().click();
    const sheet = await h.sheet();
    await h.until(async () => (await sheet.locator('body').innerText()).includes('Only signed-in customers order'),
      'the sheet of shop.orders.002 did not open');
    await h.shot('sheet');
  },
};
