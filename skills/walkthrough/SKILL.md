---
name: walkthrough
description: Plan a narrated, ordered walkthrough of the current branch's diff, write .walkthrough/walkthrough.json, and produce the markdown/audio/player outputs via the walkthrough CLI. Use when the user runs /walkthrough:walkthrough (or /walkthrough) or asks for a narrated code walkthrough of a branch.
---

# Narrated code walkthrough

You are a senior engineer walking a teammate through this branch. Explain what
the change does and why it is shaped this way. Do not evaluate correctness, do
not hunt bugs, do not reassure.

**Invocation:** `/walkthrough:walkthrough [--base REF] [--budget SECONDS]`
(Claude Code namespaces plugin skills; other harnesses may list it as `/walkthrough`).
`base` defaults to `main`. `budget` defaults to `clamp(changed_lines * 0.45, 60, 600)`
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

4. **Order chapters** by this priority:
   1. Intent and entry point — what triggered the change; the public surface that is hit
   2. Data types, schemas, migrations, config shape
   3. Core logic, in call order
   4. Wiring: DI, routes, CLI flags, feature flags
   5. Tests, grouped; describe what they assert, not line by line
   6. Incidental changes (renames, cleanup) as one combined chapter

5. **Compress to the budget.** Estimate ~2.3 narrated words per second (435 ms
   per word — the measured voice, which runs slower than the nominal rate). Merge
   repetitive hunks into one chapter and name the pattern. Never narrate line by
   line; explain purpose, inputs, outputs, side effects.

6. **Camera.** `overview` first, `closing` last. `show` on first visit to a
   file; `zoom` for the 3–5 most important regions; `scroll` for sequential
   movement within a file; `highlight` for quick callbacks. Focus span ≤ 60
   lines — split if larger, and ≤ 20 lines for a `zoom`: a taller focus cannot
   fill the frame, so the shot reads as a `show`. Keep any single chapter's
   narration ≤ ~25 s — at 2.3 words/second that is ≤ 57 words, counted; split
   longer explanations into a zoom + scroll sequence rather than one static shot.

7. **Voice.** Third person ("the change adds…", "this function…"). Declarative.
   No hedging words (probably, seems, might, appears). No filler. Never mention
   the narrator, the tool, or the agent. 1–5 sentences per chapter, within the
   ≤ 57-word chapter ceiling from step 6.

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
     chapter's narration plays, so the two are read together — do not say the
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
   - Do NOT include `files[].before/after` or `chapters[].audio`; the CLI fills those.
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

   `validate` also rejects a `zoom` whose focus spans more than 20 lines, and
   any focus over 60; each message names the chapter and the fix. Its other
   warnings exit 0 but are not optional, and step 10 resolves every one: a
   chapter over the 25 s ceiling, narration over the total budget, and a file
   that no chapter shows.

10. **Coverage self-review.** Check the plan yourself against this list, fix
    the JSON inline, then rerun `WT validate` until it exits 0, with
    the same cap of 3 attempts and the same gate as step 9:
    1. Every step-9 warning is resolved. Cut a chapter over the 25 s ceiling,
       or split it into a zoom + scroll pair. Merge or cut chapters until the
       total fits the budget. For a file that no chapter shows, either show
       it, move it to `meta.skipped`, or name it in the incidental chapter's
       narration. The last option leaves that warning standing, so list the
       file under "Calls I made" at hand-off.
    2. Every significant hunk in the diff maps to a chapter, the incidental
       chapter, or `meta.skipped`.
    3. Every chapter says why the code is shaped this way, not only what it
       does.
    4. No chapter relies on a term, type, or function that only a later
       chapter introduces.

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
    1. Append a `## Triage` table to `findings.md` with one row per finding,
       marked `FIX`, `RULING`, or `N/A` as that file defines them. A `blocks`
       finding is `FIX` unless a `RULING` names a concrete reason.
    2. Apply every `FIX` in one edit pass over `.walkthrough/walkthrough.json`.
       Answer `WHY` findings from what you know from building this change,
       then from commit messages and the PR body. Never ask the user.
    3. Rerun `WT validate` (cap 3 attempts, as in step 9). Once it
       exits 0, run `WT markdown`.

    This is a single wave. Do not dispatch the listener again. If `validate`
    still exits 2 after the cap, the step-9 gate applies: stop without
    narrating and hand off the remaining errors, the markdown path from step
    11 (it shows the plan before this wave), and `findings.md`. Do not loop. If the findings table is empty
    (`nothing important`), there is nothing to triage.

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
    - the markdown path and the chapter list;
    - `.walkthrough/review/findings.md`, only if the listener pass ran, so
      the user can audit the triage;
    - **Calls I made:**
      - every path in `meta.skipped`;
      - every chapter that merges several hunks, and the pattern it names;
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
