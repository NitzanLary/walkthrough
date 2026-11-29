#!/usr/bin/env bash
# One-time install of the walkthrough CLI and renderer into a version-keyed data
# dir outside the plugin. Safe to rerun; see usage() for the flags.
set -euo pipefail
PLUGIN_ROOT=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../../.." && pwd)
WRAPPER=$PLUGIN_ROOT/bin/walkthrough
# Measured on a fresh install; the renderer's node_modules is nearly all of it.
SIZE="about 520 MB in 26,000 files"

usage() {
  cat <<EOF
usage: setup.sh [--prefix DIR] [--kokoro] [--force]

  --prefix DIR  install under DIR and remember it, for a home directory that is
                small or has a quota (an install is $SIZE)
  --kokoro      also install the local Kokoro narrator (about 180 MB more)
  --force       rebuild an install that already exists

The install goes to \$WALKTHROUGH_HOME if that is set, else to the directory a
previous --prefix recorded in ~/.config/walkthrough/home, else to
~/.local/share/walkthrough.
EOF
}

force=0
kokoro=0
prefix=
while [ $# -gt 0 ]; do
  case "$1" in
    --force) force=1 ;;
    --kokoro) kokoro=1 ;;
    --prefix) [ $# -ge 2 ] || { usage >&2; exit 2; }; prefix=$2; shift ;;
    --prefix=*) prefix=${1#--prefix=} ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
  shift
done

if [ -n "$prefix" ]; then
  case "$prefix" in /*) ;; *) prefix=$PWD/$prefix ;; esac
  if [ -n "${WALKTHROUGH_HOME:-}" ] && [ "$WALKTHROUGH_HOME" != "$prefix" ]; then
    echo "walkthrough-setup: --prefix $prefix conflicts with WALKTHROUGH_HOME=$WALKTHROUGH_HOME, which the walkthrough command would follow instead; unset one of them" >&2
    exit 2
  fi
  export WALKTHROUGH_HOME=$prefix
fi
# shellcheck source=../../../bin/_paths.sh
. "$PLUGIN_ROOT/bin/_paths.sh"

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
node_version=$(node --version)
node_major=${node_version#v}
node_major=${node_major%%.*}
[ "$node_major" -ge 18 ] 2>/dev/null || die "Node.js >= 18 required, found $node_version"
command -v npm >/dev/null 2>&1 || die "npm not found on PATH (it ships with Node.js >= 18)"
if [ "$node_major" = 19 ]; then
  echo "note: Node $node_version is outside the lines the renderer's packages support (18, or 20 and later) and is untested"
fi

# pip and npm write here, not to the terminal: a failed npm ci can print
# megabytes. A failed run keeps the log and shows its tail.
log=$(mktemp "${TMPDIR:-/tmp}/walkthrough-setup.XXXXXX")
tmp=
made_root=0
done_ok=0
cleanup() {
  if [ -n "$tmp" ]; then rm -rf "$tmp"; fi
  if [ "$done_ok" = 1 ]; then
    rm -f "$log"
  elif [ "$made_root" = 1 ]; then
    rmdir "$WT_DATA_ROOT" 2>/dev/null || true
  fi
}
trap cleanup EXIT

# step LABEL COMMAND...: run one install step with its output in the log.
step() {
  local label=$1 status=0
  shift
  "$@" >>"$log" 2>&1 || status=$?
  [ "$status" = 0 ] && return 0
  {
    echo "walkthrough-setup: $label failed (exit $status) while installing into $WT_DATA_ROOT"
    echo "--- last lines of $log (warnings left out)"
    grep -v '^npm WARN' "$log" | tail -n 15 || true
    echo "---"
    if grep -qE -e '-122|EDQUOT|ENOSPC|No space left|quota exceeded' "$log"; then
      echo "That directory's disk is full or over quota (an install needs $SIZE)."
    else
      echo "If the cause is disk space or a quota (an install needs $SIZE):"
    fi
    echo "Rerun with --prefix DIR to install on a disk with room; $aftermath."
  } >&2
  exit 1
}
aftermath="no partial install was left behind"

# `step` runs these with errexit off, so each chains its commands with &&.
copy_renderer() {
  mkdir -p "$tmp/renderer" &&
    tar -C "$PLUGIN_ROOT/renderer" \
        --exclude=./node_modules --exclude=./out \
        --exclude=./public/walkthrough.json --exclude=./public/audio \
        -cf - . | tar -C "$tmp/renderer" -xf -
}
# Test-only packages stay out: they are a tenth of the size and want a newer Node.
# The download caches are throwaway so that nothing lands in a home directory
# that may be the reason for --prefix: about 120 MB otherwise.
npm_ci() (
  cd "$tmp/renderer" &&
    npm ci --omit=dev --no-audit --no-fund --loglevel=error --cache "$tmp/npm-cache" &&
    rm -rf "$tmp/npm-cache"
)
# pip builds cli/ in a subprocess that only the environment reaches, so the two
# settings are variables, not flags.
pip_install() {
  PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 "$1" -m pip install --quiet "$cli"
}

# The extra pulls in onnxruntime, so it is opt-in — but once an install has it,
# a rebuild keeps it without being asked again.
had_kokoro=0
if [ -f "$WT_DATA/.kokoro" ]; then had_kokoro=1; kokoro=1; fi
cli=$PLUGIN_ROOT/cli
if [ "$kokoro" = 1 ]; then cli="$cli[kokoro]"; fi

if [ -f "$WT_DATA/.ok" ] && [ "$force" = 0 ]; then
  if [ "$kokoro" = 1 ] && [ "$had_kokoro" = 0 ]; then
    echo "Adding the Kokoro narrator to walkthrough v$WT_VERSION at $WT_DATA"
    aftermath="the install at $WT_DATA is still there, without the narrator"
    step "pip install" pip_install "$WT_DATA/venv/bin/python"
    touch "$WT_DATA/.kokoro"
  else
    echo "walkthrough v$WT_VERSION already set up at $WT_DATA"
  fi
else
  echo "Installing walkthrough v$WT_VERSION into $(readlink -f "$WT_DATA_ROOT" 2>/dev/null || echo "$WT_DATA_ROOT")"
  echo "($SIZE; --prefix DIR installs somewhere else)"
  if [ ! -d "$WT_DATA_ROOT" ]; then made_root=1; fi
  mkdir -p "$WT_DATA_ROOT"
  tmp=$WT_DATA.tmp-$$
  step "creating the Python venv" "$PY" -m venv "$tmp/venv"
  step "pip install" pip_install "$tmp/venv/bin/python"
  if [ "$kokoro" = 1 ]; then touch "$tmp/.kokoro"; fi
  step "copying the renderer" copy_renderer
  step "npm ci" npm_ci
  touch "$tmp/.ok"
  rm -rf "$WT_DATA"
  mv "$tmp" "$WT_DATA"
  tmp=
fi

if [ -n "$prefix" ]; then
  { mkdir -p "$(dirname "$WT_HOME_FILE")" && printf '%s\n' "$prefix" > "$WT_HOME_FILE"; } 2>>"$log" ||
    die "the install at $prefix is complete, but $WT_HOME_FILE could not be written to record it; put WALKTHROUGH_HOME=$prefix in your shell startup file instead"
  echo "Recorded $prefix in $WT_HOME_FILE; the walkthrough command finds the install there."
fi

link=$HOME/.local/bin/walkthrough
if [ -e "$link" ] && [ ! -L "$link" ]; then
  echo "warning: $link exists and is not a symlink; leaving it alone (the skills call $WRAPPER directly)" >&2
elif ! { mkdir -p "$(dirname "$link")" && ln -sfn "$WRAPPER" "$link"; } 2>>"$log"; then
  echo "warning: could not link $link; the skills call $WRAPPER directly" >&2
fi
case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;
  *) echo "note: ~/.local/bin is not on PATH; add it to run 'walkthrough' from a shell" ;;
esac

"$WRAPPER" --help >/dev/null || die "smoke check failed: $WRAPPER --help"
# `--help` proves the CLI only; these prove the renderer's two entry points load
# on this Node. Neither starts a server or downloads a browser.
for tool in "vite --version" "remotion versions"; do
  # shellcheck disable=SC2086
  if ! (cd "$WT_DATA/renderer" && node_modules/.bin/$tool) >>"$log" 2>&1; then
    tail -n 15 "$log" >&2
    die "smoke check failed: the renderer's '$tool' does not run under Node $node_version (full log: $log)"
  fi
done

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
done_ok=1
