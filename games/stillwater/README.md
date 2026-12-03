# Stillwater

An endless, empty bathhouse. Walk through tiled vaults, green pools, quiet colonnades and changing rooms. The rooms keep unfolding. There are no enemies, objectives or jump scares.

Open [index.html](index.html) directly in a modern browser, or enter from the [Web Arcade collection](../../index.html). Everything is embedded: no installation, server, internet connection or build step is needed. The file is approximately 7.5 MB.

## Controls

| Action | Control |
| --- | --- |
| Walk | WASD |
| Look | Mouse; arrow keys; or click and drag |
| Move faster | Shift |
| Torch | F |
| Pause / resume menu | Escape or P |
| Mute ambient sound | M |
| Performance overlay | F3 |
| Touch | Left circle walks; drag on the right to look |

Click **Enter the baths** to start sound and mouse capture. If mouse capture is unavailable, drag to look or use the arrow keys. Settings include brightness, sensitivity, field of view, volume and optional walking sway. **Back to the entrance** returns you to the starting room. **Find another place** generates a different layout. Your layout seed and settings are saved locally; walking position is not saved.

The number at the bottom of the menu identifies the layout. To share a layout, append `#seed=1234567` to the game's URL, replacing the number with your own. Reloading a seed starts at the entrance.

## The space

Six room families—long baths, circular courts, reflecting galleries, four-bath crossings, changing rooms and colonnades—have three material/furnishing variants and rotated arrangements. Columns, benches, folded towels, planters, carts, lockers, drains, loungers, ladders, fountains and maintenance items continue far from the entrance. All four room edges have compatible arched openings.

Pools have shallow stepped floors. You can walk into the water; movement and footsteps change while wading. There is no swimming or jumping.

The renderer uses 2048 × 2048 base-color, normal and roughness maps, physical ceramic and limestone materials, soft shadow maps, screen-space contact shading, environment reflections, animated planar water reflections and restrained bloom. Water caustics and ambient sound are procedural. The textures are purpose-made procedural surfaces, not photographs. The game does not use Unreal Engine or ray tracing.

## Picture quality

**Cinematic** targets a modern desktop or laptop with hardware acceleration. **Balanced** reduces resolution, shadow maps and reflection updates. **Light** reduces resolution and disables reflection rendering, contact shading and bloom; it is the default for touch devices. The same rooms and furnishings remain available at every setting.

The world streams a 5 × 5 neighborhood and reuses a finite library of 18 room templates. It prepares those templates during the loading screen to avoid generating detailed geometry while walking. Very long journeys do not accumulate loaded rooms or new templates. This limits retained geometry; it is not a measured frame-rate guarantee.

## Blender source

[The Blender scene script](tools/create_blender_scene.py) creates a separate detailed bathhouse scene and a modular asset kit in an already-open Blender session. [Instructions and limitations](tools/BLENDER.md) explain how to run it and explicitly export a geometry preview.

The browser currently uses its own procedural meshes. The Blender authoring scene has been syntax-checked, but was not executed, rendered, baked or integrated as exported assets in this session. No further background Blender processes were launched after the reported Metal startup crash.

## Verification

From the repository root:

```sh
node games/stillwater/tools/check.mjs
node --test games/stillwater/tests/*.test.mjs
```

These run with Node only and exercise the actual inline simulation, geometry and streaming code. Checks cover distant generation, doorway traversal, visible doorway apertures, collision barriers, pool steps, persistent furnishing variety, bounded streaming/templates, geometry disposal and the offline package.

Browser GPU rendering, frame rate, audio output and the final appearance still need a real browser check. Browser automation and background Blender were unavailable in the authoring session; static checks and geometric tests do not substitute for that validation.

## Credits

Three.js 0.186.1 and its bundled addons are MIT licensed, copyright 2010–2026 Three.js authors. The full license is preserved inside the HTML. Tile and limestone maps were generated for Stillwater; plaster maps come from Familiar's original procedural materials in this collection. No externally downloaded photographs or CC0 texture packs are included.

Implementation references: [Three.js physical materials](https://threejs.org/docs/pages/MeshPhysicalMaterial.html), [Reflector](https://threejs.org/docs/pages/Reflector.html), and the embedded Three.js source. The editable runtime is in the HTML; no authoring bundle or external package is required to maintain it.
