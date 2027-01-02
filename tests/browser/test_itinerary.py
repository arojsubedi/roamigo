from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from playwright.sync_api import Browser, Page, Route, expect

from tests.helpers import change, form, link

from .conftest import join_plan


def test_switching_itinerary_days_keeps_the_page(owner_page: Page) -> None:
    page = owner_page
    page.get_by_role("link", name="New plan").click()
    page.get_by_label("Title").fill("New Year trip")
    page.get_by_text("Dates and trip overview").click()
    page.get_by_label("Start date").fill("2027-01-01")
    page.get_by_label("End date").fill("2027-01-03")
    page.get_by_label("Trip overview").fill("Meet by the station.")
    page.get_by_role("button", name="Create plan").click()
    expect(page.get_by_role("heading", name="New Year trip")).to_be_visible()
    page.wait_for_load_state("domcontentloaded")
    plan_url = page.url
    page.evaluate("window.originalNote = document.querySelector('#overview')")
    day_nav = page.get_by_role("navigation", name="Itinerary days")
    page.evaluate("document.fonts.ready")
    position = day_nav.bounding_box()
    expect(page.locator("#overview")).to_be_hidden()
    page.get_by_role("button", name="Trip overview").click()
    expect(page.locator("#overview")).to_be_visible()
    assert day_nav.bounding_box() == position
    page.keyboard.press("Escape")
    saturday = day_nav.get_by_role("link", name="Sat, Jan 2")
    saturday.press("Enter")
    assert page.evaluate("window.originalNote === document.querySelector('#overview')")
    expect(saturday).to_be_focused()
    expect(saturday).to_have_attribute("aria-current", "page")
    expect(page.get_by_role("heading", name="Saturday, January 2")).to_be_visible()
    expect(page.get_by_role("heading", name="Friday, January 1")).to_be_hidden()
    expect(page.get_by_role("heading", name="Sunday, January 3")).to_be_hidden()
    expect(page).to_have_url(f"{plan_url}?day=2027-01-02")
    expect(page.get_by_role("link", name="Add activity", exact=True)).to_have_attribute(
        "href", f"{urlsplit(plan_url).path}/items/new?day=2027-01-02"
    )

    day_nav.get_by_role("link", name="Sun, Jan 3").click()
    expect(page.get_by_role("heading", name="Sunday, January 3")).to_be_visible()
    page.go_back()
    expect(saturday).to_have_attribute("aria-current", "page")
    expect(page.get_by_role("heading", name="Saturday, January 2")).to_be_visible()
    page.go_forward()
    expect(page.get_by_role("heading", name="Sunday, January 3")).to_be_visible()
    assert page.evaluate("window.originalNote === document.querySelector('#overview')")
    page.set_viewport_size({"width": 1366, "height": 900})
    page.reload()
    expect(day_nav.get_by_role("link", name="Sun, Jan 3")).to_have_attribute("aria-current", "page")
    expect(page.get_by_role("heading", name="Friday, January 1")).to_be_hidden()
    day_nav.get_by_role("link", name="All days").click()
    expect(page.get_by_role("heading", name="Friday, January 1")).to_be_visible()
    expect(page.get_by_role("heading", name="Sunday, January 3")).to_be_visible()


def test_reader_day_links_work_offline_and_without_javascript(
    browser: Browser, base_url: str, client: TestClient, guest: TestClient, other_client: TestClient
) -> None:
    plan = client.post(
        "/plans/new",
        data=form(client.get("/plans/new"))
        | {"title": "New Year trip", "start_date": "2027-01-01", "end_date": "2027-01-03"},
    ).headers["location"]
    change(client, plan, "issue")
    share_path = link(client, plan + "/share")

    reader = browser.new_page(
        base_url=base_url, viewport={"width": 320, "height": 740}, has_touch=True
    )
    join_plan(reader, base_url, guest, share_path)
    reader.context.set_offline(True)
    reader.get_by_role("link", name="Sun, Jan 3").tap()
    expect(reader.get_by_role("heading", name="Sunday, January 3")).to_be_visible()
    expect(reader.get_by_role("heading", name="Friday, January 1")).to_be_hidden()
    expect(reader.get_by_role("link", name="Add activity", exact=True)).to_have_count(0)
    reader.close()

    fallback = browser.new_page(base_url=base_url, java_script_enabled=False)
    join_plan(fallback, base_url, other_client, share_path)
    fallback.get_by_role("link", name="Sat, Jan 2").click()
    expect(fallback.get_by_role("heading", name="Saturday, January 2")).to_be_visible()
    expect(fallback.get_by_role("heading", name="Sunday, January 3")).to_be_hidden()
    fallback.close()


