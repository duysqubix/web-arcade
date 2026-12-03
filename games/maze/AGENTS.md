# games/maze — Agent Notes

**File**: `index.html` (one file, one `<script type="module">`, ~3500 lines without the embedded GLB)

## OVERVIEW
3D first-person horror maze. Three.js r160 via importmap from unpkg. Objective loop: collect 5 relics → exit gate in the far corner opens → walk through it. One monster with perception-based AI (sight + noise) that escalates with every relic. Visuals: procedural PBR-ish canvas textures (albedo + height→normal + roughness), merged wall geometry, embedded Blender GLB props/monster with procedural fallbacks.

## SECTION MAP (in `<script type="module">`)
Find by banner (line numbers drift):
| Banner | Contents |
|---|---|
| `CONFIG` | All tunables incl. `AGGRO` table, noise radii, perception, battery |
| `MAZE GENERATION` | `generateMaze` (DFS backtracker), `braidMaze` (adds loops), `cellNeighbors`, `bfsPath`, `bfsDistances`, `isDeadEnd`, `worldToCell` |
| `PROCEDURAL TEXTURES` | `makeWallTextures` / `makeFloorTextures` / `makeCeilingTextures` (each returns `{map, normalMap, roughnessMap}`), `normalFromHeight`, wood, glow sprite, paintings |
| `AUDIO SYSTEM` | `AudioSystem` (all Web Audio). New: `footstep(kind)`, `click`, `relicChime`, `distantShriek`, `gateGrind` |
| `SCENE` | Renderer (ACES, sRGB, PCFSoft shadows), camera tree, flashlight SpotLight (only shadow caster), sconce light pool |
| `SHARED RESOURCES` | Materials (wall/floor/ceiling/trim/beam/iron/…) |
| `STATE` | Globals, `newAIState()`, `player` object |
| `EMBEDDED ASSETS` | `loadEmbeddedAssets()` — decodes `<script id="maze-assets">` base64 → `GLTFLoader.parse` |
| `PROPS — procedural fallbacks` | `makeFallback*`, `instantiateProp(name)` |
| `BUILD MAZE` | `buildMaze()` (merged walls/trim/beams, exit corridor + gate, sconces, paintings, relics, clutter, chains, monster spawn), `addClutter`, `placeRelic`, `resetPlayer` |
| `MONSTER — construction` | `makeMonster` (asset → `makeMonsterFromAsset`, else `makeProceduralMonster`), `setMonsterAnim` |
| `MONSTER — spatial helpers` / `LINE OF SIGHT` | `isMonsterInPlayerView`, `findTeleportCellBehindPlayer`, `hasLineOfSight` |
| `MONSTER — perception` | `monsterSeesPlayer`, `emitNoise`, `onHeard` |
| `MONSTER AI` | State helpers, `updateObjectiveField`, `observePlayer`/`observedHeading`, `predictRoute`, `planIntercept`, `pickSearchCell`/`clearVisibleCells`, `pickAmbushSpot`/`tryAmbush`, `pickExitCamp`/`pickGuardCell`/`pickRoamGoal`/`pickRoamTarget`, `pickStalkAnchor`, `maybeTeleport`, `updateOneMonster`, `animateMonster` |
| `CONTROLS` / `COLLISION` / `PLAYER` | Input, AABB collision (gate collider disabled once open), `updatePlayer` (crouch, sprint, footsteps→noise, battery, hiding), `updateFlashlight` |
| `RELICS & EXIT GATE` | Pickup, aggression side effects, gate animation, `updateSconceLights` |
| `HUD` / `OVERLAY` | Relic pips, meters, state-driven threat label, debug panel, menu/pause/win/death |
| `JUMPSCARE` / `WIN / DEATH` / `GAME LOOP` / `INIT` | Death cam, `checkWin` (past the open gate), loop, bootstrap + `window.__maze` |

