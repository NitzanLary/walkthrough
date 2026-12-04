"""Content-dependent checks. Errors are specific and actionable: the agent reads
them to self-correct, so every message names the step and the fix."""
from __future__ import annotations

import math

from . import STEP_BUDGET_MS, MS_PER_WORD
from .schema import FileEntry, Walkthrough

DRIFT_WINDOW = 20
# A taller focus cannot fill the frame, so the shot reads as a `show`.
MAX_ZOOM_SPAN = 15
# The default total budget, the same formula SKILL.md states: seconds per
# changed line in the kept diff, clamped.
BUDGET_S_PER_CHANGED_LINE = 0.9
BUDGET_MIN_S, BUDGET_MAX_S = 90, 900


def content_side(f: FileEntry) -> str:
    """Focus coordinates live in `before` for deleted files, `after` otherwise."""
    text = f.before if f.status == "deleted" else f.after
    return text or ""


def _file_by_path(wt: Walkthrough, path: str) -> FileEntry | None:
    return next((f for f in wt.files if f.path == path), None)


def content_side(f: FileEntry) -> str:
    """Focus coordinates live in `before` for deleted files, `after` otherwise."""
    text = f.before if f.status == "deleted" else f.after
    return text or ""


def _file_by_path(wt: Walkthrough, path: str) -> FileEntry | None:
    return next((f for f in wt.files if f.path == path), None)


def check_file_refs(wt: Walkthrough) -> list[str]:
    errors = []
    for label, st in wt.located_steps():
        if st.file is not None and _file_by_path(wt, st.file) is None:
            errors.append(f"{label}: file '{st.file}' is not listed in files[]")
    return errors


def check_anchors(wt: Walkthrough) -> tuple[list[str], list[str]]:
    warnings, errors = [], []
    for label, st in wt.located_steps():
        if st.focus is None:
            continue
        f = _file_by_path(wt, st.file)
        if f is None:
            continue  # reported by check_file_refs
        lines = content_side(f).splitlines()
        want = st.focus.anchor.strip()
        idx = st.focus.start - 1
        if 0 <= idx < len(lines) and lines[idx].strip() == want:
            continue
        lo, hi = max(0, idx - DRIFT_WINDOW), min(len(lines), idx + DRIFT_WINDOW + 1)
        hits = [n for n in range(lo, hi) if lines[n].strip() == want]
        if len(hits) == 1:
            delta = hits[0] - idx
            st.focus.start += delta
            st.focus.end += delta
            warnings.append(
                f"{label}: anchor drift corrected by {delta:+d} "
                f"(focus now {st.focus.start}-{st.focus.end})")
        elif not hits:
            errors.append(
                f"{label}: anchor {want!r} not found within "
                f"±{DRIFT_WINDOW} lines of {st.file}:{st.focus.start}")
        else:
            candidates = ", ".join(str(h + 1) for h in hits)
            errors.append(
                f"{label}: anchor {want!r} is ambiguous in {st.file}; "
                f"candidate lines: {candidates}. Choose a more distinctive focus start.")
    return warnings, errors


def check_focus_ranges(wt: Walkthrough) -> list[str]:
    errors = []
    for label, st in wt.located_steps():
        if st.focus is None:
            continue
        f = _file_by_path(wt, st.file)
        if f is None:
            continue
        n = len(content_side(f).splitlines())
        if st.focus.end > n:
            errors.append(
                f"{label}: focus.end ({st.focus.end}) exceeds "
                f"line count of {st.file} ({n})")
    return errors


def check_zoom_span(wt: Walkthrough) -> list[str]:
    errors = []
    for label, st in wt.located_steps():
        if st.action != "zoom" or st.focus is None:
            continue
        span = st.focus.end - st.focus.start + 1
        if span > MAX_ZOOM_SPAN:
            errors.append(
                f"{label}: zoom focus spans {span} lines "
                f"({st.focus.start}-{st.focus.end}), over the {MAX_ZOOM_SPAN}-line "
                f"zoom limit. Narrow it to the lines that matter, or use 'show'.")
    return errors


def check_uncovered_files(wt: Walkthrough) -> list[str]:
    shown = {st.file for st in wt.steps() if st.file is not None}
    return [
        f"files[{j}] '{f.path}' is shown by no step. Show it, name it in the "
        f"incidental step's narration, or move it to meta.skipped."
        for j, f in enumerate(wt.files) if f.path not in shown
    ]


def check_bookends(wt: Walkthrough) -> list[str]:
    errors = []
    last = len(wt.parts) - 1
    for i, part in enumerate(wt.parts):
        for j, st in enumerate(part.steps):
            if st.action == "overview" and not (i == 0 and len(part.steps) == 1):
                errors.append(
                    f"parts[{i}].steps[{j}] ({st.id}): action 'overview' is only "
                    f"allowed as the single step of the first part")
            if st.action == "closing" and not (i == last and len(part.steps) == 1):
                errors.append(
                    f"parts[{i}].steps[{j}] ({st.id}): action 'closing' is only "
                    f"allowed as the single step of the last part")
    for i, action in ((0, "overview"), (last, "closing")):
        if i < 0:
            continue
        steps = wt.parts[i].steps
        if len(steps) != 1 or steps[0].action != action:
            errors.append(
                f"parts[{i}] must hold exactly one step, with action '{action}'")
    return errors


def check_narration_budget(wt: Walkthrough) -> list[str]:
    """Warn on steps that will overrun the per-step ceiling once spoken.

    Narration is written before any audio exists, so the word count is the only
    signal available at validate time — and the one the author can act on.
    """
    warnings = []
    for label, st in wt.located_steps():
        words = len(st.narration.split())
        est_ms = words * MS_PER_WORD
        if est_ms <= STEP_BUDGET_MS:
            continue
        warnings.append(
            f"{label}: narration is {words} words, about "
            f"{est_ms / 1000:.0f}s spoken, over the {STEP_BUDGET_MS // 1000}s "
            f"step ceiling ({STEP_BUDGET_MS // MS_PER_WORD} words). Cut it "
            f"or split it into two steps.")
    return warnings


def default_budget_s(wt: Walkthrough) -> float:
    changed = wt.meta.stats.added + wt.meta.stats.removed
    return float(min(BUDGET_MAX_S, max(BUDGET_MIN_S, changed * BUDGET_S_PER_CHANGED_LINE)))


def check_total_budget(wt: Walkthrough, budget_s: float) -> list[str]:
    """Warn when the whole narration will overrun the walkthrough's budget."""
    located = wt.located_steps()
    counts = [len(st.narration.split()) for _, st in located]
    words = sum(counts)
    est_ms = words * MS_PER_WORD
    if est_ms <= budget_s * 1000:
        return []
    i = counts.index(max(counts))
    # Ceil the estimate and floor the budget so an overrun never prints as a tie.
    return [
        f"narration totals {words} words, about {math.ceil(est_ms / 1000)}s spoken, "
        f"over the {math.floor(budget_s)}s budget ({int(budget_s * 1000 // MS_PER_WORD)} "
        f"words). Merge repetitive steps or cut narration; the longest is "
        f"{located[i][0]}, {counts[i]} words."]
