"""Exercise the public HTTP contract and save the exact returned bytes."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import httpx

from app.topics import TOPICS


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8000")
    p.add_argument("--out", type=Path, default=Path("data/demo"))
    p.add_argument("--runs", type=int, default=1)
    a = p.parse_args()
    if not 1 <= a.runs <= 10:
        p.error("--runs must be 1..10")
    a.out.mkdir(parents=True, exist_ok=True)
    results = []
    with httpx.Client(base_url=a.url, timeout=30, trust_env=False) as client:
        print(client.get("/health").raise_for_status().json())
        for run in range(a.runs):
            pending = {}
            for topic, item in TOPICS.items():
                r = client.post("/jobs", json={"query": item.query}).raise_for_status()
                if r.status_code != 202:
                    raise RuntimeError(r.text)
                job = r.json()
                pending[job["status_url"]] = (topic, time.monotonic(), None)
            while pending:
                for url, (topic, start, last) in list(pending.items()):
                    job = client.get(url).raise_for_status().json()
                    if job["stage"] != last:
                        print(run + 1, topic, job["stage"], flush=True)
                        pending[url] = (topic, start, job["stage"])
                    if job["status"] == "failed":
                        raise RuntimeError(job["error"])
                    if time.monotonic() - start > 1200:
                        raise TimeoutError(url)
                    if job["status"] != "completed":
                        continue
                    content = client.get(job["video_url"]).raise_for_status().content
                    if (
                        len(content) != job["report"]["bytes"]
                        or content[4:8] != b"ftyp"
                    ):
                        raise RuntimeError("Download validation failed")
                    name = topic + ".mp4"
                    (a.out / name).write_bytes(content)
                    results.append(
                        dict(
                            run=run + 1,
                            topic=topic,
                            file=name,
                            query=job["query"],
                            sha256=hashlib.sha256(content).hexdigest(),
                            elapsed_with_queue_s=round(time.monotonic() - start, 2),
                            **job["report"],
                        )
                    )
                    del pending[url]
                if pending:
                    time.sleep(0.6)
            (a.out / "runs.json").write_text(
                json.dumps(results, indent=2), encoding="utf8"
            )
            (a.out / "queries.json").write_text(
                json.dumps(results[-3:], indent=2), encoding="utf8"
            )


if __name__ == "__main__":
    main()
