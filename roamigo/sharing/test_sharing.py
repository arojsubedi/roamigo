from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from roamigo.main import create_app
from roamigo.settings import Settings
from tests.helpers import form


def link(client: TestClient, path: str) -> str:
    field = BeautifulSoup(client.get(path).text, "html.parser").select_one("#share-url")
    assert field
    return urlsplit(str(field["value"])).path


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

    reader = guest.get(original).headers["location"]
    assert reader.startswith("/read/")
    page = guest.get(reader)
    assert "Quiet lake" in page.text
    assert "no-store" in page.headers["cache-control"]
    assert page.headers["referrer-policy"] == "no-referrer"
    assert "Quiet lake" in other_client.get(original, follow_redirects=True).text
    mine = other_client.get("/plans")
    assert mine.status_code == 200
    assert "Quiet lake" not in mine.text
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

    assert guest.get(replacement).status_code == 303
    assert guest.get(reader).status_code == 200
    revoke = {**form(client.get(share), share), "action": "revoke"}
    assert client.post(share, data=revoke).status_code == 303
    assert guest.get(reader).status_code == 404
    assert guest.get(replacement).status_code == 404
    assert client.get(plan).status_code == 200
