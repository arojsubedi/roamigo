from fastapi.testclient import TestClient

from roamigo.main import create_app
from roamigo.settings import Settings
from tests.helpers import change, form, join, link, username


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

    stale = {**form(client.get(share), share), "action": "revoke"}
    replace = {**form(client.get(share), share), "action": "replace"}
    forged = {**replace, **form(mine, "/logout")}
    assert other_client.post(share, data=forged).status_code == 404
    assert client.post(share, data=replace).status_code == 303
    replacement = link(client, share)
    assert replacement != original
    assert client.post(share, data=replace).status_code == 303
    assert client.post(share, data=stale).status_code == 409
    assert link(client, share) == replacement
    with TestClient(create_app(settings), follow_redirects=False) as restarted:
        restarted.cookies.update(guest.cookies)
        for path in [original, reader, "/s/unknown"]:
            unavailable = restarted.get(path)
            assert unavailable.status_code == 404
            assert "Quiet lake" not in unavailable.text

    assert join(guest, replacement) == reader
    assert guest.get(reader).status_code == 200
    revoke = {**form(client.get(share), share), "action": "revoke"}
    assert client.post(share, data=revoke).status_code == 303
    assert guest.get(reader).status_code == 404
    assert guest.get(replacement).status_code == 404
    assert client.get(plan).status_code == 200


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


def test_direct_and_link_access_are_independent(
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
        "action": "add",
        "username": "missing_person",
        "questions": "on",
    }
    assert client.post(path, data=invalid).status_code == 422
    assert client.post(path, data=invalid | {"username": username(client)}).status_code == 422
    add = invalid | {"username": handle.upper()}
    assert client.post(path, data=add).status_code == 303
    assert client.post(path, data=add).status_code == 303
    assert client.post(path, data=add | {"username": username(other_client)}).status_code == 409
    assert 'id="share-url"' not in client.get(path).text
    assert "School hike" in guest.get("/plans").text
    assert "School hike" not in other_client.get("/plans").text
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
    assert other_client.get(read).status_code == 404
    assert "School hike" not in other_client.get("/plans").text
    ask = read + "/ask"
    question = form(guest.get(ask)) | {"message": "Lunch?"}
    change(client, plan, "remove", username=handle)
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
    change(client, plan, "replace")
    assert guest.post(consent, data=data).status_code == 404
    assert "Camp" not in guest.get("/plans").text
