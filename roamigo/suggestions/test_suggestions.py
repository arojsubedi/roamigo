from concurrent.futures import ThreadPoolExecutor

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from roamigo.main import create_app
from roamigo.plans.models import Item
from roamigo.settings import Settings
from roamigo.sharing.models import Share
from roamigo.suggestions.models import Idea
from tests.helpers import change, form, join, link, removal, username


@pytest.fixture
def shared(client: TestClient, guest: TestClient) -> tuple[str, str]:
    data = {
        **form(client.get("/plans/new")),
        "title": "Camping",
        "start_date": "2027-04-10",
        "end_date": "2027-04-11",
    }
    plan = client.post("/plans/new", data=data).headers["location"]
    change(client, plan, "issue")
    reader = join(guest, link(client, plan + "/share"))
    change(client, plan, "save", suggestions="on")
    return plan, reader


def test_private_idea_and_date_changes(
    shared: tuple[str, str], client: TestClient, guest: TestClient, db: Session
) -> None:
    plan, reader = shared
    send = f"{reader}/suggest"
    sunday = f"{send}?day=2027-04-11"
    page = guest.get(sunday)
    assert "Sunday, April 11, 2027" in page.text and 'name="sender"' not in page.text
    original = {**form(page), "message": "Tea on Sunday", "sender": "Forged"}
    assert guest.post(send, data=original).status_code == 303
    assert guest.post(send, data=original).status_code == 303
    retry = guest.post(send, data={**original, "message": "Other"})
    assert retry.status_code == 409 and "Other" in retry.text
    assert "Tea on Sunday" not in retry.text and "Jin" not in retry.text
    assert "Tea on Sunday" not in guest.get(reader).text
    organizer = client.get(plan + "?day=all").text
    assert organizer.count("Tea on Sunday") == 1
    assert "Jin Lee" in organizer and username(guest) not in organizer and "Forged" not in organizer

    stale = {**form(guest.get(sunday)), "message": "Extra blankets"}
    edit = plan + "/edit"
    assert client.post(edit, data={**form(client.get(edit)), "title": "Camping"}).status_code == 303
    assert "Originally for 2027-04-11" in client.get(plan).text
    fallback = guest.post(send, data=stale)
    assert fallback.status_code == 409
    assert "Extra blankets" in fallback.text
    assert guest.post(send, data={**form(fallback), "message": "Extra blankets"}).status_code == 303
    dates = {"title": "Camping", "start_date": "2027-04-10", "end_date": "2027-04-11"}
    assert client.post(edit, data={**form(client.get(edit)), **dates}).status_code == 303
    document = BeautifulSoup(client.get(plan + "?day=2027-04-10").text, "html.parser")
    saturday = " ".join(
        section.get_text() for section in document.select(".agenda > :not([hidden])")
    )
    assert "Extra blankets" in saturday
    assert "Tea on Sunday" not in saturday
    assert "Tea on Sunday" in client.get(plan + "?day=2027-04-11").text

    pending = {**form(guest.get(sunday)), "message": "Coffee"}
    change(client, plan, "save")
    closed = guest.post(send, data=pending)
    assert closed.status_code == 403
    assert "Suggestions are closed" in closed.text and "Coffee" in closed.text
    change(client, plan, "save", suggestions="on")
    path, payload = removal(client, plan)
    assert client.post(path, data=payload).status_code == 303
    assert guest.post(send, data=pending).status_code == 404
    revoked = guest.post(send, data=original | {"message": "Correction"})
    assert revoked.status_code == 404 and "Correction" not in revoked.text
    assert len(db.scalars(select(Idea).where(Idea.plan_id == int(plan.split("/")[-1]))).all()) == 2


