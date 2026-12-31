from fastapi.testclient import TestClient
from playwright.sync_api import Browser, Page, expect

from .conftest import join_plan


def test_follow_suggest_and_revoke(
    owner_page: Page, browser: Browser, base_url: str, guest: TestClient
) -> None:
    owner = owner_page
    owner.get_by_role("link", name="New plan").click()
    owner.get_by_label("Title").fill("Weekend by the lake")
    owner.get_by_role("button", name="Create plan").click()
    owner.get_by_role("link", name="Share").click()
    owner.get_by_role("button", name="Create link").click()
    link = owner.get_by_label("Plan link").input_value()
    owner.evaluate("Object.defineProperty(navigator, 'clipboard', {value: undefined})")
    owner.get_by_role("button", name="Copy link").click()
    expect(owner.locator("#share-status")).to_have_text("Copy the selected link.")
    assert owner.locator("#share-url").evaluate("e => e.selectionEnd - e.selectionStart") == len(
        link
    )

    reader = browser.new_page(viewport={"width": 320, "height": 760})
    join_plan(reader, base_url, guest, link)
    expect(reader.get_by_label("Account menu")).to_be_visible()
    expect(reader.get_by_role("link", name="My plans")).to_be_visible()
    expect(reader.get_by_role("link", name="Suggest")).to_have_count(0)
    owner.get_by_role("checkbox", name="Suggest changes").check()
    owner.get_by_role("button", name="Save permissions").click()
    expect(owner.get_by_text("Suggestions only")).to_be_visible()
    reader.reload()
    reader.get_by_role("link", name="Suggest").click()
    reader.get_by_label("Your idea").fill("Meet beside the boat ramp?")
    expect(reader.get_by_label("Your name")).to_have_count(0)
    reader.get_by_role("button", name="Send suggestion").click()
    expect(reader.get_by_text("Sent to the organizer")).to_be_visible()

    owner.get_by_role("link", name="Back to plan").click()
    owner.get_by_role("link", name="Review idea").click()
    owner.get_by_label("Name").fill("Meet by the dock")
    owner.get_by_role("button", name="Add to plan").click()
    expect(owner.get_by_role("heading", name="Meet by the dock")).to_be_visible()
    reader.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(reader.get_by_role("heading", name="Meet by the dock")).to_be_visible()
    assert "Jin" not in reader.content() and "boat ramp" not in reader.content()

    owner.get_by_role("link", name="Share").click()
    owner.get_by_text("Manage link access").click()
    owner.get_by_role("button", name="Stop sharing").click()
    expect(owner.get_by_role("button", name="Create link")).to_be_visible()
    reader.reload()
    expect(reader.get_by_text("This plan is unavailable.")).to_be_visible()
    assert "dock" not in reader.content()
    reader.close()


def test_share_page_loses_access_on_sign_out(owner_page: Page) -> None:
    owner_page.get_by_role("link", name="New plan").click()
    owner_page.get_by_label("Title").fill("Private dinner")
    owner_page.get_by_role("button", name="Create plan").click()
    owner_page.get_by_role("link", name="Share").click()
    owner_page.get_by_role("button", name="Create link").click()
    expect(owner_page.get_by_label("Plan link")).to_be_visible()
    other = owner_page.context.new_page()
    other.goto("/plans")
    other.get_by_label("Account menu").click()
    other.get_by_role("button", name="Sign out").click()
    expect(other.get_by_label("Email address")).to_be_visible()
    other.close()
    owner_page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(owner_page.get_by_label("Email address")).to_be_visible()
    assert "Private dinner" not in owner_page.content()


def test_update_existing_stop_from_private_suggestion(
    owner_page: Page, browser: Browser, base_url: str, guest: TestClient
) -> None:
    owner = owner_page
    owner.get_by_role("link", name="New plan").click()
    owner.get_by_label("Title").fill("Yellowstone")
    owner.get_by_text("Dates and shared note").click()
    owner.get_by_label("Start date").fill("2027-04-10")
    owner.get_by_role("button", name="Create plan").click()
    owner.get_by_role("link", name="Add an item").click()
    owner.get_by_label("Name").fill("Breakfast")
    owner.get_by_label("Start time").fill("09:00")
    owner.get_by_label("End time").fill("10:00")
    owner.get_by_text("Place and details").click()
    owner.get_by_label("Place or meeting point").fill("Old Faithful Inn")
    owner.get_by_label("Details").fill("Meet by the fireplace.")
    owner.get_by_role("button", name="Add item").click()
    owner.get_by_role("link", name="Share").click()
    owner.get_by_role("checkbox", name="Suggest changes").check()
    owner.get_by_role("button", name="Create link").click()
    reader = browser.new_page(viewport={"width": 320, "height": 740}, has_touch=True)
    join_plan(reader, base_url, guest, owner.get_by_label("Plan link").input_value())
    reader.get_by_role("link", name="Suggest").tap()
    reader.get_by_label("Your idea").fill("My bus is late. Could we meet at 09:15?")
    expect(reader.get_by_label("Your name")).to_have_count(0)
    reader.get_by_role("button", name="Send suggestion").tap()
    expect(reader.get_by_text("Sent to the organizer")).to_be_visible()

    owner.get_by_role("link", name="Back to plan").click()
    owner.get_by_role("link", name="Review idea").click()
    owner.get_by_text("Add a new item", exact=True).click()
    expect(owner.get_by_label("Name")).to_have_value("")
    owner.get_by_text("Add a new item", exact=True).click()
    owner.get_by_role("link", name="Breakfast").press("Enter")
    expect(owner.get_by_label("Name")).to_have_value("Breakfast")
    expect(owner.get_by_label("Place or meeting point")).to_have_value("Old Faithful Inn")
    owner.get_by_label("Start time").fill("09:15")
    owner.get_by_role("link", name="Cancel").click()
    expect(owner.locator(".time")).to_have_text("09:00–10:00")
    owner.set_viewport_size({"width": 1366, "height": 900})
    owner.get_by_role("link", name="Review idea").click()
    owner.get_by_role("link", name="Breakfast").click()
    owner.get_by_label("Start time").fill("09:15")
    owner.get_by_role("button", name="Update item").click()
    expect(owner.locator(".time")).to_have_text("09:15–10:00")
    expect(owner.get_by_role("link", name="Review idea")).to_have_count(0)
    reader.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(reader.locator(".time")).to_have_text("09:15–10:00")
    expect(reader.get_by_text("Meet by the fireplace.")).to_be_visible()
    assert "My bus" not in reader.content() and "Jin" not in reader.content()
    reader.close()


