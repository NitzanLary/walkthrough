---
name: walkthrough-setup
description: One-time setup for the walkthrough plugin — installs the walkthrough CLI (Python) and its video renderer (Node) outside the plugin directory, and on request the local Kokoro narrator. Use when the walkthrough skill reports it is not set up, after installing or updating the walkthrough plugin, when the user asks to set up or repair walkthrough, when setup failed for lack of disk space or a quota or the user wants the install in another directory, when the user wants local or offline narration with Kokoro (TTS_PROVIDER=kokoro), or when narrate reports it could not import the kokoro extra.
---

# Set up walkthrough

Run the bundled setup script and report what it printed.

1. Choose the flags, then run `bash <this skill's directory>/scripts/setup.sh [flags]`:
   - **No flag** is the default. It installs the CLI and the renderer, for
     narration through a cloud provider.
   - **`--kokoro`** when the user wants local narration, names Kokoro or
     `TTS_PROVIDER=kokoro`, or `narrate` failed with "could not import the
     kokoro extra". It installs the local narrator as well. On an install that
     already exists it adds the narrator in place, so do not add `--force`.
     An install that has the narrator keeps it on every later run.
   - **`--force`** only when the user asks to rebuild a broken install.
   - **`--prefix DIR`** when the user names the directory to install into.
     The script records it, so later runs and the `walkthrough` command find
     the install with no flag and no environment variable.

   The script needs Python ≥ 3.11, Node.js 18 or ≥ 20, network access for pip
   and npm, and about 520 MB of disk in 26,000 files (about 700 MB with
   `--kokoro`). Without `--prefix` that goes under
   `~/.local/share/walkthrough`. The first run takes about a minute, and a
   rerun with nothing to do returns in seconds.
2. Show the user the script's output; it is short. On success the last line
   starts with `walkthrough v<version> ready` — report it and the `.env`
   instructions above it. With `--kokoro` those instructions include the
   Kokoro lines; tell the user that the script never downloads the two model
   files they name, and that `walkthrough narrate --check` proves the files
   and the voice once `.env` points at them.

   On a failure, the exit status says what happened:
   - **1** — an install step failed. The script names the step, prints the
     last lines of its log and the log's path, and leaves nothing behind.
     If the message names disk space or a quota, your next action is to ask
     the user which directory has room, then rerun with `--prefix` and the
     directory they give. The directory always comes from the user.
   - **2** — the flags are wrong, or `--prefix` conflicts with a
     `WALKTHROUGH_HOME` that is already set. Relay the message.
   - **4** — a tool is missing (the message names it and the version it
     needs), or the installed CLI or renderer did not start.
3. Do not create, read or edit `.env`, and do not run `narrate` or any other
   command that calls a paid API. The user creates `.env` themselves.