@pytest.mark.parametrize("dismiss", [False, True])
def test_only_one_review_wins(
    shared: tuple[str, str], client: TestClient, guest: TestClient, db: Session, dismiss: bool
) -> None:
    plan, reader = shared
    send = f"{reader}/suggest"
    proposal = {**form(guest.get(send)), "message": "Tea?", "sender": "Forged"}
    assert guest.post(send, data=proposal).status_code == 303
    plan_id = int(plan.split("/")[-1])
    idea_id = db.scalar(select(Idea.id).where(Idea.plan_id == plan_id))
    review = f"{plan}/ideas/{idea_id}"
    draft = {**form(client.get(review), review), "name": "Afternoon tea"}
    other = {**form(client.get(review), review), "name": "Morning tea"}
    assert "Tea?" in client.get(plan + "?day=all").text
    assert guest.get(review).status_code == 404
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(client.post, review, data=draft)
        second = pool.submit(client.post, review + ("/dismiss" if dismiss else ""), data=other)
    assert sorted([first.result().status_code, second.result().status_code]) == [303, 409]
    outcome = db.scalar(select(Idea.state).where(Idea.id == idea_id))
    items = db.scalars(select(Item).where(Item.plan_id == plan_id)).all()
    assert outcome == "adopted" or (dismiss and outcome == "dismissed")
    assert len(items) == (1 if outcome == "adopted" else 0)
    public = guest.get(reader + "?day=all").text
    assert "Tea?" not in public and username(guest) not in public
    if items:
        assert items[0].name in public


def test_revocation_and_submission_serialize(
    shared: tuple[str, str], client: TestClient, guest: TestClient, db: Session
) -> None:
    plan, reader = shared
    send = f"{reader}/suggest"
    draft = {**form(guest.get(send)), "message": "Tea"}
    sharing, revoke = removal(client, plan)
    with ThreadPoolExecutor(max_workers=2) as pool:
        withdrawal = pool.submit(client.post, sharing, data=revoke)
        pending = pool.submit(guest.post, send, data=draft)
    assert withdrawal.result().status_code == 303
    outcome = pending.result().status_code
    assert outcome in (303, 404)
    assert guest.post(send, data=draft).status_code == 404
    stored = db.scalar(select(Idea).where(Idea.plan_id == int(plan.split("/")[-1])))
    assert (stored is not None) == (outcome == 303)


def test_deleted_plan_loses_link_and_private_ideas(
    shared: tuple[str, str], client: TestClient, guest: TestClient, db: Session, settings: Settings
) -> None:
    plan, reader = shared
    send = f"{reader}/suggest"
    assert guest.post(send, data={**form(guest.get(send)), "message": "Tea"}).status_code == 303
    deletion = plan + "/delete"
    client.get(deletion)
    assert guest.get(reader).status_code == 200
    assert client.post(deletion, data=form(client.get(deletion))).status_code == 303
    plan_id = int(plan.split("/")[-1])
    assert db.get(Share, plan_id) is None
    assert db.scalar(select(Idea).where(Idea.plan_id == plan_id)) is None
    with TestClient(create_app(settings)) as restarted:
        restarted.cookies.update(guest.cookies)
        assert restarted.get(reader).status_code == 404
        restarted.cookies.update(client.cookies)
        assert restarted.get(plan).status_code == 404


def test_r14_adoption_checks_the_schedule(
    shared: tuple[str, str], client: TestClient, guest: TestClient
) -> None:
    plan, reader = shared
    add = plan + "/items/new"
    slot = {"day": "2027-04-10", "start_time": "09:00", "end_time": "10:00"}
    assert (
        client.post(add, data=form(client.get(add)) | slot | {"name": "Trail"}).status_code == 303
    )
    send = reader + "/suggest"
    assert guest.post(send, data=form(guest.get(send)) | {"message": "Brunch"}).status_code == 303
    link = BeautifulSoup(client.get(plan).text, "html.parser").select_one('a[href*="/ideas/"]')
    assert link
    review = str(link["href"])
    draft = form(client.get(review)) | slot | {"name": "Brunch", "start_time": "09:30"}
    error = client.post(review, data=draft)
    assert error.status_code == 422 and "Trail” (09:00–10:00)" in error.text
    assert "Brunch" not in guest.get(reader).text
    assert client.get(review).status_code == 200
    assert (
        client.post(review, data=draft | {"start_time": "10:00", "end_time": ""}).status_code == 422
    )
    assert (
        client.post(review, data=draft | {"start_time": "10:00", "end_time": "11:00"}).status_code
        == 303
    )
    assert "Brunch" in guest.get(reader).text