def test_mobile_day_change_and_unscheduling(owner_page: Page) -> None:
    page = owner_page
    page.get_by_role("link", name="New plan").click()
    page.get_by_label("Title").fill("Weekend by the lake")
    page.get_by_text("Dates and trip overview").click()
    page.get_by_label("Start date").fill("2027-04-10")
    page.get_by_label("End date").fill("2027-04-11")
    page.get_by_role("button", name="Create plan").click()
    page.get_by_role("link", name="Sun, Apr 11").click()
    page.get_by_role("link", name="Add activity", exact=True).click()
    expect(page.get_by_label("Date", exact=True)).to_have_count(0)
    expect(page.get_by_text("Sunday, April 11, 2027")).to_be_visible()
    page.get_by_label("Name").fill("Train")
    page.get_by_label("Start time").fill("10:00")
    page.get_by_label("End time").fill("11:00")
    page.get_by_role("button", name="Add activity").click()
    expect(page.locator("time")).to_have_text(["10:00", "11:00"])

    sunday = page.get_by_role("link", name="Sun, Apr 11")
    page.get_by_role("link", name="Edit Train").click()
    picker = page.get_by_label("Date", exact=True)
    expect(picker).to_have_attribute("min", "2027-04-10")
    expect(picker).to_have_attribute("max", "2027-04-11")
    picker.fill("2027-04-12")
    assert picker.evaluate("input => input.validity.rangeOverflow")
    page.get_by_role("link", name="Weekend by the lake").click()
    expect(sunday).to_have_attribute("aria-current", "page")
    page.get_by_role("link", name="All days").click()
    sunday.click()
    page.get_by_role("link", name="Share").click()
    page.get_by_role("button", name="Create link").click()
    expect(page.get_by_label("Plan link")).to_be_visible()
    page.get_by_role("link", name="Back to plan").click()
    expect(sunday).to_have_attribute("aria-current", "page")

    page.get_by_role("link", name="Edit plan").click()
    page.get_by_label("End date").clear()
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_role("alert")).to_contain_text("Train")
    page.get_by_role("button", name="Move items and save").click()
    expect(page.get_by_role("heading", name="Unscheduled")).to_be_visible()
    expect(page.get_by_role("heading", name="Train")).to_be_visible()
    expect(page.locator("time")).to_have_count(0)
    expect(page.get_by_role("link", name="All days")).to_have_count(0)


def test_r7_network_retry_and_competing_editor(owner_page: Page) -> None:
    page = owner_page
    page.get_by_role("link", name="New plan").click()
    page.get_by_label("Title").fill("Weekend")
    page.get_by_role("button", name="Create plan").click()
    page.get_by_role("link", name="Add activity", exact=True).click()
    page.get_by_label("Name").fill("Museum")

    def lose_response(route: Route) -> None:
        result = route.fetch(max_redirects=0)
        assert result.status == 303
        route.abort()

    page.route("**/items/new", lose_response, times=1)
    page.get_by_role("button", name="Add activity").click()
    expect(page.get_by_role("status")).to_contain_text("Save unconfirmed")
    expect(page.get_by_label("Name")).to_have_value("Museum")
    page.get_by_role("button", name="Add activity").click()
    expect(page.get_by_role("heading", name="Museum")).to_have_count(1)

    page.get_by_role("link", name="Edit Museum").click()
    page.get_by_label("Name").fill("Picnic")
    other = page.context.new_page()
    other.goto(page.url)
    other.get_by_label("Name").fill("Gallery")
    other.get_by_role("button", name="Save changes").click()
    expect(other.get_by_role("heading", name="Gallery")).to_be_visible()
    other.close()

    page.context.set_offline(True)
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(page.get_by_role("status")).to_contain_text("out of date")
    expect(page.get_by_role("button", name="Refresh")).to_have_count(0)
    page.context.set_offline(False)
    expect(page.get_by_role("status")).to_contain_text("The plan changed")
    expect(page.get_by_label("Name")).to_have_value("Picnic")
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_role("alert")).to_contain_text("Gallery")
    expect(page.get_by_label("Name")).to_have_value("Picnic")
    page.get_by_role("button", name="Reapply changes").click()
    expect(page.get_by_role("heading", name="Picnic")).to_be_visible()


