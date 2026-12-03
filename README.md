# Web Arcade

A collection of single-file, zero-install browser games. Each game lives in one HTML file — no bundlers, no build steps, no dependencies to install. Open the file in any modern browser and play.

**Live**: [duysqubix.github.io/web-arcade](https://duysqubix.github.io/web-arcade/)

## Philosophy

Inspired by the [js13kGames](https://js13kgames.com/) tradition. The constraints are deliberate:

- **One file per game.** All HTML, CSS, JavaScript, textures, audio, models — inline.
- **No build step.** What you see in the source is what runs in the browser.
- **No installed dependencies.** Libraries (when used) are loaded from CDN via ES modules or `<script>` tags.
- **Plays from `file://`.** Double-click the HTML file and it works.

## Games

### [The Maze](games/maze/)

A procedurally-generated 3D dungeon maze. First-person horror — something else is in there with you. It hears your footsteps, hunts you through dark corridors using BFS pathfinding, and you only escape by reaching the green beacon at the far corner.

- WASD + mouse · Shift to sprint (but it's loud)
- Procedural skin texture, stringy hair, tattered robe, claw fingers, digitigrade legs
- Procedural audio: heartbeat that quickens with proximity, sub-bass growl, jumpscare screech
- Built with Three.js · ~58 KB total

### [Meadowvale](games/countryside/)

A peaceful medieval countryside walk — rolling hills, a timber-frame cottage, village edges, and a pond under golden-hour light. No objectives; just wander.

- First-person walking sim
- Built with Three.js

### [Familiar](games/familiar/index.html)

An endless liminal house of carpeted staircases, quiet furnished rooms, and abandoned colorful play areas. Two connected floors unfold as you walk, with four play-structure designs and 30 furniture and clutter variants. No enemies or objectives.

- WASD + mouse · Shift to walk faster · F flashlight · Escape to pause
- High-resolution materials, warm lighting, contact shadows, and procedural ambient audio
- Fully offline: textures, models, and Three.js are embedded in the single HTML file (~28 MB)
- Requires WebGL 2 and hardware acceleration · [Controls and game notes](games/familiar/README.md)

### [Stillwater](games/stillwater/index.html)

An endless, deserted bathhouse: tiled vaults, green reflecting pools, changing rooms and colonnades. Six room families, three furnishing variations, and stepped shallow water continue as you explore. No enemies or objectives.

- WASD + mouse · Shift to move faster · F torch · Escape to pause
- 2K PBR surfaces, animated planar water reflections, contact shadows and reverberant ambient sound
- Cinematic, Balanced and Light settings; mouse, keyboard and touch controls
- Fully offline, single HTML file (~7.5 MB) · [Controls and game notes](games/stillwater/README.md)

### [Circle House](games/circle-house/index.html)

A walkable modern house built on a circle at latitude 34° S: nine furnished rooms ring an open-to-sky courtyard garden. Walk in from the street, move the sun from sunrise to night, then switch to the plan to see how it all fits together.

- WASD + mouse · Shift to run · touch joystick, drag-to-look and tap-to-walk on phones
- Walk, Overview and Plan views · mini-map tap-to-go · real sun path with summer, equinox and winter presets
- Furnished in detail: made-up beds, piped upholstery, real cabinetry, kitchen and bath fixtures
- Soft contact-hardening shadows, indoor bounce light, floor reflections, photographic finish; night lighting, procedural ambient sound, auto/high/battery quality
- Single HTML file (~6.3 MB) with three.js and the trees embedded; Poly Haven CC0 textures and furniture are hotlinked, so it needs an internet connection (~64 MB first load) · [Controls and notes](games/circle-house/README.md)

## Run locally

Any static file server works. Examples:

```bash
python3 -m http.server 8000
```
```bash
npx serve
```
```bash
caddy file-server --listen :8000
```

Then open `http://localhost:8000/`.

Or just **double-click `index.html`** — the games run from `file://` URLs too.

## Contributing a game

1. Fork the repo
2. Create `games/your-game/index.html` (single file, self-contained)
3. Add a card entry to the root `index.html` landing page
4. Update this README
5. Open a PR

Constraints to follow:

- Single HTML file per game
- Inline everything (or CDN-load libraries — no `node_modules`)
- Works offline once the page loads (or document the CDN dependencies)
- Works in current Chrome, Firefox, Safari, Edge

## License

MIT — see [LICENSE](LICENSE)
