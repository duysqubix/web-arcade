# web-arcade — Agent Notes

**Commit**: `453399b` · **Branch**: `main`

## OVERVIEW
Collection of single-file HTML browser games. Each game is one self-contained HTML file with all CSS/JS/assets inline; libraries from CDN only (no `node_modules`). Plays from `file://` or any static server.

## STRUCTURE
```
.
├── index.html          # Landing page (cards linking to games/)
├── games/
│   └── maze/           # See games/maze/AGENTS.md
└── README.md           # Player-facing intro
```

`games/` is a passthrough directory. New games go in `games/<name>/index.html`.

## WHERE TO LOOK
| Task | Location |
|---|---|
| Add a new game | `games/<name>/index.html` + card entry in root `index.html` |
| Adjust landing visuals | Root `index.html` (CSS at top, SVG thumbnails inline per card) |
| Adjust game mechanics | `games/<game>/index.html` only — never split across files |
| Game-specific agent notes | `games/<game>/AGENTS.md` (each game has its own) |

## CONVENTIONS
- **One HTML file per game.** No `.css`/`.js` split. No build step. Inline `<style>` and `<script type="module">`.
- **External libs only via CDN.** Use `<script type="importmap">` for ES module mapping (see `games/maze/index.html` head).
- **Assets: procedural or CORS-open CDN.** Textures via Canvas2D → `THREE.CanvasTexture`, or hotlinked CC0 PBR maps from CORS-open CDNs (jsdelivr, raw.githubusercontent, Poly Haven) — verify `access-control-allow-origin: *` before relying on a URL. Audio via Web Audio API oscillators/buffers. No asset files committed to the repo.
- **Tailscale-hosted local dev**: server runs on `pop-os` over Tailscale at `:8765`. Real public URL = `pop-os.moray-gila.ts.net:8765`.
- **Commit footer**: standard `git commit`, no co-author lines required.

## ANTI-PATTERNS
- ❌ `package.json` / `node_modules` / npm install steps. Repo must stay zero-install.
- ❌ External `.glb`/`.png`/`.mp3` asset files **committed to the repo**. Embed, generate, or hotlink from a CORS-open CDN.
- ❌ Build steps (webpack, vite, esbuild). What's in source must run unchanged.
- ❌ Loading CORS-restricted CDNs. Use `unpkg`, `jsdelivr`, `raw.githubusercontent` — all send `access-control-allow-origin: *`.

## COMMANDS
```bash
tmux new-session -d -s web-arcade -c ~/.repos/web-arcade \
  'python3 -m http.server 8765 --bind 0.0.0.0'

tmux kill-session -t web-arcade

python3 -c "import re; c=open('games/maze/index.html').read(); m=re.search(r'<script type=\"module\">(.*?)</script>',c,re.DOTALL); open('/tmp/m.mjs','w').write(m.group(1))" && node --check /tmp/m.mjs

pkill -9 Xvfb; Xvfb :99 -screen 0 1280x720x24 -ac >/dev/null 2>&1 &
DISPLAY=:99 ~/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome \
  --no-sandbox --use-angle=swiftshader --enable-unsafe-swiftshader \
  --user-data-dir=/tmp/cd-test --no-first-run --kiosk \
  --window-size=1280,720 "http://localhost:8765/games/maze/?debug=1" &
sleep 5; DISPLAY=:99 import -window root /tmp/snap.png
```

## NOTES
- **Repo lives at** `~/.repos/web-arcade` (moved from `~/web-arcade`).
- **GitHub remote** uses the `githubqubix` SSH alias (`~/.ssh/config` Host entry → `~/.ssh/id_ed25519`).
- **Token caveat**: `gh auth token` is a fine-grained PAT without `Administration: write` — cannot create repos / change default branch / enable Pages via API. User must do those via web UI.
- **GitHub Pages**: not yet enabled. Setting up requires `github.com/<user>/<repo>/settings/pages` — manual click. Once on, served at `https://duysqubix.github.io/web-arcade/`.
- **Game READMEs may be stale.** Code is source of truth, README is player-facing copy that drifts. Verify implementation details in the HTML source, not the README.

