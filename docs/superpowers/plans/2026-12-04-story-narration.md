# Story Narration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace flat chapters with story parts made of camera steps (schema v2), add a reading pause around every camera move, rewrite the planning skill and listener review for story-driven narration, and then compare the old and new skills on a real commit.

**Architecture:** `walkthrough.json` v2 nests `parts[].steps[]`. Python and TypeScript each flatten the parts into one list of steps once, when the file is loaded. Narration, timing, captions and camera targets keep working on a flat list, just as they did with chapters. Timing adds a lead before each step's audio and a tail after it. The renderer and the player use part boundaries for the title card, navigation and the transcript.

**Tech Stack:** Python 3 (typer, pydantic v2, pytest), TypeScript (Remotion 4.0.515, zod 4.4.3, vitest), Markdown prompts.

**Spec:** `docs/superpowers/specs/2026-12-04-story-narration-design.md`

## Global Constraints

- Schema `version` is `2`. A v1 file is rejected with exactly: `walkthrough.json is schema version 1; regenerate it with /walkthrough:walkthrough`.
- Timing in frames at 30 fps: `LEAD_MOVE = 30`, `LEAD_STILL = 9`, `LEAD_SLIDE = 15`, `TAIL_STEP = 6`, `TAIL_PART = 21`.
- Focus caps: `zoom` ≤ 15 lines, every other action ≤ 30 lines (errors).
- Per-step narration ceiling: `STEP_BUDGET_MS = 20_000`, which is 45 words at `MS_PER_WORD = 435` (warning).
- Total budget: `clamp(changed_lines × 0.9, 90, 900)` seconds (warning).
- `cameraTarget`'s framing math must not change. The `CLAUDE.md` camera invariants hold.
- Release version `0.2.0` in both `.claude-plugin/plugin.json` and `cli/pyproject.toml`.
- Never run `narrate` with `elevenlabs` or `openai`. Tests use `TTS_PROVIDER=fake` with `cwd` inside a temp repo. The comparison uses `kokoro`.
- Every renderer change passes `npx tsc --noEmit`. Camera or timing changes are verified with `npx remotion still`.
- Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **A part with no steps** (`"steps": []`). The schema rejects it; it never reaches the renderer as a part with no frames. Test in Task 1.
2. **The same step id in two different parts.** Rejected, because the audio files are `audio/<step id>.mp3` and the second clip would overwrite the first. Test in Task 1.
3. **A highlight whose lines are only partly in the previous frame** (top row visible, bottom row not). It gets its own `show` framing and `LEAD_MOVE`, not the reused target. Test in Task 5.
4. **Seeking into a step's lead.** No caption is shown before the step's audio starts. Test in Task 6.
5. **A v1 `walkthrough.json` handed to the renderer or player.** `WalkthroughSchema` rejects it, so the player reports a load failure instead of rendering nothing. Test in Task 5.

---

## File structure

| File | Change |
|---|---|
| `cli/walkthrough/__init__.py` | `CHAPTER_BUDGET_MS` becomes `STEP_BUDGET_MS = 20_000` |
| `cli/walkthrough/schema.py` | `Chapter` becomes `Step` (no `title`); new `Part`; `Walkthrough` v2 with `parts`, `steps()` and `located_steps()`; `MAX_FOCUS_SPAN = 30` |
| `skills/walkthrough/schema.json` | Regenerated from the models |
| `cli/walkthrough/validate.py` | Every check walks `located_steps()`; `check_chapter_order` becomes `check_bookends`; new caps and budget |
| `cli/walkthrough/markdown.py` | Part and step headings |
| `cli/walkthrough/__main__.py` | v1 rejection; `validate`, `narrate`, `_load_validated` and `_staged_renderer` iterate steps |
| `cli/tests/test_schema.py`, `test_validate.py`, `test_markdown.py`, `test_narrator.py`, `golden/walkthrough.md`, `test_live_skill.py` | Move to the v2 shape |
| `cli/tests/findings_format.py`, `test_findings_format.py` | New finding types, a `Where` column, a required `## Retell` |
| `skills/walkthrough/references/listener-prompt.md`, `triage.md` | New checks, the retell, and `N.M` references |
| `renderer/src/lib/schema.ts` | `StepSchema`, `PartSchema`, v2 |
| `renderer/src/lib/steps.ts` (new) | `flattenSteps`, `layoutWalkthrough` |
| `renderer/src/lib/timeline.ts` | Timing constants, `leadFor`, `buildTimeline(steps, targets, fps)`, `stepTargets` (in-frame highlight), `focusRows`, `rowsInFrame`, `stepIndexAt` |
| `renderer/src/lib/captions.ts` | Cues start after the lead |
| `renderer/src/Walkthrough.tsx`, `Root.tsx` | Render steps; audio delayed by the lead; one title card per part |
| `renderer/src/Player.tsx` | Part navigation, status line, transcript |
| `renderer/src/fixtures/walkthrough.json` | v2 |
| `skills/walkthrough/SKILL.md`, `examples/small.json` | Story rules, v2 shape |
| `.claude-plugin/plugin.json`, `cli/pyproject.toml` | `0.2.0` |

---

### Task 1: CLI schema v2

**Files:**
- Modify: `cli/walkthrough/schema.py`, `cli/walkthrough/__init__.py`, `skills/walkthrough/schema.json`, `.claude-plugin/plugin.json`, `cli/pyproject.toml`
- Test: `cli/tests/test_schema.py`