def prepare_change(
    client: TestClient, guest: TestClient, plan: str, reader: str
) -> tuple[str, str, dict[str, str]]:
    add = plan + "/items/new"
    breakfast = {
        "name": "Breakfast",
        "place": "Inn",
        "details": "By the fire",
        "day": "2027-04-10",
        "start_time": "09:00",
        "end_time": "10:00",
    }
    for values in (
        breakfast,
        {"name": "Walk", "day": breakfast["day"], "start_time": "10:00", "end_time": "11:00"},
    ):
        assert client.post(add, data=form(client.get(add)) | values).status_code == 303
    send = reader + "/suggest"
    fields = form(guest.get(send + "?day=2027-04-10"))
    assert (
        guest.post(
            send, data=fields | {"message": "My bus is late", "sender": "Forged"}
        ).status_code
        == 303
    )
    page = BeautifulSoup(client.get(plan).text, "html.parser")
    review_link = page.select_one('a[href*="/ideas/"]')
    assert review_link
    review = str(review_link["href"])
    choices = BeautifulSoup(client.get(review).text, "html.parser").select('a[href*="item_id="]')
    assert len(choices) == 2 and "Breakfast" in choices[0].get_text()
    return str(choices[0]["href"]), str(choices[1]["href"]), breakfast


def test_apply_change_once(
    shared: tuple[str, str], client: TestClient, guest: TestClient, db: Session
) -> None:
    plan, reader = shared
    path, walk, breakfast = prepare_change(client, guest, plan, reader)
    fields = form(client.get(path), path)
    draft = fields | breakfast
    unchanged = client.post(path, data=draft)
    assert unchanged.status_code == 422
    overlap = client.post(path, data=draft | {"end_time": "10:30"})
    assert overlap.status_code == 422 and "Walk” (10:00–11:00)" in overlap.text
    assert 'value="10:30"' in overlap.text
    assert client.get(path).status_code == 200
    assert "09:00" in guest.get(reader).text
    draft["start_time"] = "09:15"
    for _ in range(2):
        response = client.post(path, data=draft)
        assert response.status_code == 303
        assert response.headers["location"] == f"{plan}?day=all"
    assert client.post(walk, data=draft).status_code == 409
    retry = client.post(path, data=draft | {"place": "Other"})
    assert retry.status_code == 409 and "Other" in retry.text
    assert "My bus" not in retry.text and "Jin" not in retry.text
    assert "Review idea" not in client.get(plan).text
    public = guest.get(reader).text
    assert "My bus" not in public and username(guest) not in public
    assert "09:15" in public and "09:00" not in public
    stops = db.scalars(
        select(Item).where(Item.plan_id == int(plan.split("/")[-1])).order_by(Item.id)
    ).all()
    assert len(stops) == 2 and stops[0].id == int(path.split("=")[-1])
    assert (stops[0].place, stops[0].details, stops[0].hours) == (
        "Inn",
        "By the fire",
        "09:15–10:00",
    )


def test_change_requires_owner_and_current_item(
    shared: tuple[str, str], client: TestClient, guest: TestClient, other_client: TestClient
) -> None:
    plan, reader = shared
    path, _, breakfast = prepare_change(client, guest, plan, reader)
    draft = form(client.get(path)) | breakfast | {"start_time": "09:15"}
    assert guest.post(path, data=draft | form(guest.get(reader + "/suggest"))).status_code == 404
    assert (
        other_client.post(path, data=draft | form(other_client.get("/plans/new"))).status_code
        == 404
    )
    other = client.post(
        "/plans/new", data=form(client.get("/plans/new")) | {"title": "Other"}
    ).headers["location"]
    add = other + "/items/new"
    assert client.post(add, data=form(client.get(add)) | {"name": "Private"}).status_code == 303
    other_item = BeautifulSoup(client.get(other).text, "html.parser").select_one(".item a")
    assert other_item
    forged = path.split("=")[0] + "=" + str(other_item["href"]).split("/")[-2]
    assert client.get(forged).status_code == 404
    assert client.post(forged, data=draft).status_code == 404
    item = plan + "/items/" + path.split("=")[-1]
    edit = item + "/edit"
    assert (
        client.post(edit, data=form(client.get(edit)) | breakfast | {"place": "Pier"}).status_code
        == 303
    )
    stale = client.post(path, data=draft)
    assert stale.status_code == 409 and "Pier" in stale.text and "09:15" in stale.text
    remove = item + "/delete"
    assert client.post(remove, data=form(client.get(remove))).status_code == 303
    gone = client.post(path, data=draft | form(stale))
    assert gone.status_code == 404 and "09:15" in gone.text
    assert "Breakfast" not in guest.get(reader).text
    assert "Review idea" in client.get(plan).text


