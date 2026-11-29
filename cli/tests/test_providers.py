import base64
import json
import sys
import threading
import time
import types
from pathlib import Path

import httpx
import pytest

from walkthrough.narrator.base import MissingKeyError, RateLimited
from walkthrough.narrator.elevenlabs import ElevenLabsNarrator
from walkthrough.narrator.kokoro import KokoroNarrator
from walkthrough.narrator.openai import OpenAINarrator


class FakeResponse:
    def __init__(self, json_data=None, content=b"", status_code=200, text="",
                 headers=None):
        self._json, self.content = json_data, content
        self.status_code, self.text = status_code, text
        self.headers = headers or {}
        self.is_success = 200 <= status_code < 300

    def json(self):
        return self._json


def test_elevenlabs_decodes_audio_and_exact_duration(tmp_path, monkeypatch):
    payload = {
        "audio_base64": base64.b64encode(b"MP3DATA").decode(),
        "alignment": {
            "characters": ["h", "i"],
            "character_start_times_seconds": [0.0, 0.5],
            "character_end_times_seconds": [0.5, 1.42],
        },
    }
    seen = {}

    def fake_post(url, **kwargs):
        seen["url"], seen["kwargs"] = url, kwargs
        return FakeResponse(json_data=payload)

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setenv("TTS_VOICE_ID", "voice123")
    n = ElevenLabsNarrator(api_key="k")
    out = tmp_path / "c01.mp3"
    clip = n.synthesize("hi", out, previous_text="before.", next_text="after.")
    assert "voice123/with-timestamps" in seen["url"]
    assert seen["kwargs"]["headers"]["xi-api-key"] == "k"
    body = seen["kwargs"]["json"]
    assert body["previous_text"] == "before." and body["next_text"] == "after."
    assert body["voice_settings"] == {"stability": 0.5, "similarity_boost": 0.75,
                                      "style": 0.3}
    assert out.read_bytes() == b"MP3DATA"
    assert clip.duration_ms == 1420
    words = json.loads((tmp_path / "c01.words.json").read_text())
    assert words["characters"] == ["h", "i"]


def test_elevenlabs_defaults_to_george_and_multilingual(monkeypatch):
    monkeypatch.delenv("TTS_VOICE_ID", raising=False)
    monkeypatch.delenv("TTS_MODEL", raising=False)
    n = ElevenLabsNarrator(api_key="k")
    assert n.voice_id == "JBFqnCBsd6RMkjVDRZzb"  # George, the skill's narrative voice
    assert n.model == "eleven_multilingual_v2"


def test_elevenlabs_omits_empty_stitch_context(tmp_path, monkeypatch):
    payload = {
        "audio_base64": base64.b64encode(b"X").decode(),
        "alignment": {"characters": ["x"], "character_start_times_seconds": [0.0],
                      "character_end_times_seconds": [0.2]},
    }
    seen = {}

    def fake_post(url, **kwargs):
        seen["kwargs"] = kwargs
        return FakeResponse(json_data=payload)

    monkeypatch.setattr(httpx, "post", fake_post)
    ElevenLabsNarrator(api_key="k").synthesize("x", tmp_path / "c.mp3")
    body = seen["kwargs"]["json"]
    assert "previous_text" not in body and "next_text" not in body


def test_provider_429_surfaces_as_rate_limited(tmp_path, monkeypatch):
    """Both narrators must classify a 429 rather than raising a bare HTTP error,
    or narrate cannot tell 'slow down' from 'this request is wrong'."""
    def fake_post(url, **kwargs):
        return FakeResponse(status_code=429, text="too many concurrent requests",
                            headers={"retry-after": "3"})

    monkeypatch.setattr(httpx, "post", fake_post)
    for narrator in (ElevenLabsNarrator(api_key="k"), OpenAINarrator(api_key="k")):
        with pytest.raises(RateLimited) as e:
            narrator.synthesize("hi", tmp_path / "c.mp3")
        assert e.value.retry_after == 3.0
        assert "too many concurrent requests" in str(e.value)


def test_openai_duration_via_mutagen(tmp_path, monkeypatch):
    def fake_post(url, **kwargs):
        return FakeResponse(content=b"ID3MP3BYTES")

    monkeypatch.setattr(httpx, "post", fake_post)

    class FakeMP3:
        def __init__(self, path):
            self.info = type("I", (), {"length": 2.5})()

    import walkthrough.narrator.openai as mod
    monkeypatch.setattr(mod, "MP3", FakeMP3)

    n = OpenAINarrator(api_key="k")
    clip = n.synthesize("hello there", tmp_path / "c01.mp3")
    assert (tmp_path / "c01.mp3").read_bytes() == b"ID3MP3BYTES"
    assert clip.duration_ms == 2500


# --- kokoro (local) ---

