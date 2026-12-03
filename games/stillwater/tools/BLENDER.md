# Stillwater Blender authoring scene

`create_blender_scene.py` builds a bathhouse scene and a reusable asset kit inside the already-open Blender app. It targets the installed Blender 5.2.2. The script has been Python syntax-checked, but has **not been executed or visually verified in Blender**.

The browser game is self-contained and uses its own procedural environment. This scene is an editable art source for further development; running it does not change the game.

## Run in the open app

1. In Blender, open a **Text Editor** area, then choose **Text → Open**.
2. Open `~/.repos/web-arcade/games/stillwater/tools/create_blender_scene.py`.
3. Choose **Text → Run Script** or press **Alt-P** with the pointer over the Text Editor.
4. Select a 3D Viewport and use **View → Cameras → Active Camera** to inspect the arrival composition. Start with Solid or Material Preview shading; choose Rendered shading or a render yourself when ready.

Each run creates a separate `Stillwater | Bathhouse` scene. Blender adds a numeric suffix on subsequent runs. The script creates new materials, meshes, world, lights and camera; it does not delete existing content, reuse an existing scene's materials, change global preferences, save a `.blend`, export, or start a render. It switches the current window to the new scene at the end. Use the Scene selector to return to your previous scene.

The new scene is configured for CPU Cycles, 96 samples with adaptive sampling and denoising, AgX, and a 1536 × 1152 camera. Set `USE_CPU_CYCLES = False` before running to leave the new scene's default render engine selected. This changes scene settings only. The previous command-line Blender launch on this Mac failed during Metal startup; this workflow uses the already-open app and does not attempt to launch Blender again.

To keep the work, choose **File → Save As** yourself, for example `games/stillwater/tools/out/stillwater-authoring.blend`. Saving a `.blend` saves all scenes in that file; choose the destination deliberately.

## Scene and kit

The main hall is 24 × 24 meters with the walking deck at Z = 0. The pool basin is 9 × 13 meters, approximately 0.6 meters deep beneath the water surface. Openings have a 6-meter clear arched span, a 5-meter spring line and an 8-meter clear crown. The central lime-plaster barrel vault rises to 11.2 meters. A short north passage adds depth beyond the main hall.

`SW | Hero bathhouse` contains architecture, the lowered pool, furniture, lighting and the arrival camera. Its two colonnades frame pale ceramic walls, celadon dados, fine green borders, worn limestone coping, clerestory apertures and warm oval bulkheads. Steps, polished steel ladders, overflow grates, round drains, curved teak benches and draped striped towels provide close-range detail.

`SW | Modular asset library (hidden)` contains named collection assets:

| Asset | Intended use |
| --- | --- |
| Pier 5m | Ground pivot; stone foot, green plinth, tiled shaft and impost |
| Arch 6m clear | 48-segment curved opening with celadon archivolts |
| Gateway 6m × 8m | Complete arch and two piers; 6.9-meter arcade bay pitch |
| Tiled wall 3m | Ivory tile, celadon dado and pencil border |
| Pool ladder | Local +Y is the deck; −Y is the pool |
| Curved teak bench | 110-degree tiled apron, separate radial slats and stone feet |
| Draped cotton towel | Modeled folds, terry material and woven end stripes |
| Round floor drain | 30-centimeter grate with modeled slots |
| Channel drain 1.6m | Linear overflow grate along local X |
| Oval bulkhead lamp | Faces local −Y; fixture geometry and emissive lens |

The library is excluded from the new scene's view layer and hidden from viewport/rendering, so source assets do not appear at the hall origin. To inspect its originals, enable its view-layer checkbox and viewport monitor icon in the Outliner. The collection assets can also be reused from the current-file Asset Browser. Hero copies share their mesh data with the kit, so mesh edits propagate; object transforms remain separate.

Arches and handrails use sampled curves with smooth curved faces. Small bevel modifiers soften stone, tile and metal edges. There are no subdivision modifiers, external texture files, downloads or add-on dependencies for scene creation. The script prints mesh counts and the triangle count **before modifiers** after a successful run; these are authoring statistics, not a measured runtime budget.

Every mesh has `UVMap`. UVs use meter-scale tiling coordinates, including arc-length coordinates on arch intradoses and radial coordinates on curved benches. They intentionally repeat and overlap, so they are suitable for tiled materials and are **not a unique bake atlas**. PBR node materials include recessed grout, ceramic glaze, limestone variation, directional teak grain, cotton microtexture, steel, opal emission and transmissive mineral water.

## Optional GLB geometry preview

Export is an explicit separate action. With the generated Stillwater scene active, open Blender's Python Console and run:

```python
import runpy
from pathlib import Path
sw = runpy.run_path(str(Path.home() / ".repos/web-arcade/games/stillwater/tools/create_blender_scene.py"), run_name="stillwater_tools")
sw["export_scene_glb"]()
```

`run_name="stillwater_tools"` loads the functions without creating another scene. The default destination is:

```text
~/.repos/web-arcade/games/stillwater/tools/out/stillwater-preview.glb
```

The `out/` directory is ignored by git. The exporter creates it only when explicitly called and refuses to overwrite an existing file. For another output name, pass an absolute `.glb` path to `export_scene_glb`. The function exports only the active Stillwater hero collection, applies geometry modifiers, and omits the hidden library, camera, animation and area lights. Blender Z-up becomes glTF Y-up; Blender `(x, y, z)` maps to glTF `(x, z, -y)`.

This is a **geometry preview**, not a finished browser asset. Blender's procedural noise, brick nodes, bump graphs, volume shader and lighting do not automatically become equivalent glTF materials. Before a production export, create a separate non-overlapping bake UV channel, bake the needed base color/roughness/normal maps, and connect those images to supported Principled BSDF inputs. Convert the editable text lettering to mesh if it is needed in the exported scene. Recreate the water effect and lighting for the game renderer, then inspect the exported geometry, evaluated triangle counts, material count and draw calls. Repeated small details can be merged by material or instanced during game integration.

No `.blend`, `.glb`, textures or rendered images are committed. The game does not load this preview automatically.

## Verification and API references

The repository-side check parses the file without importing `bpy` or starting Blender:

```bash
python3 -c 'import ast,pathlib; p=pathlib.Path("games/stillwater/tools/create_blender_scene.py"); ast.parse(p.read_text(), filename=str(p)); print("Python syntax OK")'
```

The installed glTF exporter's source was checked for the export options used here. A real scene run, material inspection, render and export inspection remain manual validation steps in the open app.

- [Blender mesh data API](https://docs.blender.org/api/5.2/bpy.types.Mesh.html) — direct mesh construction and UV data.
- [Blender glTF material and geometry support](https://docs.blender.org/manual/en/5.2/addons/scene_gltf2.html) — supported export representations and material inputs.
- [Cycles texture baking](https://docs.blender.org/manual/en/latest/render/cycles/baking.html) — UV and image targets needed to bake procedural materials.