<!-- BEGIN BEADS INTEGRATION v:1 profile:minimal hash:970c3bf2 -->
## Beads Issue Tracker

This project uses **bd (beads)** for issue tracking. Run `bd prime` to see full workflow context and commands.

### Quick Reference

```bash
bd ready              # Find available work
bd show <id>          # View issue details
bd update <id> --claim  # Claim work
bd close <id>         # Complete work
```

### Rules

- Use `bd` for ALL task tracking — do NOT use TodoWrite, TaskCreate, or markdown TODO lists
- Run `bd prime` for detailed command reference and session close protocol
- Use `bd remember` for persistent knowledge — do NOT use MEMORY.md files

**Architecture in one line:** issues live in a local Dolt DB; sync uses `refs/dolt/data` on your git remote; `.beads/issues.jsonl` is a passive export. See https://github.com/gastownhall/beads/blob/main/docs/SYNC_CONCEPTS.md for details and anti-patterns.

## Agent Context Profiles

The managed Beads block is task-tracking guidance, not permission to override repository, user, or orchestrator instructions.

- **Conservative (default)**: Use `bd` for task tracking. Do not run git commits, git pushes, or Dolt remote sync unless explicitly asked. At handoff, report changed files, validation, and suggested next commands.
- **Minimal**: Keep tool instruction files as pointers to `bd prime`; use the same conservative git policy unless active instructions say otherwise.
- **Team-maintainer**: Only when the repository explicitly opts in, agents may close beads, run quality gates, commit, and push as part of session close. A current "do not commit" or "do not push" instruction still wins.

## Session Completion

This protocol applies when ending a Beads implementation workflow. It is subordinate to explicit user, repository, and orchestrator instructions.

1. **File issues for remaining work** - Create beads for anything that needs follow-up
2. **Run quality gates** (if code changed) - Tests, linters, builds
3. **Update issue status** - Close finished work, update in-progress items
4. **Handle git/sync by active profile**:
   ```bash
   # Conservative/minimal/default: report status and proposed commands; wait for approval.
   git status

   # Team-maintainer opt-in only, unless current instructions forbid it:
   git pull --rebase
   bd dolt push
   git push
   git status
   ```
5. **Hand off** - Summarize changes, validation, issue status, and any blocked sync/commit/push step

**Critical rules:**
- Explicit user or orchestrator instructions override this Beads block.
- Do not commit or push without clear authority from the active profile or the current user request.
- If a required sync or push is blocked, stop and report the exact command and error.
<!-- END BEADS INTEGRATION -->

<!-- BEGIN BEADS CODEX SETUP: generated by bd setup codex -->
## Beads Issue Tracker

Use Beads (`bd`) for durable task tracking in repositories that include it. Use the `beads` skill at `.agents/skills/beads/SKILL.md` (project install) or `~/.agents/skills/beads/SKILL.md` (global install) for Beads workflow guidance, then use the `bd` CLI for issue operations.

### Quick Reference

```bash
bd ready                # Find available work
bd show <id>            # View issue details
bd update <id> --claim  # Claim work
bd close <id>           # Complete work
bd prime                # Refresh Beads context
```

### Rules

- Use `bd` for all task tracking; do not create markdown TODO lists.
- Run `bd prime` when Beads context is missing or stale. Codex 0.129.0+ can load Beads context automatically through native hooks; use `/hooks` to inspect or toggle them.
- Keep persistent project memory in Beads via `bd remember`; do not create ad hoc memory files.

**Architecture in one line:** issues live in a local Dolt DB; sync uses `refs/dolt/data` on your git remote; `.beads/issues.jsonl` is a passive export. See https://github.com/gastownhall/beads/blob/main/docs/SYNC_CONCEPTS.md for details and anti-patterns.
<!-- END BEADS CODEX SETUP -->
