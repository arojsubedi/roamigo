import re
import time
from uuid import uuid4

import httpx2 as httpx
from playwright.sync_api import Browser, Page, expect

from roamigo.settings import Settings

from .conftest import running_app


def sign_in(page: Page, email: str, previous: str = "") -> str:
    page.goto("/")
    page.get_by_label("Email address").fill(email)
    page.get_by_role("button", name="Send code").click()
    expect(page.get_by_label("One-time code")).to_be_visible()
    with httpx.Client(base_url="http://127.0.0.1:8025") as inbox:
        for _ in range(50):
            messages = inbox.get("/api/v1/messages").raise_for_status().json()["messages"]
            for message in messages:
                if message["ID"] != previous and message["To"][0]["Address"] == email:
                    code = re.search(r"\b\d{6}\b", message["Snippet"])
                    assert code
                    page.get_by_label("One-time code").fill(code[0])
                    page.get_by_role("button", name="Sign in").click()
                    expect(page.get_by_role("heading", name="My plans")).to_be_visible()
                    return str(message["ID"])
            time.sleep(0.1)
    raise AssertionError("No new sign-in email arrived in Mailpit")


def test_r1_recover_on_another_device_after_restart(browser: Browser, settings: Settings) -> None:
    assert settings.auth_url == "http://127.0.0.1:9999", "Use the local Compose identity service"
    email = f"{uuid4()}@example.com"
    with running_app(settings) as url:
        page = browser.new_page(base_url=url, viewport={"width": 390, "height": 844})
        page.add_init_script("Intl.DateTimeFormat = undefined")
        original = sign_in(page, email)
        page.get_by_role("link", name="New plan").click()
        page.get_by_label("Title").fill("   ")
        page.get_by_role("button", name="Create plan").click()
        expect(page.get_by_role("alert")).to_have_text("Enter a title.")
        page.get_by_label("Title").fill("Weekend by the lake")
        page.get_by_role("button", name="Create plan").click()
        page.get_by_role("link", name="Add an item").click()
        page.get_by_label("Name").fill("Picnic")
        page.get_by_role("button", name="Add item").click()
        expect(page.get_by_role("heading", name="Picnic")).to_be_visible()
        page.get_by_label("Account menu").click()
        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_label("Email address")).to_be_visible()
        page.close()

    with running_app(settings) as url:
        desktop = browser.new_page(base_url=url)
        sign_in(desktop, email, original)
        expect(desktop.locator(".plan-list li")).to_have_count(1)
        desktop.get_by_role("link", name="Weekend by the lake").click()
        expect(desktop.locator("#unscheduled")).to_contain_text("Picnic")
        desktop.close()
