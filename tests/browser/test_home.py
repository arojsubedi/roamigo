from playwright.sync_api import Browser, Page, expect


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
    page.get_by_label("Account menu").click()
    page.get_by_role("link", name="Profile").click()
    page.get_by_label("Display name").fill("Maya")
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_text("Profile saved.")).to_be_visible()


def test_account_menu_and_back_navigation(owner_page: Page) -> None:
    page = owner_page
    toggle = page.get_by_label("Account menu")
    profile = page.get_by_role("link", name="Profile")
    logout = page.get_by_role("button", name="Sign out")
    for width in (320, 1366):
        page.set_viewport_size({"width": width, "height": 800})
        expect(profile).to_be_hidden()
        expect(logout).to_be_hidden()
        toggle.press("Enter")
        expect(profile).to_be_visible()
        expect(logout).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.keyboard.press("Tab")
        expect(profile).to_be_focused()
        page.keyboard.press("Escape")
        expect(toggle).to_be_focused()
        expect(logout).to_be_hidden()
        toggle.click()
        page.get_by_role("heading", name="My plans").click()
        expect(profile).to_be_hidden()

    toggle.click()
    profile.click()
    page.wait_for_url("**/profile", wait_until="load")
    back = page.get_by_role("link", name="Back to My plans")
    for control in (toggle, back):
        box = control.bounding_box()
        assert box and min(box["height"], box["width"]) >= 44
    back.click()
    expect(page.get_by_role("heading", name="My plans")).to_be_visible()


def test_account_and_back_work_on_touch_without_scripts(owner_page: Page, browser: Browser) -> None:
    page = browser.new_page(
        storage_state=owner_page.context.storage_state(),
        viewport={"width": 320, "height": 760},
        has_touch=True,
        java_script_enabled=False,
    )
    page.goto(owner_page.url)
    page.get_by_label("Account menu").tap()
    page.get_by_role("link", name="Profile").tap()
    expect(page.get_by_role("heading", name="Profile")).to_be_visible()
    page.evaluate("document.documentElement.style.fontSize = '200%'")
    page.get_by_label("Account menu").tap()
    expect(page.get_by_role("button", name="Sign out")).to_be_in_viewport(ratio=1)
    expect(page.get_by_role("link", name="Profile")).to_be_in_viewport(ratio=1)
    page.get_by_label("Account menu").tap()
    page.get_by_role("link", name="Back to My plans").tap()
    expect(page.get_by_role("heading", name="My plans")).to_be_visible()
    page.close()
