import json
import os
import subprocess
import wave
from tempfile import TemporaryDirectory

import numpy as np

from .speech import FPS, RATE, narration
from .topics import plan
from .visual import H, W, frame


def encode(topic, scenes, frames, audio, tmp, preset):
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(FPS),
        "-i",
        "pipe:0",
        "-i",
        str(audio),
        "-c:v",
        "libx264",
        "-threads",
        "4",
        "-preset",
        preset,
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "96k",
        "-movflags",
        "+faststart",
        str(tmp),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        try:
            for i, (scene, count) in enumerate(zip(scenes, frames, strict=True)):
                for j in range(count):
                    proc.stdin.write(frame(topic, scene, i, j / (count - 1)).tobytes())
            proc.stdin.close()
            if proc.wait(timeout=45):
                raise RuntimeError("FFmpeg encode failed")
        finally:
            if proc.poll() is None:
                proc.kill()


def inspect_video(path, frames):
    def run(cmd):
        return subprocess.check_output(cmd, timeout=60)

    streams = json.loads(
        run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)])
    )["streams"]
    video, audio = sorted(streams, key=lambda s: s["codec_type"], reverse=True)
    if (video["codec_name"], audio["codec_name"], video["width"], video["height"]) != (
        "h264",
        "aac",
        W,
        H,
    ):
        raise ValueError("Wrong streams")
    length = float(video["duration"])
    drift = abs(length - float(audio["duration"]))
    if (
        drift > 0.25
        or abs(length - sum(frames) / FPS) > 0.06
        or not 25 <= length <= 45
        or path.stat().st_size > 5_000_000
    ):
        raise ValueError("Duration, sync or size outside budget")
    decode = ["ffmpeg", "-v", "error", "-xerror", "-i", str(path)]
    raw = run(
        decode
        + ["-vf", "fps=4,scale=160:90", "-pix_fmt", "gray", "-f", "rawvideo", "-"]
    )
    images = (
        np.frombuffer(raw, dtype=np.uint8)
        .reshape(-1, 90, 160)[:, 24:71, 10:150]
        .astype(float)
    )
    pcm = np.frombuffer(
        run(decode + ["-ac", "1", "-ar", "8000", "-f", "s16le", "-"]), dtype="<i2"
    )
    if len(images) < length * 4 - 1 or len(pcm) < (length - 0.15) * 8000:
        raise ValueError("Truncated decode")
    start = 0
    for count in frames:
        end = start + count / FPS
        clip = images[round(start * 4) : round(end * 4)]
        if (
            clip.std(axis=(1, 2)).max() < 10
            or np.abs(clip - clip[0]).mean(axis=(1, 2)).max() < 0.15
        ):
            raise ValueError("Blank or frozen scene")
        if pcm[round(start * 8000) : round(end * 8000)].std() < 100:
            raise ValueError("Silent scene")
        start = end
    return dict(
        duration=length,
        av_drift_ms=round(drift * 1000),
        bytes=path.stat().st_size,
        frames=frames,
    )


def generate(topic, dest, stage):
    warnings = []
    stage("planning")
    scenes = plan(topic, warnings)
    stage("narrating")
    samples, frames, provider = narration(scenes, warnings)
    with TemporaryDirectory(dir=dest.parent) as folder:
        audio = os.path.join(folder, "voice.wav")
        with wave.open(audio, "wb") as f:
            f.setparams((1, 2, RATE, 0, "NONE", "NONE"))
            f.writeframes(samples.astype("<i2").tobytes())
        tmp = dest.parent / os.path.basename(folder) / "preview.mp4"
        for attempt, preset in enumerate(("veryfast", "medium"), 1):
            stage("rendering", attempt)
            try:
                encode(topic, scenes, frames, audio, tmp, preset)
                stage("validating", attempt)
                report = inspect_video(tmp, frames)
                break
            except (
                RuntimeError,
                ValueError,
                subprocess.SubprocessError,
                BrokenPipeError,
            ):
                if attempt == 2:
                    raise
                warnings.append("ENCODE_RETRY")
                stage("retrying", attempt)
        os.replace(tmp, dest)
    return dict(**report, provider=provider, warnings=warnings, opening=scenes[0].title)
