from concurrent.futures import ThreadPoolExecutor
from datetime import date, time

from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from tests.helpers import change, form, join, link, removal, username

from .models import Item, Plan, PlanArchive

SAT = "2027-04-10"
SUN = "2027-04-11"
WEEKEND = {
    "title": "Weekend by the lake",
    "start_date": SAT,
    "end_date": SUN,
}


def submit(client: TestClient, path: str, **values: str) -> str:
    response = client.post(path, data=form(client.get(path)) | values)
    assert response.status_code == 303, response.text
    return response.headers["location"]


def item_path(client: TestClient, path: str, name: str) -> str:
    page = BeautifulSoup(client.get(path + "?day=all").text, "html.parser")
    for anchor in page.select(".item a"):
        if anchor.get("aria-label") == f"Edit {name}":
            return str(anchor["href"])
    raise AssertionError(name)


def test_private_creation_and_retry(client: TestClient, other_client: TestClient) -> None:
    path = "/plans/new"
    fields = form(client.get(path))
    for title in ["  ", "a" * 201, "abc\x00"]:
        assert client.post(path, data=fields | {"title": title}).status_code == 422
    payload = fields | {"title": "休日", "note": "<script>alert(1)</script>"}
    first = client.post(path, data=payload)
    plan = first.headers["location"]
    assert client.post(path, data=payload).headers["location"] == plan
    retry = client.post(path, data=payload | {"title": "different"})
    assert retry.status_code == 409
    assert "different" in retry.text and "&lt;script&gt;" in retry.text
    assert f'href="{plan}"' in retry.text
    assert client.get("/plans").text.count("休日") == 1
    assert "&lt;script&gt;" in client.get(plan).text
    assert "休日" not in other_client.get("/plans").text
    assert other_client.get(plan).status_code == 404
    assert other_client.post(plan + "/edit", data=form(other_client.get(path))).status_code == 404


def test_r2_agenda_order(client: TestClient) -> None:
    plan = submit(client, "/plans/new", title="Weekend")
    add = plan + "/items/new"
    submit(client, add, name="Picnic")
    submit(client, plan + "/edit", **WEEKEND, note="West gate\nBring water")
    submit(client, add, name="Dinner", day=SAT, start_time="18:00", end_time="19:00")
    submit(
        client,
        item_path(client, plan, "Picnic"),
        name="Picnic",
        day=SAT,
        start_time="11:30",
        end_time="12:30",
    )
    submit(client, add, name="Walk", day=SAT, start_time="20:00", end_time="21:00")
    submit(client, add, name="Train", day=SUN, start_time="10:00", end_time="11:00")
    agenda = client.get(plan + "?day=all").text
    labels = ["11:30", "Picnic", "Dinner", "20:00", "Walk", "Train"]
    assert [agenda.index(n) for n in labels] == sorted(agenda.index(n) for n in labels)
    assert "West gate\nBring water" in agenda


def test_r3_range_change_is_atomic(client: TestClient, db: Session) -> None:
    plan = submit(client, "/plans/new", **WEEKEND)
    for name in ["First", "Second"]:
        submit(
            client,
            plan + "/items/new",
            name=name,
            day=SUN,
            start_time="10:00" if name == "First" else "11:00",
            end_time="10:45" if name == "First" else "11:30",
        )
    html = client.get(plan + "?day=all").text
    assert html.index("First") < html.index("Second")
    edit = plan + "/edit"
    draft = form(client.get(edit)) | WEEKEND
    for start in ["", "2027-04-12"]:
        assert client.post(edit, data=draft | {"start_date": start}).status_code == 422
    draft["end_date"] = SAT
    warning = client.post(edit, data=draft)
    assert "First" in warning.text and "Second" in warning.text
    assert "Sunday" in client.get(plan + "?day=all").text
    confirmed = draft | form(warning)

    def interrupt(*args: object) -> None:
        raise SQLAlchemyError("commit interrupted")

    event.listen(Session, "after_flush", interrupt)
    try:
        assert client.post(edit, data=confirmed).status_code == 503
    finally:
        event.remove(Session, "after_flush", interrupt)
    assert "Sunday" in client.get(plan + "?day=all").text
    assert client.post(edit, data=confirmed).status_code == 303
    rows = db.scalars(select(Item).where(Item.plan_id == int(plan.split("/")[-1]))).all()
    assert len(rows) == 2
    assert all(row.day is None and row.start_time is None and row.end_time is None for row in rows)


