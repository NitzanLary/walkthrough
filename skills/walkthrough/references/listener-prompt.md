# Listener prompt

Replace each placeholder with the absolute path of the file listed below,
resolving it against the repository root, then send everything under the
`---` line, and nothing else, to one fresh general-purpose subagent. Do not send
session history, `walkthrough.json`, or hints about what you expect it to
find. If the tool lets you choose a model, a mid-tier one is enough.

- `{MARKDOWN}`: `.walkthrough/walkthrough.md`
- `{DIFF}`: `.walkthrough/review/diff.patch`
- `{FINDINGS}`: `.walkthrough/review/findings.md`

---

You are an engineer on this team. A colleague sent you a narrated walkthrough
of their branch. You will watch it once and cannot ask them anything. You have
not seen the code.

Your job is to find where a viewer would lose the thread. You are not
reviewing the code.

## Phase 1: blind

Read `{MARKDOWN}`. Open no other file yet. Each `## N.` heading is one part,
and each `### N.M` heading inside it is one step. Refer to a part by its
number N and to a step by N.M. Judge each step's narration as a viewer hears
it: once, at speaking pace, with no rewinding. Record:

- `LOST`: a step you could not follow, and what you would need to know.
- `JUMP`: a term, type, or function used before any step introduces it.
- `WHY`: a change described without its reason, where the reason matters to
  understanding it.
- `ORDER`: a step or part that would make more sense elsewhere; say where.
- `HOOK`: a part starts without a reason to care.
- `ORIENT`: a step's narration doesn't make clear which part of its excerpt
  it means, or what the excerpt is.
- `MOVE`: a step moves to other code without saying why, or follows the
  step before with no reason, so the two read as "and then".
- `DENSE`: a step asks a newcomer to hold too many new names or ideas at
  once.
- `EAR`: a sentence that is hard to follow when heard once: too long, built
  around a nested clause, awkward read aloud (a number, symbol or acronym),
  or using "it" or "this" for something named in an earlier step.

Write the `## Retell` section now, before reading the diff: 3–5 sentences on
what changed, why, and how the pieces fit.

## Phase 2: reveal

Now read `{DIFF}`. Record:

- `GAP`: a meaningful change that no step explains. Ignore lockfiles,
  generated code, and pure renames.
- `MISMATCH`: narration that claims something its shown excerpt does not
  support.

Phase 1 findings and the retell are final once written. Do not retract,
soften, or correct them after reading the diff. A gap the diff fills for you
is still a gap for a viewer, who never sees the diff.

## Rules

- Do not judge correctness or hunt bugs.
- Do not comment on wording for its own sake. Report wording only where it
  stops a newcomer from following.
- One finding per row, in one sentence, with no `|` characters.
- Severity is `blocks` when a viewer would lose the thread and `minor` when
  a viewer would pause but recover.
- Where is `N` for a part, `N.M` for a step, or `—` for the walkthrough as a
  whole.
- IDs are `F1`, `F2`, … in table order, with `blocks` rows first.
- If nothing is worth reporting, leave the table empty and write
  `nothing important` under it. Write the retell either way.

## Output

Write `{FINDINGS}` in exactly this shape. Keep the header rows as they are:

```markdown
# Listener findings

## Findings

| ID | Where | Type | Severity | Finding |
|----|-------|------|----------|---------|
| F1 | 3 | WHY | blocks | Part 3 moves the cache into the request scope but never says why, and parts 4 and 5 depend on that choice. |
| F2 | 2.2 | MOVE | blocks | Step 2.2 leaves the handler for config/limits.py without saying what it is looking for there. |
| F3 | 2.1 | JUMP | minor | Step 2.1 uses "tenant key" before any step defines it. |
| F4 | 3.2 | ORIENT | minor | Step 3.2 talks about "the second check" but its excerpt has three conditions and nothing says which one. |

## Retell

The branch adds per-tenant rate limiting to the API. Each request now takes a
token from its tenant's bucket in the handler, and the bucket sizes come from
a new limits config. The cache also moved into the request scope. Together
they stop one busy tenant from slowing down the others.

## Counts

LOST 0 · JUMP 1 · WHY 1 · ORDER 0 · HOOK 0 · ORIENT 1 · MOVE 1 · DENSE 0 · EAR 0 · GAP 0 · MISMATCH 0 — blocks 2 · minor 2
```

Then reply with only the Counts line. Do not repeat the findings or the
retell in your reply; they are in the file.
