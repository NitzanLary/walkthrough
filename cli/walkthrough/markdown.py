"""Render the validated plan as an ordered markdown walkthrough — the zero-
dependency reading arm for the day-3 ordering gate and the evaluation."""
from __future__ import annotations

from .schema import Walkthrough
from .validate import content_side, _file_by_path


def render_markdown(wt: Walkthrough) -> str:
    m = wt.meta
    parts = [
        f"# {m.title}", "", m.summary, "",
        f"`{m.base}...{m.head}` — {m.stats.files} files, "
        f"+{m.stats.added} −{m.stats.removed}", "",
    ]
    for n, part in enumerate(wt.parts, 1):
        parts += [f"## {n}. {part.title}", ""]
        for k, st in enumerate(part.steps, 1):
            if st.focus is None:
                parts += [f"### {n}.{k}", "", st.narration, ""]
                continue
            f = _file_by_path(wt, st.file)
            lines = content_side(f).splitlines()
            excerpt = lines[st.focus.start - 1: st.focus.end]
            parts += [f"### {n}.{k} · {st.action} · "
                      f"{st.file}:{st.focus.start}-{st.focus.end}", "",
                      st.narration, "",
                      f"```{f.language or ''}", *excerpt, "```", ""]
    return "\n".join(parts).rstrip("\n") + "\n"
