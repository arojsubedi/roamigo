from bs4 import BeautifulSoup
from httpx2 import Response


def form(response: Response, action: str | None = None) -> dict[str, str]:
    page = BeautifulSoup(response.text, "html.parser")
    target = page.select_one(f'form[action="{action}"]' if action else "main form")
    assert target, (response.url, response.status_code, action, page.get_text(strip=True)[:200])
    return {
        str(i["name"]): str(i.get("value", "")) for i in target.select("input[type=hidden][name]")
    }
