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
from tests.helpers import change, form, link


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
    reader = guest.get(link(client, plan + "/share")).headers["location"]
    change(client, plan, "enable")
    return plan, reader


def test_private_idea_and_date_changes(
    shared: tuple[str, str], client: TestClient, guest: TestClient, db: Session
) -> None:
    plan, reader = shared
    send = f"{reader}/suggest"
    sunday = f"{send}?day=2027-04-11"
    original = {**form(guest.get(sunday)), "message": "Tea on Sunday", "sender": "Jin"}
    assert guest.post(send, data=original).status_code == 303
    assert guest.post(send, data=original).status_code == 303
    assert guest.post(send, data={**original, "message": "Other"}).status_code == 409
    assert "Tea on Sunday" not in guest.get(reader).text
    assert client.get(plan + "?day=all").text.count("Tea on Sunday") == 1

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
    change(client, plan, "disable")
    closed = guest.post(send, data=pending)
    assert closed.status_code == 403
    assert "Suggestions are closed" in closed.text and "Coffee" in closed.text
    change(client, plan, "enable")
    change(client, plan, "replace")
    assert guest.post(send, data=pending).status_code == 404
    assert len(db.scalars(select(Idea).where(Idea.plan_id == int(plan.split("/")[-1]))).all()) == 2


@pytest.mark.parametrize("dismiss", [False, True])
def test_only_one_review_wins(
    shared: tuple[str, str], client: TestClient, guest: TestClient, db: Session, dismiss: bool
) -> None:
    plan, reader = shared
    send = f"{reader}/suggest"
    proposal = {**form(guest.get(send)), "message": "Tea?", "sender": "Jin"}
    assert guest.post(send, data=proposal).status_code == 303
    plan_id = int(plan.split("/")[-1])
    idea_id = db.scalar(select(Idea.id).where(Idea.plan_id == plan_id))
    review = f"{plan}/ideas/{idea_id}"
    draft = {**form(client.get(review), review), "name": "Afternoon tea"}
    other = {**form(client.get(review), review), "name": "Morning tea"}
    assert "Tea?" in client.get(plan + "?day=all").text
    assert guest.get(review).status_code == 303
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(client.post, review, data=draft)
        second = pool.submit(client.post, review + ("/dismiss" if dismiss else ""), data=other)
    assert sorted([first.result().status_code, second.result().status_code]) == [303, 409]
    outcome = db.scalar(select(Idea.state).where(Idea.id == idea_id))
    items = db.scalars(select(Item).where(Item.plan_id == plan_id)).all()
    assert outcome == "adopted" or (dismiss and outcome == "dismissed")
    assert len(items) == (1 if outcome == "adopted" else 0)
    public = guest.get(reader + "?day=all").text
    assert "Tea?" not in public and "Jin" not in public
    if items:
        assert items[0].name in public


def test_revocation_and_submission_serialize(
    shared: tuple[str, str], client: TestClient, guest: TestClient, db: Session
) -> None:
    plan, reader = shared
    send = f"{reader}/suggest"
    draft = {**form(guest.get(send)), "message": "Tea"}
    sharing = plan + "/share"
    revoke = {**form(client.get(sharing)), "action": "revoke"}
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
        client.post(review, data=draft | {"start_time": "10:00", "end_time": ""}).status_code == 303
    )
    assert "Brunch" in guest.get(reader).text
