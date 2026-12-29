from playwright.sync_api import Page, Route, expect


def test_mobile_day_change_and_unscheduling(owner_page: Page) -> None:
    page = owner_page
    page.get_by_role("link", name="New plan").click()
    page.get_by_label("Title").fill("Weekend by the lake")
    page.locator("summary").click()
    page.get_by_label("Start date").fill("2027-04-10")
    page.get_by_label("End date").fill("2027-04-11")
    page.get_by_label("Time zone", exact=True).fill("America/Denver")
    page.get_by_role("button", name="Create plan").click()
    page.get_by_role("link", name="Sun, Apr 11").click()
    page.get_by_role("link", name="Add an item", exact=True).click()
    expect(page.get_by_label("Date", exact=True)).to_have_value("2027-04-11")
    page.get_by_label("Name").fill("Train")
    page.get_by_label("Start time").fill("10:00")
    page.get_by_role("button", name="Add item").click()
    expect(page.locator("time")).to_have_text("10:00")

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
    page.get_by_role("link", name="Add an item").click()
    page.get_by_label("Name").fill("Museum")

    def lose_response(route: Route) -> None:
        result = route.fetch(max_redirects=0)
        assert result.status == 303
        route.abort()

    page.route("**/items/new", lose_response, times=1)
    page.get_by_role("button", name="Add item").click()
    expect(page.get_by_role("status")).to_contain_text("Save unconfirmed")
    expect(page.get_by_label("Name")).to_have_value("Museum")
    page.get_by_role("button", name="Add item").click()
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
    page.get_by_role("button", name="Refresh").click()
    expect(page.get_by_role("status")).to_contain_text("out of date")
    expect(page.get_by_text("Last checked", exact=False)).to_be_visible()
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
    for width in (320, 390, 1366):
        page.set_viewport_size({"width": width, "height": 740})
        for size in ("100%", "200%"):
            page.evaluate("size => document.documentElement.style.fontSize = size", size)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("link", name="Add an item").press("Enter")
    page.get_by_label("Name", exact=True).fill("   ")
    page.keyboard.press("Enter")
    expect(page.get_by_role("alert")).to_have_text("Enter a name.")
    expect(page.get_by_label("Name", exact=True)).to_be_focused()
