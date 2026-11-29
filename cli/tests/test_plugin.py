"""Plugin packaging: manifests, skill frontmatter, the bin/walkthrough wrapper
and setup.sh preflight. Nothing here installs packages or uses the network."""
import json
import os
import re
import shutil
import subprocess
import sys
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


def test_plugin_component_paths_start_with_dot_slash():
    plugin = json.loads((REPO / ".claude-plugin" / "plugin.json").read_text())
    for key in ("skills", "agents", "commands", "hooks", "mcpServers", "lspServers"):
        if key not in plugin:
            continue
        value = plugin[key]
        paths = [value] if isinstance(value, str) else value
        for path in paths:
            if isinstance(path, str):
                assert path.startswith("./"), f"{key}: {path!r} must start with ./"
    assert (REPO / "skills").is_dir()


WRAPPER = REPO / "bin" / "walkthrough"


def script_env(tmp_path: Path, **extra: str) -> dict[str, str]:
    """Isolated env: temp HOME and data root, no inherited WALKTHROUGH_RENDERER."""
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path),
           "WALKTHROUGH_HOME": str(tmp_path / "data"), "TTS_PROVIDER": "fake"}
    env.update(extra)
    return env


def fake_install(tmp_path: Path) -> Path:
    """A finished DATA dir whose venv python records its argv and renderer env."""
    data = tmp_path / "data" / plugin_version()
    python = data / "venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text(
        "#!/usr/bin/env bash\n"
        'here=$(dirname "$0")\n'
        'printf "%s\\n" "$@" > "$here/argv"\n'
        'printf "%s" "$WALKTHROUGH_RENDERER" > "$here/renderer"\n')
    python.chmod(0o755)
    (data / ".ok").touch()
    return data


def test_wrapper_without_setup_exits_4_with_hint(tmp_path):
    res = subprocess.run([str(WRAPPER), "--help"], capture_output=True, text=True,
                         env=script_env(tmp_path))
    assert res.returncode == 4
    assert f"not set up for plugin v{plugin_version()}" in res.stderr
    assert "walkthrough-setup" in res.stderr


def test_wrapper_runs_installed_cli_with_installed_renderer(tmp_path):
    data = fake_install(tmp_path)
    res = subprocess.run([str(WRAPPER), "validate", "two words"], capture_output=True,
                         text=True, env=script_env(tmp_path))
    assert res.returncode == 0, res.stderr
    bindir = data / "venv" / "bin"
    assert (bindir / "argv").read_text().splitlines() == [
        "-P", "-m", "walkthrough", "validate", "two words"]
    assert (bindir / "renderer").read_text() == str(data / "renderer")


def test_wrapper_keeps_a_preset_renderer(tmp_path):
    data = fake_install(tmp_path)
    subprocess.run([str(WRAPPER), "view"], check=True,
                   env=script_env(tmp_path, WALKTHROUGH_RENDERER="/dev/renderer"))
    assert (data / "venv" / "bin" / "renderer").read_text() == "/dev/renderer"


def test_wrapper_works_through_a_symlink(tmp_path):
    data = fake_install(tmp_path)
    link = tmp_path / "localbin" / "walkthrough"
    link.parent.mkdir()
    link.symlink_to(WRAPPER)
    subprocess.run([str(link), "markdown"], check=True, env=script_env(tmp_path))
    assert (data / "venv" / "bin" / "argv").read_text().splitlines() == [
        "-P", "-m", "walkthrough", "markdown"]


def test_wrapper_exits_4_when_plugin_version_unreadable(tmp_path):
    bindir = tmp_path / "plugin" / "bin"
    bindir.mkdir(parents=True)
    for name in ("walkthrough", "_paths.sh"):
        shutil.copy2(REPO / "bin" / name, bindir / name)
    res = subprocess.run([str(bindir / "walkthrough"), "--help"], capture_output=True,
                         text=True, env=script_env(tmp_path))
    assert res.returncode == 4
    assert "cannot read version" in res.stderr


SETUP = REPO / "skills" / "walkthrough-setup" / "scripts" / "setup.sh"


