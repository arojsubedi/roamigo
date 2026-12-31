import os
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
import uvicorn
from fastapi.testclient import TestClient
from playwright.sync_api import Browser, Page, sync_playwright

from roamigo.main import create_app
from roamigo.settings import Settings


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        yield browser
        browser.close()


@contextmanager
def running_app(settings: Settings) -> Iterator[str]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        app = create_app(settings.model_copy(update={"base_url": url}))
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            yield url
        finally:
            server.should_exit = True
            thread.join(timeout=5)


@pytest.fixture
def base_url(settings: Settings) -> Iterator[str]:
    with running_app(settings) as url:
        yield url


@pytest.fixture
def owner_page(browser: Browser, base_url: str, client: "TestClient") -> Iterator[Page]:
    context = browser.new_context(base_url=base_url, viewport={"width": 390, "height": 844})
    page = context.new_page()
    page.context.add_cookies(
        [{"name": "roamigo", "url": base_url, "value": client.cookies["roamigo"]}]
    )
    page.goto("/plans")
    yield page
    context.close()


def join_plan(page: Page, base_url: str, account: TestClient, link: str) -> None:
    page.context.add_cookies(
        [{"name": "roamigo", "url": base_url, "value": account.cookies["roamigo"]}]
    )
    page.goto(link)
    page.get_by_role("button", name="Join plan").click()
    page.wait_for_url("**/read/*")
