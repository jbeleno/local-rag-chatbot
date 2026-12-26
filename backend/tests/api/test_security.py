"""Another website open in the same browser must not reach the documents."""

import re

import pytest

QUESTION = {"query": "hola"}


@pytest.mark.parametrize(
    "origin",
    ["https://malo.example", "null", "http://localhost:3000", "http://localhost.malo.example"],
)
def test_other_websites_cannot_write(client, origin):
    response = client.post("/api/chat/query", json=QUESTION, headers={"Origin": origin})
    assert response.status_code == 403


def test_other_websites_cannot_read(client):
    """Without this header the browser hides the response from the page."""
    response = client.get("/api/documents/list", headers={"Origin": "https://malo.example"})
    assert "access-control-allow-origin" not in response.headers
    assert response.headers["cross-origin-resource-policy"] == "same-origin"


def test_the_app_itself_can_write(client):
    headers = {"Origin": "http://localhost"}
    assert client.post("/api/chat/query", json=QUESTION, headers=headers).status_code == 200


@pytest.mark.parametrize(
    ("host", "status"),
    [
        ("localhost:8000", 200),
        ("127.0.0.1", 200),
        ("[::1]:8000", 200),
        ("malo.example", 403),
        ("localhost.malo.example:8000", 403),
    ],
)
def test_a_domain_that_points_here_is_rejected(client, host, status):
    assert client.get("/api/documents/list", headers={"Host": host}).status_code == status


def test_only_the_pages_carry_the_content_policy(client):
    policy = client.get("/").headers["content-security-policy"]
    assert "script-src 'self'" in policy
    assert "unsafe" not in policy
    assert "content-security-policy" not in client.get("/docs").headers


def test_what_the_api_docs_load_from_outside_cannot_change(client):
    """That page shares its origin with the documents."""
    page = client.get("/docs").text
    outside = re.findall(r"<(?:script|link)[^>]*https://[^>]*>", page)
    assert len(outside) == 2
    for tag in outside:
        assert 'integrity="sha384-' in tag
        assert re.search(r"@\d+\.\d+\.\d+/", tag)


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_an_image_of_another_website_is_rejected(client, site):
    headers = {"Sec-Fetch-Site": site}
    assert client.get("/api/chat/sessions", headers=headers).status_code == 403
    assert client.get("/", headers=headers).status_code == 200


def test_a_rejected_request_does_not_repeat_what_was_sent(client):
    response = client.post("/api/chat/query", json={"query": ["secreto"]})
    assert response.status_code == 422
    assert "secreto" not in response.text


@pytest.mark.parametrize("declared", [True, False], ids=["content-length", "chunked"])
def test_an_oversized_request_is_cut_before_it_is_read_whole(client, declared):
    def body():
        yield b'--x\r\nContent-Disposition: form-data; name="file"; filename="a.txt"\r\n\r\n'
        for _ in range(64):
            yield b"a" * 256 * 1024

    headers = {"Content-Type": "multipart/form-data; boundary=x"}
    if declared:
        headers["Content-Length"] = str(16 * 1024 * 1024)
    response = client.post("/api/documents/upload", content=body(), headers=headers)
    assert (response.status_code, response.json()["error"]) == (413, "too_large")
    assert client.app.state.services.library.summaries() == []