## ARCHITECTURE
- **Maze**: `buildMaze` → `braidMaze(generateMaze())`. Everything after (walls/posts mesh, collision AABBs, sconces, relic placement, dead-end/junction masks, distance fields) reads the braided `N/S/E/W` flags, so it is a graph with loops: paths are BFS shortest, not unique. Relics still prefer dead ends (4–5 of 5 land in one).
- **Camera**: `scene → yaw (Object3D) → pitch (Object3D) → camera`. Never rotate the camera directly. Crouch lerps `yaw.position.y` between `EYE` and `EYE_CROUCH`.
- **Monsters**: `monsters[]` (1 entry), each `{ root, ai }`. `ai` = state-machine fields (`newAIState()`); `root.userData.anim` = `{ mixer, actions, current }` for the GLB monster (AnimationMixer), `root.userData.limbs` for the procedural rig.
- **Aggression**: `aggroT() = relicsTaken / RELIC_COUNT`; every `AGGRO.*` pair is lerped via `lerpA([at0, atAll])`.
- **Perception**:
  - Sight (`monsterSeesPlayer`): needs LOS. Hidden → only `< MONSTER_HIDDEN_SIGHT`, or when it stands in your dead end (arrived) and is looking around / it is a remembered hide spot / it is `lastKnown`. `< MONSTER_CLOSE_SENSE` → always. Otherwise range `AGGRO.sightCells` (+`FLASH_SIGHT_BONUS` cells if your beam is on it — `playerLookDot3D` > `BEAM_ON_IT_COS`, pitch included, ×`DARK_SIGHT_MULT` light off, ×`CROUCH_SIGHT_MULT` crouched) and a 120° forward FOV (180° when the beam is on it).
  - Noise (`emitNoise`): radius in **BFS path cells** × `AGGRO.hearMult`. Footsteps emit on every stride (walk/sprint/crouch radii), relic pickup emits `NOISE_RELIC`.
  - Beam (`updateBeamSpot` once per frame → `monsterNoticesBeam`): where your beam lands (first wall on the view ray, or floor/ceiling by pitch). If that spot is within `AGGRO.beamNotice` cells, in its FOV and LOS for `BEAM_NOTICE_TIME` s while it can't see you → `investigate` your cell (the beam's origin), reason `beam`. Cooldown `BEAM_COOLDOWN`.
  - What it learns about your movement comes only from frames it sees you (or the hunt-grace tracking): `observePlayer` keeps a smoothed velocity (`pvx/pvz`) and an 8-cell `trail`.
