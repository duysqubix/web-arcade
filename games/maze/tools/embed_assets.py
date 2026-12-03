#!/usr/bin/env python3
"""Embed tools/out/maze_assets.glb into games/maze/index.html as base64.

Replaces the body of <script id="maze-assets" type="application/octet-stream">,
creating that block just before <script type="importmap"> if it is missing.
Idempotent: re-running with the same GLB leaves index.html unchanged.
"""
import base64
import re
import sys
from pathlib import Path

MAZE = Path(__file__).resolve().parent.parent
GLB = MAZE / 'tools' / 'out' / 'maze_assets.glb'
HTML = MAZE / 'index.html'
OPEN = '<script id="maze-assets" type="application/octet-stream">'
BLOCK_RE = re.compile(re.escape(OPEN) + r'.*?</script>', re.S)
ANCHOR = '<script type="importmap">'


def main():
    if not GLB.exists():
        sys.exit(f'missing {GLB}; run build_assets.py in Blender first')
    data = GLB.read_bytes()
    block = OPEN + base64.b64encode(data).decode('ascii') + '</script>'
    text = HTML.read_text(encoding='utf-8')
    if BLOCK_RE.search(text):
        new = BLOCK_RE.sub(lambda _: block, text, count=1)
    elif ANCHOR in text:
        i = text.index(ANCHOR)
        new = text[:i] + block + '\n' + text[i:]
    else:
        sys.exit(f'no {ANCHOR} anchor in {HTML}')
    if new != text:
        HTML.write_text(new, encoding='utf-8')
    print(f'embedded {len(data)} bytes GLB ({len(block)} chars) into {HTML}'
          + ('' if new != text else ' (unchanged)'))


if __name__ == '__main__':
    main()
