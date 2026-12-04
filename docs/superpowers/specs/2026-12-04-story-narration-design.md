# Story narration for walkthroughs: design

Date: 2026-12-04 · Branch: `feat/story-narration`

## Intent

Walkthrough videos are hard to follow. The narration matches what's on screen, but it
moves too fast, it's too technical, it jumps between lines without saying how they
relate, and the viewer often can't tell what they're looking at. The root problem is
that the narration tells no story.

The goal is one narrator who tells the story of the change, step by step. In each part
the narrator:
1. hooks the viewer: gives a reason to care about what comes next;
2. orients: says what is on screen;
3. connects: says why this piece exists and what role it plays in the whole change;
4. links back to earlier parts where that helps;
5. explains difficult lines in terms a developer unfamiliar with this code understands.

Pacing matters as much as wording. The viewer needs time to read. Every camera move
needs a reason, and the narration says it.

The inspiration is NotebookLM's audio overviews: they hold attention and build an idea
step by step. We want that storytelling skill in a single narrator, with no second
host, no banter and no filler, and without losing technical accuracy.

**Success:** a developer who hasn't seen the change watches once and can explain what
changed, why, and how the pieces fit. They don't need to pause or rewind to work out
what's on screen. A longer video is fine if the extra time buys clarity. Padding is not.

## Goals, non-goals, anti-goals

**Goals**
- Narration organized as a story: an overview that sets up the problem, parts that
  build on each other, and a closing that ties the pieces back to the problem.
- A short pause after each camera move before speech starts, and an opening sentence
  that says what's on screen.
- Steps small enough that the narration talks about the lines in frame, and every
  move to other lines explains why.
- The blind-listener review catches orientation, density and story problems, not only
  missing reasons.

**Non-goals**
- Changing the TTS provider, voice or speaking rate.
- Captions timed to individual words.
- Any change to the camera framing math (`cameraTarget` in `timeline.ts`). Its
  invariants stay exactly as `CLAUDE.md` states them. Only timing changes, plus *which*
  target a `highlight` uses (see Timing).
- Pointing at single lines in the middle of a sentence. Splitting a part into steps
  does that job with exact timing.
- Backward compatibility with version 1 walkthrough files.

**Anti-goals**: the change fails if any of these happen, even when everything works:
- Padding: repeating what was just said, filler ("let's dive in", "as you can see"),
  hype ("elegant", "powerful", "fascinating").
- Accuracy traded for flow: a claim the code on screen or the change's history
  doesn't support.
- A narrator who talks about itself, the tool or the agent.
- Silences longer than the pauses set out under Timing: about 1.7 s between clips
  around a camera move, and about 2.2 s at a part boundary.

## Diagnosis (current state)

| Symptom | Cause | Where |
|---|---|---|
| Too fast | A chapter lasts exactly as long as its audio, plus 0.5 s. Speech starts on frame 0, while the camera is still moving. | `renderer/src/lib/timeline.ts` `buildTimeline` |
| Too fast | The default length budget (0.45 s per changed line) plus the instruction "compress to the budget". Triage fixes budget overruns by cutting. | `SKILL.md` step 5, `validate.py`, `triage.md` |
| Too fast | Shots of up to 60 lines (zoom up to 20) with a 25 s limit per chapter. `issue_26` chapter 7 shows 45 lines for 21 s. | `SKILL.md` step 6, `schema.py` |
| Too fast | ElevenLabs measured 2.84 words/s on `issue_26`. The planner assumes 2.3. | `MS_PER_WORD` (not changed here) |
| Too technical | Voice rules that reward density ("declarative, no filler, ≤57 words"). The narrator is cast as a senior engineer talking to a teammate who already knows the code. Code names are read aloud as written. | `SKILL.md` steps 6–7 |
| Jumps | Chapters ordered by type of code (types, then logic, then wiring, then tests), not by how the idea unfolds. No rule asks for transitions. | `SKILL.md` step 4 |
| Can't tell what's on screen | One highlight covers the whole range while the narration talks about lines inside it. One chapter means one shot, so every move is a chapter break with a new title card. Nothing asks the narration to say where we are. | schema, `Walkthrough.tsx`, `SKILL.md` |
| No story | The overview sums up the change instead of posing the problem. The listener is told not to comment on wording or style, and has no finding type for orientation or pacing. | `SKILL.md`, `listener-prompt.md` |

## Approaches

