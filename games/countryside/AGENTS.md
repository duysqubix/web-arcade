#PM|# games/countryside — Agent Notes
#KM|
#YQ|**File**: `index.html` (single module script)
#RW|
#BX|## OVERVIEW
#BK|Peaceful medieval countryside walking simulator. Three.js loaded via importmap from unpkg. Runtime CC0 Poly Haven PBR textures load through one THREE.LoadingManager with Canvas2D fallbacks, dynamic time-of-day, and god-rays. No objectives, just exploration.
#HN|
#RW|## SECTION MAP (in `<script type="module">`)
#XZ|| Section | Approx. line | Purpose |
#MX||---|---|---|
#NR|| CONFIG | 124 | Tunables (worldSize, grassCount, dayDuration, etc.) |
#QB|| WORLD GEN | 141 | Perlin noise, FBM, getTerrainHeight (source of truth) |
#WW|| TEXTURES | 202 | Runtime PBR textures (loadPBR, ONE LoadingManager, getFallback, terrain splat masks) |
#JZ|| AUDIO | 409 | AudioSystem (wind, birds, footsteps) |
#KW|| SCENE | 506 | Renderer, Sky, PMREM env maps, shadow config |
#QY|| BUILD | 665 | safeMergeGeometries, terrain, grass, trees, village, water |
#HB|| STATE | 1026 | gameState machine |
#VX|| CONTROLS | 1034 | Yaw/pitch rig, collision detection |
#YB|| HUD/OVERLAY | 1097 | Menu, HUD text |
#BP|| LOOP | 1130 | animate() (time-of-day, env swap, god-rays, render) |
#JT|| INIT | 1250 | init() (bootstrap, ?debug=1 handler) |
#ZP|
#XR|## ARCHITECTURE
#SX|- **Terrain**: `getTerrainHeight(x, z)` is the single source of truth.
#RR|- **PBR Pipeline**: Poly Haven CC0 textures streamed at runtime from CORS-open CDNs, packed ARM maps bound to aoMap+roughnessMap+metalnessMap, with Canvas2D fallbacks and terrain splat vertex-color blending.
#BP|- **Lighting**: Dynamic time-of-day (phase offset, sun elevation lerp, golden-hour colors), precomputed PMREM env maps (nearest-swap).
#PX|- **God-Rays**: Crepuscular ShaderPass using half-res occlusion target.
#HY|- **Shadows**: 4096 PCFSoft, frustum follows player.
#ZR|
#BK|## TESTING
#BM|- **`?debug=1`**: URL param to skip menu, enable mouse look.
#NN|- **QA**: `module extract + node --check` for JS validation; headless screenshot loop via Playwright.
#QY|
#TH|## ANTI-PATTERNS
#ZV|- ❌ **No texture assets committed.** Runtime CDN textures must be CORS-verified (`access-control-allow-origin: *`), always keep procedural fallbacks, and never commit asset files.
#BH|- ❌ **No vColor in onBeforeCompile.** Use custom varying `vGrassTint`.
#MM|- ❌ **No PMREM fromScene per-frame.** Precompute elevations, runtime swap only.
#HK|- ❌ **No unsafe mergeGeometries.** Use `safeMergeGeometries` (toNonIndexed + attribute-intersection + null assert).
#YW|- ❌ **No file splits/build steps.** Single file only.
#ZK|
#YV|## CONFIG TUNABLES
#XH|```javascript
#ZZ|grassCount: 80000,
#RB|treeCount: 400,
#YJ|dayDuration: 600, // 10 minutes
#HT|villageRadius: 45,
#BV|pondRadius: 18,
#HY|walkSpeed: 3.5
#HN|```
#QW|
#PZ|
#YQ|**File**: `index.html` (single module script)
#NB|
#BX|## OVERVIEW
#YR|Peaceful medieval countryside walking simulator. Three.js loaded via importmap from unpkg. Runtime CC0 Poly Haven PBR textures load through one THREE.LoadingManager with Canvas2D fallbacks, static village geometry, and golden-hour lighting. No objectives, just exploration.
#XN|
#RW|## SECTION MAP (in `<script type="module">`)
#MW|Find by anchor (line numbers drift). Approximate as of `453399b`:
#JK|| Anchor | Approx. line | Section |
#HY||---|---|---|
#NX|| `// CONFIG` constants | ~50 | Tunables (terrain scale, fog, light intensity) |
#ZN|| `function getTerrainHeight` | ~120 | Heightmap function (source of truth for all placement) |
#RR|| `function generateTerrain` | ~200 | Terrain geometry generation |
#TQ|| `function buildVillage` | ~350 | Static village geometry (merged meshes) |
#RS|| `const scene = new THREE.Scene()` | ~500 | Renderer + camera setup |
#WS|| `function animate` | ~600 | Render loop + player movement |
#PX|| `(async () => { ... })()` init | ~750 | Bootstrap, debug=1 handler |
#RT|
#XR|## ARCHITECTURE
#HH|- **Terrain**: `getTerrainHeight(x, z)` is the single source of truth. All objects (cottage, trees, player) are clamped to this height.
#JP|- **Camera**: First-person controls. `scene → yaw (Object3D) → pitch (Object3D) → camera`.
#YJ|- **Village**: Static geometry, merged into a single mesh for performance.
#HB|- **Lighting**: Directional light simulating golden hour, with shadow frustum following the player.
#HQ|
#BK|## TESTING
#HB|- **`?debug=1`** URL param: skips menu, auto-starts in headless mode for QA.
#KT|- **`window.__countryside`**: exposes `{ player, scene, terrain }` for live inspection.
#PX|
#RH|## CONVENTIONS
#HP|- **Terrain-first**: All object placement MUST use `getTerrainHeight` to ensure alignment.
#TK|- **Performance**: Static geometry is merged. Shadow frustum is optimized to follow the player.
#YR|
#TH|## ANTI-PATTERNS
#KW|- ❌ **No dynamic object placement without clamping.** Objects must not float or clip through terrain.
#NB|- ❌ **No heavy per-frame calculations.** Terrain height is pre-calculated or optimized.
#KR|
#SN|## TUNABLES
#PW|```
#WV|TERRAIN_SCALE           100
#TS|FOG_DENSITY             0.02
#VJ|LIGHT_INTENSITY         1.5
#PW|```
#BX|
#XM|## NOTES
#JY|- `README.md` in this directory is player-facing. Code is source of truth.
