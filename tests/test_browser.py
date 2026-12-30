"""The site in headless Chrome, at the address where it will be published.

Nothing is asked of the network: every request to that address is answered
with the built files, and a request to any other address fails the test.

These tests run only when asked for: `uv run poe test-browser`. They need
Google Chrome.
"""

from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Browser, Page, Route, sync_playwright

import build

pytestmark = pytest.mark.browser

CATALOG = f"{build.SITE}colombia-medicines-catalog/"
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css",
    ".js": "text/javascript",
    ".json": "application/json",
}
# What a product page adds to its own HTML to carry the menu.
PRODUCT = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <title>A product</title>
    <link rel="icon" href="data:,">
    <link rel="stylesheet" href="/menu.css">
    <script type="module" src="/menu.js"></script>
  </head>
  <body>
    <nav class="portfolio-menu" aria-label="Products">
      <a href="/">{build.OWNER}</a>
      <a href="{CATALOG}" aria-current="page">Its own name</a>
    </nav>
    <h1>A product</h1>
  </body>
</html>
"""


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    dest = tmp_path_factory.mktemp("portal") / "site"
    build.build(dest)
    return dest


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        launched = playwright.chromium.launch(channel="chrome")
        yield launched
        launched.close()


def serve(page: Page, site: Path, missing: tuple[str, ...] = ()) -> list[str]:
    """Answer with the built files. Returns the list of problems, as it grows."""
    problems: list[str] = []

    def answer(route: Route) -> None:
        url = urlsplit(route.request.url)
        if not route.request.url.startswith(build.SITE):
            problems.append(f"asked for {route.request.url}")
            route.abort()
            return
        if route.request.url.startswith(CATALOG):
            route.fulfill(content_type=TYPES[".html"], body=PRODUCT)
            return
        path = site / (url.path.strip("/") or "index.html")
        if path.name in missing or not path.is_file():
            route.fulfill(status=404, body="")
            return
        route.fulfill(content_type=TYPES[path.suffix], body=path.read_bytes())

    page.route("**/*", answer)
    page.on("pageerror", lambda error: problems.append(str(error)))
    return problems


def names(page: Page) -> list[str]:
    return page.locator(".portfolio-menu a").all_inner_texts()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [320, 390, 768, 1280])
def test_the_page_fits_the_screen(
    browser: Browser, site: Path, width: int, scheme: str
) -> None:
    page = browser.new_page(
        viewport={"width": width, "height": 800},
        color_scheme="dark" if scheme == "dark" else "light",
    )
    problems = serve(page, site)

    page.goto(build.SITE)

    assert page.evaluate("document.documentElement.scrollWidth") <= width
    background = page.evaluate("getComputedStyle(document.body).backgroundColor")
    assert (
        background
        == {
            "light": "rgb(245, 247, 249)",
            "dark": "rgb(19, 24, 29)",
        }[scheme]
    )
    assert problems == []
    page.close()


def test_the_search_opens_the_catalog(browser: Browser, site: Path) -> None:
    page = browser.new_page()
    problems = serve(page, site)
    page.goto(build.SITE)

    page.fill("input[name=q]", "acetaminofen 500")
    page.press("input[name=q]", "Enter")
    page.wait_for_url(f"{CATALOG}**")

    assert page.url == f"{CATALOG}?q=acetaminofen+500"
    assert problems == []
    page.close()


def test_a_product_page_gets_the_whole_menu(browser: Browser, site: Path) -> None:
    page = browser.new_page()
    problems = serve(page, site)

    page.goto(f"{CATALOG}?q=x")
    page.wait_for_function(
        "!document.querySelector('.portfolio-menu').textContent.includes('Its own')"
    )

    assert names(page) == [build.OWNER, "Medicines catalog"]
    assert page.locator("[aria-current=page]").all_inner_texts() == [
        "Medicines catalog"
    ]
    assert problems == []
    page.close()


@pytest.mark.parametrize("missing", ["menu.json", "menu.js", "menu.css"])
def test_a_product_page_keeps_its_own_menu_if_the_portal_fails(
    browser: Browser, site: Path, missing: str
) -> None:
    page = browser.new_page()
    problems = serve(page, site, missing=(missing,))

    page.goto(CATALOG, wait_until="networkidle")

    last = "Medicines catalog" if missing == "menu.css" else "Its own name"
    assert names(page) == [build.OWNER, last]
    assert problems == []
    page.close()
