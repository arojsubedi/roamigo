from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from httpx2 import Response


def form(response: Response, action: str | None = None) -> dict[str, str]:
    page = BeautifulSoup(response.text, "html.parser")
    target = page.select_one(f'form[action="{action}"]' if action else "main form")
    assert target, (response.url, response.status_code, action, page.get_text(strip=True)[:200])
    return {
        str(i["name"]): str(i.get("value", "")) for i in target.select("input[type=hidden][name]")
    }


def link(client: TestClient, path: str) -> str:
    field = BeautifulSoup(client.get(path).text, "html.parser").select_one("#share-url")
    assert field
    return urlsplit(str(field["value"])).path


def change(client: TestClient, plan: str, action: str, **settings: str) -> None:
    path = plan + "/share"
    assert (
        client.post(path, data=form(client.get(path)) | {"action": action, **settings}).status_code
        == 303
    )


def join(client: TestClient, url: str) -> str:
    path = client.get(url).headers["location"]
    assert path.startswith("/join/")
    return client.post(path, data=form(client.get(path))).headers["location"]


def username(client: TestClient) -> str:
    field = BeautifulSoup(client.get("/profile").text, "html.parser").select_one("#username")
    assert field
    return str(field["value"])


def removal(client: TestClient, plan: str) -> tuple[str, dict[str, str]]:
    page = client.get(plan + "/share")
    target = BeautifulSoup(page.text, "html.parser").select_one("#people form")
    assert target
    path = str(target["action"])
    return path, form(page, path)
