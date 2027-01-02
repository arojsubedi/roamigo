from fastapi.testclient import TestClient

from roamigo.main import create_app
from roamigo.settings import Settings
from tests.helpers import change, form, join, link, removal, username


def test_link_lifecycle(
    client: TestClient, other_client: TestClient, guest: TestClient, settings: Settings
) -> None:
    plan = client.post(
        "/plans/new", data={**form(client.get("/plans/new")), "title": "Quiet lake"}
    ).headers["location"]
    share = f"{plan}/share"
    assert other_client.get(share).status_code == 404
    create = {**form(client.get(share), share), "action": "issue"}
    assert client.post(share, data=create).status_code == 303
    original = link(client, share)
    assert client.post(share, data=create).status_code == 303
    assert link(client, share) == original

    reader = join(guest, original)
    assert reader.startswith("/read/")
    page = guest.get(reader)
    assert "Quiet lake" in page.text
    assert "no-store" in page.headers["cache-control"]
    assert page.headers["referrer-policy"] == "no-referrer"
    assert join(other_client, original) == reader
    mine = other_client.get("/plans")
    assert mine.status_code == 200
    assert "Quiet lake" in mine.text
    assert other_client.get(plan + "/edit").status_code == 404

    revoke = form(client.get(share)) | {"action": "revoke"}
    forged = revoke | form(mine, "/logout")
    assert other_client.post(share, data=forged).status_code == 404
    assert client.post(share, data=revoke).status_code == 303
    change(client, plan, "issue")
    replacement = link(client, share)
    assert replacement != original
    assert client.post(share, data=revoke).status_code == 303
    assert link(client, share) == replacement
    with TestClient(create_app(settings), follow_redirects=False) as restarted:
        restarted.cookies.update(guest.cookies)
        for path in [original, "/s/unknown"]:
            unavailable = restarted.get(path)
            assert unavailable.status_code == 404 and "Quiet lake" not in unavailable.text
        assert restarted.get(reader).status_code == 200
        assert restarted.get(replacement).headers["location"] == reader
    assert guest.get(reader + "/people").text.count("Jin Lee") == 1
    assert other_client.get(reader).status_code == 200


def test_sharing_redirect_uses_only_local_plan_and_valid_day(client: TestClient) -> None:
    plan = client.post(
        "/plans/new",
        data=form(client.get("/plans/new"))
        | {"title": "New Year", "start_date": "2027-01-01", "end_date": "2027-01-03"},
    ).headers["location"]
    share = f"{plan}/share"
    create = form(client.get(share)) | {"action": "issue"}
    # The original submission and retries must each preserve only a valid itinerary day.
    for day, suffix in (
        ("2027-01-02", "?day=2027-01-02"),
        ("all", ""),
        ("2027-01-04", ""),
        ("20270102", ""),
        ("//example.invalid", ""),
        ("2027-01-02&next=https://example.invalid", ""),
        ("2027-01-02\r\nX-Unexpected: yes", ""),
        ("2027-01-03", "?day=2027-01-03"),
    ):
        response = client.post(share, params={"day": day, "next": "//example.invalid"}, data=create)
        assert response.status_code == 303
        assert response.headers["location"] == share + suffix
        assert "x-unexpected" not in response.headers


def test_invitations_require_consent_and_membership_survives_closure(
    client: TestClient,
    guest: TestClient,
    other_client: TestClient,
    anonymous: TestClient,
) -> None:
    plan = client.post(
        "/plans/new", data=form(client.get("/plans/new")) | {"title": "School hike"}
    ).headers["location"]
    path = plan + "/share"
    read = plan.replace("/plans", "/read")
    handle = username(guest)
    assert guest.get(read).status_code == 404
    invalid = form(client.get(path)) | {
        "action": "invite",
        "username": "missing_person",
        "questions": "on",
    }
    missing = client.post(path, data=invalid)
    assert missing.status_code == 422 and "couldn’t find that username" in missing.text
    assert 'value="missing_person"' in missing.text and 'name="questions" checked' in missing.text
    own = client.post(path, data=invalid | {"username": username(client)})
    assert own.status_code == 422 and "You’re the organizer" in own.text
    add = invalid | {"username": handle.upper()}
    assert client.post(path, data=add).status_code == 303
    assert client.post(path, data=add).status_code == 303
    assert client.post(path, data=add | {"username": username(other_client)}).status_code == 409
    assert 'id="share-url"' not in client.get(path).text
    duplicate = add | form(client.get(path))
    assert "already have an invitation" in client.post(path, data=duplicate).text
    assert "School hike" in guest.get("/plans").text
    assert "School hike" not in other_client.get("/plans").text
    consent = plan.replace("/plans", "/join")
    assert guest.get(read).status_code == 404
    assert guest.get(read + "/people").status_code == 404
    assert guest.get(read + "/ask").status_code == 404
    assert other_client.get(consent).status_code == 404
    data = form(guest.get(consent))
    assert guest.post(consent, data=data).headers["location"] == read
    assert guest.post(consent, data=data).headers["location"] == read
    assert "already joined" in client.post(path, data=duplicate).text
    assert guest.get(read + "/ask").status_code == 200
    assert guest.get(read + "/suggest").status_code == 403
    assert (
        guest.post(plan + "/share", data=add | form(guest.get("/plans"), "/logout")).status_code
        == 404
    )
    change(client, plan, "issue", questions="on", suggestions="on")
    invitation = link(client, path)
    assert anonymous.get(invitation).headers["location"] == "/"
    assert "School hike" not in anonymous.get("/", follow_redirects=True).text
    assert anonymous.get(read).headers["location"] == "/"
    assert guest.get(invitation).headers["location"] == read
    assert other_client.get(read.replace("/read", "/join")).status_code == 404
    assert join(other_client, invitation) == read
    assert guest.get(read + "/suggest").status_code == 200
    change(client, plan, "revoke")
    assert guest.get(read).status_code == 200
    assert other_client.get(read).status_code == 200
    assert "School hike" in other_client.get("/plans").text
    ask = read + "/ask"
    question = form(guest.get(ask)) | {"message": "Lunch?"}
    path, data = removal(client, plan)
    assert (
        other_client.post(path, data=data | form(other_client.get("/plans"), "/logout")).status_code
        == 404
    )
    assert client.post(path, data=data).status_code == 303
    assert guest.post(ask, data=question).status_code == 404
    assert "School hike" not in guest.get("/plans").text