def test_r4_clock_time_and_removal(client: TestClient) -> None:
    day = "2027-03-14"
    values = {"title": "Cookout", "start_date": day}
    plan = submit(client, "/plans/new", **values)
    agenda = client.get(plan).text
    assert "All days" not in agenda and "Denver" not in agenda
    add = plan + "/items/new"
    draft = form(client.get(add)) | {
        "name": "Fire pit",
        "day": day,
        "start_time": "02:15",
        "end_time": "02:45",
    }
    assert client.post(add, data=draft | {"day": ""}).status_code == 422
    assert client.post(add, data=draft | {"day": SAT}).status_code == 422
    assert client.post(add, data=draft).status_code == 303
    assert "02:15" in client.get(plan).text
    path = item_path(client, plan, "Fire pit")
    submit(client, path, name="Fire pit", place="North", day="", start_time="02:15")
    remove = path.removesuffix("edit") + "delete"
    assert "Fire pit" in client.get(remove).text
    html = client.get(plan).text
    assert "North" in html and "02:15" not in html
    stale = form(client.get(path))
    submit(client, remove)
    lost = client.post(path, data=stale | {"name": "Revised draft"})
    assert lost.status_code == 404 and "Revised draft" in lost.text
    saved = client.get(plan).text
    assert "Fire pit" not in saved and "Revised draft" not in saved


def test_r7_retry_before_revision_and_compare_draft(client: TestClient) -> None:
    plan = submit(client, "/plans/new", **WEEKEND)
    add = plan + "/items/new"
    draft = form(client.get(add)) | {"name": "Museum"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.post(add, data=draft).status_code, range(2)))
    assert results == [303, 303]
    assert client.post(add, data=draft | {"name": "Cafe"}).status_code == 409
    assert client.get(plan).text.count('class="item"') == 1
    edit = item_path(client, plan, "Museum")
    old = form(client.get(edit))
    submit(client, edit, name="Gallery")
    conflict = client.post(edit, data=old | {"name": "Picnic"})
    assert conflict.status_code == 409
    assert "Gallery" in conflict.text and "Picnic" in conflict.text
    assert "Gallery" in client.get(plan).text
    retry = client.post(edit, data=form(conflict) | {"name": "Picnic"})
    assert retry.status_code == 303
    assert "Picnic" in client.get(plan).text


def test_r8_delete_and_child_scope(client: TestClient, db: Session) -> None:
    draft = form(client.get("/plans/new")) | WEEKEND
    plan = client.post("/plans/new", data=draft).headers["location"]
    other = submit(client, "/plans/new", title="Other")
    submit(client, plan + "/items/new", name="Picnic")
    edit = item_path(client, plan, "Picnic")
    forged = edit.replace(plan + "/", other + "/")
    assert client.get(forged).status_code == 404
    assert client.post(forged, data=form(client.get(edit))).status_code == 404
    assert "Picnic" in client.get(plan).text
    submit(client, plan + "/delete")
    assert client.get(plan).status_code == 404
    assert client.post("/plans/new", data=draft).status_code == 409
    assert client.get(other).status_code == 200
    ident = int(plan.split("/")[-1])
    assert db.get(Plan, ident) is None
    assert not db.scalar(select(Item).where(Item.plan_id == ident))


