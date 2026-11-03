#!/usr/bin/env bash
# One-time install of the walkthrough CLI and renderer into a version-keyed data
# dir outside the plugin. Safe to rerun; --force rebuilds.
set -euo pipefail
PLUGIN_ROOT=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../../.." && pwd)
# shellcheck source=../../../bin/_paths.sh
. "$PLUGIN_ROOT/bin/_paths.sh"
WRAPPER=$PLUGIN_ROOT/bin/walkthrough

force=0
case "${1:-}" in
  "") ;;
  --force) force=1 ;;
  *) echo "usage: setup.sh [--force]" >&2; exit 2 ;;
esac

die() { echo "walkthrough-setup: $*" >&2; exit 4; }

PY=
for candidate in python3 python3.13 python3.12 python3.11; do
  if command -v "$candidate" >/dev/null 2>&1 &&
     "$candidate" -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
    PY=$(command -v "$candidate")
    break
  fi
done
[ -n "$PY" ] || die "Python >= 3.11 with the venv module not found (tried python3, python3.13, python3.12, python3.11; on Debian/Ubuntu install python3-venv)"
command -v node >/dev/null 2>&1 || die "Node.js >= 18 not found on PATH"
node -e 'process.exit(Number(process.versions.node.split(".")[0]) < 18 ? 1 : 0)' ||
  die "Node.js >= 18 required, found $(node --version)"
command -v npm >/dev/null 2>&1 || die "npm not found on PATH (it ships with Node.js >= 18)"

if [ -f "$WT_DATA/.ok" ] && [ "$force" = 0 ]; then
  echo "walkthrough v$WT_VERSION already set up at $WT_DATA"
else
  echo "Installing walkthrough v$WT_VERSION into $WT_DATA"
  mkdir -p "$WT_DATA_ROOT"
  tmp=$WT_DATA.tmp-$$
  trap 'rm -rf "$tmp"' EXIT
  "$PY" -m venv "$tmp/venv"
  "$tmp/venv/bin/python" -m pip install --quiet "$PLUGIN_ROOT/cli"
  mkdir -p "$tmp/renderer"
  tar -C "$PLUGIN_ROOT/renderer" \
      --exclude=./node_modules --exclude=./out \
      --exclude=./public/walkthrough.json --exclude=./public/audio \
      -cf - . | tar -C "$tmp/renderer" -xf -
  (cd "$tmp/renderer" && npm ci --no-audit --no-fund)
  touch "$tmp/.ok"
  rm -rf "$WT_DATA"
  mv "$tmp" "$WT_DATA"
  trap - EXIT
fi

link=$HOME/.local/bin/walkthrough
mkdir -p "$(dirname "$link")"
if [ -e "$link" ] && [ ! -L "$link" ]; then
  echo "warning: $link exists and is not a symlink; leaving it alone (the skills call $WRAPPER directly)" >&2
else
  ln -sfn "$WRAPPER" "$link" || echo "warning: could not link $link; the skills call $WRAPPER directly" >&2
fi
case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;
  *) echo "note: ~/.local/bin is not on PATH; add it to run 'walkthrough' from a shell" ;;
esac

"$WRAPPER" --help >/dev/null || die "smoke check failed: $WRAPPER --help"

cat <<'EOF'

Narration needs a TTS key. Create .env in the repo you review:

    TTS_PROVIDER=elevenlabs        # elevenlabs | openai | fake
    TTS_API_KEY=...                # or ELEVENLABS_API_KEY / OPENAI_API_KEY
    # optional overrides (defaults: eleven_multilingual_v2, George):
    # TTS_MODEL=eleven_multilingual_v2
    # TTS_VOICE_ID=JBFqnCBsd6RMkjVDRZzb
EOF

for dir in "$WT_DATA_ROOT"/*/; do
  [ -d "$dir" ] || continue
  [ "${dir%/}" = "$WT_DATA" ] && continue
  echo "old install (safe to delete): $(du -sh "$dir" | cut -f1)  ${dir%/}"
done

echo "walkthrough v$WT_VERSION ready: $WRAPPER"
