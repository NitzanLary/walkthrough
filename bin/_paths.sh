# shellcheck shell=bash
# Sourced by bin/walkthrough and skills/walkthrough-setup/scripts/setup.sh so both
# agree on where an install lives. Requires PLUGIN_ROOT.
WT_VERSION=$(sed -n 's/^[[:space:]]*"version":[[:space:]]*"\([^"]*\)".*/\1/p' \
  "$PLUGIN_ROOT/.claude-plugin/plugin.json" | head -n 1 || true)
if [ -z "$WT_VERSION" ]; then
  echo "walkthrough: cannot read version from $PLUGIN_ROOT/.claude-plugin/plugin.json" >&2
  exit 4
fi
WT_DATA_ROOT=${WALKTHROUGH_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/walkthrough}
WT_DATA=$WT_DATA_ROOT/$WT_VERSION