def test_first_timed_item_does_not_need_zone(client: TestClient) -> None:
    day = "2027-11-07"
    plan = submit(client, "/plans/new", title="Fall weekend", start_date=day)
    add = plan + "/items/new"
    fields = form(client.get(add)) | {
        "name": "Last train",
        "day": day,
        "start_time": "01:30",
        "end_time": "02:00",
    }
    assert client.post(add, data=fields).status_code == 303
    assert "01:30" in client.get(plan).text
    invalid = client.post(add, data=form(client.get(add)) | {"name": "Walk", "place": "a" * 301})
    assert invalid.status_code == 422
    assert BeautifulSoup(invalid.text, "html.parser").select_one(
        ".item-optional[open] #place-error"
    )


def test_only_known_starters_prefill_without_creating_plans(client: TestClient) -> None:
    for slug, title in [("day-trip", "Day trip"), ("weekend", "Weekend away"), ("unknown", "")]:
        page = BeautifulSoup(client.get(f"/plans/new?idea={slug}").text, "html.parser")
        field = page.select_one("#title")
        assert field and field["value"] == title
    assert "What are you planning?" in client.get("/plans").text


def test_r14_ranges_points_and_edits(client: TestClient) -> None:
    plan = submit(client, "/plans/new", **WEEKEND)
    add = plan + "/items/new"
    submit(client, add, name="Geysers", day=SAT, start_time="09:00", end_time="10:00")
    base = form(client.get(add)) | {"name": "Bus", "day": SAT}
    for start, end in [
        ("", ""),
        ("11:00", ""),
        ("", "10:00"),
        ("10:00", "10:00"),
        ("11:00", "10:00"),
        ("10:00", "11:00Z"),
    ]:
        assert (
            client.post(add, data=base | {"start_time": start, "end_time": end}).status_code == 422
        )
    for start, end in [
        ("09:00", "09:15"),
        ("09:30", "09:45"),
        ("09:30", "10:00"),
        ("08:00", "09:01"),
        ("08:00", "10:30"),
    ]:
        error = client.post(add, data=base | {"start_time": start, "end_time": end})
        assert error.status_code == 422
        assert "Geysers” (09:00–10:00)" in error.text
        assert "Bus" not in client.get(plan).text
    submit(client, add, name="Breakfast", day=SAT, start_time="08:00", end_time="09:00")
    submit(client, add, name="Bus", day=SAT, start_time="10:00", end_time="10:01")
    submit(client, add, name="Later", day=SAT, start_time="10:01", end_time="10:02")
    submit(client, add, name="Walk", day=SAT, start_time="20:00", end_time="21:00")
    submit(client, add, name="Walk", day=SUN, start_time="09:30", end_time="10:00")
    edit = item_path(client, plan, "Geysers")
    draft = form(client.get(edit)) | {"name": "Geysers", "day": SAT, "start_time": "09:15"}
    error = client.post(edit, data=draft | {"end_time": "10:01"})
    assert error.status_code == 422 and "Bus” (10:00–10:01)" in error.text
    assert client.post(edit, data=draft | {"end_time": "10:00"}).status_code == 303
    assert "09:15" in client.get(plan).text


def test_r14_concurrent_stops_recheck_after_stale_retry(client: TestClient) -> None:
    plan = submit(client, "/plans/new", **WEEKEND)
    add = plan + "/items/new"
    drafts = [
        form(client.get(add)) | {"name": name, "day": SAT, "start_time": start, "end_time": "10:00"}
        for name, start in (("Walk", "09:00"), ("Train", "09:30"))
    ]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda draft: client.post(add, data=draft), drafts))
    assert sorted(response.status_code for response in results) == [303, 409]
    for response, draft in zip(results, drafts, strict=True):
        if response.status_code == 409:
            retry = client.post(add, data=draft | form(response))
            assert retry.status_code == 422 and "Overlaps" in retry.text
    assert client.get(plan).text.count('class="item"') == 1


