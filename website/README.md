# The site: diloom.dev

The home page is `src/pages/index.astro`: the threads between the code and the rules, the film and the logo drawn part
by part are in `src/scripts/home.ts`, and the page is whole without it. The documentation is the one of
[docs/](../docs), and its menu is "The whole map" of [docs/README.md](../docs/README.md): change them there.
`scripts/sync.mjs` turns them into pages of the site; what it writes is not in git.

It also writes `llms.txt`, for the assistants that read the site: what diloom is, from `src/llms.md`, then the pages of the menu.

```sh
npm ci
npm run dev        # http://localhost:4321
npm run build      # in dist/; fails on a link that leads nowhere
```

The icon of the site is `public/favicon.svg`. `favicon.ico`, `favicon-96x96.png`, `icon-192.png` and `apple-touch-icon.png`
are drawn from it (`rsvg-convert`, then ImageMagick for the `.ico`): a search engine or a phone does not always take an SVG.

## The films

`film/film.html` is the film: every frame is a function of the time. Open it with `?play` to watch it, or
`?play&short&w=1080&h=1920` for another cut and format. `film/bugs.html` is the second one, "Spot the bug": its bugs are in
`src/scripts/bugs.js`, shared with the home page; `?case=1` to `5` shows one alone. `film/kit.js` is what both use.

```sh
npm i --no-save playwright && npx playwright install chromium
node film/render.mjs film.mp4 1920x1080            # also 1080x1350, 1080x1920; --short for 27 s; --film bugs, --case 1
python3 film/sound.py film.json film.mp4 public/media/film.mp4      # needs numpy
```

`film/sound.py` computes the sound, with no sample: an electric guitar, a bass and drums by default, and four other bands
(`mallet`, `cinema`, `threads`, `dance`) as a last argument. Each one stops when the logo comes and leaves the place to
the jingle of the brand, whose notes fall when the parts of the logo are drawn. `--film` also takes the path of a film
kept elsewhere, without `.html`.

Made with [Starlight](https://starlight.astro.build).
