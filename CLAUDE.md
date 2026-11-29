# CLAUDE.md

Behavioral guidelines plus the project facts that are easy to get wrong here.

Sections 1–4 adapt [multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills),
derived from Andrej Karpathy's observations on LLM coding pitfalls.

**Tradeoff:** these bias toward caution over speed. For trivial tasks, use judgment.

## 1. Think before coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

- State assumptions explicitly. If uncertain, ask.
- If multiple readings exist, present them — don't pick one silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop and name what's confusing.

## 2. Simplicity first

**The minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked, no abstractions for single-use code.
- No configurability nobody requested, no error handling for impossible states.
- If 200 lines could be 50, rewrite it.

## 3. Surgical changes

**Touch only what you must. Clean up only your own mess.**

- Don't improve adjacent code, comments, or formatting; match existing style.
- Remove imports and helpers *your* change orphaned. Leave pre-existing dead code alone — mention it instead.
- Every changed line should trace to the request.

## 4. Goal-driven execution

**Define success criteria, then loop until verified.**

Turn tasks into checks: "fix the bug" → "write a test that reproduces it, then make it pass".
Verify by running the thing, not by reasoning about it — see the camera note below for why.

---

## The project

- `.claude-plugin/` — plugin + marketplace manifests. `plugin.json` `version` is the release version;
  `cli/pyproject.toml` must match it (`cli/tests/test_plugin.py` enforces this).
- `skills/walkthrough/` — the planning skill. `/walkthrough:walkthrough` writes `.walkthrough/walkthrough.json`,
  then has a fresh subagent read it blind and triages the result into `.walkthrough/review/findings.md`
  before narrating. Its prompts live in `skills/walkthrough/references/`. It calls the CLI only through
  `bin/walkthrough`.
- `skills/walkthrough-setup/` — one-time `scripts/setup.sh`: installs `cli/` + `renderer/` into
  `<root>/<version>/`, never into the plugin dir. `<root>` is `$WALKTHROUGH_HOME`, else the directory
  `--prefix` recorded in `~/.config/walkthrough/home`, else `${XDG_DATA_HOME:-~/.local/share}/walkthrough`.
  `--kokoro` adds the `kokoro` extra to that install. It runs `npm ci --omit=dev`, so a package that
  `view`, `studio` or `render` loads must be in the renderer's `dependencies`, not `devDependencies`.
- `bin/walkthrough` — wrapper: exits 4 until setup ran, then runs the installed CLI with
  `WALKTHROUGH_RENDERER` set. `bin/_paths.sh` holds the path logic both scripts share.
- `cli/` — the `walkthrough` CLI: `validate`, `markdown`, `narrate`, `view`, `studio`, `render`, `clean`.
  Exit codes: 0 ok, 2 validation failure, 3 provider error, 4 tooling missing.
- `renderer/` — Remotion 4.0.515 (zod pinned to 4.4.3 to match). Camera math in `src/lib/timeline.ts`.

## Running things

```bash
source venv/bin/activate        # system python is PEP-668 locked
python -m pytest cli -q         # includes 1 opt-in live test, skipped by default

cd renderer
npx vitest run
npx tsc --noEmit                # MANDATORY — see below
```

**`npx tsc --noEmit` is not optional for renderer changes.** Vitest does not typecheck, and a
type error once shipped a Critical bug where dead code silently disabled the focus highlight.

There is no system `ffmpeg`/`ffprobe` — use `npx remotion ffprobe` / `npx remotion ffmpeg` from `renderer/`.

## Narration costs real money

`narrate` with `TTS_PROVIDER=elevenlabs` or `openai` bills a live API. **Never run it unless the
user has asked for it in this session.** Use `TTS_PROVIDER=fake` for any pipeline work — it
produces realistic timings without spending, and `narrate --dry-run` prices a real run without
calling anything.

`TTS_PROVIDER=kokoro` synthesizes locally and bills nothing, so it is safe to
run. It loads a 325 MB model, though: tests must never build it against real
model files. They install a stand-in `kokoro_onnx` module instead (the `kokoro`
fixture in `cli/tests/test_providers.py`), and skip unless the venv has the
extra — `pip install -e 'cli[kokoro]'`.

**Reverting a fix to prove a test catches it re-arms the bug.** Issue #22 was the CLI reading
`.env` from where the package is installed rather than from the working repo. Stashing that fix
and re-running the suite made the old code find this repo's own `.env` — `TTS_PROVIDER=elevenlabs`
and a live key — and one test billed three clips. Before running knowingly-broken code, ask what
the bug reaches for. If it is credentials, a network call, or a real path, prove the fix by
asserting on the resolution logic instead, or force `TTS_PROVIDER=fake` in the process
environment where a stale `.env` cannot outvote it.

Tests must run with `cwd` inside a temp repo. `.env` now resolves from cwd then the git root, so a
test that does not chdir reads *this* repo's `.env` and the real key with it.

- Never print or log API keys. `.env` is gitignored; keep it that way.
- Cached clips are keyed by provider, model, voice, and stitch context, so a failed run doesn't re-bill what already succeeded.
- A 429 drops the run to one request at a time and honors `Retry-After`; provider errors carry
  the API's own message, which is the only place "concurrency limit" and "quota exhausted" are
  distinguishable. Don't paper over a 429 by lowering `-j` — the handling is the fix.

## Camera invariants

In `renderer/src/lib/timeline.ts`, these hold together and break loudly when nudged:

- `CODE_VIEW_H` must stay a whole multiple of `LINE_H`, scale must snap to a whole row count,
  and `y` must snap to the row grid. Drop any one and rows get sliced through the glyphs at the edges.
- Zoom is capped by focus *height* and by row *width* — the gutter scales with the text, so the
  constraint is `scale * (GUTTER_W + chars * CHAR_W) <= CODE_VIEW_W`.
- Lines soft-wrap at `WRAP_COLS`, so no rendered row can be wider than the window and the width
  cap is always satisfiable at scale 1. Wrapping does not disturb the row grid — a continuation
  row is still exactly `LINE_H` — but a focus spans *rows*, not lines, so a wrapped line inside
  one makes the shot pull back.

**Verify camera changes by rendering, not by reasoning:**

```bash
npx remotion still src/index.ts Walkthrough /tmp/f.png --frame=N
```

Both camera bugs found in this repo looked fine in the code and were obvious in a still.

## Renders

A full render is ~13k frames and ~20 minutes. It renders to a temp file beside the target and
moves it into place on success, holding `<out>.lock` for the duration — a second render exits 4
rather than corrupting the first one's output. A killed render leaves a stale lock, which the
next run takes over once it sees the owning PID is gone.

Kill renders by PID. `pkill -f remotion` has silently failed here and let a stale render run to
completion over a live one's output — the bug the lock now prevents.

## Repo hygiene

`.walkthrough/`, `.env`, `.claude/`, `venv/`, and `node_modules/` are ignored. Don't commit
generated artifacts (audio, MP4s, staged renderer assets).

---

**These guidelines are working if:** diffs contain only what was asked for, camera changes are
verified with a rendered frame before they're claimed to work, and no paid API is called without
the user asking first.
