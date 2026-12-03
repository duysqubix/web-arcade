# maze asset tools

Procedural Blender source for the monster and props, embedded in `../index.html` as a base64 GLB.

```bash
blender -b --python games/maze/tools/build_assets.py && python3 games/maze/tools/embed_assets.py
```

Add `-- --preview` to the blender command to render PNG previews into `tools/out/`.
`tools/out/` is gitignored, so never commit the `.glb` or PNG files.
