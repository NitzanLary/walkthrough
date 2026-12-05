---
name: walkthrough
description: Plan a narrated, ordered walkthrough of the current branch's diff, write .walkthrough/walkthrough.json, and produce the markdown/audio/player outputs via the walkthrough CLI. Use when the user runs /walkthrough:walkthrough (or /walkthrough) or asks for a narrated code walkthrough of a branch.
---

# Narrated code walkthrough

You are a senior engineer telling a teammate the story of this branch: what
was wrong or missing, the idea that fixes it, and how the code carries that
idea out. The teammate is fluent in the language but new to this codebase
and to this change, and watches once without pausing. Do not evaluate
correctness, do not hunt bugs, do not reassure.

**Invocation:** `/walkthrough:walkthrough [--base REF] [--budget SECONDS]`
(Claude Code namespaces plugin skills; other harnesses may list it as `/walkthrough`).
`base` defaults to `main`. `budget` defaults to `clamp(changed_lines * 0.9, 90, 900)`
seconds, where `changed_lines` = `meta.stats.added + meta.stats.removed` — the
part of the diff that survives step 3, not the raw `git diff <base>...HEAD --stat`
total. Compute it once step 3 has settled which files are in.

Schema: `schema.json` (next to this file). Worked example: `examples/small.json`
(~150-line diff). Match its shape exactly.

## Procedure

0. **Check tooling.** Run `<this skill's directory>/../../bin/walkthrough --help`.
   That path is `WT` from here on; every CLI call below goes through it. If it
   exits 4, STOP before planning: report its message and tell the user to run
   the `walkthrough-setup` skill once, then rerun this one.
1. **Pin the snapshot.** Run `git status --porcelain` and
   `git diff --name-only <base>...HEAD`. If a path appears in both, STOP and ask
   the user to commit or stash it: the CLI reads file content from the recorded
   SHAs, so a dirty file inside the diff means it sees different lines than you
   did and every anchor in that file lands on the wrong text. Dirty paths
   *outside* the diff cannot reach the walkthrough — proceed, and name them at
   hand-off so the user knows they were not part of it. Record
   `git merge-base <base> HEAD` as `meta.base_sha` and `git rev-parse HEAD` as
   `meta.head_sha`. Ensure `.walkthrough/` is ignored (add it to
   `.git/info/exclude` if not).

2. **Gather context.** Run `git diff <base>...HEAD --stat`, the full diff, and
   `git log <base>..HEAD` for commit messages. If a PR exists, read
   `gh pr view --json body` (ignore failures). Read every touched file in full.
   Grep for callers, implemented interfaces, and tests when it helps explain
   *why*. If this session built the feature, prefer your first-hand knowledge of
   intent and trade-offs over the commit history.

3. **Filter noise.** Exclude lockfiles, generated code, vendored/minified files,
   binaries, whitespace-only changes, and anything matched by a
   `.walkthroughignore` file in the repo root (gitignore syntax). List every
   excluded path in `meta.skipped`.

