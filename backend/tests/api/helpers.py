"""What the API tests share."""

import json
import time


def upload(client, name, content):
    return client.post("/api/documents/upload", files={"file": (name, content)})


def upload_and_wait(client, name, content):
    """Upload through the API and wait until the background thread finishes."""
    document_id = upload(client, name, content).json()["document_id"]
    for _ in range(200):
        document = client.get(f"/api/documents/{document_id}").json()
        if document["status"] in ("ready", "failed"):
            return document
        time.sleep(0.02)
    raise AssertionError("The document was never indexed")


def read_events(response):
    """Server-sent events as (name, data) pairs."""
    events, name = [], ""
    for line in response.iter_lines():
        if line.startswith("event:"):
            name = line[6:].strip()
        elif line.startswith("data:"):
            events.append((name, json.loads(line[5:])))
    return events
