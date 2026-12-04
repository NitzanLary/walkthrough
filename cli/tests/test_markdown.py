from pathlib import Path

from walkthrough.markdown import render_markdown

from test_validate import filled_plan

GOLDEN = Path(__file__).parent / "golden" / "walkthrough.md"


def test_markdown_matches_golden():
    assert render_markdown(filled_plan()) == GOLDEN.read_text()


def test_deleted_file_excerpt_comes_from_before():
    wt = filled_plan()
    wt.files[0].status = "deleted"
    wt.files[0].before, wt.files[0].after = wt.files[0].after, ""
    out = render_markdown(wt)
    assert "def greet(name):" in out


def test_markdown_headings_number_parts_and_steps():
    out = render_markdown(filled_plan())
    assert "## 2. greet" in out
    assert "### 2.1 · zoom · greet.py:4-5" in out
    assert "### 1.1\n" in out