def test_r12_keyboard_and_long_titles_reflow(owner_page: Page) -> None:
    page = owner_page
    page.set_viewport_size({"width": 320, "height": 740})
    new_plan = page.get_by_role("link", name="New plan")
    new_plan.focus()
    page.keyboard.press("Enter")
    page.get_by_label("Title").fill("湖での週末 " + "LongTitle" * 19)
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", level=1)).to_contain_text("湖での週末")
    page.wait_for_load_state("load")
    page.evaluate("document.fonts.ready")
    for width in (320, 390, 1366):
        page.set_viewport_size({"width": width, "height": 740})
        for size in ("100%", "200%"):
            page.evaluate("size => document.documentElement.style.fontSize = size", size)
            scroll_width, viewport_width = page.evaluate(
                "[document.documentElement.scrollWidth, innerWidth]"
            )
            assert scroll_width <= viewport_width, (width, size, scroll_width, viewport_width)
    page.get_by_role("link", name="Add activity", exact=True).press("Enter")
    page.get_by_label("Name", exact=True).fill("   ")
    page.keyboard.press("Enter")
    expect(page.get_by_role("alert")).to_have_text("Enter a name.")
    expect(page.get_by_label("Name", exact=True)).to_be_focused()

    # The initial document must handle validation if submission bypasses the JS handler.
    with page.expect_navigation():
        page.get_by_label("Name", exact=True).evaluate("field => field.form.submit()")
    expect(page.get_by_role("alert")).to_have_text("Enter a name.")
    expect(page.get_by_label("Name", exact=True)).to_be_focused()


def test_clock_time_stays_the_same_across_viewers(owner_page: Page, browser: Browser) -> None:
    owner = browser.new_page(
        timezone_id="America/Los_Angeles", storage_state=owner_page.context.storage_state()
    )
    owner.goto(owner_page.url)
    owner.get_by_role("link", name="Dinner with friends").click()
    expect(owner.get_by_label("Title")).to_have_value("Dinner with friends")
    owner.get_by_text("Dates and trip overview").click()
    owner.get_by_label("Start date").fill("2027-04-10")
    expect(owner.get_by_label("Time zone", exact=True)).to_have_count(0)
    owner.get_by_role("button", name="Create plan").click()
    owner.get_by_role("link", name="Add activity", exact=True).click()
    expect(owner.get_by_label("Place or meeting point")).to_be_visible()
    owner.get_by_label("Name").fill("Dessert")
    owner.get_by_label("Start time").fill("23:30")
    owner.get_by_label("End time").fill("23:55")
    owner.get_by_label("Place or meeting point").fill("West patio")
    owner.get_by_role("button", name="Add activity").click()
    expect(owner.locator("time")).to_have_text(["23:30", "23:55"])
    expect(owner.locator(".viewer-time")).to_have_count(0)

    viewer = browser.new_page(
        timezone_id="America/Chicago",
        viewport={"width": 320, "height": 740},
        storage_state=owner.context.storage_state(),
    )
    viewer.goto(owner.url)
    expect(viewer.locator("time")).to_have_text(["23:30", "23:55"])
    expect(viewer.locator(".viewer-time")).to_have_count(0)
    expect(viewer.get_by_text("West patio")).to_be_visible()
    assert viewer.evaluate("document.documentElement.scrollWidth <= innerWidth")
    viewer.get_by_role("link", name="Edit plan").click()
    expect(viewer.locator("#zone")).to_have_count(0)
    viewer.close()
    owner.close()


