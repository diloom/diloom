// Renders a film: node film/render.mjs OUT.mp4 [WxH] [--film bugs] [--short] [--case 1] [--at 1.5,6,12]
// --film: film.html by default, or the path of another one, without .html; --short: a shorter cut; --case: one bug of bugs.html; --at: pictures only, beside OUT.
// Writes OUT.json too, the moments that have a sound: python3 film/sound.py OUT.json OUT.mp4 WITH_SOUND.mp4 adds them.
// Needs playwright (npm i --no-save playwright && npx playwright install chromium) and ffmpeg; CHROME: another browser.
import { chromium } from 'playwright';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';

const { values: { film, short, case: one, at: times }, positionals: [out, size = '1920x1080'] } = parseArgs({ allowPositionals: true,
  options: { film: { type: 'string', default: 'film' }, short: { type: 'boolean' }, case: { type: 'string' }, at: { type: 'string' } } });
const [w, h] = size.split('x').map(Number), FPS = 30, PAGES = 6;
const here = path.dirname(fileURLToPath(import.meta.url));
const browser = await chromium.launch({ executablePath: process.env.CHROME });
const open = async () => {
  const page = await browser.newPage({ viewport: { width: w, height: h } });
  page.on('pageerror', (e) => { console.error(e.message); process.exitCode = 1; });
  await page.goto(`${pathToFileURL(path.resolve(here, `${film}.html`))}?w=${w}&h=${h}${short ? '&short' : ''}${one ? `&case=${one}` : ''}`);
  await page.waitForFunction(() => window.seek);
  await page.evaluate(() => document.fonts.ready);
  return page;
};
const take = async (page, t, file) => { await page.evaluate((s) => window.seek(s), t); await page.screenshot({ path: file, type: 'jpeg', quality: 96 }); };
if (times) {
  const page = await open();
  for (const t of times.split(',')) await take(page, +t, out.replace(/\.\w+$/, `-${t}.jpg`));
} else {
  const dir = mkdtempSync(path.join(tmpdir(), 'film-'));
  const pages = await Promise.all(Array.from({ length: PAGES }, open));
  const total = Math.round(await pages[0].evaluate(() => window.T.end) * FPS);
  writeFileSync(out.replace(/\.\w+$/, '.json'), JSON.stringify(await pages[0].evaluate(() => ({ length: window.T.end, events: window.EVENTS, bpm: window.BPM }))));
  let next = 0;
  await Promise.all(pages.map(async (page) => { for (let i; (i = next++) < total;) await take(page, i / FPS, path.join(dir, `${String(i).padStart(5, '0')}.jpg`)); }));
  const r = spawnSync('ffmpeg', ['-v', 'error', '-y', '-framerate', `${FPS}`, '-i', path.join(dir, '%05d.jpg'), '-c:v', 'libx264', '-crf', '20', '-preset', 'slow', '-tune', 'animation',
    '-vf', 'scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-movflags', '+faststart', out], { stdio: 'inherit' });
  rmSync(dir, { recursive: true });
  if (r.status) process.exit(1);
  console.log(`${out}: ${total} frames`);
}
await browser.close();
