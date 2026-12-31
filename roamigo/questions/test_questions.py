from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from tests.helpers import change, form, link

from .models import Question


def share(client: TestClient, guest: TestClient) -> tuple[str, str]:
    plan = client.post(
        "/plans/new", data=form(client.get("/plans/new")) | {"title": "Field trip"}
    ).headers["location"]
    change(client, plan, "issue")
    read = guest.get(link(client, plan + "/share")).headers["location"]
    return plan, read


def review_url(client: TestClient, plan: str) -> str:
    anchor = BeautifulSoup(client.get(plan).text, "html.parser").select_one(
        'a[href*="/questions/"]'
    )
    assert anchor
    return str(anchor["href"])


def test_r15_school_permissions_and_publication(
    client: TestClient, guest: TestClient, other_client: TestClient, db: Session
) -> None:
    plan, read = share(client, guest)
    ask = read + "/ask"
    follower = other_client.get(link(client, plan + "/share")).headers["location"]
    assert follower == read
    assert guest.get(ask).status_code == 403
    forged = form(other_client.get("/plans"), "/logout") | {
        "generation": "1",
        "submission_id": str(uuid4()),
        "message": "No access",
    }
    assert other_client.post(ask, data=forged).status_code == 403
    change(client, plan, "open_questions")
    assert other_client.post(read + "/suggest", data=forged).status_code == 403
    assert other_client.post(plan + "/items/new", data=forged).status_code == 404
    draft = form(guest.get(ask)) | {"message": "Student Sam <script> asks about lunch"}
    assert guest.post(ask, data=draft | {"csrf": "wrong"}).status_code == 403
    for message in ("  ", "x" * 501):
        assert guest.post(ask, data=draft | {"message": message}).status_code == 422
    for _ in range(2):
        assert guest.post(ask, data=draft).status_code == 303
    retry = guest.post(ask, data=draft | {"message": "Changed"})
    assert retry.status_code == 409 and "Changed" in retry.text
    assert "Student Sam" not in retry.text and f'href="{read}"' in retry.text
    assert "Student Sam" not in other_client.get(read).text
    assert client.get(plan).text.count("Student Sam &lt;script&gt;") == 1
    review = review_url(client, plan)
    assert other_client.get(review).status_code == 404
    assert other_client.post(review, data=forged | {"action": "publish"}).status_code == 404
    assert guest.post(review, data=draft | {"action": "dismiss"}).status_code == 401
    post = form(client.get(review)) | {
        "action": "publish",
        "topic": "Bring lunch?",
        "answer": "Pack a sandwich.",
    }
    assert client.post(review, data=post | {"answer": " "}).status_code == 422
    for _ in range(2):
        assert client.post(review, data=post).status_code == 303
    assert client.post(review, data=post | {"action": "dismiss"}).status_code == 409
    pending = form(guest.get(ask)) | {"message": "Bus?"}
    change(client, plan, "close_questions")
    closed = guest.post(ask, data=pending)
    assert closed.status_code == 403 and "Bus?" in closed.text
    public = other_client.get(read).text
    assert "Student Sam" not in public and "Pack a sandwich." in public
    assert "Bring lunch?" in public and "Ask a question" not in public
    assert client.post(review, data=post | {"action": "withdraw"}).status_code == 303
    assert "Pack a sandwich." not in guest.get(read).text
    assert client.post(review, data=post).status_code == 409
    deletion = plan + "/delete"
    assert client.post(deletion, data=form(client.get(deletion))).status_code == 303
    assert not db.scalar(select(Question).where(Question.plan_id == int(plan.split("/")[-1])))


def test_r16_stale_answer_and_rotated_grant(client: TestClient, guest: TestClient) -> None:
    plan, read = share(client, guest)
    change(client, plan, "open_questions")
    ask = read + "/ask"
    assert (
        guest.post(ask, data=form(guest.get(ask)) | {"message": "Old private text"}).status_code
        == 303
    )
    review = review_url(client, plan)
    post = form(client.get(review)) | {
        "action": "publish",
        "topic": "Meet where?",
        "answer": "Old public answer",
    }
    edit = plan + "/edit"
    assert (
        client.post(edit, data=form(client.get(edit)) | {"title": "New title"}).status_code == 303
    )
    stale = client.post(review, data=post)
    assert stale.status_code == 409 and "Old public answer" in stale.text
    assert "Old public answer" not in guest.get(read).text
    assert client.post(review, data=post | form(stale)).status_code == 303
    assert "Old public answer" in guest.get(read).text
    pending = form(guest.get(ask)) | {"message": "Stale"}
    assert guest.post(ask, data=pending).status_code == 303
    second = review_url(client, plan)
    assert second != review
    change(client, plan, "replace")
    assert guest.post(ask, data=pending).status_code == 404
    assert client.post(second, data=post).status_code == 409
    assert guest.get(link(client, plan + "/share")).status_code == 303
    page = guest.get(read).text
    assert "Ask a question" not in page and "Old public answer" not in page
    change(client, plan, "open_questions")
    assert guest.post(ask, data=pending).status_code == 404
    assert "Old public answer" not in guest.get(read).text
    assert "Old public answer" in client.get(plan).text


def test_answer_and_dismiss_serialize(client: TestClient, guest: TestClient) -> None:
    plan, read = share(client, guest)
    change(client, plan, "open_questions")
    ask = read + "/ask"
    assert guest.post(ask, data=form(guest.get(ask)) | {"message": "Thursday?"}).status_code == 303
    review = review_url(client, plan)
    post = form(client.get(review)) | {"topic": "When?", "answer": "Friday"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        publish, dismiss = pool.map(
            lambda action: client.post(review, data=post | {"action": action}),
            ["publish", "dismiss"],
        )
    assert sorted([publish.status_code, dismiss.status_code]) == [303, 409]
    assert ("Friday" in guest.get(read).text) == (publish.status_code == 303)
