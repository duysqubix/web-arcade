# games/familiar — Agent Notes

Familiar is an endless two-floor liminal walking simulator. The canonical runtime is `index.html`, a self-contained offline file. Follow the root Web Arcade conventions: no npm installation, build requirement, external runtime files, or separately committed binary assets.

## Source layout

- `<style>`: menus, settings, HUD, touch controls, and the collection return link.
- `script#familiar-assets`: `globalThis.STILLWATER_ASSETS`, containing twelve JPEG material maps and `props.glb` as data URLs. Do not print this block in tool output.
- `script#familiar-runtime`: Three.js 0.186.1 and addons, then readable game sections marked `// FAMILIAR: ...`.

| Section | Responsibility |
| --- | --- |
| MATERIALS | PBR materials, asset lookup, wall art |
| WORLD | Seeded room descriptions, collisions, stairs, visible cells |
| CLUTTER | Thirty variants across ten prop types |
| PLAY-STRUCTURES | Four curved slide/climbing models |
| ARCHITECTURE | Material batches, bounded templates, streaming and lights |
| AUDIO | Procedural ambient sound and footsteps |
| GAME | WebGL scene, postprocessing, controls, menus, render loop |

Keep these section markers and script IDs intact. Test tools extract the simulation before the GAME section without starting the DOM or WebGL renderer. Tests exercise the actual inline code; they do not maintain a second copy of the implementation.

## Verification

From the repository root:

```sh
node games/familiar/tools/check.mjs
node --test games/familiar/tests/*.test.mjs
```

The checks need Node only, not `node_modules`. `tools/check.mjs` also verifies embedded asset hashes; update its manifest deliberately when replacing an asset. Run browser QA from `file://` and a static server when available. Preserve the inline Three.js license when sharing the standalone HTML.

## Invariants

- Every room has dressing on both floors, and every three consecutive rooms along either cardinal axis include a play area on each floor.
- Room descriptions, geometry, and collision footprints agree; furniture must leave central passages and staircase access clear.
- Geometry is owned by each streamed chunk, while materials and finite template caches are shared. Unloading rooms must not dispose shared templates or materials.
- `familiar-settings` and `familiar-seed` retain the existing storage keys. Moving to a different file URL or origin may give the browser a separate storage area.
- The game must open by itself, with no CDN requests. Embedded library code is part of this imported standalone file.

The historical Downloads authoring project is a recovery snapshot, not the source to rebuild over this file. Maintain the game here.