def test_corrected_draft_after_interrupted_save(owner_page: Page) -> None:
    page = owner_page
    page.set_viewport_size({"width": 320, "height": 740})
    page.get_by_role("link", name="New plan").click()
    page.get_by_label("Title").fill("Yellowstone")
    page.get_by_role("button", name="Create plan").click()
    page.get_by_role("link", name="Add activity", exact=True).click()
    page.wait_for_load_state("load")
    page.get_by_label("Name").fill("Breakfast")
    place = page.get_by_label("Place or meeting point")
    place.fill("Lobby")
    add = page.get_by_role("button", name="Add activity")
    page.route("**/items/new", lambda route: route.abort(), times=1)
    add.click()
    expect(page.get_by_role("status")).to_contain_text("Save unconfirmed")

    def drop_confirmation(route: Route) -> None:
        assert route.fetch(max_redirects=0).status == 303
        route.abort()

    place.fill("North gate")
    page.route("**/items/new", drop_confirmation, times=1)
    with page.expect_event("requestfailed", predicate=lambda req: req.method == "POST"):
        add.click()
    expect(page.get_by_role("status")).to_contain_text("Save unconfirmed")
    place.fill("South gate")
    add.click()
    expect(page.get_by_role("heading", level=1)).to_be_focused()
    expect(page.get_by_text("South gate")).to_be_visible()
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {value: undefined})")
    page.get_by_role("button", name="Copy draft").click()
    assert "South gate" in page.evaluate("window.getSelection().toString()")
    page.evaluate("document.documentElement.style.fontSize = '200%'")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    with page.expect_popup() as opened:
        page.get_by_role("link", name="Open plan in new tab").click()
    saved = opened.value
    expect(saved.get_by_text("North gate")).to_be_visible()
    expect(saved.get_by_role("heading", name="Breakfast")).to_have_count(1)
    expect(saved.get_by_text("South gate")).to_have_count(0)
    saved.close()
    expect(page.get_by_text("South gate")).to_be_visible()


def test_r21_add_beside_saved_stops_and_check_times_before_save(
    owner_page: Page, client: TestClient
) -> None:
    page = owner_page
    saturday, sunday = "2027-04-10", "2027-04-11"
    plan = client.post(
        "/plans/new",
        data=form(client.get("/plans/new"))
        | {"title": "Yellowstone", "start_date": saturday, "end_date": sunday},
    ).headers["location"]
    add = plan + "/items/new"
    for day, name in [(saturday, "Trailhead"), (sunday, "Train")]:
        assert (
            client.post(
                add,
                data=form(client.get(add))
                | {"day": day, "name": name, "start_time": "09:00", "end_time": "10:00"},
            ).status_code
            == 303
        )

    page.set_viewport_size({"width": 320, "height": 760})
    page.goto(plan)
    page.get_by_role("link", name="Add activity for Saturday").click()
    expect(page.get_by_role("heading", name="Saturday, April 10, 2027")).to_be_visible()
    expect(page.get_by_text("Trailhead")).to_be_visible()
    expect(page.get_by_text("Train")).to_have_count(0)
    page.get_by_label("Name").fill("Picnic")
    start = page.get_by_label("Start time")
    end = page.get_by_label("End time")
    error = page.locator("#clock-error")
    end.fill("09:00")
    assert not page.page_errors()
    expect(error).to_have_text("Add a start time first.")
    start.fill("10:00")
    expect(error).to_have_text("Choose a later end time.")
    expect(start).to_be_focused()
    page.wait_for_load_state("load")
    page.evaluate("document.fonts.ready")
    for width in (1280, 320):
        page.set_viewport_size({"width": width, "height": 760})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert error.evaluate(
            "node => node.clientHeight <= Math.ceil(parseFloat(getComputedStyle(node).lineHeight))"
        )
    end.fill("10:00")
    expect(end).to_have_attribute("aria-invalid", "true")
    page.get_by_role("button", name="Add activity").click()
    expect(end).to_be_focused()
    expect(page.get_by_label("Name")).to_have_value("Picnic")
    start.fill("09:30")
    expect(error).to_contain_text("Overlaps “Trailhead”")
    end.fill("11:00")
    start.fill("10:00")
    expect(error).to_be_empty()
    page.get_by_role("button", name="Add activity").click()
    page.get_by_role("link", name="Edit Picnic").click()
    expect(page.locator(".schedule-preview:visible")).to_contain_text("Trailhead")
    expect(page.locator(".schedule-preview strong")).to_have_text(["Trailhead", "Train"])
    picker = page.get_by_label("Date", exact=True)
    picker.fill(sunday)
    expect(page.get_by_text("Sun, Apr 11", exact=True)).to_be_visible()
    expect(page.get_by_text("Train", exact=True)).to_be_visible()
    expect(page.get_by_text("Trailhead", exact=True)).to_be_hidden()
    page.get_by_role("link", name="Cancel").click()
    page.get_by_role("link", name="All days").click()
    page.get_by_role("link", name="Add activity", exact=True).click()
    picker.fill(saturday)
    expect(page.locator(".schedule-preview:visible strong")).to_have_text(["Trailhead", "Picnic"])
    picker.fill(sunday)
    expect(page.locator(".schedule-preview:visible strong")).to_have_text(["Train"])


