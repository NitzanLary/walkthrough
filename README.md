# walkthrough

Narrated code walkthroughs planned by the coding agent that wrote the change.

## Install

Install the plugin, then run its setup skill once.

Claude Code:

    /plugin marketplace add NitzanLary/walkthrough
    /plugin install walkthrough@walkthrough

GitHub Copilot CLI:

    copilot plugin marketplace add NitzanLary/walkthrough
    copilot plugin install walkthrough@walkthrough

Then ask the agent to run the `walkthrough-setup` skill (or run
`skills/walkthrough-setup/scripts/setup.sh` from the plugin directory). It needs
Python ≥ 3.11 with the `venv` module (`python3-venv` on Debian/Ubuntu),
Node.js 18 or ≥ 20 with npm, and about 520 MB of disk in 26,000 files (about
700 MB with the Kokoro narrator). It
installs the CLI and renderer under
`${XDG_DATA_HOME:-~/.local/share}/walkthrough/<version>/` and links
`~/.local/bin/walkthrough`. Rerun it after updating the plugin.

If your home directory is small or has a quota, install somewhere else:

    skills/walkthrough-setup/scripts/setup.sh --prefix /path/with/room

Setup records that directory in `~/.config/walkthrough/home`, so the
`walkthrough` command finds the install with nothing to export.
`$WALKTHROUGH_HOME`, when set, wins over both that file and the default. Setup
keeps pip's and npm's download caches out of your home directory too.

If you previously copied `skills/walkthrough/` into a repo's `.claude/skills/`,
delete that copy: a project-level skill with the same name shadows the plugin's.

Create `.env` in the repo you review:

    TTS_PROVIDER=elevenlabs        # elevenlabs | openai | kokoro | fake
    TTS_API_KEY=...                # or ELEVENLABS_API_KEY / OPENAI_API_KEY
    # optional overrides (defaults: eleven_multilingual_v2, George):
    # TTS_MODEL=eleven_multilingual_v2
    # TTS_VOICE_ID=JBFqnCBsd6RMkjVDRZzb

It is read from the working directory, then the repository root — wherever the
CLI itself is installed. `--env-file PATH` overrides both; anything already
exported in the shell wins over all of them.

To narrate locally instead, with no key, no network call and no bill, use
[Kokoro](https://github.com/thewh1teagle/kokoro-onnx). It is an optional part
of the install, because it pulls in onnxruntime. Add it by running setup with
`--kokoro` (ask the agent to run `walkthrough-setup` with Kokoro, or from the
plugin directory):

    skills/walkthrough-setup/scripts/setup.sh --kokoro

An install that has it keeps it when setup rebuilds.

Download `kokoro-v1.0.onnx` and `voices-v1.0.bin` from its
[releases page](https://github.com/thewh1teagle/kokoro-onnx/releases) — the CLI
never downloads them — and point `.env` at both:

    TTS_PROVIDER=kokoro
    KOKORO_MODEL_PATH=/path/to/kokoro-v1.0.onnx
    KOKORO_VOICES_PATH=/path/to/voices-v1.0.bin
    # TTS_VOICE_ID=af_heart        # optional: any voice in the voices file

`TTS_API_KEY` and `TTS_MODEL` are ignored. A `TTS_VOICE_ID` left over from
another provider is not: remove it or set a Kokoro voice. `narrate --check`
loads the model and synthesizes one sample, which proves both files and the
voice.

### Development

Working on walkthrough itself, use the checkout directly:

    cd cli && pip install -e .         # add '.[kokoro]' for the local narrator
    cd renderer && npm install

`plugin.json`'s `version` is the release version; keep `cli/pyproject.toml` equal
to it (a test enforces this). Bumping it makes users rerun setup.

The skills always run the installed copy, so after editing `cli/` or `renderer/` rerun `skills/walkthrough-setup/scripts/setup.sh --force` to see the change in a skill run.

## Use

    # inside the agent, ideally the session that built the feature
    /walkthrough:walkthrough --base main

    # later, from a shell
    walkthrough render             # → .walkthrough/out.mp4

Before narrating, the skill has a fresh subagent read the walkthrough blind,
then fixes or rules on each finding. The record lands in
`.walkthrough/review/findings.md`, and the hand-off lists every call the agent
made on your behalf. A plan that still fails `validate` after three fix
attempts is never narrated; the hand-off reports its errors instead.

Commands: `validate [--budget SECONDS]` · `markdown` ·
`narrate [--dry-run] [--check] [--no-cache] [-j N]` ·
`view` · `studio` · `render [--out PATH]` · `clean`.
Exit codes: 0 ok, 2 validation failure, 3 provider error, 4 environment
problem (tooling missing, or another render already holds the output path).

`validate` checks the plan against the schema and the recorded SHAs, corrects
small anchor drift, and rejects a `zoom` over 15 lines and any focus over 30
lines. It warns, still exiting 0, when a step's narration runs past 26 s (60
words), when the whole narration runs past the budget (`--budget`, default
`clamp((added + removed) × 0.9, 90, 900)` seconds from `meta.stats`), and when
a file in `files[]` is shown by no step.

0.2.0 uses schema v2: a walkthrough is a story of parts, each made of camera
steps. `validate` rejects a v1 `walkthrough.json` with "walkthrough.json is
schema version 1; regenerate it with /walkthrough:walkthrough".

`narrate --dry-run` prints the provider, model, voice, step and character
counts, cache hits and estimated narration length without calling the API;
`narrate --check` synthesizes one short sample to prove the key, model and voice
work. A run then reports one line per step and a summary splitting cached,
synthesized, retried and failed clips.

`narrate` synthesizes 2 steps at a time; a 429 from the provider drops the
run to one at a time and honors `Retry-After` rather than failing the step.
Kokoro synthesizes one step at a time whatever `-j` says.
Each finished step is checkpointed into `walkthrough.json`, so an interrupted
or partly failed run keeps what landed and the rerun pays only for the rest.
`render` writes to a temp file and moves it into place only on success, so a
failed or interrupted render leaves the previous MP4 intact.

The player page is keyboard-operable and captioned, and respects
`prefers-reduced-motion`. Shortcuts are listed on the page itself; see
`renderer/ACCESSIBILITY.md` for the manual keyboard and screen-reader tests.

Artifacts land in `./.walkthrough/` (add it to your repo's ignores).
Audio is cached at `~/.cache/walkthrough/audio/` keyed by provider, model,
voice, and the narration text with its stitch context — reruns pay only for
changed narration (a step also re-synthesizes when a neighbor's text
changes, since request stitching makes its audio depend on them).