All three approaches share the prompt rewrite, the reading pause and the new listener
checks. They differ in how narration points at specific lines inside one part of the
story.

1. **Prompts and timing only.** Every camera move stays a chapter. This is the least
   code. The cost is a title card on every move and a chapter list that bloats
   (about 35 chapters for a 12-part story). The title cards break the flow we're
   trying to build.
2. **Flat chapters with an optional `part` field.** Consecutive chapters with the same
   `part` form one part of the story. This is a small change that keeps old files
   working. But a typo or a misordered chapter silently splits a part, and part-level
   information has no home.
3. **Steps nested inside parts, schema version 2 (chosen).** This matches how the
   planner should think: plan the story's parts first, then the camera steps within
   each part. A part can't be split by accident. Most code still sees a flat list,
   because the parts and steps are flattened once when the file is loaded.

**Picked: 3.** The user isn't keeping backward compatibility ("we are developing
something new here"), which removed option 2's main advantage. Option 3 then costs
little more than 2 and models the story directly.

## Design

### Schema v2

```jsonc
{
  "version": 2,
  "meta": { /* unchanged from v1 */ },
  "files": [ /* unchanged from v1 */ ],
  "parts": [
    { "id": "p01", "title": "Overview",
      "steps": [ { "id": "p01s01", "action": "overview", "narration": "…" } ] },
    { "id": "p04", "title": "Captions with no word timings",
      "steps": [
        { "id": "p04s01", "action": "zoom", "file": "renderer/src/lib/captions.ts",
          "focus": { "start": 1, "end": 7, "anchor": "/** Caption cues derived …" },
          "narration": "…", "audio": null }
      ] }
  ]
}
```

- `Part`: `id`, `title`, and `steps` (at least one).
- `Step` is v1's `Chapter` without `title`: `id`, `action`, `file`, `focus`,
  `narration`, `audio`. The existing rules carry over: overview and closing steps take
  no file and no focus, and every other action requires both.
- Step ids are unique across the whole walkthrough, because audio is written to
  `audio/<step id>.mp3`. Part ids are unique too.
- The first part has exactly one step, with action `overview`. The last part has
  exactly one step, with action `closing`. No other step may use either action.
- `version: 1` is rejected with one clear message: "walkthrough.json is schema
  version 1; regenerate it with /walkthrough:walkthrough". *(My call.)*
- Python (`schema.py`, which emits `schema.json`) and TypeScript (`lib/schema.ts`)
  change together. The existing test that keeps `schema.json` in step with the models
  still applies.