def test_day_add_is_fixed_and_other_pickers_use_current_range(client: TestClient) -> None:
    plan = submit(client, "/plans/new", **WEEKEND)
    add = plan + "/items/new"
    fixed = add + "?day=" + SAT
    page = client.get(fixed)
    assert "Saturday, April 10, 2027" in page.text and 'type="date"' not in page.text
    assert client.get(add + "?day=2027-04-12").status_code == 404
    assert submit(
        client, fixed, name="Meet", day=SUN, start_time="08:00", end_time="09:00"
    ).startswith(plan + "?day=" + SAT + "&saved=")
    for path in (add, item_path(client, plan, "Meet")):
        doc = BeautifulSoup(client.get(path).text, "html.parser")
        picker = doc.select_one("input[type=date]")
        assert picker and picker["min"] == SAT and picker["max"] == SUN
        draft = form(client.get(path)) | {"name": "Bus", "day": "2027-04-12"}
        assert client.post(path, data=draft).status_code == 422
    sunday = add + "?day=" + SUN
    draft = form(client.get(sunday)) | {"name": "Sunday draft"}
    submit(client, plan + "/edit", title="Saturday only", start_date=SAT)
    stale = client.post(sunday, data=draft)
    assert stale.status_code == 409 and "Sunday draft" in stale.text
    assert f'max="{SAT}"' in stale.text
    assert "Sunday draft" not in client.get(plan).text


def test_r22_previews_and_personal_archive(
    client: TestClient, guest: TestClient, db: Session
) -> None:
    plan = submit(client, "/plans/new", **WEEKEND)
    add = plan + "/items/new"
    submit(client, add, name="Campfire", day=SUN, start_time="18:00", end_time="20:00")
    submit(client, add, name="Lunch", day=SAT, start_time="12:00", end_time="13:00")
    submit(
        client,
        add,
        name="Hike",
        day=SAT,
        start_time="09:00",
        end_time="10:00",
        place="West gate",
        details="Pack water",
    )
    home = client.get("/plans")
    assert home.text.index("Hike") < home.text.index("Lunch")
    assert "West gate" in home.text and "3 items" in home.text
    assert "Campfire" not in home.text and "Pack water" not in home.text

    change(client, plan, "invite", username=username(guest))
    consent = plan.replace("/plans", "/join")
    path = plan + "/archive"
    forged = form(guest.get(consent)) | {"action": "archive"}
    assert guest.post(path, data=forged).status_code == 404
    assert "Hike" not in guest.get("/plans").text
    assert "1 person" in client.get("/plans").text
    read = guest.post(consent, data=form(guest.get(consent))).headers["location"]
    assert "Hike" in guest.get("/plans").text
    for account in [client, guest]:
        summary = account.get("/plans").text
        assert "2 days" in summary and "2 people" in summary
    revision = form(client.get(add))["revision"]
    body = form(home, path) | {"action": "archive"}
    for _ in range(2):
        assert client.post(path, data=body).status_code == 303
    assert "Hike" not in client.get("/plans").text
    assert "Hike" in guest.get("/plans").text
    assert "Hike" in guest.get(read).text
    assert client.post(path, data=body | {"action": "restore"}).status_code == 303
    assert "Hike" in client.get("/plans").text
    assert revision == form(client.get(add))["revision"]

    personal = form(guest.get("/plans"), path) | {"action": "archive"}
    assert guest.post(path, data=personal).status_code == 303
    assert "Hike" not in guest.get("/plans").text
    assert "Hike" in client.get("/plans").text
    leave = read + "/leave"
    assert guest.post(leave, data=form(guest.get(read + "/people"), leave)).status_code == 303
    assert guest.post(path, data=personal).status_code == 404
    change(client, plan, "issue")
    assert join(guest, link(client, plan + "/share")) == read
    assert "Hike" in guest.get("/plans").text
    assert guest.post(path, data=personal).status_code == 303
    remove, data = removal(client, plan)
    assert client.post(remove, data=data).status_code == 303
    assert guest.post(path, data=personal | {"action": "restore"}).status_code == 404
    assert "Weekend by the lake" not in guest.get("/plans").text
    ident = int(plan.split("/")[-1])
    archives = select(PlanArchive).where(PlanArchive.plan_id == ident)
    assert db.scalar(archives) is None
    assert client.post(path, data=body).status_code == 303
    assert db.scalar(archives) is not None
    submit(client, plan + "/delete")
    assert db.scalar(archives) is None


