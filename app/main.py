import asyncio
import os
import shutil
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from .jobs import Repository, Worker
from .media import generate
from .topics import INDEX, TOPICS, normalize


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(
        min_length=1, max_length=200, examples=[x.query for x in TOPICS.values()]
    )


def create_app(root=None, provider=generate):
    @asynccontextmanager
    async def lifespan(api):
        api.state.repo = Repository(root or os.getenv("CHEM_DATA", "data"))
        worker = Worker(api.state.repo, provider)
        api.state.worker = worker
        api.state.task = asyncio.create_task(worker.run())
        try:
            yield
        finally:
            worker.stopping = True
            worker.ready.set()
            await api.state.task

    api = FastAPI(title="ChemMotion", version="1.0", lifespan=lifespan)

    @api.get("/health")
    def health():
        return {
            "worker": not api.state.task.done(),
            "tools": {k: bool(shutil.which(k)) for k in ("ffmpeg", "ffprobe")},
        }

    @api.post("/jobs", status_code=202)
    async def submit(req: Request):
        topic = INDEX.get(normalize(req.query))
        if not topic:
            raise HTTPException(422, {"supported": [x.query for x in TOPICS.values()]})
        job = await asyncio.to_thread(api.state.repo.add, req.query, topic)
        api.state.worker.ready.set()
        return job

    @api.get("/jobs")
    def jobs(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
        return api.state.repo.recent(limit, offset)

    @api.get("/jobs/{job_id}")
    def details(job_id: str):
        job = api.state.repo.get(job_id)
        if not job:
            raise HTTPException(404, "Unknown job")
        return job

    @api.get("/jobs/{job_id}/video")
    def video(job_id: str):
        job = details(job_id)
        if job["status"] != "completed":
            raise HTTPException(409, "Video unavailable: " + job["status"])
        path = api.state.repo.artifact(job)
        if not path.is_file():
            raise HTTPException(410, "Artifact removed")
        return FileResponse(
            path,
            media_type="video/mp4",
            filename=job["topic"] + ".mp4",
            content_disposition_type="inline",
        )

    return api


app = create_app()
