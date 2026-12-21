# ChemMotion architecture

## Job and storage boundaries

FastAPI accepts three normalized queries. Each POST commits a queued row to SQLite before returning 202. An asyncio event wakes one consumer. SQLite is the durable FIFO queue, so a missed notification cannot lose work across restart. A short immediate transaction claims the oldest queued row. Rendering and database calls run off the event loop.

The normal lifecycle is queued → running → validating → completed. The stage distinguishes planning, narrating, rendering, validating and publication. A recoverable encoding or verification failure enters retrying before a second attempt. An exception records a terminal failed job with its stage and a safe error. Restart requeues interrupted work and sets recovered. This is at-least-once execution. Run one process against each CHEM_DATA directory (default data).

The repository stores metadata and resolves server-generated IDs to local paths. Temporary WAV and MP4 files stay in a private working directory on the same filesystem. The pipeline validates and atomically replaces the destination before saving completed. A crash between those operations leaves an inaccessible artifact which recovery can overwrite. Only the completed state permits download.

## Generation and safeguards

* app/topics.py owns reviewed narration and scene order. Pydantic models and an allowlist constrain content. Setting CHEM_OLLAMA to a local model name such as qwen3:4b enables an optional choice between two opening styles through loopback. Two failed attempts restore the default. No arbitrary code, narration or formulas are accepted from the model.
* app/speech.py uses local neural TTS. CHEM_VOICE can point to a compatible 22,050 Hz Piper voice. A bad rate, silent or clipped speech or excessive duration causes a full switch to FFmpeg Flite if installed. The entire lesson uses one voice. Each clip is padded to a multiple of four frames so audio boundaries are exact at 24 fps.
* app/visual.py maps lesson scenes to procedural diagrams, using a logarithmic pH ratio, a schematic energy minimum and explicit ion or electron marks. Positions are illustrations. The graphs are qualitative and the dots represent relative counts. Add a lesson, reviewed scenes and rendering cases plus tests to extend the catalog.
* app/media.py streams RGB frames into FFmpeg. Before publication it checks H.264/AAC, 720p, duration (25–45 s), size (5 MB), stream duration difference (≤250 ms), decode integrity, per-scene sound, contrast and motion in the diagram area. The second encode uses a slower preset. Failure never substitutes a prebuilt clip.

## Limits

Automated checks can miss a mispronunciation, a brief glitch, a wrong diagram or a poorly timed cue. Stream duration difference measures end alignment only. Review the full clips for scientific meaning, legibility and pacing. The nine-run report includes queue time and preserves hashes from all rounds. Only round three is bundled.

This local prototype has no authentication, job leases, retention policy or hard deadline around a blocked native inference call. Keep it on loopback. A hosted version would use an isolated worker process with deadlines, durable leases and retries, shared object storage, access control and quotas. The API can keep its current resource model.
