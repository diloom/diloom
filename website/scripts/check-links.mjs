// Every link between the pages of dist/ leads to a page, and to a heading that exists; those of llms.txt to a page.
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const dist = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../dist');
const read = (file) => readFileSync(path.join(dist, file), 'utf8');
const pages = readdirSync(dist, { recursive: true }).filter((f) => f.endsWith('.html'));
const ids = new Map(pages.map((p) => [p, new Set([...read(p).matchAll(/\sid="([^"]+)"/g)].map((m) => m[1]))]));
const bad = new Set();
let count = 0;
for (const page of pages) {
  for (const [, href] of read(page).matchAll(/<a\s[^>]*?href="([^"]+)"/g)) {
    if (!/^[/#]/.test(href)) continue;
    count++;
    const [to, hash] = href.split('#');
    const file = !to ? page : to.endsWith('/') ? path.join(to, 'index.html').slice(1) : to.slice(1);
    if (!existsSync(path.join(dist, file))) bad.add(`${page}: ${href}`);
    else if (hash && !ids.get(file)?.has(decodeURIComponent(hash))) bad.add(`${page}: ${href} (no such heading)`);
  }
}
for (const [, to] of read('llms.txt').matchAll(/\]\(https:\/\/diloom\.dev\/([^)#]*)\)/g)) {
  count++;
  if (!existsSync(path.join(dist, to, 'index.html'))) bad.add(`llms.txt: /${to}`);
}
console.log(`${count} links between ${pages.length} pages, ${bad.size} broken`);
if (bad.size) { console.error([...bad].join('\n')); process.exit(1); }
