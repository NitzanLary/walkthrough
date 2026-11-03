"""Plugin packaging: manifests, skill frontmatter, the bin/walkthrough wrapper
and setup.sh preflight. Nothing here installs packages or uses the network."""
import json
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def plugin_version() -> str:
    return json.loads((REPO / ".claude-plugin" / "plugin.json").read_text())["version"]


def test_plugin_version_matches_cli_version():
    pyproject = tomllib.loads((REPO / "cli" / "pyproject.toml").read_text())
    assert plugin_version() == pyproject["project"]["version"]


def test_marketplace_points_at_this_repo():
    market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text())
    plugin = json.loads((REPO / ".claude-plugin" / "plugin.json").read_text())
    [entry] = market["plugins"]
    assert entry["name"] == plugin["name"] == market["name"] == "walkthrough"
    assert (REPO / entry["source"] / "skills").is_dir()
