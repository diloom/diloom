# The site: diloom.dev

The home page is `src/pages/index.astro`. The documentation is the one of [docs/](../docs), and its menu is
"The whole map" of [docs/README.md](../docs/README.md): change them there. `scripts/sync.mjs` turns them into pages
of the site; what it writes is not in git.

```sh
npm ci
npm run dev        # http://localhost:4321
npm run build      # in dist/; fails on a link that leads nowhere
```

Made with [Starlight](https://starlight.astro.build).
