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
      components: { SiteTitle: './src/components/SiteTitle.astro' },
      disable404Route: true,      // src/pages/404.astro
      // code is black everywhere, as on the home page
      expressiveCode: {
        themes: ['vesper'],
        defaultProps: { overridesByLang: { 'sh,bash,console': { frame: 'none' } } },
        styleOverrides: { borderRadius: '14px', borderWidth: '0px', codeFontSize: '0.785rem', codePaddingInline: '1.1rem', codePaddingBlock: '1.1rem', codeBackground: '#0a0a0a',
          frames: { frameBoxShadowCssValue: 'none', editorBackground: '#0a0a0a' } },
      },
      favicon: '/favicon.svg',
      social: [{ icon: 'github', label: 'GitHub', href: 'https://github.com/diloom/diloom' }],
      customCss: [
        '@fontsource-variable/schibsted-grotesk',
        '@fontsource-variable/jetbrains-mono',
        './src/styles/logo.css',
        './src/styles/docs.css',
      ],
      head: [{ tag: 'meta', attrs: { property: 'og:image', content: 'https://diloom.dev/social.png' } }],
      sidebar: JSON.parse(readFileSync(menu, 'utf8')),
    }),
  ],
});
