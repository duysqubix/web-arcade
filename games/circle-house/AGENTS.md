# Circle House — agent notes

Follow the root Web Arcade conventions. `index.html` here is a **generated, self-contained release file**. Do not hand-edit it: the next release overwrites it.

## Source

- The source lives in the private workshop repo `github.com/duysqubix/circle-house` (`~/.repos/circle-house`): Vite + three.js modules, asset scripts and test scripts.
- `npm run release` in the workshop builds one HTML file and writes it here. It inlines all code (three.js r187, postprocessing 6.39.6, n8ao 2.1.0 bundled) and the embedded assets as data URLs. No build step or install runs in this repo.
- Release flow: change the workshop, `npm run release`, verify (below), commit only `games/circle-house/` here.

## Assets

- **Hotlinked:** Poly Haven textures (1k JPG maps; desktops stream 2k for the hero surfaces after the first frame) and nineteen Poly Haven glTF models, all from `dl.polyhaven.org`, which sends `access-control-allow-origin: *`. The URLs and sizes are resolved from the Poly Haven API at release time (`scripts/cdn-manifest.mjs`) and baked into the file. A glTF's relative `.bin`/texture paths are remapped to their real CDN paths by a URL map.
- **Embedded:** the trees (three EZ-Tree bakes in one quantized GLB with 512 px WebP textures), the ambientCG lawn and hedge WebPs, and the procedural terrazzo and artwork (canvas).
- If the CDN is unreachable the loader says so. There is no offline fallback.

## Invariants

- The plan follows the reference layout. Bearings are clockwise from north (north = −Z, east = +X): Bed 1 322–12°, Bath 12–34°, Bed 2 34–78°, Laundry 78–97°, Bed 3 97–153.5°, Dining 153.5–200°, Kitchen 200–244°, Living 244–300°, Bath closet 300–322°. The entry is at 200°.
- Rings: garden r < 4.8 m, gallery 4.8–6.4 m, rooms to 11.0 m; floor +0.45 m, ceilings 3.0 m.
- Sun: real solar position for latitude −34° from hour angle and declination.
- Every furniture item carries audit metadata (kind, role, parent). The placement audit must stay at 0 flags.

## Checks (run from the workshop)

```sh
CH_FILE=$HOME/.repos/web-arcade/games/circle-house/index.html node scripts/audit-placement.mjs
CH_FILE=$HOME/.repos/web-arcade/games/circle-house/index.html WALKTEST=1 node scripts/shoot.mjs /tmp/ch-shots
CH_ROOT=$HOME/.repos/web-arcade CH_PAGE=/games/circle-house/index.html node scripts/shoot.mjs /tmp/ch-shots
```

The test scripts drive real Chrome (Metal GPU), check the console, and use the page hook `window.__circleHouse` (`setMode`, `setHour`, `walk`, `walkSpot`, `goTo`, `audit`, `info`).
