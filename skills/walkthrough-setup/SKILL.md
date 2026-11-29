---
name: walkthrough-setup
description: One-time setup for the walkthrough plugin — installs the walkthrough CLI (Python) and its video renderer (Node) outside the plugin directory. Use when the walkthrough skill reports it is not set up, after installing or updating the walkthrough plugin, or when the user asks to set up or repair walkthrough.
---

# Set up walkthrough

Run the bundled setup script and report what it printed.

1. Run `bash <this skill's directory>/scripts/setup.sh`. It needs Python ≥ 3.11,
   Node.js ≥ 18 and network access for pip and npm. It takes a few minutes on the first run, and
   a rerun with nothing to do returns at once. Pass `--force` only when the user
   asks to rebuild a broken install. Pass `--kokoro` only when the user asks for
   local narration or Kokoro: it adds the local narrator to the install, and an
   install that has it keeps it on later runs.
2. Show the user the script's output. On success the last line starts with
   `walkthrough v<version> ready` — report it and the `.env` instructions above
   it. Exit 4 names a missing tool and the version it needs. Any other non-zero exit is
   a pip or npm failure; report its last lines.
3. Do not create, read or edit `.env`, and do not run `narrate` or any other
   command that calls a paid API. The user creates `.env` themselves.
