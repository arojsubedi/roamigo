from playwright.sync_api import Page, expect


def test_r13_empty_home_starter_is_editable_and_private(owner_page: Page) -> None:
    page = owner_page
    for width in (320, 1366):
        page.set_viewport_size({"width": width, "height": 840})
        expect(page.get_by_role("heading", name="What are you planning?")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(page.get_by_text("Last checked", exact=False)).to_have_count(0)
    page.get_by_role("link", name="Dinner with friends").click()
    expect(page.get_by_label("Title")).to_have_value("Dinner with friends")
    page.get_by_role("link", name="Cancel").click()
    expect(page.get_by_role("heading", name="Try a starting point")).to_be_visible()
    page.get_by_role("link", name="Dinner with friends").click()
    page.get_by_label("Title").fill("Saturday supper")
    page.get_by_role("button", name="Create plan").click()
    expect(page.get_by_role("heading", name="Saturday supper")).to_be_visible()
    page.get_by_role("link", name="My plans").click()
    expect(page.get_by_role("link", name="Saturday supper")).to_be_visible()
    expect(page.get_by_role("heading", name="Try a starting point")).to_have_count(0)
    page.get_by_role("link", name="Profile").click()
    page.get_by_label("Display name").fill("Maya")
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_text("Profile saved.")).to_be_visible()