**Interfaces:**
- Produces:
  - `class Step(BaseModel)`: `id: str`, `action: Action`, `file: str | None = None`, `focus: Focus | None = None`, `narration: str`, `audio: AudioRef | None = None`. It keeps v1 `Chapter`'s `_focus_rules` validator unchanged.
  - `class Part(BaseModel)`: `id: str`, `title: str`, `steps: list[Step] = Field(min_length=1)`.
  - `class Walkthrough(BaseModel)`: `version: Literal[2]`, `meta`, `files`, `parts: list[Part]`, plus:
    - `steps(self) -> list[Step]`: every step, in order.
    - `located_steps(self) -> list[tuple[str, Step]]`: pairs a label with each step. The label is `"parts[{i}].steps[{j}] ({step.id})"`.
  - `MAX_FOCUS_SPAN = 30`. `STEP_BUDGET_MS = 20_000` in `walkthrough/__init__.py`, replacing `CHAPTER_BUDGET_MS`.
  - Test helper `make_plan(**overrides) -> dict` in `test_schema.py`. It returns a v2 plan with three parts:
    - `p01`: one step `s01`, overview.
    - `p02` ("greet"): one step `s02`, zoom on `greet.py` lines 1–2, anchor `def greet(name):`.
    - `p03`: one step `s03`, closing.
  - Its narration texts stay the same as today's helper, and the focus is at `p["parts"][1]["steps"][0]["focus"]`.

- [ ] **Step 1: Rewrite `make_plan` to the v2 shape and update the existing schema tests to it.**
  - Tests that reached into `p["chapters"][k]` now use `p["parts"][k]["steps"][0]`.
  - `test_focus_span_60_accepted_61_names_the_fix` becomes `test_focus_span_30_accepted_31_names_the_fix`. The 31-line message still contains `"exceeds 30 lines"`.
  - `test_focus_span_over_60_rejected` becomes `..._over_30_...`.
  - `test_duplicate_chapter_ids_rejected` becomes `test_duplicate_step_ids_rejected`.
- [ ] **Step 2: Add the new tests.**

```python
def test_part_with_no_steps_rejected():
    p = make_plan(); p["parts"][1]["steps"] = []
    with pytest.raises(ValidationError): Walkthrough.model_validate(p)

def test_duplicate_step_id_across_parts_rejected():
    p = make_plan(); p["parts"][2]["steps"][0]["id"] = p["parts"][1]["steps"][0]["id"]
    with pytest.raises(ValidationError, match="duplicate step id 's02'"):
        Walkthrough.model_validate(p)

def test_duplicate_part_id_rejected():
    p = make_plan(); p["parts"][2]["id"] = "p02"
    with pytest.raises(ValidationError, match="duplicate part id 'p02'"):
        Walkthrough.model_validate(p)

def test_steps_flatten_in_order_with_labels():
    wt = Walkthrough.model_validate(make_plan())
    assert [s.id for s in wt.steps()] == ["s01", "s02", "s03"]
    assert wt.located_steps()[1][0] == "parts[1].steps[0] (s02)"

def test_version_1_rejected():
    p = make_plan(); p["version"] = 1
    with pytest.raises(ValidationError): Walkthrough.model_validate(p)
```

- [ ] **Step 3: Run `python -m pytest cli/tests/test_schema.py -q`.** Expected: the new tests fail. (`test_small_example_is_schema_valid_agent_form` and `test_schema_json_in_sync_with_models` may also fail; Task 8 and Step 5 fix them.)
- [ ] **Step 4: Implement `Step`, `Part`, the v2 `Walkthrough`, `steps()` and `located_steps()`.** Rename `CHAPTER_BUDGET_MS` to `STEP_BUDGET_MS = 20_000` and fix its comment. Implement uniqueness in `_unique_ids_and_paths`:
  - error format `parts[]: duplicate part id '<id>'` and `steps[]: duplicate step id '<id>'`;
  - step ids are unique across all parts.
- [ ] **Step 5: Regenerate the schema.** Run `python -m walkthrough.schema > skills/walkthrough/schema.json`, and set `version` to `0.2.0` in `.claude-plugin/plugin.json` and `cli/pyproject.toml`.
- [ ] **Step 6: Run `python -m pytest cli/tests/test_schema.py cli/tests/test_plugin.py -q`.** Expected: PASS, except `test_small_example_is_schema_valid_agent_form`, which Task 8 fixes. Validate, markdown and narrate tests are red until Tasks 2–3.
- [ ] **Step 7: Commit.** Message: `feat(schema): v2 parts and steps`.

### Task 2: Validation over steps

**Files:**
- Modify: `cli/walkthrough/validate.py`, `cli/walkthrough/__main__.py` (`_load_plan`, `validate`)
- Test: `cli/tests/test_validate.py`

**Interfaces:**
- Consumes: `Walkthrough.located_steps()`, `STEP_BUDGET_MS` (Task 1).
- Produces:
  - Every check takes the same arguments and returns the same result as today, but walks `located_steps()`. Each message starts with its label, for example `parts[1].steps[0] (s02): zoom focus spans 16 lines …`.
  - The checks that keep their names: `check_file_refs`, `check_anchors`, `check_focus_ranges`, `check_zoom_span`, `check_narration_budget`, `check_total_budget`, `check_uncovered_files`.
  - `check_chapter_order` is renamed to `check_bookends(wt) -> list[str]`.
  - `MAX_ZOOM_SPAN = 15`, `BUDGET_S_PER_CHANGED_LINE = 0.9`, `BUDGET_MIN_S, BUDGET_MAX_S = 90, 900`.
  - `filled_plan()` and `cli_plan()` in `test_validate.py` set the focus on `p["parts"][1]["steps"][0]`.

