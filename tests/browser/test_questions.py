from fastapi.testclient import TestClient
from playwright.sync_api import Browser, Page, expect

from .conftest import join_plan


def test_r16_yellowstone_meeting_change(
    owner_page: Page, browser: Browser, base_url: str, guest: TestClient, other_client: TestClient
) -> None:
    owner = owner_page
    owner.set_viewport_size({"width": 1366, "height": 900})
    owner.get_by_role("link", name="New plan").click()
    owner.get_by_label("Title").fill("Yellowstone")
    owner.get_by_role("button", name="Create plan").click()
    owner.get_by_role("link", name="Add activity", exact=True).click()
    owner.get_by_label("Name").fill("Old Faithful")
    owner.get_by_role("button", name="Add activity").click()
    owner.get_by_label("Plan options").click()
    owner.get_by_role("link", name="Edit plan").click()
    owner.get_by_label("Start date").fill("2027-06-12")
    owner.get_by_label("Trip overview").fill(
        "Bring water and a warm layer. We’ll follow the boardwalk to the geysers."
    )
    owner.get_by_role("button", name="Save changes").click()
    owner.get_by_role("link", name="Edit Old Faithful").click()
    owner.get_by_label("Date", exact=True).fill("2027-06-12")
    owner.get_by_label("Start time").fill("10:00")
    owner.get_by_label("End time").fill("11:00")
    owner.get_by_text("Place and details").click()
    owner.get_by_label("Place or meeting point").fill("Visitor Education Center")
    owner.get_by_role("button", name="Save changes").click()
    owner.get_by_role("link", name="Add activity", exact=True).click()
    owner.get_by_label("Name").fill("Meet for breakfast")
    owner.get_by_label("Start time").fill("09:00")
    owner.get_by_label("End time").fill("10:15")
    owner.get_by_text("Place and details").click()
    owner.get_by_label("Place or meeting point").fill("Old Faithful Inn")
    owner.get_by_label("Details").fill("Meet by the fireplace in the lobby.")
    owner.get_by_role("button", name="Add activity").click()
    expect(owner.get_by_role("alert")).to_contain_text("Old Faithful” (10:00–11:00)")
    expect(owner.get_by_label("End time")).to_be_focused()
    expect(owner.get_by_label("Details")).to_have_value("Meet by the fireplace in the lobby.")
    owner.get_by_label("End time").fill("10:00")
    owner.get_by_role("button", name="Add activity").click()
    owner.get_by_role("link", name="Share").click()
    owner.get_by_role("checkbox", name="Ask questions").check()
    owner.get_by_role("button", name="Create link").click()
    link = owner.get_by_label("Plan link").input_value()
    owner.get_by_role("link", name="Back to plan").click()
    expect(owner.get_by_role("heading", name="Yellowstone")).to_be_visible()
    friend = browser.new_page(viewport={"width": 390, "height": 844})
    join_plan(friend, base_url, guest, link)
    expect(friend.get_by_role("link", name="Suggest")).to_have_count(0)
    friend.get_by_role("link", name="Ask a question").click()
    question = "My bus is late. Could we meet 15 minutes later?"
    friend.get_by_label("Your question").fill(question)
    friend.context.set_offline(True)
    friend.get_by_role("button", name="Send question").click()
    expect(friend.get_by_role("status")).to_contain_text("Save unconfirmed")
    expect(friend.get_by_label("Your question")).to_have_value(question)
    friend.context.set_offline(False)
    friend.get_by_role("button", name="Send question").click()
    expect(friend.get_by_text("Question posted", exact=False)).to_be_visible()
    owner.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(owner.get_by_text(question)).to_be_visible()
    owner.get_by_role("link", name="Edit Meet for breakfast").click()
    owner.get_by_label("Start time").fill("09:15")
    owner.get_by_role("button", name="Save changes").click()
    owner.get_by_role("link", name="Answer", exact=True).click()
    expect(owner.get_by_text("Asked by Jin Lee", exact=False)).to_be_visible()
    owner.get_by_label("Your answer").fill(
        "Yes, breakfast starts at 09:15. We’ll still reach the geyser by 10:00."
    )
    owner.get_by_role("button", name="Publish answer").click()
    expect(owner.get_by_role("link", name="Manage answer")).to_be_visible()
    friend.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(friend.get_by_role("heading", name=question)).to_be_visible()
    reader = browser.new_page(viewport={"width": 320, "height": 760}, timezone_id="America/Chicago")
    join_plan(reader, base_url, other_client, link)
    expect(reader.locator(".item").first).to_contain_text("09:15–10:00")
    expect(reader.get_by_text("Meet by the fireplace in the lobby.")).to_be_visible()
    expect(reader.get_by_role("heading", name="Old Faithful")).to_be_visible()
    assert "My bus is late" in reader.content() and "Maya Lee" in reader.content()
    reader.get_by_role("link", name="Questions & answers").click()
    expect(reader.get_by_text("Yes, breakfast starts", exact=False)).to_be_in_viewport()
    stamp = reader.locator("[data-instant]").last
    assert stamp.evaluate(
        "e => e.textContent === new Date(e.dateTime).toLocaleString(undefined, {dateStyle:'medium', timeStyle:'short'})"
    )
    for width in (320, 390, 1366):
        reader.set_viewport_size({"width": width, "height": 800})
        for size in ("100%", "200%"):
            reader.evaluate("size => document.documentElement.style.fontSize = size", size)
            assert reader.evaluate("document.documentElement.scrollWidth <= innerWidth")
    reader.close()
    friend.close()


