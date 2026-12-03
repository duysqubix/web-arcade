# Stillwater — agent notes

Follow root Web Arcade conventions. The game is a single offline `index.html`; do not add a runtime build, package installation, external texture/model files or separate JS/CSS. Preserve Familiar and unrelated games.

## Inline source

- `script#stillwater-assets`: ten embedded 2K JPEG maps in `STILLWATER_TEXTURES`. Avoid printing the base64 block.
- `script#stillwater-engine`: Three.js 0.186.1 and addons in `StillwaterEngine`; retain the MIT notice.
- `script#stillwater-runtime`: readable sections `WORLD`, `ARCHITECTURE`, `MATERIALS & WATER`, `SOUND`, `BROWSER`.
- Menus, settings, loading/error UI and touch controls are in the same file.

The HTML is canonical. Edit its marked sections directly. Temporary authoring scripts outside this repository are not a build dependency or canonical source.

## Invariants

- Every room has four aligned 6m-wide archways; the lower opening is a notch in a wall's outer contour, not a hole extending outside a polygon.
- `roomAt`, `poolsFor` and `propsFor` drive both geometry and collision. Room rotation must agree in both paths.
- All six room types remain furnished at distant coordinates. Pools descend in four 13cm steps.
- A world holds at most 25 visible rooms and 18 shared templates. Unloading/resetting rooms never disposes shared template geometry; `World.dispose` releases it.
- The one planar reflection is rendered explicitly before postprocessing. Water is hidden during that pass. Its world projection matrix removes the reflector's model transform.
- Signs use normalized UVs. Architectural/material UVs use meter coordinates; tile maps repeat per 2m, stone/plaster per 3m.
- Base-color maps are sRGB; normal and roughness maps are linear. Keep material roughness at 1 for mapped materials unless deliberately scaling the authored roughness.
- User settings and seed use `stillwater-settings` / `stillwater-seed`. Validate saved numeric settings. No walking-position persistence is currently promised.

## Checks

```sh
node games/stillwater/tools/check.mjs
node --test games/stillwater/tests/*.test.mjs
```

Tests extract and execute the shipped inline code without DOM/WebGL. Update asset hashes deliberately when changing maps. Actual browser checks should cover `file://`, WebGL shader errors, entry/pause/mouse-lock fallback, touch controls, all quality modes, reset, long travel, audio and context loss. Do not claim that Node geometry tests establish visual quality or FPS.

`tools/create_blender_scene.py` is an optional independent art source. It does not run as part of the game and is not an integrated baked asset pipeline. It creates a new scene and never automatically saves, renders or exports. `tools/out/` is ignored. The CLI crashed in Metal initialization during authoring; avoid repeated background launches without new evidence. See `tools/BLENDER.md` for the explicitly manual workflow and unverified steps.