- [ ] **Step 1: Port the existing validate tests to v2 and to the new numbers.**
  - `test_zoom_span_20_ok_21_is_error` becomes `test_zoom_span_15_ok_16_is_error`.
  - The default-budget parametrize cases become: `(10, 0) → 90`, `(100, 0) → 90`, `(200, 0) → 180`, `(1000, 0) → 900`, `(400, 100) → 450`.
  - The narration budget test uses `STEP_BUDGET_MS`: 45 words passes, 46 words warns, and the message contains `"20s step ceiling (45 words)"`.
  - The uncovered-file message says `"is shown by no step"`.
  - `test_chapter_order_checks` becomes `test_bookend_checks`.
- [ ] **Step 2: Add `test_bookend_checks` cases.**
  - A first part with two steps: error `"parts[0] must hold exactly one step, with action 'overview'"`.
  - A last part with two steps: error `"parts[2] must hold exactly one step, with action 'closing'"`.
  - An `overview` step in a middle part: error containing `"parts[1].steps[0] (s02): action 'overview' is only allowed as the single step of the first part"`.
  - The `make_plan()` default: no errors.
- [ ] **Step 3: Add `test_cli_validate_rejects_v1_with_regenerate_message(repo)`.** Write `{"version": 1, "chapters": []}` to `.walkthrough/walkthrough.json` and run `walkthrough validate`. Assert exit code 2 and that `"walkthrough.json is schema version 1; regenerate it with /walkthrough:walkthrough"` is in stderr.
- [ ] **Step 4: Add `test_cli_validate_ok_line_counts_parts_and_steps(repo)`.** On success, stdout contains `"ok — 3 parts, 3 steps, 1 files"`.
- [ ] **Step 5: Run `python -m pytest cli/tests/test_validate.py -q`.** Expected: FAIL.
- [ ] **Step 6: Implement the checks in `validate.py`.**
  - `check_narration_budget`'s fix hint becomes `"Cut it or split it into two steps."`
  - `check_total_budget` names the longest *step* by its label.
- [ ] **Step 7: Update `__main__.py`.**
  - In `_load_plan`, once the JSON parses, a dict with `version == 1` calls `_fail([...])` with the exact v1 message.
  - `validate` calls `check_bookends` and prints `ok — {P} parts, {S} steps, {F} files`.
  - The `--budget` help text says `clamp((added + removed) × 0.9, 90, 900)`.
- [ ] **Step 8: Run `python -m pytest cli/tests/test_validate.py cli/tests/test_schema.py -q`.** Expected: PASS, apart from the example test noted in Task 1.
- [ ] **Step 9: Commit.** Message: `feat(validate): check parts and steps`.

### Task 3: Markdown and narrate over steps

**Files:**
- Modify: `cli/walkthrough/markdown.py`, `cli/walkthrough/__main__.py` (`_load_validated`, `_report_dry_run`, `narrate`, `_staged_renderer`), `cli/tests/golden/walkthrough.md`
- Test: `cli/tests/test_markdown.py`, `cli/tests/test_narrator.py`

