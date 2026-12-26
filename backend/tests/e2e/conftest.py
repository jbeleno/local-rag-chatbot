"""The real page in a real browser, against the real server with fake models."""

import os
import threading
import time
from collections.abc import Iterator

import pytest
import uvicorn
from playwright import sync_api

from app.main import create_app

# How another device of the network would open the app: plain http and not localhost
OTHER_NAME = "rag.test"


@pytest.fixture(scope="session")
def browser() -> Iterator[sync_api.Browser]:
    with sync_api.sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            channel=os.environ.get("BROWSER_CHANNEL"),
            args=[f"--host-resolver-rules=MAP {OTHER_NAME} 127.0.0.1"],
        )
        yield browser
        browser.close()


@pytest.fixture
def server(settings, models) -> Iterator[str]:
    settings.allowed_hosts = [*settings.allowed_hosts, OTHER_NAME]
    config = uvicorn.Config(create_app(settings, models), port=0, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join()


@pytest.fixture(params=[(1280, 800), (390, 844)], ids=["desktop", "mobile"])
def page(request, browser, server) -> Iterator[sync_api.Page]:
    width, height = request.param
    context = browser.new_context(
        viewport={"width": width, "height": height}, locale="es-ES", has_touch=width < 500
    )
    page = context.new_page()
    page.set_default_timeout(5000)
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(server)
    yield page
    context.close()
    assert errors == []
