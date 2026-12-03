# Circle House

A walkable modern house built on a circle, at latitude 34° S. Nine furnished rooms ring an open-to-sky courtyard garden, with a glazed gallery between them. Walk in from the street, wander the rooms and the garden, and move the sun from sunrise to night. Switch to the plan to see how it all fits together. There are no objectives.

Open [index.html](index.html) directly in a modern browser, or enter from the [Web Arcade collection](../../index.html). It needs WebGL 2 and an internet connection: the textures and furniture are hotlinked from [Poly Haven](https://polyhaven.com)'s CDN (about 45 MB on first load; desktops then stream sharper 2K maps for the main surfaces). The HTML file itself is about 4.3 MB, with three.js and the trees embedded.

## Controls

| Action | Desktop | Touch |
| --- | --- | --- |
| Walk | WASD or arrow keys | Left-thumb joystick |
| Run | Shift | Push the joystick to its edge |
| Look | Drag, or click to capture the mouse (Esc releases) | Drag anywhere else |
| Walk to a spot | — | Tap the floor |
| Go to a room | Click it on the mini-map | Tap it on the mini-map |

Doors open as you approach and close behind you. Nearby rooms are reached by walking through the gallery; far ones with a short fade.

## Views

- **Walk** (the default): first person at eye height, starting on the street path facing the front door.
- **Overview**: orbit around the house. Drag to rotate, scroll or pinch to zoom. **Cutaway** hides the roof.
- **Plan**: a top-down plan in the colours of an architect's sketch, with room labels and the day's sun path.

## Sun, seasons and sound

The time chip opens a time-of-day slider and **Summer**, **Equinox** and **Winter** presets. The sun position is computed for 34° S, so the sun passes through the north: at the equinox it reaches 56° at noon, 79° in midsummer and 33° in midwinter. The deep north eaves shade the bedrooms from the high summer sun, and timber fins screen the low western sun from the living room. At dusk the house lights, path lights and garden lights come on.

**Sound** starts when you press it: wind and birds by day, crickets at night, footsteps as you walk. **Bob** toggles head bob, which is off if your system asks for reduced motion. **Auto / High / Battery** picks the picture quality.

## Credits

Textures and furniture: [Poly Haven](https://polyhaven.com) and [ambientCG](https://ambientcg.com), CC0. Trees generated with [EZ-Tree](https://github.com/dgreenheck/ez-tree) (MIT). Built with [three.js](https://threejs.org), [postprocessing](https://github.com/pmndrs/postprocessing) and [N8AO](https://github.com/N8python/n8ao). See [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt).
