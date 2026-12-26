"""Another website open in the same browser must not reach the documents."""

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