**Interfaces:**
- Consumes: `Walkthrough.steps()`, `Part` (Task 1).
- Produces:
  - The markdown format. Each part gets `## {n}. {part.title}`. Then each of its steps gets a heading, its narration, and (for code steps) its excerpt:
    - code steps: `### {n}.{m} · {action} · {file}:{start}-{end}`, then the narration, then the fenced excerpt (the excerpt keeps today's code-fence format, minus the old backticked `path:lines` line);
    - overview and closing steps: `### {n}.{m}`, then the narration.
  - Audio paths are `audio/{step.id}.mp3`.
  - The narrate progress lines read `[k/N] {step.id} {kind}`, and the summary reads `{landed}/{N} clips, …`.
  - The dry run prints `steps: …` instead of `chapters: …`.

- [ ] **Step 1: Port the markdown and narrator tests.** In `test_narrator.py`:
  - plan paths become `saved["parts"][0]["steps"][0]["audio"]["path"] == "audio/s01.mp3"`;
  - the audio file checked is `audio/s02.mp3`;
  - the dry-run assertions match `"steps: 3 — 0 cached, 3 to synthesize"`.
- [ ] **Step 2: Add `test_markdown_headings_number_parts_and_steps`.** For `filled_plan()`, `render_markdown` contains:
  - `"## 2. greet"`;
  - `"### 2.1 · zoom · greet.py:4-5"`;
  - `"### 1.1\n"`.
- [ ] **Step 3: Run `python -m pytest cli/tests/test_markdown.py cli/tests/test_narrator.py -q`.** Expected: FAIL.
- [ ] **Step 4: Implement the markdown format, and switch `narrate`, `_report_dry_run`, `_load_validated` and `_staged_renderer` from `wt.chapters` to `wt.steps()`.**
  - The stitch context is the previous and next step across the whole flat list.
  - `_staged_renderer`'s error reads `steps have no audio — run \`walkthrough narrate\` first`.
- [ ] **Step 5: Regenerate the golden file.** Run `python -c "from test_validate import filled_plan; from walkthrough.markdown import render_markdown; print(render_markdown(filled_plan()), end='')" > golden/walkthrough.md` from `cli/tests`, and read the result to check the format by eye.
- [ ] **Step 6: Port `test_live_skill.py`.** The bookend assertions read `plan["parts"][0]["steps"][0]["action"]` and `plan["parts"][-1]["steps"][-1]["action"]`, and the word sum runs over every step. It still skips without `LIVE_REPO`.
- [ ] **Step 7: Run `python -m pytest cli -q`.** Expected: all pass except `test_small_example_*` (Task 8) and the findings tests Task 4 touches. Grep `cli/walkthrough` for `chapters` and expect no code hits.
- [ ] **Step 8: Commit.** Message: `feat(cli): markdown and narrate over steps`.

### Task 4: Listener and triage for story checks

**Files:**
- Modify: `skills/walkthrough/references/listener-prompt.md`, `skills/walkthrough/references/triage.md`, `cli/tests/findings_format.py`
- Test: `cli/tests/test_findings_format.py`

**Interfaces:**
- Produces:
  - `TYPES = {"LOST", "JUMP", "WHY", "ORDER", "GAP", "MISMATCH", "HOOK", "ORIENT", "MOVE", "DENSE", "RETELL"}`.
  - `FINDINGS_HEADER = ["ID", "Where", "Type", "Severity", "Finding"]`. `Where` is `N` (a part), `N.M` (a step) or `—`.
  - `violations()` also reports `"no '## Retell' section"` when the `## Retell` section is missing or blank. It checks this even when the findings table is empty.

- [ ] **Step 1: Update `HEAD` in the test to the `Where` header.** Add:
  - `test_retell_section_is_required`: a document without `## Retell` reports `"no '## Retell' section"`.
  - `test_new_types_are_known`: a `HOOK`, an `ORIENT`, a `MOVE`, a `DENSE` and a `RETELL` row produce no unknown-type problem.
  - `test_where_accepts_part_step_and_whole`: `2`, `2.3` and `—` all parse.
  - Make the `doc()` helper and `test_nothing_important_needs_no_triage` include a one-line `## Retell`.
- [ ] **Step 2: Run `python -m pytest cli/tests/test_findings_format.py -q`.** Expected: FAIL.
- [ ] **Step 3: Implement the changes in `findings_format.py`.**
- [ ] **Step 4: Rewrite `listener-prompt.md`.** The structure stays: one `---` separator, the `{MARKDOWN}`, `{DIFF}` and `{FINDINGS}` slots, and a worked example. The changes, per the spec's "Listener and triage":
  - The markdown is described as `## N.` parts containing `### N.M` steps. Refer by `N` or `N.M`.
  - Phase 1 adds the `HOOK`, `ORIENT`, `MOVE` and `DENSE` definitions (spec wording).
  - "Do not comment on wording, voice, or style" is replaced with "Do not comment on wording for its own sake. Report wording only where it stops a newcomer from following."
  - Phase 1 ends with: "Write the `## Retell` section now, before reading the diff: 3–5 sentences on what changed, why, and how the pieces fit." Phase 1 findings and the retell are final once written.
  - The output shape adds `## Retell` after `## Findings` and before `## Counts`. The counts line lists all ten listener types (`RETELL` is the author's).
  - The worked example uses the `Where` header, includes one `ORIENT` and one `MOVE` row, and has a retell.
- [ ] **Step 5: Rewrite `triage.md`.**
  - The chapter-number section becomes: `N.M` is `parts[N-1].steps[M-1]`, `N` is `parts[N-1]`, `—` is the whole walkthrough.
  - A new section, **Checking the retell**, comes before the decisions. Compare `## Retell` with what you know the change does and why. Add one finding row per missing or wrong piece to the Findings table, with type `RETELL`, severity `blocks`, and the next free ID. Then triage it like any other.
  - The worked example adds one `RETELL` row and its `FIX`.
  - The fix wave edits steps and parts.
- [ ] **Step 6: Run `python -m pytest cli/tests/test_findings_format.py -q`.** Expected: PASS. That includes `test_listener_prompt_example_parses_cleanly` and `test_triage_example_satisfies_every_rule` against the rewritten examples.
- [ ] **Step 7: Commit.** Message: `feat(skill): listener checks hooks, orientation, moves, and a retell`.

### Task 5: Renderer schema, flattening, and timing

**Files:**
- Create: `renderer/src/lib/steps.ts`
- Modify: `renderer/src/lib/schema.ts`, `renderer/src/lib/timeline.ts`, `renderer/src/fixtures/walkthrough.json`
- Test: `renderer/src/lib/__tests__/schema.test.ts`, `renderer/src/lib/__tests__/timeline.test.ts`, new `renderer/src/lib/__tests__/steps.test.ts`

**Interfaces:**
- Produces:
  - In `schema.ts`: `StepSchema` (v1's `ChapterSchema` without `title`, keeping its `superRefine`), `PartSchema = z.object({ id, title, steps: z.array(StepSchema).min(1) })`, and `WalkthroughSchema` with `version: z.literal(2)` and `parts`. Types: `Step`, `Part`, and `Action = Step["action"]`; `Chapter` is removed.
  - In `steps.ts`:
    - `type FlatStep = Step & { partIndex: number; partTitle: string; firstInPart: boolean; lastInPart: boolean }`;
    - `flattenSteps(data: Walkthrough): FlatStep[]`;
    - `type Layout = { steps: FlatStep[]; targets: (CameraTarget | null)[]; timeline: StepTiming[]; partStarts: number[] }`, where `partStarts[i]` is the index in `steps` of part *i*'s first step;
    - `layoutWalkthrough(data: Walkthrough, fps: number): Layout`.
  - In `timeline.ts`:
    - `LEAD_MOVE = 30`, `LEAD_STILL = 9`, `LEAD_SLIDE = 15`, `TAIL_STEP = 6`, `TAIL_PART = 21`;
    - `type StepTiming = { id: string; from: number; durationInFrames: number; lead: number }`;
    - `leadFor(step: FlatStep, prev: FlatStep | null, target: CameraTarget | null, prevTarget: CameraTarget | null): number`;
    - `buildTimeline(steps: FlatStep[], targets: (CameraTarget | null)[], fps: number): StepTiming[]`, where `durationInFrames = lead + ceil(ms / 1000 * fps) + (lastInPart ? TAIL_PART : TAIL_STEP)`;
    - `focusRows(lines: LineInfo[], focus: Focus, side: "old" | "new"): [number, number]`, the first and last *rendered* rows (extracted from `cameraTarget`, which then calls it);
    - `rowsInFrame(target: CameraTarget, top: number, bottom: number): boolean`;
    - `stepTargets(data: Walkthrough, steps: FlatStep[]): (CameraTarget | null)[]`, replacing `chapterTargets`;
    - `stepIndexAt`, replacing `chapterIndexAt`; `totalFrames` is unchanged.

`leadFor` rules:
- An `overview` or `closing` step gets `LEAD_SLIDE`.
- A code step gets `LEAD_STILL` when `prev` showed the same file and `prevTarget` has the same `y` and `scale` as `target`.
- Every other code step gets `LEAD_MOVE`.

`rowsInFrame` is true when the frame shows every row from `top` to `bottom`. The frame's first row is `round(-y / (LINE_H * scale))`, and it shows `CODE_VIEW_H / (LINE_H * scale)` rows (a whole number, by `snapScale`).

`stepTargets` handles a `highlight` that follows a step on the same file (with a non-null target) like this:
- It reuses the previous target when `rowsInFrame(prevTarget, ...focusRows(highlight))` is true.
- Otherwise it uses `cameraTarget(lines, focus, "show", side)`.
- Every other case is unchanged from `chapterTargets`.

- [ ] **Step 1: Convert the fixture to v2.**
  - `p01` Overview: `[c01]`.
  - `p02` "A bucket of tokens": `[c02 zoom, c03 scroll]`.
  - `p03` "Where requests meet the limiter": `[c04 show, plus a new highlight step c04b]`. `c04b` uses the same file and a 2-line focus inside `c04`'s focus.
  - `p04` "Retiring the old throttle": `[c05]`.
  - `p05` Closing: `[c06]`.
  - Step ids keep their `c0N` names. `c04b` reuses `c04`'s audio path and duration.
  - Drop every `title` field from the steps.
- [ ] **Step 2: Write the failing tests.**
  - `schema.test.ts`: accepts the fixture; rejects `version: 1` (Review Focus 5); rejects a part with `steps: []`.
  - `steps.test.ts`:
    - `flattenSteps` on the fixture returns 7 steps;
    - the steps' `firstInPart` flags are `[true, true, false, true, false, true, true]`;
    - `partTitle` of step index 2 is `"A bucket of tokens"`;
    - `layoutWalkthrough(...).partStarts` equals `[0, 1, 3, 5, 6]`.
  - `timeline.test.ts`:
    - `"step length is lead + ceil(ms/1000*fps) + tail and ranges do not overlap"`, with exact values for a two-step part. The first step is `LEAD_MOVE + n + TAIL_STEP`, and the last is `... + TAIL_PART`.
    - `"overview and closing lead by LEAD_SLIDE"`.
    - `"a highlight inside the previous frame reuses it and leads by LEAD_STILL"` (the fixture's `c04b`).
    - `"a highlight partly outside the previous frame is reframed as a show and leads by LEAD_MOVE"`: build a 120-line file, zoom 10–14, then highlight 13–60. Assert the highlight's target equals `cameraTarget(lines, focus, "show", "new")` and its lead is `LEAD_MOVE` (Review Focus 3).
    - `"rowsInFrame is inclusive at both edges and false one row past either"`.
    - The existing `cameraTarget` tests stay unchanged and must still pass.
    - `chapterTargets` tests are renamed to `stepTargets` and ported.
- [ ] **Step 3: Run `cd renderer && npx vitest run src/lib`.** Expected: FAIL.
- [ ] **Step 4: Implement `schema.ts`, `steps.ts` and `timeline.ts`.** Extracting `focusRows` must leave `cameraTarget`'s output identical for every existing test.
- [ ] **Step 5: Run `npx vitest run src/lib`.** Expected: PASS. (`npx tsc --noEmit` fails until Task 6 updates the consumers.)
- [ ] **Step 6: Commit.** Message: `feat(renderer): v2 schema, step layout, and reading-pause timing`.

### Task 6: Composition, captions, and title cards

**Files:**
- Modify: `renderer/src/Walkthrough.tsx`, `renderer/src/Root.tsx`, `renderer/src/lib/captions.ts`
- Test: `renderer/src/lib/__tests__/captions.test.ts`, `renderer/src/__tests__/Walkthrough.narration.test.tsx`

**Interfaces:**
- Consumes: `layoutWalkthrough`, `FlatStep`, `StepTiming` (Task 5).
- Produces:
  - `buildCues(steps: FlatStep[], timeline: StepTiming[], fps: number): Cue[]`. `Cue.chapterIndex` is renamed to `stepIndex`.
  - The first cue starts at `t.from + t.lead`. The span is `min(round(audio frames), t.durationInFrames - t.lead)`.

- [ ] **Step 1: Write the failing tests.**
  - `captions.test.ts`: port the existing cases. Add `"no cue covers a frame inside the step's lead"`: `cueAt(cues, t.from + t.lead - 1)` is null for a step with `lead = LEAD_MOVE` (Review Focus 4), and `cueAt(cues, t.from + t.lead)` is the step's first cue.
  - `Walkthrough.narration.test.tsx`: the existing three cases still hold for the v2 fixture, and "requested before its chapter starts" becomes "requested before its step starts". Add `"plays after the step's lead"`: the audio for a `LEAD_MOVE` step is not playing at the step's frame 0 and is at frame `LEAD_MOVE`. Assert this the way the file already observes audio elements.
- [ ] **Step 2: Run `npx vitest run src/lib/__tests__/captions.test.ts src/__tests__/Walkthrough.narration.test.tsx`.** Expected: FAIL.
- [ ] **Step 3: Implement the changes in `Walkthrough.tsx`.**
  - Take `steps`, `targets` and `timeline` from `layoutWalkthrough(data, fps)`.
  - Each step's `<Audio>` moves into an inner `<Sequence from={t.lead} layout="none" premountFor={Math.round(PREMOUNT_S * fps)}>`, so the audio is still requested before the step is on screen.
  - The `LowerThird` renders once per part, in its own `<Sequence from={timeline[partStarts[i]].from} durationInFrames={90}>`, so a short first step can't cut it off.
  - The camera's `prev` rule is unchanged: the previous step's target when it showed the same file, otherwise `{ y: 0, scale: 1 }`.
- [ ] **Step 4: Update `Root.tsx`** to compute the duration with `totalFrames(layoutWalkthrough(data, FPS).timeline)`. Update `captions.ts` to the signature above.
- [ ] **Step 5: Run `npx vitest run`, then `npx tsc --noEmit`.** Expected: vitest passes everywhere except `Player.a11y` (Task 7); `tsc` reports errors only in `Player.tsx`.
- [ ] **Step 6: Verify with stills.** From `renderer/`:
  - Copy `src/fixtures/walkthrough.json` to `public/walkthrough.json`.
  - For each step's `audio.path`, write a silent 44.1 kHz mono WAV of `audio.duration_ms` to `public/<path>`, the way `cli/walkthrough/narrator/fake.py` writes one.
  - Both paths are gitignored, so they never get committed.

  Then render frames at:
  - the `c02` step's frame 0;
  - `c02`'s `from + LEAD_MOVE`;
  - `c04b`'s `from + 2`;
  - part `p03`'s `from + 95`.

  Command: `npx remotion still src/index.ts Walkthrough /tmp/claude-1000/s/303538069828/scratchpad/f<N>.png --frame=<N>`. Read each image and confirm:
  - the camera is mid-travel at `c02`'s frame 0 and settled at `from + LEAD_MOVE`;
  - `c04b` pulses rows that are visible, at the same framing as `c04`;
  - the title card is gone by `p03`'s `from + 95`;
  - no row is sliced at the top or bottom edge.
- [ ] **Step 7: Commit.** Message: `feat(renderer): delay narration past the camera move; one title card per part`.

### Task 7: Player navigation by part

**Files:**
- Modify: `renderer/src/Player.tsx`
- Test: `renderer/src/__tests__/Player.a11y.test.tsx`

**Interfaces:**
- Consumes: `layoutWalkthrough`, `stepIndexAt`, `buildCues` (Tasks 5–6).
- Produces the player's part-based UI:
  - The active part is `steps[stepIndexAt(timeline, frame)].partIndex`.
  - `goToPart(i)` clamps `i` to the valid range and seeks to `timeline[partStarts[i]].from`.
  - The status line reads `Part {i+1} of {n}: {title}`.
  - The nav has `aria-label="Parts"`, and the current part's button carries `aria-current`.
  - The buttons are labelled `Previous part` and `Next part`.
  - The shortcut help reads `— previous or next part` and `— first or last part`.
  - The transcript gives each part a heading button that seeks to it, and each of the part's steps a `<p>` with its narration.

- [ ] **Step 1: Port the a11y tests to the v2 fixture and the part wording.**
  - Five part buttons, the current one marked.
  - The N/P/Home/End keys move between parts.
  - The transcript holds every step's narration.
  - Add `"next part from the last part stays on the last part"`: press `N` on the last part, and the status still reads `Part 5 of 5`.
- [ ] **Step 2: Run `npx vitest run src/__tests__/Player.a11y.test.tsx`.** Expected: FAIL.
- [ ] **Step 3: Implement the player changes.** The axe test still passes with no rules newly disabled.
- [ ] **Step 4: Run `npx vitest run` and `npx tsc --noEmit`.** Expected: both pass with zero errors.
- [ ] **Step 5: Commit.** Message: `feat(player): navigate and transcribe by part`.

### Task 8: The planning skill and its example

**Files:**
- Modify: `skills/walkthrough/SKILL.md`, `skills/walkthrough/examples/small.json`
- Test: `cli/tests/test_schema.py`, `cli/tests/test_validate.py`

**Interfaces:**
- Consumes: the v2 schema (Task 1), the validate constants (Task 2), the listener and triage changes (Task 4).

- [ ] **Step 1: Write the failing tests.**
  - `test_small_example_is_schema_valid_agent_form` (exists) now validates v2.
  - `test_small_example_fits_its_own_budget` (exists).
  - New `test_small_example_obeys_step_caps`: `check_zoom_span` returns no errors, and every step is ≤ 45 words.
  - New `test_small_example_has_a_multi_step_part`: at least one part has ≥ 2 steps, and at least one step is a `highlight`.
  - New `test_skill_md_states_the_enforced_numbers`: `SKILL.md` contains `"0.9"`, `"90, 900"`, `"45 words"`, `"15 lines"` and `"30 lines"`. This keeps the prose in step with `validate.py`.
  - New `test_skill_md_states_the_story_rules`: `SKILL.md` contains each of these phrases verbatim: `"Open each part with its hook"`, `"says what is on screen"`, `"Every move gives its reason"`, `"Link back to an earlier part"`, `"Explain a hard line by what it does for the program"`, `"State the idea before its name"`, `"## Sample narration"`. This keeps the voice rules from being paraphrased away.
- [ ] **Step 2: Run `python -m pytest cli/tests/test_schema.py cli/tests/test_validate.py -q`.** Expected: the new tests fail.
- [ ] **Step 3: Rewrite `examples/small.json` as v2, in the new voice.**
  - It is the same rate-limit change (`api/rate_limit.py`, `api/app.py`, `tests/test_rate_limit.py`, same `meta`).
  - Parts:
    - Overview, which poses the problem: one client could exhaust the API for everyone.
    - "A bucket of tokens": a zoom of at most 15 lines on `TokenBucket`, then a highlight on its take logic.
    - "One bucket per key": a scroll on `RateLimiter`.
    - "Where requests meet the limiter": a show on the middleware, then a highlight on the 429 branch.
    - "How the tests pin it down": a show on the tests.
    - Closing, which returns to the problem from the overview.
  - Every code step opens by saying what's on screen, and every move gives its reason.
- [ ] **Step 4: Rewrite `SKILL.md`.**
  - Keep steps 0–3, the metadata rules in step 8, and the gate wording in steps 9 and 12 as they are.
  - Replace the opening paragraph (lines 8–10) and steps 4–7 with the exact text below. It is the copy the spec's "Planning skill" section fixes; do not paraphrase it.
  - Step 8 describes `parts[].steps[]`: part ids `p01`, `p02`, …; step ids unique across the whole file; the first part holds exactly one `overview` step and the last exactly one `closing` step; no `audio`. Step 9's numbers become a zoom over 15 lines and any focus over 30 lines, and its warnings name a step over 45 words.
  - Step 10 keeps its four checks (with "part"/"step" for "chapter") and adds these four: every part's first sentence is its hook; the first sentence after every camera move says what is on screen; every move gives its reason; the closing returns to the overview's problem.
  - Steps 11–13 say "part" and "step" wherever they said "chapter". The hand-off reports the part list.
  - The invocation line states the budget formula `clamp(changed_lines * 0.9, 90, 900)` seconds.
  - Append the `## Sample narration` section below at the end of the file.

  Opening paragraph:

  ```markdown
  You are a senior engineer telling a teammate the story of this branch: what
  was wrong or missing, the idea that fixes it, and how the code carries that
  idea out. The teammate is fluent in the language but new to this codebase
  and to this change, and watches once without pausing. Do not evaluate
  correctness, do not hunt bugs, do not reassure.
  ```

  Steps 4–7:

  ```markdown
  4. **Tell it as a story.** Group steps into parts, and order the parts the
     way a newcomer comes to understand the idea, not by kind of code:
     1. *Overview* (one `overview` step): the problem from the viewer's side.
        What was missing or wrong before, why it matters, and the shape of the
        answer in one sentence. No list of files.
     2. The problem made concrete, in the code or behavior where it shows.
     3. The central idea of the answer.
     4. The path through the code: follow one concrete example, such as one
        request or one key press, in call order.
     5. Edge cases.
     6. How the tests show it works: what they assert, not line by line.
     7. Incidental changes (renames, cleanup) as one brief part.
     8. *Closing* (one `closing` step): return to the opening problem and say
        how the pieces fit together.

     Leave out a part the change does not need. Each part gets a short title
     that names its idea, not its file; it shows on screen as the part begins.

  5. **Budget.** Estimate ~2.3 narrated words per second (435 ms per word, the
     measured voice). The budget is a ceiling against padding, not a target:
     a walkthrough well under it is fine. Summarize a repeated pattern once and
     name it. When over budget, cut whole ideas, merge parts, or summarize
     tests; orientation sentences and reasons are never the cuts.

  6. **Steps and the camera.** A step is one shot with one new idea. Its focus
     is the lines its narration talks about, usually 3–15.
     - `show` when first arriving in a file.
     - `zoom` for the lines that matter most; a zoom spans at most 15 lines.
     - `scroll` to move further through the same file.
     - `highlight` to point at lines already in frame, with no camera travel.
       Use `highlight` only for lines already in frame; `scroll` otherwise.

     Any focus spans at most 30 lines; split a larger region into steps. A part
     usually has 2–6 steps. Each step's narration stays at or under 45 words,
     counted (about 20 s); split a longer explanation into two steps rather
     than one long shot. The player pauses after every camera move so the
     viewer can read; do not fill that pause with narration about nothing.

  7. **Voice.** The audience is a developer fluent in the language, new to
     this codebase and to this change.
     - Open each part with its hook: the question or problem the part answers.
     - The first sentence after a camera move says what is on screen, in plain
       words ("This comment, at the top of the new captions module, …").
     - Every move gives its reason, either at the end of the step before it or
       at the start of the step itself ("So captions come from the one thing
       every clip does have: its text. That starts here…").
     - State the idea before its name. Name an identifier only when the viewer
       needs it to find something on screen, and say it as words ("build
       cues"). Never read paths, punctuation or types aloud.
     - One new idea per step.
     - Link back to an earlier part when it explains this one.
     - Explain a hard line by what it does for the program, in everyday terms,
       then give the detail.
     - "We", "you", "here" and "notice" are allowed. Never mention the
       narrator, the tool or the agent. Every claim must be supported by the
       code shown or the change's history. No hype, no hedging, no filler. A
       rhetorical question is allowed only as a part's hook.

     `## Sample narration` at the end of this file shows these rules applied
     to one part. Match its voice, not its content.
  ```

  Sample section (from the spec's before/after; "chapter" in step 4.4 becomes "section" so the file stays free of the old word):

  ```markdown
  ## Sample narration

  One part of a walkthrough of an accessible video player, on the module that
  builds its captions. Each step is one shot; the line after the number gives
  the camera action and the lines in focus.

  **Part 4: Captions with no word timings**

  - **4.1** · zoom 1–7: Captions raise a timing question: which sentence
    belongs on screen, and when? The voice service could answer that exactly,
    because it reports when each word is spoken. This comment, at the top of
    the new captions module, explains why the player can't use that answer.
  - **4.2** · highlight 3–5: Clips are cached, so a rerun never pays for the
    same clip twice. But the cache keeps only the sound and its length. A
    cached clip has lost its word timings, so captions built on them would
    change depending on the cache.
  - **4.3** · zoom 38–45: So captions come from the one thing every clip does
    have: its text. That starts here, in split narration. It cuts the text
    into sentences, and hands any sentence too long for the caption bar to the
    wrap helper just above.
  - **4.4** · zoom 57–64: Each sentence then needs time on screen. Further
    down, build cues takes one section at a time and first works out how much
    time it can share out: the length of the speech, so captions are gone
    before the short silence that ends each section.
  - **4.5** · scroll 65–75: Everything after that relies on the guess the
    comment at the top named: a longer sentence takes longer to say. Each
    sentence gets time in proportion to its length, and the last one takes
    whatever is left, so captions never leave a gap or overlap.

  What each step does: 4.1 hooks with a question, then says what is on
  screen. 4.2 gives the reason by pointing at three lines without moving the
  camera. 4.3 opens with the reason for the move. 4.4 names the next need
  before the code that meets it. 4.5 links back to the comment from 4.1.
  ```
- [ ] **Step 5: Run `python -m pytest cli -q`.** Expected: all pass (the live test skips).
- [ ] **Step 6: Proofread, then commit.** Read `SKILL.md` top to bottom for any remaining "chapter" (`grep -n -i chapter skills/walkthrough`); none may remain except the change log, if there is one. Commit message: `feat(skill): plan walkthroughs as stories of parts and steps`.

### Task 9: The comparison run

This task has no product code. Its deliverable is two walkthroughs of the same commit, made by the old skill and the new one.

Commands use `S=/tmp/claude-1000/s/303538069828/scratchpad/compare`. Never put an API key in a command line or a log.

- [ ] **Step 1: Set up both plugin versions.**
  - Run `git worktree add $S/plugin-main main`.
  - Install both versions under one scratch home, with `--kokoro`:
    - `WALKTHROUGH_HOME=$S/home bash $S/plugin-main/skills/walkthrough-setup/scripts/setup.sh --kokoro`
    - `WALKTHROUGH_HOME=$S/home bash skills/walkthrough-setup/scripts/setup.sh --kokoro`
  - Fetch the Kokoro model files the setup output names, into `$S/kokoro/`.
  - Expected: `$S/home/0.1.0/` and `$S/home/0.2.0/` both exist.
- [ ] **Step 2: Prepare the target repo.**
  - Run `gh repo clone NitzanLary/StocksAgent $S/stocks-src`.
  - In it, create an empty base commit and re-parent the target commit's tree onto it:
    - `EMPTY=$(git commit-tree $(git hash-object -t tree /dev/null) -m "empty base")`
    - `HEAD2=$(git commit-tree 81abb2b30af38c947ab7afb6ec45f478c0a4a92a^{tree} -p $EMPTY -m "Initial commit")`
  - Then `git branch empty-base $EMPTY`, `git checkout -B walkthrough-target $HEAD2`, and `git remote remove origin`.
  - Clone it twice: `git clone --no-local $S/stocks-src $S/stocks-current` and the same into `$S/stocks-new`.
  - In each clone, create the `empty-base` branch from `origin/empty-base`, and remove the remote.
  - Expected: `git diff --stat empty-base...HEAD` in each clone shows 34 files and 10,307 insertions.
- [ ] **Step 3a: Confirm the session flag exists.** `claude --help` must list `--plugin-dir`. If it doesn't, stop and report. Do not install either plugin into the user's own Claude config as a workaround.
- [ ] **Step 3: Run the current skill in a fresh session.** From `$S/stocks-current`, with `WALKTHROUGH_HOME=$S/home TTS_PROVIDER=kokoro KOKORO_MODEL_PATH=… KOKORO_VOICES_PATH=…` set in the process environment, run `claude -p "/walkthrough:walkthrough --base empty-base" --plugin-dir $S/plugin-main --dangerously-skip-permissions`. Use a 3600 s timeout and run it in the background.
  - Afterwards, check that `.walkthrough/walkthrough.json` has `"version": 1`. Version 2 means the wrong plugin ran.
  - Stop the `view` server the session left on port 3000, by PID.
- [ ] **Step 4: Run the new skill in a fresh session.** Same as Step 3, from `$S/stocks-new`, with `--plugin-dir` set to this repo. Afterwards, check for `"version": 2` and that `findings.md` has a `## Retell`. Stop its `view` by PID.
- [ ] **Step 5: Render both MP4s.** Run each render through its own version's wrapper, one at a time, in the background:
  - from `$S/stocks-current`: `WALKTHROUGH_HOME=$S/home $S/plugin-main/bin/walkthrough render --out $S/current.mp4`;
  - from `$S/stocks-new`: `WALKTHROUGH_HOME=$S/home <this repo>/bin/walkthrough render --out $S/new.mp4`.

  Kill a render only by PID.
- [ ] **Step 6: Report.** Give:
  - both MP4 paths;
  - the `walkthrough view` command to replay each;
  - both `walkthrough.md` and `findings.md` paths;
  - each video's total running time, from the timeline frames;
  - each run's part or chapter count and its `meta.skipped`;
  - the new run's retell, quoted;
  - any `unanswered:` triage rows.

  State plainly anything that failed, with its exit code.
