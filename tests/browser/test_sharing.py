from playwright.sync_api import Browser, Page, expect


def test_follow_suggest_and_revoke(owner_page: Page, browser: Browser) -> None:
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
    reader.goto(link)
    expect(reader.get_by_role("link", name="Suggest")).to_have_count(0)
    owner.get_by_role("button", name="Enable suggestions").click()
    expect(owner.get_by_role("button", name="Disable suggestions")).to_be_visible()
    reader.get_by_role("button", name="Refresh").click()
    reader.get_by_role("link", name="Suggest").click()
    reader.get_by_label("Your idea").fill("Meet beside the boat ramp?")
    reader.get_by_label("Your name").fill("Jin")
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
    owner.locator("summary").click()
    owner.get_by_role("button", name="Stop sharing").click()
    expect(owner.get_by_role("button", name="Create link")).to_be_visible()
    reader.get_by_role("button", name="Refresh").click()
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
    other.get_by_role("button", name="Sign out").click()
    expect(other.get_by_label("Email address")).to_be_visible()
    other.close()
    owner_page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(owner_page.get_by_label("Email address")).to_be_visible()
    assert "Private dinner" not in owner_page.content()