def test_r21_no_script_time_validation_preserves_draft(
    owner_page: Page, browser: Browser, base_url: str, client: TestClient
) -> None:
    plan = client.post(
        "/plans/new",
        data=form(client.get("/plans/new")) | {"title": "Hike", "start_date": "2027-04-10"},
    ).headers["location"]
    page = browser.new_page(
        base_url=base_url,
        storage_state=owner_page.context.storage_state(),
        java_script_enabled=False,
    )
    page.goto(plan)
    page.get_by_role("link", name="Add activity", exact=True).click()
    page.get_by_label("Name").fill("Walk")
    page.get_by_label("Start time").fill("10:00")
    page.get_by_label("End time").fill("09:00")
    page.get_by_role("button", name="Add activity").click()
    expect(page.get_by_role("alert")).to_have_text("Choose a later end time.")
    expect(page.get_by_label("Name")).to_have_value("Walk")
    page.get_by_label("End time").fill("11:00")
    page.get_by_role("button", name="Add activity").click()
    expect(page.get_by_role("heading", name="Walk")).to_be_visible()
    page.close()


def test_r21_time_entered_before_script_load(owner_page: Page, client: TestClient) -> None:
    plan = client.post(
        "/plans/new",
        data=form(client.get("/plans/new")) | {"title": "Walk", "start_date": "2027-04-10"},
    ).headers["location"]
    held: list[Route] = []
    owner_page.route("**/static/app.js", lambda route: held.append(route))
    owner_page.goto(plan + "/items/new?day=2027-04-10", wait_until="commit")
    owner_page.get_by_label("End time").fill("09:00")
    held[0].continue_()
    expect(owner_page.locator("#clock-error")).to_have_text("Add a start time first.")
    owner_page.get_by_label("Start time").fill("08:00")
    expect(owner_page.locator("#clock-error")).to_be_empty()