- **Layout knowledge** (built in `buildMaze`, allowed: layout, relics, exit): `deadEndMask`, `junctionMask`, `relicDist[]` + `exitDist` BFS fields, `objDist` = distance to the nearest untaken relic, or to the exit once all are taken (`updateObjectiveField`, refreshed on pickup).
- **Prediction** (`predictRoute`): from a cell, step through the graph scoring each branch by heading (`PREDICT_W_HEAD`, halved after the first step), toward `objDist` (`PREDICT_W_OBJ`), away from the monster (`PREDICT_W_AWAY`), and against empty dead ends unless one is a remembered hiding spot (`PREDICT_W_DEAD`). Length `AGGRO.predictSteps`.
- **AI state machine** (`updateOneMonster`):
  - `stare`: you look at it (3D view dot > 0.45 against its chest height, so pitch counts; no close-range shortcut; LOS, ≤24 m beam on / 12 m off, not hidden) → frozen, then creeps up to `STARE_CREEP_MAX` × hunt speed after `STARE_CREEP_DELAY`. On release → `hunt` if it saw you in the last 1.5 s, else previous state.
  - `stare` counterplay: light off → creep starts at half the delay and ×`STARE_DARK_MULT`; backing away (`distVel` > 0.5 m/s) ×`STARE_BACKOFF_MULT`; creep capped at `STARE_CREEP_CAP` × hunt speed. Glancing away (the 0.45 s hold) → `STARE_GLANCE_BURST` × hunt speed, but only while it is > 2 cells from you (reaction window).
  - `hunt`: sees you → chase `lastKnown` (updated every frame it sees you, and for `AGGRO.huntGrace` s after losing LOS). Every `PLAN_INTERVAL` while it sees you (≥`INTERCEPT_MIN_AGGRO`), `planIntercept` routes with your cell blocked to the first cell on your predicted route it reaches before you (+`INTERCEPT_SLACK`): coming toward it and ≥`INTERCEPT_MIN_CELLS` away → `intercept`; fleeing → `flank` (needs a loop; `braidMaze` provides them). Grace over → `predictRoute` from last-known, then `tryAmbush`, else `search` from the route's end (reason `predict`).
  - `search`: fans out from `searchOrigin`; `pickSearchCell` takes the best-scoring cell within `SEARCH_RADIUS` path cells that is not cleared (closer to origin, cheap to reach, along your heading, toward objectives, dead ends ×`SEARCH_W_DEAD` — more if it has caught you hiding, most for a remembered spot). `SEARCH_LOOK` s look-around per cell. `ai.cleared[cell]` = time it last looked down that cell (`clearVisibleCells`: own cell + straight corridor runs, forward on each arrival, all 4 after a look-around); cleared cells are skipped for `SEARCH_CLEAR_TTL` s. Nothing left uncleared → search ends. Then → `stalk` (≥1 relic and knowledge younger than `AGGRO.memory`) or `roam`.
  - `investigate`: walk to a heard noise / your beam's origin, look around 2.5 s, then short `search` from there.
  - `ambush`: `tryAmbush` (stalk every 2.5 s, or on losing you; chance `AGGRO.ambushChance`, cooldown `AMBUSH_COOLDOWN`) picks a cell off your predicted route — side branch first, else the route cell itself — it reaches before you without passing you and that you can't see from the route beyond `AMBUSH_TRIGGER` cells. Walks there, stands still (Stare/Idle clip, faces the route), ignores footsteps. Sees you inside `AMBUSH_TRIGGER` cells (or for `AMBUSH_PATIENCE` s farther) → `hunt` with `AMBUSH_BURST` for `AMBUSH_BURST_TIME`. Gives up after `AMBUSH_MAX_WAIT` → `search`. No teleport while waiting.
  - Hiding spots: it remembers dead ends where it saw you crouched/hidden (`ai.hideSpots`); prediction and search check those first.
  - Stare episodes: `stareTime` keeps building through the 0.45 s glance-away hold and only decays once it really leaves `stare` (no glance-lock). With no fresh knowledge of you it creeps toward its previous goal (`target` / `stalkAnchor` / `ambushCell`). Spotting an ambusher still gives it the `AMBUSH_BURST` when the stare releases into `hunt`.
  - Belief (`buildBelief` on losing you): one hypothesis per exit of the last-known cell (doubling back included), softmax of `stepScore`, spread along each branch's predicted continuation into `ai.belief` (per cell). Searching zeroes the belief of cells it clears, so the odds shift to the other branches (`branchOdds`, shown in the `plan` line); belief diffuses `BELIEF_SPREAD` every 0.5 s while searching. `pickSearchCell` adds `SEARCH_W_BELIEF` × normalised belief.
  - Habits: `observePlayer` records, for cells it saw/tracked you in, which exit you took at each junction (`junctionUse`, per maze) and run-wide `habits` (straight vs turn, toward vs away from objectives). `stepScore` uses them (`PREDICT_W_HABIT`, heading weight × straight rate, objective weight × toward rate); `pickAmbushSpot` scores every feasible spot (earlier, side branch, junctions you use ×`AMBUSH_W_HABIT`, −2 near its last 4 ambushes in `ambushHistory`) instead of taking the first.
  - Constrained routes: `planIntercept` / `tryAmbush` set `ai.avoidCell` (your cell at planning time); while flanking / heading to an ambush, movement follows `pathFromField(bfsDistances(cell, ∞, avoidCell), goal)`. Intercept ETAs are movement-aware: its edge progress (either way along the edge), where it last saw you within your cell along the route, and your observed speed.
  - `stalk`: anchor = cell `STALK_BACK` steps short of last-known on the BFS path, nudged back until out of your LOS; backs off if closer than `STALK_MIN`. Ends after `AGGRO.memory`. Quiet noises refresh it.
  - `roam`: random targets scored by fewer visits + closeness to a fuzzy (±5 cells) region around its `lastKnown` of you (`AGGRO.roamBias`, 0 if it never knew) + closeness to objectives (`AGGRO.objPull`). From `GUARD_MIN_AGGRO` with nothing fresher than `GUARD_STALE` s it guards instead: walks to the junction in front of each untaken relic in turn (`guard relic #n`, 2.2 s look-around); once all are taken it camps (`ambush`, reason `guard exit`) beside your likely route `EXIT_CAMP_CELLS` from the exit.
  - Quiet footsteps heard while roaming with ≥2 relics → `stalk` instead of `investigate`.
  - Relic pickup at ≥2 relics → `distantShriek()` + forced `investigate` at your cell regardless of distance ("it knows").