@pytest.fixture
def kokoro(tmp_path, monkeypatch):
    """Model paths in the environment and a stand-in kokoro_onnx module, so no
    test loads the real 325 MB model. Returns the stand-in class; `.last` is
    the instance the narrator built."""
    pytest.importorskip("soundfile")  # the real encoder, from the kokoro extra
    import numpy as np

    class StubKokoro:
        last = None

        def __init__(self, model_path, voices_path):
            self.paths = (model_path, voices_path)
            self.calls = []
            self.active = self.peak = 0
            StubKokoro.last = self

        def get_voices(self):
            return ["af_heart", "am_michael"]

        def create(self, text, voice, speed, lang):
            self.calls.append({"text": text, "voice": voice, "speed": speed,
                               "lang": lang})
            self.active += 1
            self.peak = max(self.peak, self.active)
            time.sleep(0.05)  # long enough for an unserialized call to overlap
            self.active -= 1
            return np.zeros(36000, dtype=np.float32), 24000  # 1.5 s

    module = types.ModuleType("kokoro_onnx")
    module.Kokoro = StubKokoro
    monkeypatch.setitem(sys.modules, "kokoro_onnx", module)
    for var, name in (("KOKORO_MODEL_PATH", "kokoro-v1.0.onnx"),
                      ("KOKORO_VOICES_PATH", "voices-v1.0.bin")):
        (tmp_path / name).write_bytes(b"")
        monkeypatch.setenv(var, str(tmp_path / name))
    monkeypatch.delenv("TTS_VOICE_ID", raising=False)
    return StubKokoro


def test_kokoro_writes_a_real_mp3_with_duration_from_the_sample_count(
        kokoro, tmp_path, monkeypatch):
    from mutagen.mp3 import MP3

    monkeypatch.setenv("TTS_VOICE_ID", "am_michael")
    out = tmp_path / "c01.mp3"
    clip = KokoroNarrator().synthesize("hello there", out,
                                       previous_text="before.", next_text="after.")
    assert kokoro.last.calls == [{"text": "hello there", "voice": "am_michael",
                                  "speed": 1.0, "lang": "en-us"}]
    assert clip.path == out and clip.duration_ms == 1500
    # mutagen refuses anything that is not MPEG audio, so this proves the format.
    assert abs(MP3(out).info.length * 1000 - 1500) < 100


def test_kokoro_defaults_to_af_heart_and_names_the_model_after_its_file(
        kokoro, tmp_path, monkeypatch):
    monkeypatch.setenv("TTS_MODEL", "eleven_multilingual_v2")  # left from a cloud setup
    n = KokoroNarrator()
    assert (n.provider, n.model, n.voice_id) == ("kokoro", "kokoro-v1.0", "af_heart")
    assert kokoro.last.paths == (str(tmp_path / "kokoro-v1.0.onnx"),
                                 str(tmp_path / "voices-v1.0.bin"))


@pytest.mark.parametrize("var", ["KOKORO_MODEL_PATH", "KOKORO_VOICES_PATH"])
def test_kokoro_names_the_unset_path_variable(kokoro, monkeypatch, var):
    monkeypatch.delenv(var)
    with pytest.raises(MissingKeyError) as e:
        KokoroNarrator()
    assert e.value.var_name == var


def test_kokoro_names_a_missing_file_and_where_to_download_it(kokoro, tmp_path):
    (tmp_path / "voices-v1.0.bin").unlink()
    with pytest.raises(ValueError) as e:
        KokoroNarrator()
    assert str(tmp_path / "voices-v1.0.bin") in str(e.value)
    assert "github.com/thewh1teagle/kokoro-onnx/releases" in str(e.value)


def test_kokoro_reports_model_files_that_do_not_load(kokoro, tmp_path, monkeypatch):
    def refuse(self, model_path, voices_path):
        raise RuntimeError("INVALID_PROTOBUF : Load model failed")

    monkeypatch.setattr(kokoro, "__init__", refuse)
    with pytest.raises(ValueError) as e:
        KokoroNarrator()
    assert "INVALID_PROTOBUF" in str(e.value)
    assert str(tmp_path / "kokoro-v1.0.onnx") in str(e.value)
    assert str(tmp_path / "voices-v1.0.bin") in str(e.value)


def test_kokoro_rejects_an_unknown_voice_before_any_chapter(kokoro, monkeypatch):
    monkeypatch.setenv("TTS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb")  # an ElevenLabs id
    with pytest.raises(ValueError) as e:
        KokoroNarrator()
    assert "JBFqnCBsd6RMkjVDRZzb" in str(e.value)
    assert kokoro.last.calls == []


def test_kokoro_without_the_extra_names_the_install_command(kokoro, monkeypatch):
    monkeypatch.setitem(sys.modules, "kokoro_onnx", None)  # import now fails
    with pytest.raises(ValueError) as e:
        KokoroNarrator()
    assert "pip install -e '.[kokoro]'" in str(e.value)
    assert "setup.sh --kokoro" in str(e.value)  # the fix for a plugin install


def test_kokoro_import_failure_keeps_the_real_reason(kokoro, monkeypatch):
    # Installed but broken: the module is there, the name is not.
    monkeypatch.setitem(sys.modules, "kokoro_onnx", types.ModuleType("kokoro_onnx"))
    with pytest.raises(ValueError) as e:
        KokoroNarrator()
    assert "cannot import name 'Kokoro'" in str(e.value)
    assert isinstance(e.value.__cause__, ImportError)


def test_kokoro_reports_a_soundfile_that_cannot_load_its_library(kokoro, monkeypatch):
    import builtins
    real_import = builtins.__import__

    def without_libsndfile(name, *args, **kwargs):
        if name == "soundfile":
            raise OSError("sndfile library not found")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_libsndfile)
    with pytest.raises(ValueError) as e:
        KokoroNarrator()
    assert "sndfile library not found" in str(e.value)
    assert "pip install -e '.[kokoro]'" in str(e.value)


def test_kokoro_synthesizes_one_clip_at_a_time(kokoro, tmp_path):
    n = KokoroNarrator()
    threads = [threading.Thread(target=n.synthesize,
                                args=("hi", tmp_path / f"c{i}.mp3"))
               for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(kokoro.last.calls) == 2
    assert kokoro.last.peak == 1
