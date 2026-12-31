import { existsSync, readFileSync } from 'node:fs';
import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';

const menu = new URL('./src/sidebar.json', import.meta.url);
if (!existsSync(menu)) throw new Error('No pages yet: npm run sync');

export default defineConfig({
  site: 'https://diloom.dev',
  integrations: [
    starlight({
      title: 'diloom',
      description: 'What your product does, written down from its code, and checked at every change.',
      logo: { src: './public/favicon.svg', alt: '' },
      favicon: '/favicon.svg',
      social: [{ icon: 'github', label: 'GitHub', href: 'https://github.com/diloom/diloom' }],
      customCss: [
        '@fontsource-variable/schibsted-grotesk',
        '@fontsource-variable/jetbrains-mono',
        './src/styles/docs.css',
      ],
      head: [{ tag: 'meta', attrs: { property: 'og:image', content: 'https://diloom.dev/icon-512.png' } }],
      sidebar: JSON.parse(readFileSync(menu, 'utf8')),
    }),
  ],
});
