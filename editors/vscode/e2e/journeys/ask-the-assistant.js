// Plays journey.ask-the-assistant (settings: diloom.assistant = clipboard). shop.orders.002 has no
// test, so the sheet offers "Write a test" (a tested requirement offers only Explain).
module.exports = {
  journey: 'journey.ask-the-assistant',
  async play(h) {
    h.step(1, 'sheet');
    await h.cmd('diloom: Find a requirement');
    await h.page.keyboard.type('orders.002');
    await h.sleep(600);
    await h.page.keyboard.press('Enter');
    const sheet = await h.sheet();

    h.step(2, 'ask for a test');
    await sheet.locator('button', { hasText: 'Write a test' }).click();
    const text = await h.until(async () => { const c = await h.clipboard(); return c.includes('shop.orders.002') && c; },
      'no request in the clipboard');
    for (const want of ['Requirement `shop.orders.002`', 'shop/orders.py', 'Write a test that verifies this requirement']) {
      h.expect(text.includes(want), `the request lacks "${want}"`);
    }

    h.step(3, 'told where it is');
    await h.until(async () => (await h.text('.notification-toast')).some(t => t.includes('the request is copied')),
      'no message says the request was copied');
    await h.shot('copied');
  },
};