- **The hook has no field of its own.** *(My call. Earlier in the conversation I said
  the hook would get a field; I've reversed that.)* The hook is the first sentence of
  the part's first step, because the viewer only hears narration. Text the viewer
  never hears would let the listener review judge something the viewer doesn't get.
  The new `HOOK` finding type checks for it instead.

### Flattening

Python and TypeScript each get a single helper that turns `parts` into a flat list of
steps, each tagged with its part index and whether it is the first or last step of
its part. `narrate` (clips, stitch context, cache keys), `buildTimeline`,
`chapterTargets`, `buildCues`, and `Root.tsx`'s duration all run on that list, so their
logic doesn't change. Narration still gets its neighbors' text as stitch context, now
the previous and next *step*, across part boundaries too.

### Timing (renderer)

A step's length is `lead + audio + tail` in frames, at 30 fps:

| Constant | Value | When |
|---|---|---|
| `LEAD_MOVE` | 45 frames (1.5 s) | The camera target differs from the previous step's (a new file, a new framing, or the first code step) |
| `LEAD_STILL` | 9 frames (0.3 s) | Same target: a `highlight` in place |
| `LEAD_SLIDE` | 15 frames | `overview` and `closing` |
| `TAIL_STEP` | 6 frames (0.2 s) | After a step that is not the last in its part |
| `TAIL_PART` | 21 frames (0.7 s) | After a part's last step, to mark the boundary |

The silence between two clips is the tail plus the next step's lead: about 1.7 s around a
camera move, 0.5 s for a highlight in place, and 2.2 s at a part boundary. The anti-goal
is measured against these gaps. The tail before a move is cut from today's 0.5 s to 0.2 s
so the gap stays near the "about 1 s" the user chose. The camera spring stays at
20 frames, so with `LEAD_MOVE` the camera is still for about 0.8 s before speech. These
are starting values. *(My call. They are constants the user tunes after watching the
comparison; see Verification.)*

**A highlight must be in frame.** Today `chapterTargets` reuses the previous step's
target for a same-file `highlight` without checking that the highlighted lines are
visible. The reviewer ported the camera math and found the spec's own first draft of this
example pulsing lines that were off screen. From now on, `chapterTargets` checks whether
the highlight's rows lie inside the previous target's visible rows (from `y`, `scale`,
`LINE_H` and `CODE_VIEW_H`). If they do, it reuses that target and the step gets
`LEAD_STILL`. If they don't, the step gets its own `show` framing and `LEAD_MOVE`.
`cameraTarget` itself is unchanged. `SKILL.md` step 6 says to use `highlight` only for
lines already in frame, and to `scroll` otherwise. *(My call: this fixes the problem
where the viewer sees it, without porting the camera math to Python for `validate`.)*

- The `<Audio>` for each step goes in an inner `Sequence` that starts at `lead`.
- Caption cues start at `t.from + lead` and still never run past the audio.
- The title card (`LowerThird`) appears only on the first step of each part.

### Player

- The navigation list, P/N, Home/End and the "Previous/Next chapter" buttons work on
  **parts**: each jumps to the first frame of a part's first step. Inside a part, the
  existing ±seek keys still work. *(My call: one list level keeps the a11y surface the
  same. Steps have no titles to list.)*
- The status line reads "Part N of M: title".
- The transcript lists parts, with each step's narration as its own paragraph.
- The `Player.a11y` tests are updated to match. The axe rules stay as they are.

### CLI

- **`validate`**: the new structural rules above, plus:
  - focus caps tighten: `zoom` ≤ 15 lines and every other action ≤ 30 lines
    (errors). *(My call. Today they are 20 and 60. Steps should frame what the
    narration talks about, usually 3–15 lines.)*
  - the per-step ceiling is 26 s spoken, 60 words at `MS_PER_WORD` (warning: 26 100 ÷ 435).
    It replaces the 25 s chapter ceiling.
  - the total budget becomes `clamp(changed_lines × 0.9, 90, 900)` seconds
    (warning). *(My call: double today's rate, raise the cap from 10 to 15 minutes.
    The budget becomes a guard against padding, not a target to compress to. Revisit
    after the comparison.)*
  - error messages name steps as `parts[i].steps[j] (id)`.
- **`markdown`**: `## N. <part title>`, then for each step
  `### N.M · <action> · <path>:<start>-<end>` (just `### N.M` for overview and
  closing), then the narration and the excerpt, as today.
- **`narrate`**: runs on the flattened steps. Clip naming and caching are unchanged
  apart from using the step id.
- **Version**: `plugin.json` and `cli/pyproject.toml` both go to `0.2.0`, because the
  schema change breaks old files. *(My call.)*

### Planning skill (`SKILL.md`)

Steps 0–3, 8's metadata rules, and the validation gates in 9 and 12 stay. Steps 4–7 are
rewritten, and 8 and 10 are adjusted:

**Step 4: tell it as a story.**
- *Overview*: the problem from the viewer's side. What was missing or wrong before, why
  it matters, and the shape of the answer in one sentence. No list of files.
- *Parts* in the order the idea is understood: the problem made concrete, then the
  central idea, then the path through the code (follow one concrete example, such as
  one request or one key press, in call order), then edge cases, then how the tests
  show it works, then incidental changes (one brief part).
- *Closing*: return to the opening problem and say how the pieces fit together.

**Step 5: budget.** The budget is a ceiling against padding, not a target. Repeated
patterns are summarized and named once. Orientation sentences and reasons are never
the cuts.

**Step 6: steps and the camera.** A step's focus is the lines its narration talks about,
usually 3–15. Use `show` when first arriving in a file, `zoom` for the lines that matter
most, `scroll` to move further through the same file, and `highlight` to point at lines
already in frame (no camera travel). A part usually has 2–6 steps. Each step's
narration stays at or under 60 words.

**Step 7: voice.** These are the rules the before/after below follows:
- The audience is a developer fluent in the language, new to this codebase and to this
  change.
- Open each part with its hook: the question or problem the part answers.
- The first sentence after a camera move says what is on screen, in plain words ("This
  comment, at the top of the new captions module, …").
- Every move gives its reason, either at the end of the step before it or at the start
  of the step itself ("So captions come from the one thing every clip does have: its
  text. That starts here…").
- State the idea before its name. Name an identifier only when the viewer needs it to
  find something on screen, and say it as words ("build cues"). Never read paths,
  punctuation or types aloud.
- One new idea per step.
- Link back to an earlier part when it explains this one.
- Explain a hard line by what it does for the program, in everyday terms, then give
  the detail.
- "We", "you", "here" and "notice" are allowed. Never mention the narrator, the tool or
  the agent. Every claim must be supported by the code shown or the change's history.
  No hype, no hedging, no filler. A rhetorical question is allowed only as a part's
  hook.

**Step 8**: describe the v2 shape. **Step 10** (coverage self-review) adds: every part has
a hook, every step after a move orients, every move gives its reason, and the closing
returns to the overview's problem.

`examples/small.json` is rewritten as v2 in the new voice. It stays about 150 lines of
diff and becomes about 4 parts and 8 steps.

### Listener and triage

`listener-prompt.md`:
- Steps are referenced as `N.M` and parts as `N`.
- New finding types:
  - `HOOK`: a part starts without a reason to care.
  - `ORIENT`: a step's narration doesn't make clear which part of its excerpt it
    means, or what the excerpt is.
  - `MOVE`: a step moves to other code without saying why.
  - `DENSE`: a step asks a newcomer to hold too many new names or ideas at once.
- "Do not comment on wording, voice, or style" becomes: "Do not comment on wording for
  its own sake. Report wording only where it stops a newcomer from following."
- **Retell** ends phase 1, before the listener reads the diff. The listener writes a
  `## Retell` section of 3–5 sentences: what changed, why, and how the pieces fit. This
  is the success criterion, tested directly.

`triage.md`:
- Maps `N.M` to `parts[N-1].steps[M-1]`.
- Adds a step: compare the retell with the author's intent. Each missing or wrong
  piece becomes a row with type `RETELL` and severity `blocks`, triaged like any other
  finding.

The listener can't judge pacing from markdown. `DENSE` and the focus caps stand in for
it, and the comparison render checks it for real.

## Before/after

This is part of the `issue_26` walkthrough (the accessible player,
`7610cf9...969a537`), on `renderer/src/lib/captions.ts`.

**Before**: 2 chapters, 114 words, about 41 s (ElevenLabs).

> **4. Why captions come from the text** · show 1–20
> Captions want word alignment, and the provider does return it. The cache does not
> keep it. Narrate stores only the mp3 and its duration, so a cached chapter has no
> alignment while a freshly synthesized one does, and captions would drift between the
> two. The module header records that, because the reason matters more than the
> workaround.
>
> **5. Cues that tile the chapter exactly** · scroll 51–78
> So cues split the narration at sentence boundaries and share the chapter's audio
> duration out by character count. Each cue is capped at the chapter's own span, so
> captions never bleed into the padding that follows the audio, and the last cue
> absorbs the rounding so the cues tile the span with no gap and no overlap.

**After**: 1 part, 5 steps, 218 words, about 77 s of speech plus about 6 s of pauses.

> **4. Captions with no word timings** *(one title card)*
>
> **4.1** · zoom 1–7: Captions raise a timing question: which sentence belongs on
> screen, and when? The voice service could answer that exactly, because it reports
> when each word is spoken. This comment, at the top of the new captions module,
> explains why the player can't use that answer.
>
> **4.2** · highlight 3–5: Clips are cached, so a rerun never pays for the same clip
> twice. But the cache keeps only the sound and its length. A cached clip has lost its
> word timings, so captions built on them would change depending on the cache.
>
> **4.3** · zoom 38–45: So captions come from the one thing every clip does have: its
> text. That starts here, in split narration. It cuts the text into sentences, and
> hands any sentence too long for the caption bar to the wrap helper just above.
>
> **4.4** · zoom 57–64: Each sentence then needs time on screen. Further down,
> build cues takes one chapter at a time and first works out how much time it can
> share out: the length of the speech, so captions are gone before the short silence
> that ends each chapter.
>
> **4.5** · scroll 65–75: Everything after that relies on the guess the comment at
> the top named: a longer sentence takes longer to say. Each sentence gets time in
> proportion to its length, and the last one takes whatever is left, so captions never
> leave a gap or overlap.

**What changed, step by step:** 4.1 hooks with a question and orients on the comment.
4.2 explains *why* by pointing at the three lines that matter, without moving the
camera. 4.3 opens with the reason to move ("So captions come from… its text"). 4.4
introduces the next need before the code that meets it. 4.5 scrolls to the lines just
below and links back to the comment from 4.1. The code names "word alignment", "tile the span" and "absorbs the rounding"
are replaced with what they mean.

**The cost:** this section about doubles in length (about 41 s to about 83 s). It was
one of the densest in the walkthrough. The whole video should grow less than this.
That is a projection, and the comparison will measure it.

## Verification and the comparison

- `python -m pytest cli -q`, `npx vitest run`, and `npx tsc --noEmit` all pass. Existing
  tests move to v2 fixtures, and the golden `walkthrough.md` fixture is regenerated and
  checked by eye.
- Timing is verified with rendered stills, not by reasoning: frames at a step's start,
  at `lead`, and after the part's title card disappears, plus the frame-0 audio offset
  in the timeline unit tests.
- **The comparison** runs both skills on the same change, with the same voice
  (Kokoro), each in a fresh headless session (`claude -p "/walkthrough --base <base>"`,
  the way `cli/tests/test_live_skill.py` launches one). Neither session sees this
  conversation, the spec, or the other run. *(The user's choice: a fresh session, so
  the comparison measures the skill and not the builder.)*
  - **The change** (the user's choice): the initial commit of the user's private
    `NitzanLary/StocksAgent` repo,
    `81abb2b30af38c947ab7afb6ec45f478c0a4a92a`. It has 34 files and 10,307 added lines,
    but only about 1,640 of them are code (`tech-scout-agent/`, 9 Python modules, plus
    `.gitignore`). The rest is fetched-article JSON, stock lists and a CSV, which step 3
    should move to `meta.skipped`. Both budgets hit their caps: 600 s for the current
    skill and 900 s for the new one.
  - **The commit has no parent**, so `<base>...HEAD` has nothing to diff against. The
    scratch clone gets an empty root commit, and the commit's tree is re-parented
    onto it (`git commit-tree <tree of 81abb2b> -p <empty>`) on a branch. `<base>` is
    the empty commit. Both runs use the same scratch clone (or two identical ones).
  - **No commit message or PR to draw on** ("Initial commit"), so each session has to
    infer the project's purpose from the code. Expect `unanswered:` triage rows for
    design reasons. This applies equally to both runs.
  - **Current**: the `main` plugin (0.1.0), installed with `--kokoro` under the scratch
    `WALKTHROUGH_HOME`.
  - **New**: this branch's plugin (0.2.0), installed the same way. The two versions
    install side by side under `<root>/<version>/`.
  - Each session runs with `TTS_PROVIDER=kokoro` set in its process environment, so no
    `.env` can override it.
  - Delivered: both player URLs (or MP4s), both `walkthrough.md` files, both
    `findings.md` files (the new one includes the listener's retell), the total
    running time of each, and the `meta.skipped` list from each run.
- The comparison is the hand-off, not a tuning loop. The builder ships the starting
  timing values and the budget, checks them with stills, and the user judges the
  pacing by watching. The player plays the plan live, so changing a constant needs no
  re-narration and no 20-minute render. *(Answered by the request: "generate a
  walkthrough … so I can compare it.")*
- Kokoro isn't installed on this machine. It's installed with
  `walkthrough-setup --kokoro` under a scratch `WALKTHROUGH_HOME`, so the user's own
  setup isn't touched. That downloads the packages (about 180 MB) and the model (about
  325 MB). It runs locally and bills nothing. **No paid TTS call is made at any point.**

## Calls I made (for review)

- No `hook` field; the hook is the first spoken sentence (reverses what I said earlier).
- Player navigation works on parts only; steps have no titles.
- Timing constants: 1.5 s, 0.3 s and 0.5 s leads; 0.2 s and 0.7 s tails, giving gaps of
  about 1.7 s around a move and 2.2 s at a part boundary. The user tunes them after the
  comparison.
- A `highlight` whose lines are out of frame gets its own framing and the longer lead.
- Focus caps: `zoom` ≤ 15 lines, everything else ≤ 30. Each step's narration ≤ 45
  words.
- Budget: `clamp(changed × 0.9, 90, 900)` s, as a guard against padding.
- v1 files are rejected with a "regenerate" message. Version goes to 0.2.0.

## Left to the builder

- The exact wording of the rewritten `SKILL.md` steps and the prompts, within the rules
  above. Keep the existing style of short, imperative steps.
- Helper names and where the flattening helper lives.
- Visual details of the part list in the player, within the existing styles.
- Whether `LowerThird` takes a "show" flag or the caller skips rendering it.