def test_suggest_a_specific_breakfast_without_scripts(
    owner_page: Page, browser: Browser, base_url: str, guest: TestClient
) -> None:
    owner = owner_page
    owner.set_viewport_size({"width": 1366, "height": 820})
    owner.get_by_role("link", name="New plan").click()
    owner.get_by_label("Title").fill("Yellowstone")
    owner.get_by_text("Dates and shared note").click()
    owner.get_by_label("Start date").fill("2027-04-10")
    owner.get_by_role("button", name="Create plan").click()
    for time, place in [("08:00", "Old Faithful Inn"), ("09:00", "Visitor Center")]:
        owner.get_by_role("link", name="Add an item").click()
        owner.get_by_label("Name").fill("Breakfast")
        owner.get_by_label("Start time").fill(time)
        owner.get_by_text("Place and details").click()
        owner.get_by_label("Place or meeting point").fill(place)
        owner.get_by_role("button", name="Add item").click()
        expect(owner.get_by_text(place)).to_be_visible()

    owner.get_by_role("link", name="Share").click()
    owner.get_by_role("checkbox", name="Suggest changes").check()
    owner.get_by_role("button", name="Create link").click()
    reader = browser.new_page(
        viewport={"width": 320, "height": 800}, has_touch=True, java_script_enabled=False
    )
    join_plan(reader, base_url, guest, owner.get_by_label("Plan link").input_value())
    reader.get_by_role("link", name="Suggest").tap()
    expect(reader.get_by_label("The whole day")).to_be_checked()
    breakfast = reader.get_by_role("radio", name="2. Breakfast 09:00 · Visitor Center")
    breakfast.tap()
    expect(breakfast).to_be_checked()
    assert reader.evaluate("document.documentElement.scrollWidth <= innerWidth")
    reader.get_by_label("Your idea").fill("Could we start at 09:15?")
    reader.get_by_role("button", name="Send suggestion").tap()
    expect(reader.get_by_text("Sent to the organizer")).to_be_visible()
    owner.get_by_role("link", name="Back to plan").click()
    owner.get_by_role("link", name="Review change").click()
    expect(owner.get_by_label("Start time")).to_have_value("09:00")
    expect(owner.get_by_label("Place or meeting point")).to_have_value("Visitor Center")
    owner.get_by_role("link", name="Choose another item or add one").click()
    expect(owner.get_by_text("Update an existing item")).to_be_visible()
    owner.get_by_role("link", name="Back to plan").click()
    owner.get_by_role("link", name="Review change").click()
    owner.get_by_label("Start time").fill("09:15")
    owner.get_by_role("button", name="Update item").click()
    expect(owner.locator(".time")).to_have_text(["08:00", "09:15"])
    reader.reload()
    expect(reader.locator(".time")).to_have_text(["08:00", "09:15"])
    assert "Could we start" not in reader.content()
    reader.close()


def test_add_by_copied_username_without_link(
    owner_page: Page, base_url: str, guest: TestClient, browser: Browser
) -> None:
    page = browser.new_page(base_url=base_url, viewport={"width": 320, "height": 760})
    page.context.add_cookies(
        [{"name": "roamigo", "url": base_url, "value": guest.cookies["roamigo"]}]
    )
    page.goto("/profile")
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.get_by_role("button", name="Copy username").click()
    expect(page.get_by_text("Username copied.")).to_be_visible()
    handle = page.evaluate("navigator.clipboard.readText()")
    assert handle.startswith("@jin")
    page.get_by_role("link", name="My plans").click()
    owner = owner_page
    owner.goto("/plans/new")
    owner.get_by_label("Title").fill("Class picnic")
    owner.get_by_role("button", name="Create plan").click()
    owner.get_by_role("link", name="Share").click()
    owner.get_by_role("checkbox", name="Ask questions").check()
    field = owner.get_by_label("Add by username")
    field.fill("@not_registered")
    field.press("Enter")
    expect(owner.get_by_role("alert")).to_be_visible()
    expect(owner.get_by_role("checkbox", name="Ask questions")).to_be_checked()
    field.fill(handle)
    field.press("Enter")
    expect(owner.get_by_text(handle + " · Direct")).to_be_visible()
    expect(owner.get_by_label("Plan link")).to_have_count(0)
    page.reload()
    page.get_by_role("link", name="Class picnic").click()
    expect(page.get_by_role("link", name="Ask a question")).to_be_visible()
    expect(page.get_by_role("link", name="Suggest")).to_have_count(0)
    owner.get_by_role("button", name="Remove " + handle).click()
    expect(owner.get_by_text("Access removed.")).to_be_visible()
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(page.get_by_text("This plan is unavailable.")).to_be_visible()
    page.close()
