import logging
import os
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np

RATE = 22050
FPS = 24


@lru_cache(maxsize=1)
def voice():
    from piper_tts import PiperVoice

    return PiperVoice.load(
        Path(os.getenv("CHEM_VOICE", "models/en_US-lessac-medium.onnx"))
    )


def piper(text):
    chunks = list(voice().synthesize(text))
    if not chunks or any(c.sample_rate != RATE for c in chunks):
        raise ValueError("Invalid voice rate")
    return np.concatenate(
        [np.frombuffer(c.audio_int16_bytes, dtype="<i2") for c in chunks]
    )


def flite(text):
    # Only trusted, fixed English narration from topics.py reaches this filter.
    return np.frombuffer(
        subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"flite=text='{text}':voice=slt",
                "-ar",
                str(RATE),
                "-f",
                "s16le",
                "-",
            ],
            timeout=15,
        ),
        dtype="<i2",
    )


def check_audio(samples):
    if not RATE < len(samples) < RATE * 16:
        raise ValueError("Invalid clip length")
    x = samples.astype(float) / 32768
    if np.std(x) < 0.004 or np.mean(abs(x) > 0.999) > 0.02:
        raise ValueError("Silent or clipped speech")


def narration(scenes, warnings):
    for provider in [piper, flite]:
        try:
            clips = []
            frames = []
            for scene in scenes:
                x = provider(scene.narration)
                check_audio(x)
                # Whole groups of four frames give integral sample boundaries at 22.05 kHz.
                count = int(np.ceil((len(x) / RATE + 0.55) * FPS / 4)) * 4
                lead = int(0.15 * RATE)
                clips.append(np.pad(x, (lead, count * RATE // FPS - len(x) - lead)))
                frames.append(count)
            if not 25 <= sum(frames) / FPS <= 45:
                raise ValueError("Outside lesson duration budget")
            return np.concatenate(clips), frames, provider.__name__
        except Exception as exc:
            logging.warning("Speech provider failed: %s", exc)
            if provider == flite:
                raise RuntimeError("No usable narration") from exc
            warnings.append("SPEECH_FALLBACK")
