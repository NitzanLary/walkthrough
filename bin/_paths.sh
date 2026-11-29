# shellcheck shell=bash
# Sourced by bin/walkthrough and skills/walkthrough-setup/scripts/setup.sh so both
# agree on where an install lives. Requires PLUGIN_ROOT.
WT_VERSION=$(sed -n 's/^[[:space:]]*"version":[[:space:]]*"\([^"]*\)".*/\1/p' \
  "$PLUGIN_ROOT/.claude-plugin/plugin.json" | head -n 1 || true)
if [ -z "$WT_VERSION" ]; then
  echo "walkthrough: cannot read version from $PLUGIN_ROOT/.claude-plugin/plugin.json" >&2
  exit 4
fi
# Where installs live: WALKTHROUGH_HOME, else the directory `setup.sh --prefix`
# recorded in WT_HOME_FILE, else the XDG data dir.
WT_HOME_FILE=${XDG_CONFIG_HOME:-$HOME/.config}/walkthrough/home
WT_DATA_ROOT=${WALKTHROUGH_HOME:-}
if [ -z "$WT_DATA_ROOT" ] && [ -f "$WT_HOME_FILE" ]; then
  IFS= read -r WT_DATA_ROOT < "$WT_HOME_FILE" || true
fi
if [ -z "$WT_DATA_ROOT" ]; then
  WT_DATA_ROOT=${XDG_DATA_HOME:-$HOME/.local/share}/walkthrough
fi
WT_DATA=$WT_DATA_ROOT/$WT_VERSION
