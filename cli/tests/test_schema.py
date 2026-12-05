import json
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from walkthrough.schema import Walkthrough

REPO = Path(__file__).resolve().parents[2]


def make_plan(**overrides) -> dict:
    plan = {
        "version": 2,
        "meta": {
            "repo": "demo", "base": "main", "head": "feat/x",
            "base_sha": "a" * 40, "head_sha": "b" * 40,
            "title": "Add greeting", "summary": "Adds a greeting helper.",
            "stats": {"files": 1, "added": 4, "removed": 0},
            "skipped": [], "generated_at": "2026-08-21T00:00:00Z",
        },
        "files": [{"path": "greet.py", "language": "python", "status": "added",
                   "old_path": None, "before": None, "after": None}],
        "parts": [
            {"id": "p01", "title": "Overview", "steps": [
                {"id": "s01", "action": "overview", "file": None, "focus": None,
                 "narration": "Adds a greeting helper.", "audio": None}]},
            {"id": "p02", "title": "greet", "steps": [
                {"id": "s02", "action": "zoom", "file": "greet.py",
                 "focus": {"start": 1, "end": 2, "anchor": "def greet(name):"},
                 "narration": "The greet function formats a salutation.", "audio": None}]},
            {"id": "p03", "title": "Wrap-up", "steps": [
                {"id": "s03", "action": "closing", "file": None, "focus": None,
                 "narration": "Done.", "audio": None}]},
        ],
    }
    plan.update(overrides)
    return plan


def test_valid_agent_plan_loads_without_before_after_or_audio():
    wt = Walkthrough.model_validate(make_plan())
    assert wt.files[0].before is None
    assert wt.steps()[0].audio is None


def test_focus_span_over_30_rejected():
    p = make_plan()
    p["parts"][1]["steps"][0]["focus"] = {"start": 1, "end": 31, "anchor": "x"}
    with pytest.raises(ValidationError, match="30"):
        Walkthrough.model_validate(p)


def test_focus_span_30_accepted_31_names_the_fix():
    p = make_plan()
    p["parts"][1]["steps"][0]["action"] = "show"
    p["parts"][1]["steps"][0]["focus"] = {"start": 1, "end": 30, "anchor": "x"}
    Walkthrough.model_validate(p)

    p["parts"][1]["steps"][0]["focus"]["end"] = 31
    with pytest.raises(ValidationError, match="31 exceeds 30 lines.*scroll"):
        Walkthrough.model_validate(p)


def test_focus_end_before_start_rejected():
    p = make_plan()
    p["parts"][1]["steps"][0]["focus"] = {"start": 10, "end": 5, "anchor": "x"}
    with pytest.raises(ValidationError):
        Walkthrough.model_validate(p)


def test_zoom_without_focus_rejected():
    p = make_plan()
    p["parts"][1]["steps"][0]["focus"] = None
    with pytest.raises(ValidationError, match="focus"):
        Walkthrough.model_validate(p)


def test_overview_with_file_rejected():
    p = make_plan()
    p["parts"][0]["steps"][0]["file"] = "greet.py"
    with pytest.raises(ValidationError):
        Walkthrough.model_validate(p)


def test_renamed_requires_old_path():
    p = make_plan()
    p["files"][0]["status"] = "renamed"
    with pytest.raises(ValidationError, match="old_path"):
        Walkthrough.model_validate(p)


def test_duplicate_step_ids_rejected():
    p = make_plan()
    p["parts"][2]["steps"][0]["id"] = p["parts"][0]["steps"][0]["id"]
    with pytest.raises(ValidationError, match="duplicate step id 's01'"):
        Walkthrough.model_validate(p)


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


def test_duplicate_file_paths_rejected():
    p = make_plan()
    p["files"].append({"path": "greet.py", "language": "python", "status": "added",
                        "old_path": None, "before": None, "after": None})
    with pytest.raises(ValidationError, match="duplicate path 'greet.py'"):
        Walkthrough.model_validate(p)


def test_schema_json_in_sync_with_models():
    emitted = Walkthrough.model_json_schema()
    on_disk = json.loads((REPO / "skills/walkthrough/schema.json").read_text())
    assert emitted == on_disk


def test_small_example_is_schema_valid_agent_form():
    data = json.loads((REPO / "skills/walkthrough/examples/small.json").read_text())
    wt = Walkthrough.model_validate(data)
    assert all(f.before is None and f.after is None for f in wt.files)
    assert all(c.audio is None for c in wt.steps())
    assert wt.steps()[0].action == "overview"
    assert wt.steps()[-1].action == "closing"


def test_skill_md_points_only_at_files_that_exist():
    skill = REPO / "skills/walkthrough"
    text = (skill / "SKILL.md").read_text()
    refs = set(re.findall(r"`((?:examples|references)/[\w.-]+)`", text))
    assert {"examples/small.json", "references/listener-prompt.md",
            "references/triage.md"} <= refs
    assert [r for r in sorted(refs) if not (skill / r).exists()] == []


def test_skill_md_states_the_enforced_numbers():
    text = (REPO / "skills/walkthrough/SKILL.md").read_text()
    for number in ("0.9", "90, 900", "60 words", "15 lines", "30 lines"):
        assert number in text, number


def test_skill_md_states_the_story_rules():
    text = (REPO / "skills/walkthrough/SKILL.md").read_text()
    for phrase in ("Open each part with its hook", "says what is on screen",
                   "Every move gives its reason", "Link back to an earlier part",
                   "Explain a hard line by what it does for the program",
                   "State the idea before its name", "## Sample narration",
                   "running example", "follows from the one before by *but* or *so*",
                   "Write for the ear", "20 words or fewer"):
        assert phrase in text, phrase
