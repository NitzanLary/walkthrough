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
    and npm calls it made.

    Knobs, all environment variables: NODE_VERSION is what `node --version`
    prints; NPM_FAILS_WITH makes `npm ci` print a flood of warnings, then that
    error, and fail; RENDERER_EXIT is the exit status of the installed
    renderer's vite and remotion."""
    tools = tmp_path / "tools"
    tools.mkdir()
    (tmp_path / "tmp").mkdir()
    bash = shutil.which("bash")
    # Passes the preflight; `-m venv DIR` leaves a copy of itself as DIR's python.
    # Like the real tools, pip and npm cache downloads under HOME unless told not
    # to. pip builds cli/ in a subprocess that never sees --no-cache-dir, so, as
    # with the real one, only the environment variable keeps the cache away.
    (tools / "python3").write_text(
        f"#!{bash}\n"
        'case "$1 ${2:-}" in\n'
        '  "-c "*) exit 0 ;;\n'
        '  "-m venv") mkdir -p "$3/bin" && cp "$0" "$3/bin/python" ;;\n'
        '  *) echo "python $*" >> "$CALLS"\n'
        '     case " $* " in *" pip "*) [ -n "${PIP_NO_CACHE_DIR:-}" ] || mkdir -p "$HOME/.cache/pip" ;; esac ;;\n'
        "esac\n")
    (tools / "node").write_text(f"#!{bash}\n" 'echo "${NODE_VERSION:-v20.11.0}"\n')
    # A successful `npm ci` leaves the two entry points setup.sh smoke-checks.
    (tools / "npm").write_text(
        f"#!{bash}\n"
        'echo "npm $*" >> "$CALLS"\n'
        'cache=$HOME/.npm\n'
        'while [ $# -gt 0 ]; do\n'
        '  if [ "$1" = --cache ]; then cache=$2; fi\n'
        "  shift\n"
        "done\n"
        'mkdir -p "$cache/_cacache"\n'
        'if [ -n "${NPM_FAILS_WITH:-}" ]; then\n'
        '  for i in $(seq 400); do echo "npm WARN tar TAR_ENTRY_ERROR ENOENT $i"; done\n'
        '  echo "npm ERR! $NPM_FAILS_WITH"\n'
        "  exit 134\n"
        "fi\n"
        "mkdir -p node_modules/.bin\n"
        "for tool in vite remotion; do\n"
        f"  printf '#!{bash}\\nexit \"${{RENDERER_EXIT:-0}}\"\\n' > node_modules/.bin/$tool\n"
        "  chmod +x node_modules/.bin/$tool\n"
        "done\n")
    for name in ("python3", "node", "npm"):
        (tools / name).chmod(0o755)
    calls = tmp_path / "calls"
    env = script_env(tmp_path, PATH=f"{tools}:{os.environ['PATH']}", CALLS=str(calls),
                     TMPDIR=str(tmp_path / "tmp"))
    return env, calls


def run_setup(env: dict[str, str], *flags: str) -> subprocess.CompletedProcess:
    return subprocess.run([shutil.which("bash"), str(SETUP), *flags],
                          capture_output=True, text=True, env=env)


NPM_CI = "npm ci --omit=dev --no-audit --no-fund --loglevel=error --cache TMP/npm-cache"


def test_setup_installs_kokoro_only_on_request_and_keeps_it_on_a_rebuild(tmp_path):
    env, calls = stub_toolchain(tmp_path)
    plain = f"python -m pip install --quiet {REPO}/cli"
    extra = f"{plain}[kokoro]"
    build_dir = re.escape(f"{tmp_path}/data/{plugin_version()}.tmp-") + r"\d+"

    def run(*flags: str) -> list[str]:
        res = run_setup(env, *flags)
        assert res.returncode == 0, res.stderr
        return [re.sub(build_dir, "TMP", c) for c in calls.read_text().splitlines()
                if " pip " in c or c.startswith("npm")]

    # Test-only renderer packages are left out of an install.
    assert run() == [plain, NPM_CI]
    # An existing install gains the extra in place: no second npm ci.
    assert run("--kokoro") == [plain, NPM_CI, extra]
    assert run() == [plain, NPM_CI, extra]  # nothing left to do
    assert run("--force")[-2:] == [extra, NPM_CI]


def test_setup_rejects_an_unknown_flag_and_names_the_real_ones(tmp_path):
    res = run_setup(script_env(tmp_path), "--kokoro", "--bogus")
    assert res.returncode == 2
    for name in ("--force", "--kokoro", "--prefix", "WALKTHROUGH_HOME"):
        assert name in res.stderr
    assert not (tmp_path / "data").exists()


def test_setup_prefix_is_remembered_so_the_wrapper_needs_no_variable(tmp_path):
    env, calls = stub_toolchain(tmp_path)
    del env["WALKTHROUGH_HOME"]
    big = tmp_path / "big disk" / "wt"

    res = run_setup(env, "--prefix", str(big))

    assert res.returncode == 0, res.stderr
    assert (big / plugin_version() / ".ok").is_file()
    assert not (tmp_path / ".local" / "share" / "walkthrough").exists()
    assert list((tmp_path / "tmp").iterdir()) == []  # the install log of a good run
    calls.unlink()
    subprocess.run([str(WRAPPER), "validate"], check=True, env=env)
    assert calls.read_text().splitlines() == ["python -P -m walkthrough validate"]


