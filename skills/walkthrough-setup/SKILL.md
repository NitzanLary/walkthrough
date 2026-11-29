---
name: walkthrough-setup
description: One-time setup for the walkthrough plugin — installs the walkthrough CLI (Python) and its video renderer (Node) outside the plugin directory, and on request the local Kokoro narrator. Use when the walkthrough skill reports it is not set up, after installing or updating the walkthrough plugin, when the user asks to set up or repair walkthrough, when the user wants local or offline narration with Kokoro (TTS_PROVIDER=kokoro), or when narrate reports it could not import the kokoro extra.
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

   The script needs Python ≥ 3.11, Node.js ≥ 18 and network access for pip and
   npm. It takes a few minutes on the first run, and a rerun with nothing to do
   returns at once.
2. Show the user the script's output. On success the last line starts with
   `walkthrough v<version> ready` — report it and the `.env` instructions above
   it. With `--kokoro` those instructions include the Kokoro lines; tell the
   user that the script never downloads the two model files they name, and
   that `walkthrough narrate --check` proves the files and the voice once
   `.env` points at them. Exit 4 names a missing tool and the version it
   needs. Any other non-zero exit is a pip or npm failure; report its last
   lines.
3. Do not create, read or edit `.env`, and do not run `narrate` or any other
   command that calls a paid API. The user creates `.env` themselves.
