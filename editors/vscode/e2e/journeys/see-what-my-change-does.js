// Plays journey.see-what-my-change-does: a repository without specs nor configuration.
const childProcess = require('child_process');
const fs = require('fs');
const path = require('path');

const MAIN = `from fastapi import FastAPI
from .routers import orders, users

app = FastAPI()
app.include_router(orders.router, prefix="/api/orders")
app.include_router(users.router, prefix="/api/users")
`;
const ORDERS = `from fastapi import APIRouter, Depends
from ..deps import get_admin_user, get_current_user

router = APIRouter()


@router.get("/")
def list_orders(user=Depends(get_current_user)):
    return []


@router.post("/{id}/refund")
def refund_order(id: int, user=Depends(get_admin_user)):
    return {"refunded": id}


@router.delete("/{id}")
def delete_order(id: int, user=Depends(get_admin_user)):
    return {"deleted": id}
`;
const USERS = `from fastapi import APIRouter, Depends
from ..deps import get_admin_user

router = APIRouter()


@router.get("/{id}")
def read_user(id: int, user=Depends(get_admin_user)):
    return {"id": id}
`;

module.exports = {
  journey: 'journey.see-what-my-change-does',
  async prepare({ project }) {
    fs.rmSync(project, { recursive: true, force: true });       // the copy of the fixture: no specs here
    const put = (rel, text) => { const f = path.join(project, rel); fs.mkdirSync(path.dirname(f), { recursive: true }); fs.writeFileSync(f, text); };
    put('requirements.txt', 'fastapi\n');
    put('app/__init__.py', ''); put('app/routers/__init__.py', '');
    put('app/main.py', MAIN); put('app/routers/orders.py', ORDERS); put('app/routers/users.py', USERS);
    put('app/deps.py', 'def get_current_user(): ...\n\n\ndef get_admin_user(): ...\n');
    const git = (...a) => childProcess.execFileSync('git', ['-c', 'user.name=Dev', '-c', 'user.email=dev@example.com', ...a], { cwd: project });
    git('init', '-q', '-b', 'main'); git('add', '-A'); git('commit', '-qm', 'A small shop');
    return {};
  },
  async play(h) {
    const file = path.join(h.project, 'app/routers/orders.py');
    h.step(1, 'nothing changed');
    await h.showDiloom();
    const pane = h.page.locator('.sidebar .pane:has(.title:text("Changes"))');
    await h.until(async () => (await pane.innerText()).includes('Nothing has changed yet'),
      'the view does not say that nothing changes', 20000);
    await h.shot('nothing');

    h.step(2, 'an assistant edits the files');
    fs.writeFileSync(file, ORDERS.replace('def refund_order(id: int, user=Depends(get_admin_user))', 'def refund_order(id: int)')
      .replace('def delete_order(id: int, user=Depends(get_admin_user))', 'def delete_order(id: int, user=Depends(get_current_user))')
      + '\n\n@router.get("/export")\ndef export_orders(user=Depends(get_admin_user)):\n    return []\n');
    const rows = await h.until(async () => {
      const r = await h.rows('Changes'); return r.some(x => x.includes('Lost every guard')) && r;
    }, 'the view does not say which route lost its guard', 30000);
    h.expect(rows.some(r => r.includes('POST /api/orders/{id}/refund')), `the refund route is not listed: ${rows}`);
    h.expect(rows.some(r => r.includes('DELETE /api/orders/{id}')), `the delete route is not listed: ${rows}`);
    await h.shot('changes');

    h.step(3, 'the code of a line');
    const line = pane.locator('.monaco-list-row', { hasText: '/refund' }).first();
    await line.click();
    await h.until(async () => (await h.activeTab()) === 'orders.py', 'orders.py did not open');
    const at = fs.readFileSync(file, 'utf8').split('\n').findIndex(l => l.includes('def refund_order')) + 1;
    await h.until(async () => Math.abs((await h.cursor())?.[0] - at) <= 1, `the cursor is not on the route (line ${at})`);
    await h.shot('code');

    h.step(4, 'said above the route');
    await h.until(async () => (await h.text('.codelens-decoration')).some(t => t.includes('Lost every guard: get_admin_user')),
      'nothing is written above the route', 20000);
    await h.shot('in-code');

    h.step(5, 'before and after');
    await line.hover();
    await line.locator('.action-label[aria-label*="before and after"]').first().click();
    await h.until(async () => (await h.activeTab()).includes('before ↔ now'), 'the diff did not open');
    await h.shot('diff');

    h.step(6, 'handed to the assistant');
    const click = async (row, label) => { await row.hover(); await row.locator(`.action-label[aria-label*="${label}"]`).first().click(); };
    await click(line, 'Ask my assistant');
    const asked = await h.until(async () => { const c = await h.clipboard(); return c.includes('/api/orders/{id}/refund') && c; },
      'no request in the clipboard');
    h.expect(/`git show [0-9a-f]+:app\/routers\/orders\.py`/.test(asked), `the version before is not given: ${asked}`);

    h.step(7, 'meant, with the reason');
    await click(line, 'It is meant');
    await h.pick('Refunds are checked by the gateway');
    await h.until(async () => {
      const r = await h.rows('Changes'); return r.some(x => x.includes('Accepted, with a reason')) && !r.some(x => x.includes('Lost every guard'));
    }, 'the alert did not leave its section', 30000);
    const kept = fs.readFileSync(path.join(h.project, '.diloom-accepted.yml'), 'utf8');
    h.expect(kept.includes('POST /api/orders/{id}/refund') && kept.includes('checked by the gateway'), `not kept: ${kept}`);
    await h.shot('accepted');
  },
};
