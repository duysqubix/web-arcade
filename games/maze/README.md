# The Maze

A procedurally generated 3D horror maze. Something lives in it with you. It has no map of you, only its eyes and ears. One HTML file.

**Play**: open `index.html` in any modern browser, or visit [duysqubix.github.io/web-arcade/games/maze/](https://duysqubix.github.io/web-arcade/games/maze/)

## Goal

Find the **5 relics** hidden deep in the maze, usually in dead ends. The gate in the far corner stays sealed until you have all of them. Then get through it.

Each relic you take makes the thing angrier. It gets faster, hears further, and starts turning up behind you. From the second relic on, it screams when you take one, and it comes to look.

## Controls

| Key | Action |
|---|---|
| W A S D / Arrows | Move |
| Mouse | Look |
| Shift | Sprint (loud) |
| C | Crouch on/off: slower and nearly silent |
| F | Flashlight on/off |
| E | Take a relic (or just walk into it) |
| N | Generate a fresh maze |
| Esc | Pause / release mouse |

## Surviving

- **It hears you.** Footsteps carry along the corridors, not through walls. Walking is heard nearby, sprinting from far away, crouching almost not at all.
- **It sees you.** It needs line of sight and has to be roughly facing you. Your flashlight carries further when the beam is on it. With the light off you are much harder to spot.
- **Look at it.** While you watch it, it freezes. Keep watching and it starts to creep toward you anyway.
- **Hide.** Crouch in a dark dead end with your flashlight off. After a couple of seconds it can walk right past you.
- **Mind the battery.** The flashlight drains while on, recharges slowly while off, and flickers when it's low.
- The bottom-right label tells you what it's doing: roaming, investigating a noise, searching for you, following you, or hunting you.

## How it works

| System | Implementation |
|---|---|
| Maze | Iterative recursive backtracker, 16×16 perfect maze, BFS for paths and noise propagation |
| Rendering | Three.js r160 from unpkg. ACES tone mapping, exponential fog, soft shadows from the flashlight only |
| Textures | All procedural Canvas2D: brick, flagstone and concrete albedo, height maps converted to normal maps, roughness maps with wet grime streaks and puddles |
| Geometry | Walls, posts, trim and ceiling beams merged into a few meshes. AABB collision |
| Models | An embedded custom GLB (monster with Idle/Walk/Run/Stare/Lunge animations, sconces, gate, relics, clutter). Procedural fallbacks for everything if it's absent |
| Lighting | Flickering wall sconces (4 real lights follow you to the nearest ones), your flashlight, a red/white beacon at the exit |
| Monster AI | Perception-driven states: roam → investigate → search → stalk → hunt, plus the stare freeze |
| Audio | Web Audio, fully procedural: footsteps (walk/sprint/crouch), heartbeat, relic chime, distant shriek, gate grind, random ambient events, death scream |

## Configuration

Gameplay constants live at the top of the `<script type="module">` block (`CONFIG`). The `AGGRO` table holds each value at 0 relics and at all relics:

```js
const RELIC_COUNT = 5;
const AGGRO = {
  speedHunt:  [1.55, 2.75],  // cells/s (your sprint is 1.875)
  hearMult:   [0.7, 1.6],
  sightCells: [4.5, 7.5],
  // …
};
```

Add `?debug=1` to the URL to skip the menu with god mode and a live AI debug panel.

## Dependencies

- [Three.js r160](https://unpkg.com/three@0.160.0/build/three.module.js), loaded from the unpkg CDN

No npm, no bundler, no build.
