# ChemMotion

Request a short narrated chemistry animation over HTTP. FastAPI returns a job immediately. A single CPU worker builds five scenes, checks the encoded MP4 and makes the video available through the API. The sample clips are actual HTTP downloads. They are never served as fallback responses.

| Learner query | 720p video |
|---|---|
| How does the pH scale work? | [pH scale](samples/ph.mp4) |
| Why do atoms form covalent bonds? | [Covalent bonds](samples/covalent.mp4) |
| What is the difference between ionic and covalent bonding? | [Bond comparison](samples/bonding.mp4) |

[Inputs and checksums](samples/queries.json) · [Architecture](ARCHITECTURE.md) · [Nine HTTP runs](tests/run_results.json)

## Run locally

Use Python 3.12, FFmpeg with libx264 and AAC, ffprobe on PATH, and DejaVu Sans or Arial (regular and bold). First setup requires internet for Python packages and the [Piper voice](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/lessac/medium). No API key or GPU is needed. Run from the project root.

**Windows PowerShell** with the Python launcher and FFmpeg installed

```powershell
.\setup.ps1
```

This creates a virtual environment, installs dependencies, downloads the voice, runs tests and generates all three videos in data/demo. For subsequent runs use `.\.venv\Scripts\python.exe practice.py`. If script execution is restricted, use the manual steps below with `py -3.12 -m venv .venv` and replace each subsequent `python` with `.\.venv\Scripts\python.exe` instead of activating the environment.

**Linux / macOS** with system dependencies installed

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
mkdir -p models
python -m piper_tts.download_voices --download-dir models en_US-lessac-medium
python -m pytest -q
python practice.py
```

The rehearsal starts an isolated server on a free loopback port, downloads the three videos and stops. Use `python practice.py --runs 3 --out data/repeat` to retain measurements for nine generations and clips from the last round. Use a fresh output directory to preserve previous results.

## Persistent service

With the virtual environment active, run `python -m uvicorn app.main:app --workers 1`. Open [Swagger](http://127.0.0.1:8000/docs) or run `python demo.py` in another terminal. On PowerShell the following submits one request and retrieves the result.

```powershell
$base = 'http://127.0.0.1:8000'
$body = @{query='How does the pH scale work?'} | ConvertTo-Json
$j = Invoke-RestMethod "$base/jobs" -Method Post -ContentType 'application/json' -Body $body
do {
    Start-Sleep -Seconds 1
    $j = Invoke-RestMethod "$base$($j.status_url)"
    $j.stage
} while ($j.status -notin 'completed','failed')
if ($j.status -eq 'completed') {
    Invoke-WebRequest "$base$($j.video_url)" -OutFile ph.mp4
} else { $j.error }
```

| Endpoint | Behavior |
|---|---|
| POST /jobs | JSON query, 202 with id and status_url. Unsupported questions return 422. |
| GET /jobs?limit=50&offset=0 | Newest jobs first |
| GET /jobs/{id} | Status, stage, attempt, error, report and video_url. Unknown ID returns 404. |
| GET /jobs/{id}/video | Inline MP4, 409 until completed, 410 if removed |
| GET /health | Worker liveness and tool discovery |

## Verification

Run `python -m pytest -q` for API, recovery, malformed content, media fault injection and sample checksum/decode checks. Run the rehearsal for fresh inference. The Linux CPU rehearsal completed nine of nine jobs using Piper. Three queued jobs took 25.66–28.10 seconds per batch on the test host. These are small-sample observations. Voice timing and hardware vary.

If narration fails, check the ONNX file and adjacent .onnx.json under models. A build of FFmpeg with the optional flite filter can provide a secondary voice. For missing glyphs, install DejaVu Sans. A failed job retains its stage and ID for log lookup.
