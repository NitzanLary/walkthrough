"""Local narrator: Kokoro through kokoro-onnx on CPU. No key, no network call.
kokoro_onnx and soundfile come from the optional `kokoro` extra, so they are
imported in the constructor and the CLI starts without them."""
from __future__ import annotations

import os
import threading
from pathlib import Path

from .base import Clip, MissingKeyError

DEFAULT_VOICE = "af_heart"
RELEASES_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases"


def _model_file(var: str) -> Path:
    value = os.environ.get(var)
    if not value:
        raise MissingKeyError(var)
    path = Path(value).expanduser()
    if not path.is_file():
        raise ValueError(f"{var}: no file at {path} — download the Kokoro "
                         f"model files from {RELEASES_URL}")
    return path


class KokoroNarrator:
    provider = "kokoro"

    def __init__(self):
        model_path = _model_file("KOKORO_MODEL_PATH")
        voices_path = _model_file("KOKORO_VOICES_PATH")
        try:
            import soundfile
            from kokoro_onnx import Kokoro
        except (ImportError, OSError) as e:
            # The import's own message stays in: "not installed" and "installed
            # but broken" need different fixes. OSError is soundfile failing to
            # load the libsndfile library.
            raise ValueError(
                f"TTS_PROVIDER=kokoro could not import the kokoro extra ({e}) — "
                f"install it with `pip install -e '.[kokoro]'` in cli/, or with "
                f"`setup.sh --kokoro` for a plugin install") from e
        self._soundfile = soundfile
        # Loaded here, not on first use: a bad file or voice then fails once,
        # before narrate's retry loop can repeat it for every chapter.
        try:
            self._kokoro = Kokoro(str(model_path), str(voices_path))
            voices = self._kokoro.get_voices()
        except Exception as e:
            raise ValueError(
                f"could not load the Kokoro model files — check KOKORO_MODEL_PATH "
                f"({model_path}) and KOKORO_VOICES_PATH ({voices_path}): {e}") from e
        self.model = model_path.stem
        self.voice_id = os.environ.get("TTS_VOICE_ID", DEFAULT_VOICE)
        if self.voice_id not in voices:
            raise ValueError(f"TTS_VOICE_ID {self.voice_id!r} is not one of the "
                             f"{len(voices)} voices in {voices_path}")
        # kokoro-onnx's thread safety is unverified, so -j never overlaps calls.
        self._lock = threading.Lock()

    def synthesize(self, text: str, out: Path,
                   previous_text: str = "", next_text: str = "") -> Clip:
        # Kokoro has no request stitching; context args are accepted for
        # protocol compatibility and ignored.
        with self._lock:
            samples, sample_rate = self._kokoro.create(
                text, voice=self.voice_id, speed=1.0, lang="en-us")
        self._soundfile.write(out, samples, sample_rate, format="MP3")
        return Clip(path=out,
                    duration_ms=round(len(samples) / sample_rate * 1000))