def test_update_races_dismissal(
    shared: tuple[str, str], client: TestClient, guest: TestClient
) -> None:
    plan, reader = shared
    path, _, breakfast = prepare_change(client, guest, plan, reader)
    draft = form(client.get(path)) | breakfast | {"start_time": "09:15"}
    dismiss = path.split("?")[0] + "/dismiss"
    with ThreadPoolExecutor(max_workers=2) as pool:
        update, close = pool.map(lambda url: client.post(url, data=draft), [path, dismiss])
    assert sorted([update.status_code, close.status_code]) == [303, 409]
    assert ("09:15" in guest.get(reader).text) == (update.status_code == 303)
    assert "Review idea" not in client.get(plan).text


def test_review_in_another_tab_keeps_unsaved_draft(
    shared: tuple[str, str], client: TestClient, guest: TestClient
) -> None:
    plan, reader = shared
    path, _, breakfast = prepare_change(client, guest, plan, reader)
    draft = form(client.get(path)) | breakfast | {"start_time": "09:15"}
    dismiss = path.split("?")[0] + "/dismiss"
    assert client.post(dismiss, data=form(client.get(plan), dismiss)).status_code == 303
    response = client.post(path, data=draft)
    assert response.status_code == 409
    assert "Suggestion already reviewed" in response.text and "09:15" in response.text
    assert "09:15" not in guest.get(reader).text


def test_suggested_day_first_and_schedule_an_undated_item(
    shared: tuple[str, str], client: TestClient, guest: TestClient
) -> None:
    plan, reader = shared
    add = plan + "/items/new"
    for name, day in [("Museum", "2027-04-10"), ("Picnic", ""), ("Walk", "2027-04-11")]:
        assert (
            client.post(
                add,
                data=form(client.get(add))
                | {
                    "name": name,
                    "day": day,
                    "start_time": "12:00" if day else "",
                    "end_time": "13:00" if day else "",
                },
            ).status_code
            == 303
        )
    send = reader + "/suggest"
    sunday = form(guest.get(send + "?day=2027-04-11"))
    assert guest.post(send, data=sunday | {"message": "Sunday picnic?"}).status_code == 303
    page = BeautifulSoup(client.get(plan).text, "html.parser")
    review_link = page.select_one('a[href*="/ideas/"]')
    assert review_link
    review = client.get(str(review_link["href"]))
    links = BeautifulSoup(review.text, "html.parser").select('a[href*="item_id="]')
    assert "Walk" in links[0].get_text()
    picnic = str(next(a for a in links if "Picnic" in a.get_text())["href"])
    draft = form(client.get(picnic)) | {
        "name": "Picnic",
        "day": "2027-04-11",
        "start_time": "11:00",
        "end_time": "12:00",
    }
    assert client.post(picnic, data=draft).status_code == 303
    page = BeautifulSoup(guest.get(reader).text, "html.parser")
    assert not page.select_one("#unscheduled")
    sunday_items = page.select('[data-itinerary-day="2027-04-11"] .item h3')
    # The moved picnic belongs before the later walk.
    assert [item.get_text() for item in sunday_items] == ["Picnic", "Walk"]