def test_walkthrough_home_overrides_a_remembered_prefix(tmp_path):
    env, _ = stub_toolchain(tmp_path)
    del env["WALKTHROUGH_HOME"]
    assert run_setup(env, "--prefix", str(tmp_path / "big")).returncode == 0

    res = subprocess.run([str(WRAPPER), "validate"], capture_output=True, text=True,
                         env={**env, "WALKTHROUGH_HOME": str(tmp_path / "elsewhere")})

    assert res.returncode == 4
    assert "not set up" in res.stderr


def test_setup_refuses_a_prefix_that_walkthrough_home_would_override(tmp_path):
    env, _ = stub_toolchain(tmp_path)  # WALKTHROUGH_HOME is tmp_path/data

    res = run_setup(env, "--prefix", str(tmp_path / "big"))

    assert res.returncode == 2
    assert "WALKTHROUGH_HOME" in res.stderr
    assert not (tmp_path / "big").exists() and not (tmp_path / "data").exists()


def test_setup_keeps_pip_and_npm_download_caches_out_of_the_home_directory(tmp_path):
    env, _ = stub_toolchain(tmp_path)  # HOME is tmp_path

    assert run_setup(env).returncode == 0
    assert run_setup(env, "--kokoro").returncode == 0  # pip into the existing venv

    assert not (tmp_path / ".npm").exists() and not (tmp_path / ".cache").exists()
    install = tmp_path / "data" / plugin_version()
    assert sorted(p.name for p in install.iterdir()) == [".kokoro", ".ok", "renderer", "venv"]


def test_setup_succeeds_when_the_command_link_cannot_be_made(tmp_path):
    env, _ = stub_toolchain(tmp_path)
    (tmp_path / ".local").write_text("")  # a file where the directory must go

    res = run_setup(env)

    assert res.returncode == 0, res.stderr
    assert "could not link" in res.stderr
    assert f"walkthrough v{plugin_version()} ready" in res.stdout


def test_setup_says_what_to_do_when_the_prefix_cannot_be_recorded(tmp_path):
    env, _ = stub_toolchain(tmp_path)
    del env["WALKTHROUGH_HOME"]
    (tmp_path / ".config").write_text("")  # a file where the directory must go
    big = tmp_path / "big"

    res = run_setup(env, "--prefix", str(big))

    assert res.returncode == 4
    assert f"WALKTHROUGH_HOME={big}" in res.stderr


def test_setup_reports_a_failed_npm_install_briefly_and_leaves_nothing_behind(tmp_path):
    env, _ = stub_toolchain(tmp_path)
    del env["WALKTHROUGH_HOME"]
    big = tmp_path / "big"

    res = run_setup({**env, "NPM_FAILS_WITH": "registry timed out"}, "--prefix", str(big))

    assert res.returncode == 1
    assert len((res.stdout + res.stderr).splitlines()) < 40
    assert "npm ERR! registry timed out" in res.stderr  # the tail of the log
    assert "TAR_ENTRY_ERROR" not in res.stderr  # warnings stay in the log file
    assert "--prefix" in res.stderr
    [log] = (tmp_path / "tmp").iterdir()
    assert str(log) in res.stderr
    assert "TAR_ENTRY_ERROR ENOENT 1\n" in log.read_text()
    assert not big.exists()
    # A failed attempt must not redirect the wrapper to a directory with no install.
    assert not (tmp_path / ".config" / "walkthrough" / "home").exists()


def test_setup_names_the_quota_when_npm_dies_with_errno_122(tmp_path):
    env, _ = stub_toolchain(tmp_path)

    plain = run_setup({**env, "NPM_FAILS_WITH": "registry timed out"})
    quota = run_setup({**env, "NPM_FAILS_WITH": "Unknown system error -122, mkdir"})

    assert "over quota" in quota.stderr
    assert "over quota" not in plain.stderr


def test_setup_fails_when_a_renderer_entry_point_does_not_start(tmp_path):
    env, _ = stub_toolchain(tmp_path)

    res = run_setup({**env, "RENDERER_EXIT": "1"})

    assert res.returncode == 4
    assert "smoke check failed" in res.stderr and "renderer" in res.stderr


def test_setup_accepts_node_19_but_says_it_is_outside_the_supported_lines(tmp_path):
    env, _ = stub_toolchain(tmp_path)

    lts = run_setup({**env, "NODE_VERSION": "v20.11.0"}, "--force")
    odd = run_setup({**env, "NODE_VERSION": "v19.0.0"}, "--force")
    old = run_setup({**env, "NODE_VERSION": "v16.20.2"}, "--force")

    assert (lts.returncode, odd.returncode, old.returncode) == (0, 0, 4)
    assert "v19.0.0" in odd.stdout and "v20.11.0" not in lts.stdout
    assert "Node.js >= 18 required, found v16.20.2" in old.stderr
