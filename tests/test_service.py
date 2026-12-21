import threading
import time

import pytest
from fastapi.testclient import TestClient

from app.jobs import Repository
from app.main import create_app
from app.topics import TOPICS

Q = {"query": TOPICS["ph"].query}


def wait(client, url):
    for _ in range(200):
        job = client.get(url).json()
        if job["status"] in ("completed", "failed"):
            return job
        time.sleep(0.015)
    pytest.fail("worker did not finish")


def test_http_lifecycle(tmp_path):
    gate = threading.Event()

    def fake(topic, dest, stage):
        stage("rendering")
        assert gate.wait(4)
        dest.write_bytes(b"example")
        return {}

    with TestClient(create_app(tmp_path, fake)) as c:
        assert c.get("/health").json()["worker"]
        for query in ("", "What is gravity?", " ", "A" * 201):
            assert c.post("/jobs", json={"query": query}).status_code == 422
        assert c.get("/jobs/missing").status_code == 404
        r = c.post("/jobs", json=Q)
        assert r.status_code == 202
        url = r.json()["status_url"]
        assert c.get(url + "/video").status_code == 409
        assert len(c.get("/jobs").json()) == 1
        gate.set()
        job = wait(c, url)
        assert c.get(job["video_url"]).content == b"example"
        (tmp_path / (job["id"] + ".mp4")).unlink()
        assert c.get(job["video_url"]).status_code == 410


def test_worker_survives_one_failure(tmp_path):
    def fake(topic, dest, stage):
        stage("validating")
        dest.write_bytes(b"partial")
        if topic == "ph":
            raise ValueError("bad video")
        return {}

    with TestClient(create_app(tmp_path, fake)) as client:
        a, b = [
            client.post("/jobs", json={"query": TOPICS[k].query}).json()["status_url"]
            for k in ("ph", "bonding")
        ]
        job = wait(client, a)
        assert job["error"]["code"] == "VALIDATING_FAILED"
        assert client.get(a + "/video").status_code == 409
        assert wait(client, b)["status"] == "completed"


def test_restart(tmp_path):
    r = Repository(tmp_path)
    a, b = [r.add(Q["query"], "ph") for _ in range(2)]
    r.claim()
    r = Repository(tmp_path)
    job = r.claim()
    assert job["id"] == a["id"] and job["recovered"]
    assert r.claim()["id"] == b["id"]
    assert r.claim() is None
