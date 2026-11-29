#!/usr/bin/env bash
# One-time install of the walkthrough CLI and renderer into a version-keyed data
# dir outside the plugin. Safe to rerun; --force rebuilds; --kokoro adds the
# local Kokoro narrator.
set -euo pipefail
PLUGIN_ROOT=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../../.." && pwd)
# shellcheck source=../../../bin/_paths.sh
. "$PLUGIN_ROOT/bin/_paths.sh"
WRAPPER=$PLUGIN_ROOT/bin/walkthrough

force=0
kokoro=0
for arg in "$@"; do
  case "$arg" in
    --force) force=1 ;;
    --kokoro) kokoro=1 ;;
    *) echo "usage: setup.sh [--force] [--kokoro]" >&2; exit 2 ;;
  esac
done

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

# The extra pulls in onnxruntime, so it is opt-in — but once an install has it,
# a rebuild keeps it without being asked again.
had_kokoro=0
if [ -f "$WT_DATA/.kokoro" ]; then had_kokoro=1; kokoro=1; fi
cli=$PLUGIN_ROOT/cli
if [ "$kokoro" = 1 ]; then cli="$cli[kokoro]"; fi

if [ -f "$WT_DATA/.ok" ] && [ "$force" = 0 ]; then
  if [ "$kokoro" = 1 ] && [ "$had_kokoro" = 0 ]; then
    echo "Adding the Kokoro narrator to walkthrough v$WT_VERSION at $WT_DATA"
    "$WT_DATA/venv/bin/python" -m pip install --quiet "$cli"
    touch "$WT_DATA/.kokoro"
  else
    echo "walkthrough v$WT_VERSION already set up at $WT_DATA"
  fi
else
  echo "Installing walkthrough v$WT_VERSION into $WT_DATA"
  mkdir -p "$WT_DATA_ROOT"
  tmp=$WT_DATA.tmp-$$
  trap 'rm -rf "$tmp"' EXIT
  "$PY" -m venv "$tmp/venv"
  "$tmp/venv/bin/python" -m pip install --quiet "$cli"
  if [ "$kokoro" = 1 ]; then touch "$tmp/.kokoro"; fi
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

    TTS_PROVIDER=elevenlabs        # elevenlabs | openai | kokoro | fake
    TTS_API_KEY=...                # or ELEVENLABS_API_KEY / OPENAI_API_KEY
    # optional overrides (defaults: eleven_multilingual_v2, George):
    # TTS_MODEL=eleven_multilingual_v2
    # TTS_VOICE_ID=JBFqnCBsd6RMkjVDRZzb

EOF
if [ "$kokoro" = 1 ]; then
  cat <<'EOF'
Or narrate locally with Kokoro, which needs no key. Download kokoro-v1.0.onnx
and voices-v1.0.bin from https://github.com/thewh1teagle/kokoro-onnx/releases
and use these lines instead:

    TTS_PROVIDER=kokoro
    KOKORO_MODEL_PATH=/path/to/kokoro-v1.0.onnx
    KOKORO_VOICES_PATH=/path/to/voices-v1.0.bin

EOF
else
  echo "To narrate locally with no key instead, rerun this script with --kokoro."
  echo
fi

for dir in "$WT_DATA_ROOT"/*/; do
  [ -d "$dir" ] || continue
  [ "${dir%/}" = "$WT_DATA" ] && continue
  echo "old install (safe to delete): $(du -sh "$dir" | cut -f1)  ${dir%/}"
done

echo "walkthrough v$WT_VERSION ready: $WRAPPER"
