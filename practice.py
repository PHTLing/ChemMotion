"""Local rehearsal: check dependencies, launch an isolated API, run the demo and stop."""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

from app.speech import voice
from app.visual import font


def main():
    for binary in ("ffmpeg", "ffprobe"):
        if not shutil.which(binary):
            raise SystemExit(f"Add {binary} to PATH first")
    font(24, True)
    font(24, False)
    try:
        voice()
    except Exception as exc:
        print(f"Piper unavailable ({exc}). Checking secondary voice.")
        if b"flite" not in subprocess.check_output(
            ["ffmpeg", "-hide_banner", "-filters"]
        ):
            raise SystemExit("Install the Piper voice as described in README.md")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory() as root:
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--no-access-log",
            ],
            env=dict(os.environ, CHEM_DATA=root),
        )
        try:
            for _ in range(150):
                if server.poll() is not None:
                    raise SystemExit("Server startup failed")
                try:
                    if httpx.get(
                        url + "/health", trust_env=False, timeout=1
                    ).is_success:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.2)
            else:
                raise SystemExit("API did not become ready")
            subprocess.run(
                [sys.executable, "demo.py", "--url", url, *sys.argv[1:]], check=True
            )
        finally:
            if server.poll() is None:
                server.terminate()
            try:
                server.wait(timeout=30)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
    if "--out" not in sys.argv:
        print("Videos in", Path("data/demo").resolve())


if __name__ == "__main__":
    main()
