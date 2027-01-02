import re
import time
from uuid import uuid4

import httpx2 as httpx
from playwright.sync_api import Browser, Page, expect

from roamigo.settings import Settings

from .conftest import running_app


def sign_in(page: Page, email: str, previous: str = "", invitation: str = "") -> str:
    page.goto(invitation or "/")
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
                    if not previous:
                        page.get_by_label("Full name").fill("Elena Chen")
                        page.get_by_label("Username").fill("user_" + email[:8])
                        page.get_by_role("button", name="Continue").click()
                    if invitation:
                        expect(page.get_by_role("button", name="Join plan")).to_be_visible()
                    else:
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
        page.get_by_role("link", name="Add activity", exact=True).click()
        page.get_by_label("Name").fill("Picnic")
        page.get_by_role("button", name="Add activity").click()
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


def test_invitation_survives_login_and_profile_setup(
    owner_page: Page, browser: Browser, base_url: str
) -> None:
    page = owner_page
    page.goto("/plans/new")
    page.get_by_label("Title").fill("Yellowstone camp")
    page.get_by_text("Dates and trip overview").click()
    page.get_by_label("Start date").fill("2030-04-01")
    page.get_by_label("End date").fill("2030-04-10")
    page.get_by_role("button", name="Create plan").click()
    page.get_by_role("link", name="Wed, Apr 10").click()
    page.get_by_role("link", name="Add activity", exact=True).click()
    page.get_by_label("Name").fill("Geyser walk")
    page.get_by_label("Start time").fill("09:00")
    page.get_by_label("End time").fill("10:00")
    page.get_by_role("button", name="Add activity").click()
    page.get_by_role("link", name="Timeline").click()
    page.get_by_role("link", name="Share").click()
    page.get_by_role("checkbox", name="Ask questions").check()
    page.get_by_role("button", name="Create link").click()
    invitation = page.get_by_label("Plan link").input_value()

    email = f"{uuid4()}@example.com"
    reader = browser.new_page(base_url=base_url, viewport={"width": 320, "height": 780})
    original = sign_in(reader, email, invitation=invitation)
    expect(reader.get_by_role("heading", name="Yellowstone camp")).to_be_visible()
    expect(reader.get_by_text("Organized by Maya Lee", exact=False)).to_be_visible()
    reader.get_by_role("button", name="Join plan").click()
    expect(reader.get_by_role("link", name="Wed, Apr 10")).to_have_attribute("aria-current", "page")
    expect(reader.get_by_role("link", name="Timeline")).to_have_attribute("aria-current", "page")
    expect(reader.get_by_role("heading", name="Geyser walk")).to_be_visible()
    expect(reader.get_by_role("link", name="Ask a question")).to_be_visible()
    reader.close()

    desktop = browser.new_page(base_url=base_url)
    sign_in(desktop, email, original)
    expect(desktop.get_by_role("heading", name="Shared with me")).to_be_visible()
    desktop.get_by_role("link", name="Yellowstone camp").click()
    expect(desktop.get_by_role("link", name="Ask a question")).to_be_visible()
    desktop.close()