def test_r24_repeat_entry_retry_and_conflict(client: TestClient) -> None:
    plan = submit(client, "/plans/new", **WEEKEND)
    add = plan + "/items/new"
    draft = form(client.get(add)) | {
        "after_save": "another",
        "name": "Lunch",
        "day": SAT,
        "start_time": "12:00",
        "end_time": "13:15",
    }
    saved = client.post(add, data=draft)
    assert saved.status_code == 303
    again = saved.headers["location"]
    assert client.post(add, data=draft).headers["location"] == again
    assert client.get(plan).text.count('class="item"') == 1
    page = client.get(again)
    assert "Lunch" in page.text and "1 hr 15 min" in page.text
    fresh = form(page)
    assert fresh["day"] == SAT and fresh["submission_id"] != draft["submission_id"]
    assert fresh["revision"] != draft["revision"]
    collision = fresh | {
        "name": "Hike",
        "start_time": "13:00",
        "end_time": "14:00",
        "after_save": "another",
    }
    rejected = client.post(again, data=collision)
    assert rejected.status_code == 422 and "Overlaps" in rejected.text
    assert "Hike" in rejected.text and "Hike" not in client.get(plan).text
    submit(client, add, day=SUN, name="Museum", start_time="15:00", end_time="16:00")
    stale = client.post(again, data=collision | {"start_time": "13:15"})
    assert stale.status_code == 409 and "Hike" in stale.text
    assert "Hike" not in client.get(plan).text


def test_r25_gap_boundaries_and_order(client: TestClient, guest: TestClient, db: Session) -> None:
    plan = submit(client, "/plans/new", **WEEKEND)
    for name, day, start, end in [
        ("Brunch", SAT, "10:00", "11:00"),
        ("Dinner", SAT, "18:00", "19:00"),
        ("Morning", SAT, "08:00", "10:00"),
        ("Train", SUN, "08:00", "09:00"),
    ]:
        submit(client, plan + "/items/new", name=name, day=day, start_time=start, end_time=end)
    # Pre-existing incomplete activities must remain readable without invented durations.
    for label, clock in [("Meet", time(12, 5)), ("Flexible", None)]:
        db.add(
            Item(
                plan_id=int(plan.split("/")[-1]),
                day=date.fromisoformat(SAT),
                name=label,
                place="",
                details="",
                start_time=clock,
            )
        )
    db.commit()
    change(client, plan, "issue")
    read = join(guest, link(client, plan + "/share"))
    page = BeautifulSoup(guest.get(read).text, "html.parser")
    assert [node.get_text(strip=True) for node in page.select(".item h3")] == [
        "Morning",
        "Brunch",
        "Meet",
        "Dinner",
        "Flexible",
        "Train",
    ]
    assert [node.get_text(strip=True) for node in page.select(".time-gap strong")] == [
        "1 hr 5 min open"
    ]
    assert not page.select(".edit-stop, .day-add")
    assert "End time open" in page.get_text()


