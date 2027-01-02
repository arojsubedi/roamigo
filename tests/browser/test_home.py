from fastapi.testclient import TestClient
from playwright.sync_api import Browser, Page, expect

from tests.helpers import form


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
    page.get_by_label("Full name").fill("Maya")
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
    back = page.get_by_role("link", name="My plans")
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
    page.get_by_role("link", name="My plans").tap()
    expect(page.get_by_role("heading", name="My plans")).to_be_visible()
    page.close()


def test_header_stays_in_place_across_plan_navigation(owner_page: Page) -> None:
    page = owner_page
    home = page.url

    def header_positions() -> list[list[float]]:
        page.wait_for_load_state("load")
        page.evaluate("document.fonts.ready")
        return page.get_by_role("banner").evaluate(
            """header => [header, header.querySelector('a'), header.querySelector('summary')]
                .map(element => {
                    const {x, y, width, height} = element.getBoundingClientRect();
                    return [x, y, width, height];
                })"""
        )

    page.get_by_role("link", name="New plan").click()
    page.get_by_label("Title").fill("Yellowstone")
    page.get_by_role("button", name="Create plan").click()
    expect(page.get_by_role("heading", name="Yellowstone")).to_be_visible()
    plan = page.url
    for width in (320, 1366):
        page.set_viewport_size({"width": width, "height": 580})
        page.goto(home)
        baseline = header_positions()
        page.get_by_role("link", name="Yellowstone").click()
        page.wait_for_url(plan)
        assert header_positions() == baseline
        page.get_by_label("Plan options").click()
        page.get_by_role("link", name="Edit plan").click()
        page.wait_for_url(plan + "/edit")
        assert header_positions() == baseline
        page.get_by_role("main").get_by_role("link", name="Back to plan").click()
        page.wait_for_url(plan)
        page.get_by_role("main").get_by_role("link", name="My plans").click()
        page.wait_for_url(home)
        assert header_positions() == baseline


def test_r22_past_and_archived_plans(owner_page: Page, client: TestClient) -> None:
    page = owner_page
    page.clock.set_fixed_time("2027-04-11T12:00:00")
    for title, day in [
        ("Past hike", "2027-04-10"),
        ("Today’s picnic", "2027-04-11"),
        ("Ideas", ""),
    ]:
        path = client.post(
            "/plans/new", data=form(client.get("/plans/new")) | {"title": title, "start_date": day}
        ).headers["location"]
    add = path + "/items/new"
    assert (
        client.post(
            add, data=form(client.get(add)) | {"name": "Bike ride", "place": "Park"}
        ).status_code
        == 303
    )
    page.reload()
    past = page.get_by_role("link", name="Past hike")
    today = page.get_by_role("link", name="Today’s picnic")
    idea = page.get_by_role("link", name="Ideas")
    expect(past).to_be_hidden()
    expect(today).to_be_visible()
    expect(idea).to_contain_text("Bike ride")
    expect(idea).to_contain_text("Park")
    page.get_by_text("Past plans", exact=True).click()
    expect(past).to_be_visible()
    expect(page.get_by_role("button", name="Archive for me")).to_have_count(0)
    options = page.locator("li").filter(has=idea).locator("summary")
    expect(options).to_have_accessible_name("Options for Ideas")
    options.click()
    page.get_by_role("button", name="Archive for me").click()
    expect(page.get_by_text("Archived plans (1)")).to_be_visible()
    page.reload()
    expect(idea).to_be_hidden()
    expect(today).to_be_visible()
    page.get_by_text("Archived plans (1)").click()
    expect(idea).to_be_visible()
    page.get_by_role("button", name="Restore").click()
    expect(idea).to_contain_text("Bike ride")
    expect(page.get_by_text("Archived plans (1)")).to_have_count(0)
    page.clock.set_fixed_time("2027-04-12T00:01:00")
    page.reload()
    expect(today).to_be_hidden()
    expect(idea).to_be_visible()
    page.get_by_text("Past plans", exact=True).click()
    expect(today).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
