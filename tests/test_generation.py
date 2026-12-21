import hashlib
import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import httpx
import numpy as np
import pytest

from app import media, speech, topics, visual


@pytest.mark.parametrize("topic", topics.TOPICS)
def test_scene_contract(topic):
    lesson = topics.TOPICS[topic]
    assert topics.INDEX[topics.normalize(lesson.query.upper())] == topic
    with pytest.raises(ValueError):
        topics.validate_plan(topic, lesson.scenes[::-1])
    for i, scene in enumerate(lesson.scenes):
        a, b = [
            np.asarray(visual.frame(topic, scene, i, t))[190:570].astype(float)
            for t in (0.02, 0.89)
        ]
        assert b.std() > 10 and abs(a - b).mean() > 0.15


def test_science():
    assert visual.ratio(3, 4) == 10 and visual.ratio(3, 5) == 100
    original = topics.TOPICS["ph"].scenes
    with pytest.raises(ValueError):
        topics.validate_plan(
            "ph",
            (
                *original[:-1],
                original[-1].model_copy(
                    update={"narration": "Two steps mean twice as much."}
                ),
            ),
        )


@pytest.mark.parametrize(
    "error", [httpx.ReadTimeout("timeout"), ValueError("invalid json")]
)
def test_optional_planner_fallback(monkeypatch, error):
    monkeypatch.setenv("CHEM_OLLAMA", "qwen3:4b")
    post = Mock(side_effect=error)
    monkeypatch.setattr(httpx, "post", post)
    warnings = []
    assert topics.plan("ph", warnings) == topics.TOPICS["ph"].scenes
    assert post.call_count == 2 and warnings == ["PLANNER_FALLBACK"]


def test_forbid_unreviewed_opening(monkeypatch):
    monkeypatch.setenv("CHEM_OLLAMA", "fake")
    post = Mock()
    monkeypatch.setattr(httpx, "post", post)
    post.return_value.json.return_value = {
        "response": '{"opening":"direct","narration":"unsafe"}'
    }
    warnings = []
    topics.plan("ph", warnings)
    assert warnings
    post.return_value.json.return_value = {"response": '{"opening":"direct"}'}
    assert topics.plan("ph", [])[0].title == "Acidity and the pH scale"


def test_audio_and_sync(monkeypatch):
    silent = lambda text: np.zeros(speech.RATE * 6, dtype=np.int16)

    def alternate(text):
        return np.tile(np.array([-800, 800], dtype=np.int16), speech.RATE * 3)

    monkeypatch.setattr(speech, "piper", silent)
    monkeypatch.setattr(speech, "flite", alternate)
    warnings = []
    clips, frames, _ = speech.narration(topics.TOPICS["ph"].scenes, warnings)
    assert warnings == ["SPEECH_FALLBACK"]
    assert len(clips) * speech.FPS == sum(frames) * speech.RATE
    monkeypatch.setattr(speech, "flite", lambda text: silent(text))
    with pytest.raises(RuntimeError):
        speech.narration(topics.TOPICS["ph"].scenes, [])


def test_media_never_publishes_failed_attempt(tmp_path, monkeypatch):
    monkeypatch.delenv("CHEM_OLLAMA", raising=False)
    monkeypatch.setattr(
        media, "narration", lambda *a: (np.zeros(200), [150] * 5, "stub")
    )

    def encode(*args):
        args[-2].write_bytes(b"partial")

    monkeypatch.setattr(media, "encode", encode)
    check = Mock(side_effect=ValueError("blank scene"))
    monkeypatch.setattr(media, "inspect_video", check)
    dest = tmp_path / "final.mp4"
    with pytest.raises(ValueError):
        media.generate("ph", dest, lambda *a: None)
    assert not dest.exists() and not list(tmp_path.iterdir()) and check.call_count == 2


def test_corrupt_file(tmp_path):
    p = tmp_path / "bad.mp4"
    p.write_bytes(b"corrupt")
    with pytest.raises(subprocess.CalledProcessError):
        media.inspect_video(p, [150] * 5)


@pytest.mark.parametrize("fault", ["black", "frozen", "silent", "drift"])
def test_bad_media(tmp_path, fault):
    p = tmp_path / "fault.mp4"
    source = {"black": "color", "frozen": "smptebars"}.get(fault, "testsrc2")
    sound = "anullsrc" if fault == "silent" else "sine"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            source + "=size=1280x720:rate=4:duration=26",
            "-f",
            "lavfi",
            "-i",
            sound + "=duration=" + ("24" if fault == "drift" else "26"),
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "38",
            "-threads",
            "2",
            "-c:a",
            "aac",
            str(p),
        ],
        check=True,
    )
    with pytest.raises(ValueError, match="Silent|Blank|Duration"):
        media.inspect_video(p, [124, 124, 124, 124, 128])


def test_demo_artifacts():
    root = Path("samples")
    if not (root / "queries.json").exists():
        pytest.skip("Generate samples first")
    rows = json.loads((root / "queries.json").read_text())
    assert {r["query"] for r in rows} == {l.query for l in topics.TOPICS.values()}
    for r in rows:
        path = root / r["file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == r["sha256"]
        media.inspect_video(path, r["frames"])


def test_loopback_ignores_environment_proxy(monkeypatch):
    monkeypatch.setenv("CHEM_OLLAMA", "test")
    post = Mock(side_effect=httpx.ConnectError("offline"))
    monkeypatch.setattr(httpx, "post", post)
    topics.plan("ph", [])
    assert post.call_args.kwargs["trust_env"] is False