- **Plan readout**: `ai.plan` (debug panel `plan` line) — e.g. `intercept @ 7,3`, `flank @ 9,15`, `ambush @ 4,9 (waiting)`, `guard relic #2 @ 5,6`, `guard exit`, `predict @ 3,8`, `search @ 3,9`, `beam → 2,4`, `stare: glance burst`.
- **Teleport** (`maybeTeleport`): only with ≥`TELEPORT_MIN_RELICS` relics, not in hunt/stare/ambush, not while you look at it, path distance ≥7, cooldown lerped `TELEPORT_COOLDOWN`. Destination ≥`TELEPORT_MIN_CELLS` (Manhattan and BFS) and not visible from you (5-point LOS). After teleport → `stalk`.
- **Movement**: cell-grid; BFS path recomputed on each cell arrival (no stutter). Direct approach in your cell when hunting/staring and it sees you (×0.42 in hunt). World position eases toward the grid position so leaving direct approach never snaps.
- **Hiding**: crouched + light off + in a dead-end cell with no sconce for `HIDE_DELAY` s, while no monster currently sees you → `player.hidden`. A dark dead end is only ever "cleared" by standing in it (`clearVisibleCells` skips them from outside). Sconces are never placed in dead ends, so every dead end is dark.
- **Exit**: gap in the south outer wall at `EXIT_CELL` (15,15) with a 1-cell corridor behind it. `gateCollider` blocks until `gateOpenT > 0.6`. Win = `yaw.position.z > exitGate.winZ`.
- **Lights**: hemisphere + flashlight SpotLight (only shadow caster; walls cast so the beam doesn't leak through) + player glow + `goalLight` + `SCONCE_LIGHTS` (4) PointLights reassigned to the nearest sconces every 0.2 s with fade-in. Light count is fixed so shaders never recompile.
- **Geometry**: walls, corner posts, baseboard/crown trim and ceiling beams are each one merged BufferGeometry with world-space UVs (`worldBox`). Collision stays as AABBs in `walls[]` (crates add AABBs too).

## GLB ASSET CONTRACT (`<script id="maze-assets" type="application/octet-stream">BASE64</script>`, just before the importmap)
- Empty/missing/failed → everything falls back to procedural. Status string: `__maze.assets().status`.
- Names looked up with `getObjectByName`; the clone root is the node's top-level ancestor unless that ancestor also holds other contract names (`templateRoot`). Position zeroed, rotation/scale kept. Placed via a wrapper Group (`instantiateProp`).
- `Monster`: `SkeletonUtils.clone`, AnimationMixer. Clips matched case-insensitively (exact, `…|name`, then substring): `Idle`, `Walk`, `Run`, `Stare`, `Lunge`. Missing clips fall back `Run→Walk→Idle`, `Stare→Idle`, `Lunge→Run`. Head = bone `Head` or the first bone matching `/head/i`. Clone failure → procedural.
- `Prop_Sconce` (child `Sconce_Flame` → light/glow position), `Prop_ExitGate` (child `Gate_Bars` lifts by 0.92 × its bbox height), `Prop_Relic` (child `Relic_Core`; its material is cloned per relic and emissive is pulsed, black emissive gets tinted), `Prop_Crate` (gets an AABB), `Prop_Bones`, `Prop_Chair`, `Prop_Chains` (origin at the top, hung at `WALL_H`).
- No Draco/meshopt/KTX2: the loader has no decoders attached.

## JUMPSCARE PIPELINE
1. Killer snaps to face you; GLB plays `Lunge` (LoopOnce, clamped).
2. Camera goes in front of the head (0.38 m procedural, 0.8 m GLB). `updateJumpscare` keeps the camera aimed at the head bone while the Lunge plays.
3. Flashlight cranked (intensity 40, 5 m, 0.32π); `updateFlashlight` leaves it alone while `jumpscare` is set.
4. Music/ambient gains cut, 55 ms silence, `scream()` + `glassShatter()`, `body.jumpscare-active` CSS for 2.4 s, then the `YOU DIED` overlay.

## TESTING
- **`?debug=1`**: skips the menu, **turns on god mode**, puts the monster up to 3 cells up the starting corridor facing you, and shows the debug panel (AI state, plan, knowledge, speed, relics, aggression, last noise, hidden, assets status).
- **`T`** (`?debug=1` + pointer locked): spawn the monster at the centre of the cell 6 m in front, forced hunt for 5 s. **`N`**: new maze. In debug mode a canvas click grabs the pointer.
- **Clock**: `gameTime` advances by `dt` only while `playing`; every AI timestamp, noise time and the run timer use it, so pause freezes the monster. `__maze.now()` returns it — tests must use it, not `performance.now()`.
- **Timers**: game-event timeouts (shriek, gate impact, jumpscare) go through `later(fn, ms)`; `buildMaze` cancels them and drops `body.jumpscare-active`. `deathRevealPending` stops `pointerlockchange` from showing YOU DIED before the jumpscare ends.
- **Input/pause**: one-shot keys ignore `e.repeat`; `gateOpenT` only advances while `playing` (paused gate can't open).
- **Threat feedback** (heartbeat, threat label) uses BFS path distance (`distFieldFrom`, cached per player cell, shared with noise and teleport), not straight-line distance.
- **`window.__maze`**: `monsters()`, `yaw`, `pitch`, `CELL`, `EYE`, `assets()`, `gameState()`, `setGameState(s)`, `overlay`, `relics()`, `relicsTaken()`, `aggression()`, `ai()`, `player()`, `lastNoise()`, `collectRelic(i?)`, `collectAll()`, `setGod(bool)`, `spawnInFront()`, `noise(radius?, kind?)`, `gateOpen()`, `maze()`, `cellLit()`, `newMaze()`, `cleared(i?)` (per-cell cleared timestamps), `tryAmbush(force?)`, `predictRoute(cell, steps?)`, `beamSpot()`, `now()`, `belief(i?)`, `habits()`, `stalkAnchor()`, `los(ax, az, bx, bz)`, `gateT()`.
- Syntax: see root AGENTS.md. Headless check without the Chrome extension: start Chrome with `--headless=new --remote-debugging-port` and drive it over CDP using Node's built-in `WebSocket` (Node ≥22). No npm needed.

## CONVENTIONS
- **Procedural monster = LatheGeometry profiles**, not capsules. Keep `makeProceduralMonster` working: it is the fallback whenever the GLB is missing.
- **Facing**: the monster's local −Z is forward. To face the player: `rotation.y = atan2(monster.x − player.x, monster.z − player.z)`. Don't use `Object3D.lookAt` on the monster (it aims +Z).
- **Albedo canvases** get `colorSpace = SRGBColorSpace`; normal/roughness maps stay linear. Roughness is read from the G channel.
- **Audio routes through submix gains**: `(osc/buffer) → filter → submixGain → master → compressor`. Use `sfxGain` for events. Never connect to `master` directly.

## ANTI-PATTERNS
- ❌ **No proximity-tracking audio.** `setGrowl()`/`monsterStep()` stay no-op stubs. Event sounds (relic chime, distant shriek, gate) are one-shots, not positional.
- ❌ **No drone/pad music.** `_startMusic()`/`_startAmbientBed()` exist but are never called.
- ❌ **No camera shake on proximity.** Threat comes from the heartbeat, vignette, and the state-driven threat label.
- ❌ **No hotlinked third-party GLB monsters** (CesiumMan, Soldier, … rejected). The monster is the embedded custom Blender GLB or the procedural rig.
- ❌ **No omniscient chasing.** The AI only knows what it sees, hears or notices of your beam, plus the maze layout and relic/exit locations. Deliberate cheats: the aggression-gated teleport (incl. its live-visibility safeguards), the `huntGrace` tracking, and the ≥2-relic "it knows" scream. Planning code (stalk anchor, roam bias, intercept, belief, habits, ambush) must take your position/velocity from `ai.lastKnown`/`ai.trail`/`ai.pvx/pvz`/`ai.prevSeenX/Z`, never from `yaw` — `cellsSeeEachOther(a, b)` is the concealment test for planning.
- ❌ **No "stare locks it forever".** Stare creeps.
- ❌ **Don't add or remove lights at runtime.** Reassign the pooled lights instead (shader recompiles hitch).

## TUNABLES
```
MAZE_W / MAZE_H        16×16 cells, CELL = 4 m
BRAID                  12–18 % of interior walls removed (≈30–40 loops), dead ends first, ≥8 dead ends kept,
                       exit cell walls untouched, no wall-less 2×2 rooms
SPEED_WALK/RUN/CROUCH  4.2 / 7.5 / 2.0 m/s
STAMINA_MAX            4 s sprint; BATTERY ~110 s on, ~150 s recharge, flicker < 20 %
RELIC_COUNT            5 (≥7 BFS cells from start, prefer dead ends, spread ≥6 cells)
NOISE (path cells)     crouch 0.4 · walk 2.5 · sprint 7 · relic 10   (× hearMult)
AGGRO [0 relics → 5]   speedRoam 0.75→1.3 · speedStalk 1.1→1.9 · speedHunt 1.55→2.75 c/s
                       hearMult 0.7→1.6 · sightCells 4.5→7.5 · memory 10→30 s
                       searchTime 7→16 s · huntGrace 1.2→2.6 s · roamBias 0.12→0.4
TELEPORT               from 1 relic, cooldown 48→14 s, ≥4 cells, never visible
STARE                  creep after 1.2 s (0.6 s light off), max 22 % hunt speed; ×1.8 light off,
                       ×1.6 backing away, cap 45 %; glance-away burst 0.8× hunt speed only > 2 cells
AGGRO (planning)       objPull 0.04→0.2 · predictSteps 3→7 · ambushChance 0.15→0.6 · beamNotice 3→6 cells
INTERCEPT / FLANK      from 2 relics, re-plan every 0.25 s, intercept only ≥4 path cells, slack 0.6 s
GUARD                  from 2 relics after 6 s without info; camps 3 cells from the exit once all relics are taken
SEARCH                 radius 6 path cells, cleared for 25 s, 0.9 s look per cell, dead-end bonus 1.5
AMBUSH                 cooldown 30→12 s, trigger 1.5 cells, max wait 14 s, patience 0.8 s, burst 1.25× for 1.2 s
BEAM                   notice after 0.35 s in view, cooldown 3 s
BELIEF / HABITS        spread 0.2 per 0.5 s, search weight 4 · habit exit weight 1.5 · ambush habit 1.0
STAMINA                sprint cutoff 0.05 counts as empty → exhausted until 40 %
MONSTER_CATCH_DIST     0.95 m
```
Player sprint is 1.875 cells/s: at 0 relics you outrun a hunt (1.55), at 5 relics you can't (2.75). Look back to freeze it.

## NOTES
- `README.md` is player-facing. Code is the source of truth.
- `hasLineOfSight()` is an exact 2D ray vs the rendered geometry: every crossing of a cell boundary line is blocked by a wall there or by the corner post (within `WT/2` of a corner; every interior corner has a post). No player-radius padding. Returns false when the start point is outside the grid (exit corridor).
