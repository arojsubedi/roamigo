from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from unittest.mock import patch

from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from tests.helpers import form

from .models import Item, Plan

SAT = "2027-04-10"
SUN = "2027-04-11"
WEEKEND = {
    "title": "Weekend by the lake",
    "start_date": SAT,
    "end_date": SUN,
    "zone": "America/Denver",
}


def submit(client: TestClient, path: str, **values: str) -> str:
    response = client.post(path, data=form(client.get(path)) | values)
    assert response.status_code == 303, response.text
    return response.headers["location"]


def item_path(client: TestClient, path: str, name: str) -> str:
    page = BeautifulSoup(client.get(path + "?day=all").text, "html.parser")
    for link in page.select(".item a"):
        if link.get_text(strip=True) == "Edit" + name:
            return str(link["href"])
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
    assert client.post(path, data=payload | {"title": "different"}).status_code == 409
    assert client.get("/plans").text.count("休日") == 1
    assert "&lt;script&gt;" in client.get(plan).text
    assert "休日" not in other_client.get("/plans").text
    assert other_client.get(plan).status_code == 404
    assert other_client.post(plan + "/edit", data=form(other_client.get(path))).status_code == 404


def test_r2_agenda_and_local_midnight(client: TestClient) -> None:
    plan = submit(client, "/plans/new", title="Weekend")
    add = plan + "/items/new"
    submit(client, add, name="Picnic")
    submit(client, plan + "/edit", **WEEKEND, note="West gate\nBring water")
    submit(client, add, name="Dinner", day=SAT, start_time="18:00")
    submit(client, item_path(client, plan, "Picnic"), name="Picnic", day=SAT, start_time="11:30")
    submit(client, add, name="Walk", day=SAT)
    submit(client, add, name="Train", day=SUN, start_time="10:00")
    agenda = client.get(plan + "?day=all").text
    labels = ["11:30", "Picnic", "Dinner", "Time open", "Walk", "Train"]
    assert [agenda.index(n) for n in labels] == sorted(agenda.index(n) for n in labels)
    assert "West gate\nBring water" in agenda

    with patch("roamigo.plans.views.datetime") as clock:
        for hour, expected in [(0, "Picnic"), (6, "Train")]:
            instant = datetime(2027, 4, 11, hour, tzinfo=UTC)
            clock.now.side_effect = instant.astimezone
            current = client.get(plan).text
            assert expected in current
            assert ("Picnic" in current) != ("Train" in current)


def test_r3_range_change_is_atomic(client: TestClient, db: Session) -> None:
    plan = submit(client, "/plans/new", **WEEKEND)
    for name in ["First", "Second"]:
        submit(client, plan + "/items/new", name=name, day=SUN, start_time="10:00")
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
    assert all(row.day is None and row.start_time is None for row in rows)


def test_r4_zone_changes_and_removal(client: TestClient) -> None:
    day = "2027-03-14"
    values = {"title": "Cookout", "start_date": day, "zone": "America/Denver"}
    plan = submit(client, "/plans/new", **values)
    assert "All days" not in client.get(plan).text
    add = plan + "/items/new"
    draft = form(client.get(add)) | {"name": "Fire pit", "day": day, "start_time": "02:15"}
    assert "daylight-saving gap" in client.post(add, data=draft).text
    assert client.post(add, data=draft | {"day": ""}).status_code == 422
    assert client.post(add, data=draft | {"day": SAT}).status_code == 422
    submit(client, plan + "/edit", **(values | {"zone": "UTC"}))
    submit(client, add, name="Fire pit", day=day, start_time="02:15")
    edit = plan + "/edit"
    assert client.post(edit, data=form(client.get(edit)) | values).status_code == 422
    submit(client, edit, **(values | {"zone": "Asia/Tokyo"}))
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


def test_first_timed_item_without_device_and_ambiguous_hour(client: TestClient) -> None:
    day = "2027-11-07"
    plan = submit(client, "/plans/new", title="Fall weekend", start_date=day)
    add = plan + "/items/new"
    fields = form(client.get(add)) | {"name": "Last train", "day": day, "start_time": "01:30"}
    rejected = client.post(add, data=fields)
    assert rejected.status_code == 422 and "Choose a time zone" in rejected.text
    assert client.post(add, data=fields | {"zone": "America/Chicago"}).status_code == 303
    html = client.get(plan).text
    assert "Chicago time" in html and "Repeated hour" in html
    assert BeautifulSoup(html, "html.parser").select_one("time[datetime]") is None

    submit(client, add, name="Coffee", day=day, start_time="09:00", zone="Asia/Tokyo")
    assert "2027-11-07T09:00:00-06:00" in client.get(plan).text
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