def test_r24_through_r26_repeat_entry_timeline_and_theme(
    owner_page: Page, client: TestClient
) -> None:
    page = owner_page
    plan = client.post(
        "/plans/new",
        data=form(client.get("/plans/new"))
        | {"title": "Yellowstone", "start_date": "2030-04-10", "end_date": "2030-04-11"},
    ).headers["location"]
    page.set_viewport_size({"width": 1280, "height": 800})
    page.goto(plan)
    page.get_by_role("link", name="Wed, Apr 10").click()
    page.get_by_role("link", name="Add activity", exact=True).click()
    page.wait_for_load_state()
    name = page.get_by_label("Name", exact=True)
    name.fill("Lunch")
    page.get_by_label("Account menu").click()
    dark = page.get_by_role("switch", name="Dark mode")
    dark.press("Space")
    expect(dark).to_be_checked()
    page.keyboard.press("Escape")
    expect(name).to_have_value("Lunch")
    page.get_by_label("Start time").fill("12:00")
    page.get_by_label("End time").fill("13:15")
    page.evaluate("window.originalHeader = document.querySelector('header')")
    page.get_by_label("Keep adding activities").check()
    page.get_by_role("button", name="Add activity").click()
    expect(name).to_have_value("")
    expect(name).to_be_focused()
    assert page.evaluate("window.originalHeader === document.querySelector('header')")
    expect(page.locator("#start_time")).to_have_value("")
    expect(page.locator(".schedule-preview")).to_contain_text("1 hr 15 min")
    preview = page.locator(".schedule-preview").bounding_box()
    field = name.bounding_box()
    assert preview and field and preview["x"] > field["x"] + field["width"]
    page.set_viewport_size({"width": 320, "height": 760})
    preview = page.locator(".schedule-preview").bounding_box()
    field = name.bounding_box()
    assert preview and field and preview["y"] > field["y"] + field["height"]
    page.get_by_text("Wednesday, April 10 · Schedule").click()
    expect(page.get_by_label("Keep adding activities")).to_be_checked()
    page.get_by_label("Keep adding activities").uncheck()
    expect(page.get_by_text("Lunch")).to_be_hidden()
    name.fill("Walk")
    page.get_by_label("Start time").fill("09:00")
    page.get_by_label("End time").fill("10:30")
    page.get_by_role("button", name="Add activity").click()
    toggle = page.get_by_role("link", name="Timeline")
    expect(page.get_by_role("link", name="List", exact=True)).to_have_attribute(
        "aria-current", "page"
    )
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    expect(page.locator(".time-gap")).to_be_hidden()
    toggle.press("Enter")
    expect(page.get_by_text("1 hr 30 min open")).to_be_visible()
    expect(page.locator(".item h3")).to_have_text(["Walk", "Lunch"])
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("link", name="Thu, Apr 11").click()
    expect(page.locator(".time-gap")).to_be_hidden()
    page.get_by_role("link", name="Wed, Apr 10").click()
    expect(page.locator(".time-gap")).to_be_visible()
    page.reload()
    expect(toggle).to_have_attribute("aria-current", "page")
    page.get_by_label("Account menu").click()
    expect(dark).to_be_checked()
    dark.click()
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    page.keyboard.press("Escape")
    edit = page.get_by_role("link", name="Edit Walk")
    edit.focus()
    expect(edit.locator("svg")).to_have_css("opacity", "1")
    edit.press("Enter")
    expect(name).to_have_value("Walk")


def test_r27_r28_switch_and_fill_a_gap(owner_page: Page, client: TestClient) -> None:
    page = owner_page
    plan = client.post(
        "/plans/new",
        data=form(client.get("/plans/new")) | {"title": "Day out", "start_date": "2030-04-10"},
    ).headers["location"]
    add = plan + "/items/new"
    for name, start, end in [("Walk", "09:00", "10:00"), ("Lunch", "11:00", "12:00")]:
        assert (
            client.post(
                add,
                data=form(client.get(add))
                | {"name": name, "day": "2030-04-10", "start_time": start, "end_time": end},
            ).status_code
            == 303
        )
    page.goto(plan)
    timeline = page.get_by_role("link", name="Timeline")
    timeline.click()
    gap = page.get_by_role("link", name="Add activity between 10:00 and 11:00")
    gap.click()
    start_time = page.get_by_label("Start time")
    end_time = page.get_by_label("End time")
    expect(start_time).to_have_value("10:00")
    expect(end_time).to_have_value("11:00")
    page.wait_for_load_state()
    page.evaluate("window.header = document.querySelector('header')")
    page.get_by_role("link", name="Edit Walk").click()
    field = page.get_by_label("Name", exact=True)
    expect(field).to_have_value("Walk")
    expect(page.locator(".preview-stop[aria-current]")).to_contain_text("Walk")
    expect(page.locator("[data-unschedule]")).to_be_hidden()
    day = page.get_by_label("Date", exact=True)
    day.clear()
    expect(page.locator("[data-unschedule]")).to_be_visible()
    day.fill("2030-04-10")
    expect(start_time).to_have_value("09:00")
    field.fill("Hike")
    lunch = page.get_by_role("link", name="Edit Lunch")
    lunch.click()
    page.keyboard.press("Escape")
    expect(field).to_have_value("Hike")
    end_time.fill("11:15")
    lunch.click()
    page.get_by_role("button", name="Save and continue").click()
    expect(page.get_by_role("alert")).to_contain_text("Overlaps “Lunch”")
    expect(field).to_have_value("Hike")
    end_time.fill("10:00")
    lunch.click()
    page.get_by_role("button", name="Save and continue").click()
    expect(field).to_have_value("Lunch")
    expect(page.get_by_role("link", name="Edit Hike")).to_be_visible()
    field.fill("Draft")
    gap.click()
    page.context.set_offline(True)
    page.get_by_role("button", name="Discard changes").click()
    expect(page.get_by_role("status")).to_contain_text("draft is still here")
    expect(field).to_have_value("Draft")
    page.context.set_offline(False)
    gap.click()
    page.get_by_role("button", name="Discard changes").click()
    expect(start_time).to_have_value("10:00")
    expect(end_time).to_have_value("11:00")
    assert page.evaluate("window.header === document.querySelector('header')")
    field.fill("Coffee")
    end_time.fill("10:45")
    page.get_by_role("button", name="Add activity").click()
    expect(timeline).to_have_attribute("aria-current", "page")
    expect(page.get_by_text("15 min open")).to_be_visible()
    page.get_by_role("link", name="Edit Coffee").click()
    page.get_by_text("Remove activity", exact=True).click()
    page.get_by_role("button", name="Confirm removal").click()
    expect(page.get_by_text("Activity removed.")).to_be_visible()
    expect(gap).to_be_visible()
    expect(field).to_have_count(0)
    assert not page.page_errors()


