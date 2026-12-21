"""One durable SQLite queue, one consumer. Only replaceable artifacts live on disk."""

import asyncio
import json
import logging
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .media import generate


def now():
    return datetime.now(timezone.utc).isoformat()


class Repository:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(exist_ok=True, parents=True)
        with self.db() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, status TEXT, payload TEXT)"
            )
            for row in db.execute(
                "SELECT payload FROM jobs WHERE status IN ('running','validating','retrying')"
            ).fetchall():
                job = json.loads(row[0])
                self.update(db, job, status="queued", stage="recovered", recovered=True)

    @contextmanager
    def db(self):
        con = sqlite3.connect(self.root / "jobs.sqlite", timeout=5)
        try:
            with con:
                yield con
        finally:
            con.close()

    def add(self, query, topic):
        job = dict(
            id=uuid.uuid4().hex,
            query=query,
            topic=topic,
            status="queued",
            stage="queued",
            created_at=now(),
            attempt=0,
            error=None,
            video_url=None,
            report=None,
            recovered=False,
        )
        job["status_url"] = "/jobs/" + job["id"]
        with self.db() as db:
            db.execute(
                "INSERT INTO jobs VALUES(?,?,?)", (job["id"], "queued", json.dumps(job))
            )
        return job

    def update(self, db, job, **fields):
        job.update(fields, updated_at=now())
        db.execute(
            "UPDATE jobs SET status=?,payload=? WHERE id=?",
            (job["status"], json.dumps(job), job["id"]),
        )

    def save(self, job, **fields):
        with self.db() as db:
            self.update(db, job, **fields)

    def claim(self):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT payload FROM jobs WHERE status='queued' ORDER BY rowid LIMIT 1"
            ).fetchone()
            if row:
                job = json.loads(row[0])
                self.update(db, job, status="running", stage="planning", attempt=1)
                return job

    def get(self, key):
        with self.db() as db:
            row = db.execute("SELECT payload FROM jobs WHERE id=?", (key,)).fetchone()
            return json.loads(row[0]) if row else None

    def recent(self, limit, offset):
        with self.db() as db:
            return [
                json.loads(r[0])
                for r in db.execute(
                    "SELECT payload FROM jobs ORDER BY rowid DESC LIMIT ? OFFSET ?",
                    (limit, offset),
                )
            ]

    def artifact(self, job):
        return self.root / (job["id"] + ".mp4")


class Worker:
    def __init__(self, repo, provider=generate):
        self.repo = repo
        self.provider = provider
        self.ready = asyncio.Event()
        self.stopping = False

    def process(self, job):
        def stage(name, attempt=1):
            logging.info("%s %s attempt=%d", job["id"], name, attempt)
            status = name if name in ("validating", "retrying") else "running"
            self.repo.save(job, status=status, stage=name, attempt=attempt)

        try:
            report = self.provider(job["topic"], self.repo.artifact(job), stage)
            if not self.repo.artifact(job).is_file():
                raise ValueError("Missing artifact")
            self.repo.save(
                job,
                status="completed",
                stage="published",
                report=report,
                video_url=job["status_url"] + "/video",
            )
        except Exception:
            logging.exception("Generation failed for %s", job["id"])
            self.repo.save(
                job,
                status="failed",
                video_url=None,
                error={
                    "code": job["stage"].upper() + "_FAILED",
                    "message": f"Video generation stopped during {job['stage']}. Check server logs for job {job['id']}.",
                },
            )

    async def run(self):
        while not self.stopping:
            self.ready.clear()
            try:
                job = await asyncio.to_thread(self.repo.claim)
                if job:
                    await asyncio.to_thread(self.process, job)
                else:
                    await self.ready.wait()
            except sqlite3.Error:
                logging.exception("Job storage unavailable")
                await asyncio.sleep(1)
