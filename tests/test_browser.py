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
NORMALIZER = f"{build.SITE}colombia-medicines-normalizer/"
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css",
    ".js": "text/javascript",
    ".json": "application/json",
    ".woff2": "font/woff2",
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
        if route.request.url.startswith((CATALOG, NORMALIZER)):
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
    return page.locator(".portfolio-menu > a").all_inner_texts()


def open_portal(page: Page, address: str = build.SITE) -> None:
    page.goto(address)
    page.wait_for_function("document.body.dataset.state === 'ready'")
    page.wait_for_selector(".menu-products")


def shown(page: Page) -> list[str]:
    return page.locator(".product:visible h3").all_inner_texts()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [320, 390, 768, 1280])
def test_the_page_fits_the_screen_and_is_always_light(
    browser: Browser, site: Path, width: int, scheme: str
) -> None:
    page = browser.new_page(
        viewport={"width": width, "height": 800},
        color_scheme="dark" if scheme == "dark" else "light",
    )
    problems = serve(page, site)

    open_portal(page)
    page.click("#open-all")
    page.click(".menu-products button")

    assert page.evaluate("document.documentElement.scrollWidth") <= width
    box = page.locator("#menu-products").bounding_box()
    assert box is not None
    assert box["x"] >= 0
    assert box["x"] + box["width"] <= width
    background = page.evaluate("getComputedStyle(document.body).backgroundColor")
    assert background == "rgb(255, 255, 255)"
    assert problems == []
    page.close()


def test_the_products_can_be_filtered(browser: Browser, site: Path) -> None:
    page = browser.new_page()
    problems = serve(page, site)
    open_portal(page)
    products = build.load()

    page.click("[data-show=planned]")
    assert shown(page) == [p.name for p in products if p.status == "planned"]
    assert page.inner_text("#shown") == "Showing 7 of 9 products."
    assert page.is_hidden("section[data-status=available]")

    page.fill("#find", "OPENFDA")
    assert shown(page) == ["Drug safety signals", "Label search"]

    page.fill("#find", "nothing like this")
    assert shown(page) == []
    page.click("#clear")
    assert len(shown(page)) == 9
    assert page.input_value("#find") == ""
    assert problems == []
    page.close()


def test_a_capsule_leads_to_its_product(browser: Browser, site: Path) -> None:
    """Also when the filters had hidden it."""
    page = browser.new_page()
    problems = serve(page, site)
    open_portal(page)
    page.click("[data-show=available]")
    assert page.is_hidden("#label-search")

    page.focus('.cells a[href="#label-search"]')
    assert page.locator(".cells .lit").count() == 2  # Assistant and Platform
    page.keyboard.press("Enter")
    page.wait_for_function("location.hash === '#label-search'")

    assert page.is_visible("#label-search dl")
    assert "product labels of openFDA" in page.inner_text("#label-search dl")
    assert problems == []
    page.close()


def test_details_open_together(browser: Browser, site: Path) -> None:
    page = browser.new_page()
    problems = serve(page, site)
    open_portal(page)

    page.click("#open-all")
    assert page.locator("details[open]").count() == 9
    page.click("#open-all")
    assert page.locator("details[open]").count() == 0
    assert problems == []
    page.close()


def test_the_page_is_whole_without_javascript(browser: Browser, site: Path) -> None:
    page = browser.new_page(java_script_enabled=False)
    problems = serve(page, site)

    page.goto(build.SITE)

    assert len(shown(page)) == 9
    assert page.is_hidden("#tools")
    page.click("#label-search summary")
    assert page.is_visible("#label-search dl")
    assert problems == []
    page.close()


@pytest.mark.parametrize(("number", "address"), [(1, CATALOG), (2, NORMALIZER)])
def test_a_search_opens_its_product(
    browser: Browser, site: Path, number: int, address: str
) -> None:
    page = browser.new_page()
    problems = serve(page, site)
    page.goto(build.SITE)

    page.fill(f"#q{number}", "acetaminofen 500")
    page.press(f"#q{number}", "Enter")
    page.wait_for_url(f"{address}**")

    assert page.url == f"{address}?q=acetaminofen+500"
    assert problems == []
    page.close()


def test_a_product_page_gets_the_whole_menu(browser: Browser, site: Path) -> None:
    page = browser.new_page()
    problems = serve(page, site)

    page.goto(f"{CATALOG}?q=x")
    page.wait_for_selector(".menu-products")

    assert names(page) == [build.OWNER, "Medicines catalog"]
    assert page.is_hidden("#menu-products")
    page.focus(".menu-products button")
    page.keyboard.press("Enter")
    items = page.locator("#menu-products li")
    assert items.count() == len(build.load())
    assert items.first.inner_text().split("\n") == ["Medicines catalog", "Ready to use"]
    # Only a product with a page is a link: the planned ones are text.
    pages = [p.page for p in build.load() if p.page]
    assert page.locator("#menu-products a").count() == len(pages) == 2
    page.keyboard.press("Escape")
    assert page.is_hidden("#menu-products")
    assert page.evaluate("document.activeElement.textContent") == "Products"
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