def test_stop_suggestion_follows_move_and_survives_removal(
    shared: tuple[str, str], client: TestClient, guest: TestClient, db: Session
) -> None:
    plan, reader = shared
    saturday, sunday = "2027-04-10", "2027-04-11"
    add = plan + "/items/new"
    for day, place in [(saturday, "Inn"), (saturday, "Pier"), (sunday, "Cabin")]:
        stop = {
            "name": "Breakfast",
            "place": place,
            "day": day,
            "start_time": "09:00" if place == "Pier" else "08:00",
            "end_time": "10:00" if place == "Pier" else "09:00",
        }
        assert client.post(add, data=form(client.get(add)) | stop).status_code == 303
    send = reader + "/suggest"
    page = guest.get(send + "?day=" + saturday)
    options = BeautifulSoup(page.text, "html.parser").select(".subject-list input")
    assert len(options) == 3
    label = options[2].find_parent("label")
    assert label and "Pier" in label.get_text()
    target = str(options[2]["value"])
    draft = form(page) | {"item_id": target, "message": "Can we meet later?"}
    assert guest.post(send, data=draft).status_code == 303
    changed = guest.post(send, data=draft | {"item_id": str(options[1]["value"])})
    assert changed.status_code == 409 and "Can we meet later?" in changed.text
    assert "Inn" in changed.text and "Pier" not in changed.text
    assert "Can we meet later?" not in guest.get(reader).text
    waiting = form(guest.get(send + "?day=" + saturday)) | {"item_id": target, "message": "Wait"}
    item = f"{plan}/items/{target}"
    edit = item + "/edit"
    moved = {
        "name": "Brunch",
        "day": sunday,
        "place": "Dock",
        "start_time": "11:00",
        "end_time": "12:00",
    }
    assert client.post(edit, data=form(client.get(edit)) | moved).status_code == 303
    assert guest.post(send, data=draft).status_code == 303
    stale = guest.post(send, data=waiting)
    assert stale.status_code == 409 and "Wait" in stale.text and "stop is unavailable" in stale.text
    assert "Dock" not in stale.text
    owner = BeautifulSoup(client.get(plan).text, "html.parser")
    review = owner.select_one(f'[data-itinerary-day="{saturday}"] a[href*="/ideas/"]')
    assert review and "Review change" in review.text
    review_path = str(review["href"])
    assert review_path.endswith(f"?item_id={target}")
    editor = client.get(review_path)
    assert 'value="Brunch"' in editor.text and 'value="11:00"' in editor.text
    remove = item + "/delete"
    assert client.post(remove, data=form(client.get(remove))).status_code == 303
    assert guest.post(send, data=draft).status_code == 303
    assert guest.post(send, data=draft | {"item_id": "all"}).status_code == 409
    assert guest.post(send, data=waiting).status_code == 409
    assert "suggested stop was removed" in client.get(review_path).text
    gone = client.post(review_path, data=form(editor) | moved)
    assert gone.status_code == 404
    assert "Review change" not in client.get(plan).text
    assert guest.post(send, data=waiting | {"item_id": "all"}).status_code == 303
    ids = db.scalars(select(Idea).where(Idea.plan_id == int(plan.split("/")[-1])).order_by(Idea.id))
    assert [(i.item_id, i.submitted_item_id) for i in ids] == [(None, int(target)), (None, None)]


def test_stop_suggestion_scope_and_permissions(client: TestClient, guest: TestClient) -> None:
    def plan_with_item(title: str) -> tuple[str, str]:
        path = client.post(
            "/plans/new", data=form(client.get("/plans/new")) | {"title": title}
        ).headers["location"]
        add = path + "/items/new"
        client.post(add, data=form(client.get(add)) | {"name": title})
        edit = BeautifulSoup(client.get(path).text, "html.parser").select_one(".item a")
        assert edit
        return path, str(edit["href"]).split("/")[-2]

    plan, own = plan_with_item("Walk")
    _, foreign = plan_with_item("Private dinner")
    change(client, plan, "issue")
    change(client, plan, "save", suggestions="on")
    read = join(guest, link(client, plan + "/share"))
    send = read + "/suggest"
    page = guest.get(send)
    assert "The whole plan" in page.text and "Private dinner" not in page.text
    draft = form(page) | {"message": "Later?", "item_id": own}
    invalid = guest.post(send, data=draft | {"item_id": foreign})
    assert invalid.status_code == 409 and "Private dinner" not in invalid.text
    assert guest.post(send, data=draft | {"item_id": "bad"}).status_code == 422
    change(client, plan, "save")
    change(client, plan, "save", questions="on")
    assert guest.post(send, data=draft).status_code == 403
    assert "Later?" not in client.get(plan).text
    change(client, plan, "save", suggestions="on")
    assert guest.post(send, data=draft).status_code == 303
    assert "Review change" in client.get(plan).text
    path, payload = removal(client, plan)
    assert client.post(path, data=payload).status_code == 303
    assert guest.post(send, data=draft).status_code == 404
    delete = plan + "/delete"
    assert client.post(delete, data=form(client.get(delete))).status_code == 303
