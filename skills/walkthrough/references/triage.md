# Triage

Read this immediately before triaging `.walkthrough/review/findings.md`.

You built this change and you wrote its walkthrough. That is why the listener
pass exists. You cannot see what a newcomer is missing, and you will be
tempted to dismiss findings about your own work. Every finding gets a
decision you can defend in writing.

## Part and step numbers

The listener numbers parts and steps as the markdown does, from 1. A finding
at `N.M` is `parts[N-1].steps[M-1]` in `walkthrough.json`, the index
`validate` reports. `N` is `parts[N-1]`, and `—` is the whole walkthrough.

## Checking the retell

The `## Retell` section is what the listener took away. Compare it with what
you know the change does and why. Add one finding row per missing or wrong
piece to the Findings table, with type `RETELL`, severity `blocks`, and the
next free ID. Its Where is the part that should have made the piece clear,
or `—`. Then triage it like any other.

## Decisions

Append a `## Triage` table to `findings.md`, with one row per finding:

- `FIX`: change the plan. The note says what changed.
- `RULING`: keep the plan as it is. The note reads
  `reason: <why> — cost if wrong: <what a viewer loses if you are mistaken>`.
- `N/A`: the listener misread, for example a `GAP` on a hunk the incidental
  step's narration already names. The note says what it misread. Use it
  for `minor` findings only.

If the findings table is still empty (`nothing important`) after checking
the retell, there is nothing to triage. Go on to hand-off.

## Rules

- Every finding gets exactly one row. Nothing is discarded silently.
- A `blocks` finding is `FIX` unless a `RULING` names a concrete reason.
  "Clear enough" is not a reason. A `blocks` finding the listener misread
  gets a `RULING` whose reason names the misread, never `N/A`.
- Budget pressure is resolved by merging or cutting other steps or parts,
  never by leaving a `blocks` finding unfixed.
- Each note is one line. It is never empty and has no `|` characters.

## Answering WHY

You are the author, so the reason is usually in what you know from building
this change. Use that first, then commit messages, then the PR body. Never
ask the user. If none of them holds the reason, narrate only what the code
shows. Mark the row `FIX` with the note `unanswered: <the question>`, and list
it at hand-off.

## Red flags

| Excuse | Reality |
|--------|---------|
| "The listener just lacks context" | So will the viewer. That is the finding. |
| "A viewer would figure it out" | The listener did not. Fix it or rule with a reason. |
| "Fixing it blows the budget" | Merge or cut elsewhere. |
| "It's obvious from the code" | The viewer sees the excerpt, not the code. |

## The fix wave

1. Apply every `FIX` in one edit pass over the steps and parts in
   `.walkthrough/walkthrough.json`.
2. Rerun `WT validate`, at most 3 attempts, then `WT markdown` (`WT` is the
   wrapper path from step 0 of `SKILL.md`).
3. Stop. There is no second listener pass. If `validate` still exits 2
   after the cap, do not narrate: hand off the remaining errors with this
   file.

## Worked example

```markdown
# Listener findings

## Findings

| ID | Where | Type | Severity | Finding |
|----|-------|------|----------|---------|
| F1 | 3 | WHY | blocks | Part 3 moves the cache into the request scope but never says why. |
| F2 | 2.1 | JUMP | blocks | Step 2.1 passes a TenantKey that no step has defined yet. |
| F3 | — | GAP | minor | The diff raises the default timeout in config/defaults.yaml and no step mentions it. |
| F4 | 4.2 | LOST | minor | Step 4.2 says the limiter drains without saying what drains it. |
| F5 | 4 | RETELL | blocks | The retell says requests over the limit are queued, but they are rejected with a 429. |

## Retell

The branch adds per-tenant rate limiting. Each request takes a token from its
tenant's bucket, and requests over the limit wait in a queue until a token
frees up. The cache moved into the request scope at the same time.

## Counts

LOST 1 · JUMP 1 · WHY 1 · ORDER 0 · HOOK 0 · ORIENT 0 · MOVE 0 · DENSE 0 · EAR 0 · GAP 1 · MISMATCH 0 — blocks 2 · minor 2

## Triage

| ID | Decision | Note |
|----|----------|------|
| F1 | FIX | Part 3 now opens by saying a request-scoped cache cannot leak one tenant's data into another's response. |
| F2 | RULING | reason: step 2.1 shows only the call site, where TenantKey reads as an opaque ID, and moving its definition earlier would put validation before the entry point — cost if wrong: a viewer carries an undefined name for three steps. |
| F3 | N/A | Step 6.1, the incidental step, already names the raised timeout default in config/defaults.yaml. |
| F4 | FIX | Step 4.2 now says each request takes one token. |
| F5 | FIX | Step 4.3 now says a request over the limit is rejected with a 429 and is not retried. |
```