def test_r15_teacher_controls_publication(
    owner_page: Page, browser: Browser, base_url: str, guest: TestClient
) -> None:
    teacher = owner_page
    teacher.get_by_role("link", name="New plan").click()
    teacher.get_by_label("Title").fill("School trip")
    teacher.get_by_role("button", name="Create plan").click()
    teacher.get_by_role("link", name="Share").click()
    teacher.get_by_role("button", name="Create link").click()
    link = teacher.get_by_label("Plan link").input_value()
    student = browser.new_page(viewport={"width": 320, "height": 760})
    join_plan(student, base_url, guest, link)
    expect(student.get_by_role("link", name="Ask a question")).to_have_count(0)
    teacher.get_by_role("checkbox", name="Ask questions").check()
    teacher.get_by_role("button", name="Save permissions").click()
    expect(teacher.get_by_text("Questions only")).to_be_visible()
    student.reload()
    student.get_by_role("link", name="Ask a question").click()
    student.get_by_label("Your question").fill("I'm Alex. Where is the bus?")
    student.get_by_role("button", name="Send question").click()
    expect(student.get_by_text("Question posted", exact=False)).to_be_visible()
    teacher.get_by_role("link", name="Back to plan").click()
    teacher.get_by_role("link", name="Answer", exact=True).click()
    teacher.get_by_label("Your answer").fill("Outside the library.")
    teacher.get_by_role("button", name="Publish answer").click()
    teacher.get_by_role("link", name="Share").click()
    teacher.get_by_role("checkbox", name="Ask questions").uncheck()
    teacher.get_by_role("button", name="Save permissions").click()
    expect(teacher.get_by_text("View only")).to_be_visible()
    student.reload()
    expect(student.get_by_text("Outside the library.")).to_be_visible()
    expect(student.get_by_role("link", name="Ask a question")).to_have_count(0)
    assert "Alex" in student.content() and "Asked by Jin Lee" in student.content()
    teacher.get_by_role("link", name="Back to plan").click()
    teacher.get_by_role("link", name="Manage answer").click()
    teacher.get_by_role("button", name="Withdraw answer").click()
    expect(teacher.get_by_role("heading", name="School trip")).to_be_visible()
    student.reload()
    expect(student.get_by_text("Outside the library.")).to_have_count(0)
    student.close()


def test_question_correction_without_scripts(
    owner_page: Page, browser: Browser, base_url: str, guest: TestClient
) -> None:
    owner = owner_page
    owner.get_by_role("link", name="New plan").click()
    owner.get_by_label("Title").fill("School trip")
    owner.get_by_role("button", name="Create plan").click()
    owner.get_by_role("link", name="Share").click()
    owner.get_by_role("checkbox", name="Ask questions").check()
    owner.get_by_role("button", name="Create link").click()
    student = browser.new_page(java_script_enabled=False)
    join_plan(student, base_url, guest, owner.get_by_label("Plan link").input_value())
    student.get_by_role("link", name="Ask a question").click()
    question = student.get_by_label("Your question")
    question.fill("Bus stop?")
    # Simulate a committed submission whose response never reached the form.
    data = student.locator("main form").evaluate("form => Object.fromEntries(new FormData(form))")
    assert student.request.post(student.url, form=data, max_redirects=0).status == 303
    question.fill("Which gate?")
    student.get_by_role("button", name="Send question").click()
    expect(student.get_by_text("Which gate?")).to_be_visible()
    expect(student.get_by_text("Bus stop?")).to_have_count(0)
    expect(student.get_by_role("link", name="Open plan in new tab")).to_be_visible()
    student.close()
    owner.get_by_role("link", name="Back to plan").click()
    expect(owner.get_by_text("Bus stop?")).to_have_count(1)
    expect(owner.get_by_text("Which gate?")).to_have_count(0)
