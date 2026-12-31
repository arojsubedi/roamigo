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


def change(client: TestClient, plan: str, action: str) -> None:
    path = plan + "/share"
    assert client.post(path, data=form(client.get(path)) | {"action": action}).status_code == 303