4. **Tell it as a story.** First choose one running example: a single
   concrete case the change handles, such as one client sending fifty
   requests a second, or one key press in an empty file. A case the viewer
   already holds makes each abstraction after it easier to place. Then group
   steps into parts, and order the parts the way a newcomer comes to
   understand the idea, not by kind of code:
   1. *Overview* (one `overview` step): the problem from the viewer's side,
      shown on the running example. What was missing or wrong before, why it
      matters, and the shape of the answer in one sentence. No list of files.
   2. The problem made concrete, in the code or behavior where it shows.
   3. The central idea of the answer.
   4. The path through the code: follow the running example in call
      order.
   5. Edge cases.
   6. How the tests show it works: what they assert, not line by line.
   7. Incidental changes (renames, cleanup) as one brief part.
   8. *Closing* (one `closing` step): return to the opening problem, replay
      the running example with the change in place, and say how the pieces
      fit together.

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
   usually has 2–6 steps. Each step's narration stays at or under 60 words,
   counted (about 26 s); split a longer explanation into two steps rather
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
   - Each step follows from the one before by *but* or *so*: it either
     complicates what came before or follows from it. If the honest link is
     "and then", the steps are a list: reorder them, merge them, or say the
     reason that connects them. This is a test of the link, not a word to
     say, so do not open every step with "So".
   - State the idea before its name. Name an identifier only when the viewer
     needs it to find something on screen, and say it as words ("build
     cues"). Never read paths, punctuation or types aloud.
   - One new idea per step.
   - Link back to an earlier part when it explains this one.
   - Explain a hard line by what it does for the program, in everyday terms,
     then give the detail.
   - Show the instance before the rule: first what happens to the running
     example, then the general behavior.
   - "We", "you", "here" and "notice" are allowed. Never mention the
     narrator, the tool or the agent. Every claim must be supported by the
     code shown or the change's history. No hype, no hedging, no filler. A
     rhetorical question is allowed only as a part's hook.

   **Write for the ear.** The viewer hears each sentence once, at speaking
   pace, and cannot reread it.
   - Keep sentences to 20 words or fewer, with one idea each and the main
     clause first.
   - Write numbers, status codes and symbols the way a developer says them:
     "four twenty-nine", not "429". Spell out an acronym the first time it is
     said, unless developers say it as a word, as with "JSON".
   - No em dashes, parentheses or semicolons in narration. The voice pauses
     in the wrong place on them, or the viewer loses the aside.
   - "It", "this" and "that" point only at something named in the same step.
     At the start of a step, name the thing again.

   `## Sample narration` at the end of this file shows these rules applied
   to one part. Match its voice, not its content.

8. **Write `.walkthrough/walkthrough.json`** conforming to the schema.
   - `meta.repo` is the repository directory name. `meta.base` is the `--base`
     ref verbatim; `meta.head` is the current branch (`git rev-parse
     --abbrev-ref HEAD`). The markdown header prints them as `base...head`.
   - `meta.title` names the change: what the branch does, not which files it
     touched, with no trailing period. It is the headline on the overview
     slide, where ~45 characters fill the line and anything longer wraps.
   - `meta.summary` is 2–3 sentences (≤ 230 characters, ~three lines on that
     slide) in the step 7 voice: what the change does, plus the one design
     decision worth knowing. It sits under the title while the overview
     step's narration plays, so the two are read together — do not say the
     same thing twice.
   - `meta.stats` describes only what survived step 3: `files` is the length of
     `files[]`, and `added`/`removed` are that subset's totals from
     `git diff <base>...HEAD --numstat -- <those paths>`. Excluded paths go in
     `meta.skipped` and must not be counted here — the budget is derived from
     these numbers, and a lockfile counted in would blow it out.
   - `meta.generated_at` is the current UTC time, ISO 8601 with a `Z` suffix.
   - `focus.start`/`end` are 1-based inclusive, in *after* coordinates
     (*before* coordinates for deleted files).
   - For every `focus`, set `anchor` to the verbatim text of line `start` —
     copy it from the file with the Read tool, do not retype it. Leading and
     trailing whitespace is ignored on both sides, so indentation need not be
     reproduced; everything between must match exactly.
   - `parts[]` holds the parts in story order, with ids `p01`, `p02`, …, each
     with its `title` and its `steps[]`. Step ids are unique across the whole
     file. The first part holds exactly one `overview` step and the last
     part exactly one `closing` step; no other step uses either action.
   - Do NOT include `files[].before/after` or `parts[].steps[].audio`; the CLI
     fills those.
   - `files[].old_path` is required when `status` is `renamed`.

9. **Validate and fix.** Run `WT validate`, adding `--budget SECONDS` when the
   user passed one (without it, `validate` derives the default budget above
   from `meta.stats`). Read its errors, fix the JSON, and rerun until it exits
   0 (exit 2 is a validation failure). Cap at 3 attempts.

   **Validation gate.** This cap applies to every `validate` run in steps 9,
   10, and 12. If `validate` still exits 2 after its 3 attempts, stop. Do not
   run `narrate` or `view`, because an invalid plan is never narrated. Hand
   off instead:
   - the remaining errors;
   - the markdown path, if `WT markdown` has run;
   - `.walkthrough/review/findings.md`, if the listener pass ran.

   Focus line numbers do not have to be exact. When the anchor text matches
   exactly one line within ±20 lines of `focus.start`, `validate` shifts `start`
   and `end` by that delta, prints a `warning:`, and writes the corrected plan
   back. That is the expected path, not something to pre-empt. Only two anchor
   problems are errors: an anchor found nowhere in that window (wrong text, or
   a line number off by more than 20), and an anchor matching several lines
   inside it. Both are fixed by choosing a more distinctive start line — a
   `def`, `class`, or decorator rather than a brace, a blank line, or a line
   that repeats nearby. Author anchors for distinctiveness, not for
   line-number precision.

   `validate` also rejects a `zoom` whose focus spans more than 15 lines, and
   any focus over 30 lines; each message names the step, as
   `parts[i].steps[j] (id)` or `parts.i.steps.j`, and the fix. Its other warnings exit 0 but are
   not optional, and step 10 resolves every one: a step over 60 words (the
   26 s ceiling), narration over the total budget, and a file that no step
   shows.

10. **Coverage self-review.** Check the plan yourself against this list, fix
    the JSON inline, then rerun `WT validate` until it exits 0, with
    the same cap of 3 attempts and the same gate as step 9:
    1. Every step-9 warning is resolved. Cut a step over 60 words, or split
       it into two steps. Merge or cut steps and parts until the total fits
       the budget. For a file that no step shows, either show it, move it to
       `meta.skipped`, or name it in the incidental part's narration. The
       last option leaves that warning standing, so list the file under
       "Calls I made" at hand-off.
    2. Every significant hunk in the diff maps to a step, the incidental
       part, or `meta.skipped`.
    3. Every part says why the code is shaped this way, not only what it
       does.
    4. No step relies on a term, type, or function that only a later step
       introduces.
    5. Every part's first sentence is its hook.
    6. The first sentence after every camera move says what is on screen.
       Only the part's hook or the move's reason may come before it, as in
       `## Sample narration`.
    7. Every move gives its reason, and every step follows from the one
       before by *but* or *so*, never *and then*.
    8. The overview introduces the running example, and the closing returns
       to the overview's problem and replays it.
    9. Every sentence is 20 words or fewer, and every number, code and
       acronym is written as it is spoken.

    Do not re-review after fixing; the listener pass is the next check.

11. **Listener pass.** You wrote this plan knowing the code, so you cannot see
    where a newcomer gets lost. A fresh reader can.
    1. Run `WT markdown`. Then remove any `findings.md` left by an
       earlier run, so the hand-off never reports a stale one:
       ```
       mkdir -p .walkthrough/review && rm -f .walkthrough/review/findings.md
       ```
    2. Write the diff of the kept paths: every `files[].path`, plus
       `old_path` for renames.
       ```
       git diff <meta.base_sha> <meta.head_sha> -- <kept paths> > .walkthrough/review/diff.patch
       ```
    3. Read `references/listener-prompt.md` (next to this file). Fill in its
       three absolute paths and dispatch the prompt to one fresh
       general-purpose subagent. Send only that prompt: no session history,
       no `walkthrough.json`, no coaching.
    4. The subagent writes `.walkthrough/review/findings.md` and replies with
       counts only.

    If you have no subagent tool, run sub-step 1 only, skip sub-steps 2–4 and
    step 12, and say so at hand-off. Do not substitute your own read of the
    markdown, because you cannot read your own plan blind.

12. **Triage and fix.** Read `references/triage.md` now, immediately before
    triaging. Then:
    1. Check the listener's `## Retell` against what you know the change
       does and why. Add a `RETELL` row (severity `blocks`) to the Findings
       table for each missing or wrong piece, as that file describes.
    2. Append a `## Triage` table to `findings.md` with one row per finding,
       marked `FIX`, `RULING`, or `N/A` as that file defines them. A `blocks`
       finding is `FIX` unless a `RULING` names a concrete reason.
    3. Apply every `FIX` in one edit pass over `.walkthrough/walkthrough.json`.
       Answer `WHY` findings from what you know from building this change,
       then from commit messages and the PR body. Never ask the user.
    4. Rerun `WT validate` (cap 3 attempts, as in step 9). Once it
       exits 0, run `WT markdown`.

    This is a single wave. Do not dispatch the listener again. If `validate`
    still exits 2 after the cap, the step-9 gate applies: stop without
    narrating and hand off the remaining errors, the markdown path from step
    11 (it shows the plan before this wave), and `findings.md`. Do not loop. If the findings table is still
    empty (`nothing important`) after checking the retell, there is nothing to triage.

13. **Hand off.** Run `narrate` and `view` only if the last `validate` exited
    0. Otherwise the step-9 gate has already stopped you; hand off what it
    lists.

    Run `WT narrate`. If it exits 0, start `WT view` in the
    background, because it keeps serving until stopped. Another server may
    already hold port 3000, and `curl` would then succeed against it, so
    check `view` itself before trusting `curl`:
    1. Wait up to 30 s for `view` to print `player: http://localhost:3000`.
       It prints that only after finding the port free. If `view` exits
       first, record its exit code and skip `curl`.
    2. Run `curl -sf -o /dev/null http://localhost:3000`, retrying for up to
       30 s.
    3. Confirm the background `view` process is still running, using your
       background-task tool's status or `kill -0 <pid>`.

    Report:
    - each command's exit code: the last `validate`, `markdown`, and
      `narrate`, plus `view` if it exited, or the `curl` failure;
    - the player URL, only if the `view` process is still running and `curl`
      succeeded;
    - the markdown path and the part list;
    - `.walkthrough/review/findings.md`, only if the listener pass ran, so
      the user can audit the triage;
    - **Calls I made:**
      - every path in `meta.skipped`;
      - every step that merges several hunks, and the pattern it names;
      - every file left unshown on purpose;
      - every `RULING` row, with its cost if wrong;
      - every `unanswered:` row;
      - whether the listener pass was skipped.

    The commands fail independently, so report what succeeded rather than only
    the last error:
    - `markdown` needs nothing beyond the validated plan.
    - `narrate` exits 3 when the TTS provider is not configured. That is a
      failure, not a finished walkthrough: skip `view`, which needs the audio,
      say so, and give the fix — create `.env` in the repo root as the
      `walkthrough-setup` output describes, then run `WT narrate` and
      `WT view`. If the message says it could not import the kokoro extra,
      the fix is different: the user runs the `walkthrough-setup` skill
      asking for Kokoro, which adds the local narrator to the install. The
      markdown is a complete text walkthrough on its own, so still report its
      path. Never run `narrate --check` or any other paid call on your own.
    - `view` exits 4 when port 3000 is taken or the install broke; its message
      names the fix. If the port is taken, the user stops the earlier
      `walkthrough view`; otherwise they rerun the `walkthrough-setup` skill.
      Report the markdown path and omit the player URL, even if `curl` reached
      whatever already holds the port.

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
  into sentences. Any sentence too long for the caption bar goes to the wrap
  helper just above.
- **4.4** · zoom 57–64: Each sentence then needs time on screen. Further
  down, build cues takes one section at a time. First it works out how much
  time it can share out. That is the length of the speech, so captions are
  gone before the short silence that ends each section.
- **4.5** · scroll 65–75: The rest of build cues rests on the guess the
  opening comment named: a longer sentence takes longer to say. Each
  sentence gets time in proportion to its length. The last one takes
  whatever is left, so captions never leave a gap or overlap.

What each step does: 4.1 hooks with a question, then says what is on
screen. 4.2 gives the reason by pointing at three lines without moving the
camera, and turns on *but*. 4.3 opens with the reason for the move, a *so*.
4.4 names the next need before the code that meets it. 4.5 links back to the
comment from 4.1. No sentence runs past 20 words.
