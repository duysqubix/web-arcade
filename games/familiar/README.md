# Familiar

[Play Familiar](index.html) · [Back to Web Arcade](../../index.html)

A place you almost remember. An endless liminal walking simulator inspired by a domestic staircase, children's road carpet, and an empty indoor play centre. There are no enemies, objectives, or scripted jump scares.

Open `index.html` in a current browser and choose **Enter the house**. Everything is embedded, including Three.js, twelve 2048-pixel material maps, and the architectural model pack. No server, installation, internet connection, or build is needed. The file is about 28 MB; allow a moment for the first load. WebGL 2 and hardware acceleration are required.

## Explore

Staircases connect two floors. Rooms continue generating as you walk, and revisiting a place preserves its arrangement. Play areas recur on both floors, with four curved slide and climbing designs. Every room has furnishings drawn from 30 variants of sofas, chairs, consoles, bookshelves, plants, toy boxes, carts, benches, tables, and scattered objects.

**A different dream** starts another seeded layout. Settings include graphics quality, brightness, volume, look sensitivity, field of view, and optional head movement. Use **Performance** quality on slower devices.

## Controls

| Control | Action |
| --- | --- |
| WASD | Walk |
| Mouse | Look; click and drag if mouse capture is unavailable |
| Arrow keys | Look without mouse capture |
| Shift | Walk faster |
| F | Toggle flashlight |
| M | Toggle sound |
| Escape or P | Pause |

Touch controls provide movement and look areas. The paused menu includes a **Web Arcade** link back to the collection.

## Maintenance and checks

`index.html` is the canonical game source. The readable game sections are marked `FAMILIAR: MATERIALS`, `WORLD`, `CLUTTER`, `PLAY-STRUCTURES`, `ARCHITECTURE`, `AUDIO`, and `GAME`. Three.js 0.186.1 and its required addons appear earlier in the same inline runtime. Edit this file directly; there is no rebuild step.

Optional checks use only Node's built-in modules, with no installed packages:

```sh
node games/familiar/tools/check.mjs
node --test games/familiar/tests/*.test.mjs
```

The 31 simulation and geometry tests execute the code extracted from this HTML. They check deterministic generation, recurring play areas at distant coordinates on both floors, furnishing variety, collision clearance, stair movement, model bounds, and disposal of old rooms. The package check validates the inline scripts, embedded assets, and collection links.

Browser playtesting remains unverified in the migration environment. The automated checks do not establish rendered lighting quality, pointer capture, touch behavior, or GPU frame rate.

Familiar was imported from the standalone authoring project at revision `76a8495`. The original authoring directory is retained locally as a recovery copy; this directory is the maintained Web Arcade version. Original game textures, geometry, and audio are procedural assets. Three.js is MIT licensed; its full notice is embedded in the HTML and included in [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt).