def test_every_skill_has_frontmatter_matching_its_directory():
    skills = sorted((REPO / "skills").glob("*/SKILL.md"))
    assert {p.parent.name for p in skills} == {"walkthrough", "walkthrough-setup"}
    for path in skills:
        m = re.match(r"---\n(.*?)\n---\n", path.read_text(), re.S)
        assert m, f"{path} has no frontmatter"
        fields = dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)
        assert fields["name"].strip() == path.parent.name
        assert fields["description"].strip()


def test_setup_without_node_exits_4_before_creating_anything(tmp_path):
    # PATH holds only what setup.sh needs up to its Node check — no node, no npm.
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in ("readlink", "dirname", "sed", "head"):
        (tools / name).symlink_to(shutil.which(name))
    (tools / "python3").symlink_to(sys.executable)
    env = script_env(tmp_path, PATH=str(tools))
    res = subprocess.run([shutil.which("bash"), str(SETUP)], capture_output=True,
                         text=True, env=env)
    assert res.returncode == 4, res.stderr
    assert "Node.js >= 18" in res.stderr
    assert not (tmp_path / "data").exists()


def test_setup_without_usable_python_exits_4(tmp_path):
    # python3 exists but is unusable (stands in for one lacking venv/ensurepip).
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in ("readlink", "dirname", "sed", "head"):
        (tools / name).symlink_to(shutil.which(name))
    bash = shutil.which("bash")
    stub = tools / "python3"
    stub.write_text(f"#!{bash}\nexit 1\n")
    stub.chmod(0o755)
    env = script_env(tmp_path, PATH=str(tools))
    res = subprocess.run([bash, str(SETUP)], capture_output=True, text=True, env=env)
    assert res.returncode == 4, res.stderr
    assert "Python >= 3.11" in res.stderr
    assert not (tmp_path / "data").exists()


def stub_toolchain(tmp_path: Path) -> tuple[dict[str, str], Path]:
    """PATH led by stand-ins for python3, node and npm, so setup.sh runs to the
    end without installing anything. Returns the env and the log of the pip
    and npm calls it made."""
    tools = tmp_path / "tools"
    tools.mkdir()
    bash = shutil.which("bash")
    # Passes the preflight; `-m venv DIR` leaves a copy of itself as DIR's python.
    (tools / "python3").write_text(
        f"#!{bash}\n"
        'case "$1 ${2:-}" in\n'
        '  "-c "*) exit 0 ;;\n'
        '  "-m venv") mkdir -p "$3/bin" && cp "$0" "$3/bin/python" ;;\n'
        '  *) echo "python $*" >> "$CALLS" ;;\n'
        "esac\n")
    (tools / "node").write_text(f"#!{bash}\nexit 0\n")
    (tools / "npm").write_text(f'#!{bash}\necho "npm $*" >> "$CALLS"\n')
    for name in ("python3", "node", "npm"):
        (tools / name).chmod(0o755)
    calls = tmp_path / "calls"
    env = script_env(tmp_path, PATH=f"{tools}:{os.environ['PATH']}", CALLS=str(calls))
    return env, calls


def test_setup_installs_kokoro_only_on_request_and_keeps_it_on_a_rebuild(tmp_path):
    env, calls = stub_toolchain(tmp_path)
    plain = f"python -m pip install --quiet {REPO}/cli"
    extra = f"{plain}[kokoro]"

    def run(*flags: str) -> list[str]:
        res = subprocess.run([shutil.which("bash"), str(SETUP), *flags],
                             capture_output=True, text=True, env=env)
        assert res.returncode == 0, res.stderr
        return [c for c in calls.read_text().splitlines() if " pip " in c or c.startswith("npm")]

    assert run() == [plain, "npm ci --no-audit --no-fund"]
    # An existing install gains the extra in place: no second npm ci.
    assert run("--kokoro") == [plain, "npm ci --no-audit --no-fund", extra]
    assert run() == [plain, "npm ci --no-audit --no-fund", extra]  # nothing left to do
    assert run("--force")[-2:] == [extra, "npm ci --no-audit --no-fund"]


def test_setup_rejects_an_unknown_flag_and_names_the_real_ones(tmp_path):
    res = subprocess.run([shutil.which("bash"), str(SETUP), "--kokoro", "--bogus"],
                         capture_output=True, text=True, env=script_env(tmp_path))
    assert res.returncode == 2
    assert "--force" in res.stderr and "--kokoro" in res.stderr
    assert not (tmp_path / "data").exists()