def test_r29_long_trip_navigation(owner_page: Page, client: TestClient) -> None:
    page = owner_page
    plan = client.post(
        "/plans/new",
        data=form(client.get("/plans/new"))
        | {"title": "Road trip", "start_date": "2030-04-01", "end_date": "2030-04-30"},
    ).headers["location"]
    add = plan + "/items/new"
    assert (
        client.post(
            add,
            data=form(client.get(add))
            | {"name": "Flight", "day": "2030-04-30", "start_time": "11:00", "end_time": "12:30"},
        ).status_code
        == 303
    )
    page.set_viewport_size({"width": 320, "height": 740})
    page.goto(plan)
    toggle = page.get_by_role("link", name="Timeline")
    toggle.click()
    page.evaluate("window.scrollTo(0,document.body.scrollHeight)")
    nav = page.get_by_role("navigation", name="Itinerary days")
    expect(nav).to_be_in_viewport()
    expect(page.get_by_role("heading", name="Flight")).to_be_hidden()
    page.context.set_offline(True)
    first = nav.get_by_role("link", name="Mon, Apr 1", exact=True)
    first.click()
    expect(first).to_have_attribute("aria-current", "page")
    last = nav.get_by_role("link", name="Tue, Apr 30")
    last.click()
    expect(page.get_by_role("heading", name="Flight")).to_be_in_viewport()
    expect(toggle).to_have_attribute("aria-current", "page")
    expect(last).to_be_in_viewport()
    expect(page.get_by_role("link", name="Add activity", exact=True)).to_have_attribute(
        "href", add + "?day=2030-04-30&view=timeline"
    )
    page.go_back()
    expect(first).to_have_attribute("aria-current", "page")
    page.go_forward()
    expect(last).to_have_attribute("aria-current", "page")
    page.context.set_offline(False)
    page.reload()
    expect(toggle).to_have_attribute("aria-current", "page")
    expect(last).to_be_in_viewport()
    page.get_by_role("button", name="Previous day", exact=True).click()
    expect(nav.get_by_role("link", name="Mon, Apr 29")).to_have_attribute("aria-current", "page")
    page.get_by_role("link", name="All days").click()
    page.get_by_role("button", name="Tuesday, April 30 · 1 activity").click()
    expect(page.get_by_role("heading", name="Flight")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_empty_day_note_follows_activity_date(owner_page: Page, client: TestClient) -> None:
    page = owner_page
    plan = client.post(
        "/plans/new",
        data=form(client.get("/plans/new"))
        | {"title": "Day walks", "start_date": "2030-04-01", "end_date": "2030-04-02"},
    ).headers["location"]
    note = "Bring a jacket. " * 10 + "Meet at the lodge."
    edit_note = plan + "/notes/2030-04-02"
    client.post(edit_note, data=form(client.get(edit_note)) | {"note": note})
    page.goto(plan)
    expect(page.get_by_role("button", name="Tuesday, April 2 · Open day")).to_be_visible()
    page.get_by_role("link", name="Add activity", exact=True).click()
    date = page.get_by_label("Date", exact=True)
    date.fill("2030-04-02")
    expect(page.get_by_text(note, exact=True)).to_be_hidden()
    page.get_by_role("button", name="Read full note").click()
    expect(page.get_by_text(note, exact=True)).to_be_visible()
    page.keyboard.press("Escape")
    date.fill("2030-04-01")
    expect(page.locator(".day-note")).to_be_hidden()


def test_shared_timeline_refresh_and_day_note(
    owner_page: Page, client: TestClient, guest: TestClient, browser: Browser, base_url: str
) -> None:
    page = owner_page
    plan = client.post(
        "/plans/new",
        data=form(client.get("/plans/new"))
        | {"title": "Yellowstone", "start_date": "2030-04-01", "end_date": "2030-04-07"},
    ).headers["location"]
    add = plan + "/items/new"
    assert (
        client.post(
            add,
            data=form(client.get(add))
            | {"name": "Walk", "day": "2030-04-07", "start_time": "10:00", "end_time": "11:00"},
        ).status_code
        == 303
    )
    page.goto(plan)
    page.get_by_role("link", name="Sun, Apr 7").click()
    page.get_by_role("link", name="Timeline").click()
    url = page.url
    assert url.endswith("?day=2030-04-07&view=timeline")
    page.evaluate("window.schedule = document.querySelector('[data-itinerary]')")
    with page.expect_response(url):
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_function("!refreshing")
    assert page.evaluate("window.schedule === document.querySelector('[data-itinerary]')")
    expect(page.locator("#status")).to_be_empty()
    page.get_by_role("link", name="Add note for").click()
    page.get_by_label("Day note").fill("Bring water")
    page.get_by_role("button", name="Save note").click()
    expect(page.get_by_text("Bring water")).to_be_visible()
    page.get_by_role("link", name="Add activity", exact=True).click()
    expect(page.get_by_text("Bring water")).to_be_visible()
    page.get_by_role("link", name="Cancel").click()
    expect(page).to_have_url(url)
    page.get_by_role("link", name="Share").click()
    page.get_by_role("button", name="Create link").click()
    invitation = page.get_by_label("Plan link").input_value()
    assert invitation.endswith("?day=2030-04-07&view=timeline")
    reader = browser.new_page(base_url=base_url, viewport={"width": 320, "height": 760})
    join_plan(reader, base_url, guest, invitation)
    for path in [None, url]:
        if path:
            reader.goto(path)
        expect(reader.get_by_role("link", name="Timeline")).to_have_attribute(
            "aria-current", "page"
        )
        expect(reader.get_by_role("link", name="Sun, Apr 7")).to_have_attribute(
            "aria-current", "page"
        )
        expect(reader.get_by_text("Bring water")).to_be_visible()
        expect(reader.get_by_role("link", name="Edit note for")).to_have_count(0)
        assert reader.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("link", name="Back to plan").click()
    expect(page).to_have_url(url)
    page.get_by_role("link", name="People", exact=True).click()
    expect(page.locator(".people li")).to_have_count(2)
    page.get_by_role("link", name="Back to plan").click()
    expect(page).to_have_url(url)
    page.get_by_role("link", name="Edit Walk").click()
    page.get_by_label("End time").clear()
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_label("End time")).to_be_focused()
    page.get_by_role("link", name="Cancel").click()
    expect(page).to_have_url(url)
    page.get_by_role("link", name="Edit Walk").click()
    page.get_by_text("Remove activity", exact=True).click()
    page.get_by_role("button", name="Cancel", exact=True).click()
    expect(page.get_by_role("button", name="Confirm removal")).to_be_hidden()
    page.get_by_text("Remove activity", exact=True).click()
    page.get_by_role("button", name="Confirm removal").click()
    expect(
        page.get_by_text("Nothing scheduled yet", exact=True).filter(visible=True)
    ).to_be_visible()
    expect(page.get_by_role("link", name="Add activity", exact=True)).to_be_visible()
    reader.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(reader.get_by_role("heading", name="Walk")).to_have_count(0)
    expect(reader.get_by_text("Bring water")).to_be_visible()
    reader.close()