def test_join_requires_current_invitation_and_consent(
    client: TestClient, guest: TestClient
) -> None:
    plan = client.post(
        "/plans/new", data=form(client.get("/plans/new")) | {"title": "Camp"}
    ).headers["location"]
    change(client, plan, "issue", questions="on")
    path = plan + "/share"
    consent = guest.get(link(client, path)).headers["location"]
    data = form(guest.get(consent))
    assert "Camp" not in guest.get("/plans").text
    stale = form(client.get(path))
    change(client, plan, "save", suggestions="on")
    assert client.post(path, data=stale | {"action": "save"}).status_code == 409
    change(client, plan, "revoke")
    assert guest.post(consent, data=data).status_code == 404
    assert "Camp" not in guest.get("/plans").text


def test_names_follow_accounts_and_removed_members_need_new_invites(
    client: TestClient, guest: TestClient, other_client: TestClient
) -> None:
    plan = client.post(
        "/plans/new", data=form(client.get("/plans/new")) | {"title": "Reunion"}
    ).headers["location"]
    change(client, plan, "issue", questions="on", suggestions="on")
    url = link(client, plan + "/share")
    read = join(guest, url)
    join(other_client, url)
    for path in [read + "/ask", read + "/suggest"]:
        assert (
            guest.post(path, data=form(guest.get(path)) | {"message": "North gate?"}).status_code
            == 303
        )

    old = username(guest)
    handle = old + "_2"
    edit = form(guest.get("/profile")) | {"username": handle, "full_name": "Ren Gómez"}
    assert guest.post("/profile", data=edit).status_code == 303
    assert username(guest) == handle
    assert "Suggested by Ren Gómez" in client.get(plan).text
    assert "Asked by Ren Gómez" in other_client.get(read).text
    assert "Ren Gómez" in other_client.get(read + "/people").text
    assert handle not in other_client.get(read).text
    assert old + " " not in client.get(plan + "/share").text
    assert handle in client.get(plan + "/share").text

    # Ren now sorts before Sam. A removed account cannot use a forwarded link.
    remove, data = removal(client, plan)
    assert client.post(remove, data=data).status_code == 303
    assert guest.get(read).status_code == 404
    assert guest.get(url, follow_redirects=True).status_code == 404
    assert "Asked by Ren Gómez" in other_client.get(read).text
    assert "Ren Gómez" not in other_client.get(read + "/people").text
    assert "Suggested by Ren Gómez" in client.get(plan).text
    change(client, plan, "invite", username=handle, questions="on")
    consent = plan.replace("/plans", "/join")
    assert guest.post(consent, data=form(guest.get(consent))).headers["location"] == read
    assert client.post(remove, data=data).status_code == 404
    assert guest.get(read).status_code == 200


def test_decline_cancel_and_voluntary_departure(client: TestClient, guest: TestClient) -> None:
    plan = client.post(
        "/plans/new", data=form(client.get("/plans/new")) | {"title": "Lunch"}
    ).headers["location"]
    consent = plan.replace("/plans", "/join")
    handle = username(guest)
    change(client, plan, "invite", username=handle)
    pending = form(guest.get(consent))
    assert guest.post(consent, data=pending | {"decision": "decline"}).status_code == 303
    assert "Lunch" not in guest.get("/plans").text
    assert guest.post(consent, data=pending).status_code == 404
    change(client, plan, "invite", username=handle)
    pending = form(guest.get(consent))
    remove, data = removal(client, plan)
    assert client.post(remove, data=data).status_code == 303
    assert guest.post(consent, data=pending).status_code == 404
    change(client, plan, "invite", username=handle)
    read = guest.post(consent, data=form(guest.get(consent))).headers["location"]
    people = read + "/people"
    leave = read + "/leave"
    before = form(guest.get(people), leave)
    assert guest.post(leave, data=before).headers["location"] == "/plans"
    assert guest.get(people).status_code == 404
    change(client, plan, "issue")
    assert join(guest, link(client, plan + "/share")) == read
    assert guest.post(leave, data=before).status_code == 409
    assert guest.get(people).status_code == 200
