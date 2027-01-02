// The pages of docs/ as Starlight reads them: a title and an address in the front matter, links that work on the site.
// The menu comes from "The whole map" of docs/README.md, so that a page is listed in one place only.
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const repo = path.dirname(site);
const docs = path.join(repo, 'docs');
const out = path.join(site, 'src/content/docs');
const code = 'https://github.com/diloom/diloom';
const home = 'https://diloom.dev';

const pages = readdirSync(docs, { recursive: true }).filter((f) => f.endsWith('.md')).map((f) => f.split(path.sep).join('/')).sort();
const address = (page) => page === 'README.md' ? 'docs'
  : 'docs/' + page.replace(/\.md$/, '').replace(/^product\//, 'specs/').replaceAll('.', '-');

const link = (page, target) => {
  if (/^([a-z]+:|#|\/)/i.test(target)) return target;
  const [file, hash] = target.split('#');
  const full = path.resolve(docs, path.dirname(page), file);
  if (!existsSync(full)) throw new Error(`docs/${page} links to ${target}, which does not exist`);
  const inDocs = path.relative(docs, full).split(path.sep).join('/');
  if (pages.includes(inDocs)) return `/${address(inDocs)}/${hash ? '#' + hash : ''}`;
  const lines = hash?.replace(/^L(\d+)-L?(\d+)$/, 'L$1-L$2');        // GitLab writes #L1-5, GitHub #L1-L5
  const kind = statSync(full).isDirectory() ? 'tree' : 'blob';
  return `${code}/${kind}/main/${path.relative(repo, full).split(path.sep).join('/')}${lines ? '#' + lines : ''}`;
};

// outside of the code blocks only
const outsideCode = (text, change) => text.split(/(^```[\s\S]*?^```)/m).map((part, i) => i % 2 ? part : change(part)).join('');
const plain = (md) => md.replace(/\[([^\]]+)\]\([^)]*\)/g, '$1').replace(/[`*]/g, '').replace(/\s+/g, ' ').trim();

rmSync(out, { recursive: true, force: true });
const titles = {};
for (const page of pages) {
  const text = readFileSync(path.join(docs, page), 'utf8').replaceAll('\r\n', '\n');
  const heading = text.match(/^# (.+)$/m);
  if (!heading) throw new Error(`docs/${page} has no title`);
  titles[page] = plain(heading[1]);
  const body = outsideCode(text.replace(heading[0], ''), (part) => part
    .replace(/<!--[\s\S]*?-->/g, '')
    .replace(/\]\(([^)\s]+)\)/g, (_, target) => `](${link(page, target)})`));
  const first = body.split(/\n\s*\n/).map((p) => p.trim()).find((p) => /^[A-Za-z`*[]/.test(p));
  const front = { title: titles[page], slug: address(page), ...(first && { description: plain(first).slice(0, 200) }) };
  const file = path.join(out, address(page) + (page === 'README.md' ? '/index.md' : '.md'));
  mkdirSync(path.dirname(file), { recursive: true });
  writeFileSync(file, `---\n${Object.entries(front).map(([k, v]) => `${k}: ${JSON.stringify(v)}`).join('\n')}\n---\n${body}`);
}

const menu = [], told = [];
const map = readFileSync(path.join(docs, 'README.md'), 'utf8').split('## The whole map')[1]?.split(/^## /m)[0];
if (!map) throw new Error('docs/README.md has no "The whole map": the menu is read there');
for (const line of map.split('\n')) {
  const group = line.match(/^\*\*(.+)\*\*$/), item = line.match(/^- \[(.+?)\]\((.+?\.md)\)(?:: (.+))?/);
  if (group) menu.push({ label: group[1], items: [] });
  if (item) menu.at(-1).items.push({ label: plain(item[1]), slug: address(item[2]) });
  if (item) told.push({ group: menu.at(-1).label, page: item[2], about: item[3] && plain(item[3]) });
}
const listed = new Set(menu.flatMap((g) => g.items.map((i) => i.slug)));
const forgotten = pages.filter((p) => !p.includes('/') && !['README.md', 'overview.md'].includes(p) && !listed.has(address(p)));
if (forgotten.length) throw new Error(`not in "The whole map" of docs/README.md: ${forgotten.join(', ')}`);

// for the assistants that read a site rather than look at it: llms.txt (https://llmstxt.org) says what diloom is and where
// each page is
const groups = [...Map.groupBy(told, (t) => t.group)].map(([name, list]) => `## ${name}\n\n`
  + list.map((t) => `- [${titles[t.page]}](${home}/${address(t.page)}/)${t.about ? ': ' + t.about : ''}\n`).join(''));
writeFileSync(path.join(site, 'public/llms.txt'), [readFileSync(path.join(site, 'src/llms.md'), 'utf8').trim() + '\n', ...groups].join('\n'));

const item = (page, label) => ({ label: label ?? titles[page], slug: address(page) });
const modules = Map.groupBy(pages.filter((p) => p.startsWith('product/')), (p) => p.slice(8).split('.')[0]);
const names = { agent: 'Local agent', connectors: 'Connections', profiles: 'Frameworks', review: 'Review', vscode: 'VS Code' };
menu.push({ label: 'diloom, described by diloom', collapsed: true, items: [
  item('overview/diloom.md', 'Overview'),
  item('summary/diloom.md', 'Every capability'),
  { label: 'Guides by role', collapsed: true, items: pages.filter((p) => p.startsWith('guide/')).map((p) => item(p, titles[p].replace(/^Guide — /, ''))) },
  ...[...modules].map(([name, list]) => ({ label: names[name] ?? name, collapsed: true, items: list.map((p) => item(p)) })),
] });
writeFileSync(path.join(site, 'src/sidebar.json'), JSON.stringify(menu, null, 1));
console.log(`${pages.length} pages from docs/`);