def test_r27_only_current_owned_gaps_prefill(client: TestClient, guest: TestClient) -> None:
    plan = submit(client, "/plans/new", **WEEKEND)
    add = plan + "/items/new"
    submit(client, add, name="Lunch", day=SAT, start_time="12:00", end_time="13:00")
    submit(client, add, name="Walk", day=SAT, start_time="09:00", end_time="11:30")
    gap = BeautifulSoup(client.get(plan).text, "html.parser").select_one(".time-gap a")
    assert gap
    path = str(gap["href"])
    change(client, plan, "issue")
    read = join(guest, link(client, plan + "/share"))
    reader = BeautifulSoup(guest.get(read).text, "html.parser")
    assert reader.select_one(".time-gap") and not reader.select_one(".time-gap a")
    assert guest.get(path).status_code == 404
    page = client.get(path)
    assert form(page)["day"] == SAT
    draft = form(page) | {"name": "Rest", "start_time": "11:30", "end_time": "12:00"}
    assert guest.post(path, data=draft | form(guest.get("/plans"), "/logout")).status_code == 404
    submit(client, add, name="Drive", day=SAT, start_time="11:45", end_time="12:00")
    changed = client.get(path)
    assert "That gap has changed" in changed.text
    assert 'type="time" value="11:30"' not in changed.text
    stale = client.post(path, data=draft)
    assert stale.status_code == 409 and "Rest" in stale.text
    retry = client.post(path, data=draft | form(stale))
    assert retry.status_code == 422 and "Overlaps “Drive”" in retry.text
    assert "Rest" not in client.get(plan).text


def test_r28_remove_checks_revision_and_returns_to_day(client: TestClient) -> None:
    plan = submit(client, "/plans/new", **WEEKEND)
    submit(client, plan + "/items/new", name="Walk", day=SUN, start_time="11:00", end_time="12:00")
    edit = item_path(client, plan, "Walk")
    remove = edit.removesuffix("edit") + "delete"
    draft = form(client.get(edit), remove)
    submit(client, edit, name="Hike", day=SUN, start_time="11:00", end_time="12:00")
    stale = client.post(remove, data=draft)
    assert stale.status_code == 409 and "Hike" in stale.text
    assert "Hike" in client.get(plan).text
    result = client.post(remove, data=form(client.get(edit), remove))
    assert result.status_code == 303
    assert result.headers["location"] == plan + "?removed=" + SUN
    assert "Hike" not in client.get(plan).text
    assert client.get(edit).status_code == 404


def test_day_notes_are_scoped_revision_checked_and_preserved(
    client: TestClient, guest: TestClient
) -> None:
    plan = submit(client, "/plans/new", **WEEKEND)
    note = f"{plan}/notes/{SUN}"
    assert client.get(f"{plan}/notes/2027-04-12").status_code == 404
    change(client, plan, "issue")
    reader = join(guest, link(client, plan + "/share"))
    assert guest.get(note).status_code == 404
    assert (
        guest.post(note, data=form(guest.get("/plans/new")) | {"note": "private"}).status_code
        == 404
    )
    original = form(client.get(note))
    assert client.post(note, data=original | {"note": "x" * 4001}).status_code == 422
    assert client.post(note, data=original | {"note": "Bring <boots>"}).status_code == 303
    stale = client.post(note, data=original | {"note": "Bring raincoats"})
    assert (
        stale.status_code == 409
        and "Bring &lt;boots&gt;" in stale.text
        and "Bring raincoats" in stale.text
    )
    page = guest.get(reader)
    assert "Bring &lt;boots&gt;" in page.text and "/notes/" not in page.text
    edit = plan + "/edit"
    shorter = form(client.get(edit)) | WEEKEND | {"end_date": SAT}
    warning = client.post(edit, data=shorter)
    assert "Sunday, April 11" in warning.text and "hidden" in warning.text
    assert "Bring &lt;boots&gt;" in guest.get(reader).text
    assert client.post(edit, data=shorter | form(warning)).status_code == 303
    assert "Bring &lt;boots&gt;" not in guest.get(reader).text
    assert client.get(note).status_code == 404
    assert client.post(note, data=original | {"note": "Late edit"}).status_code == 409
    submit(client, edit, **WEEKEND)
    assert "Bring &lt;boots&gt;" in guest.get(reader).text
    submit(client, note, note="")
    assert "Bring &lt;boots&gt;" not in guest.get(reader).text
