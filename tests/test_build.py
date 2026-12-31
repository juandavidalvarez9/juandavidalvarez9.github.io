"""The rules of products.json, and the page and the menu built from it."""

import json
import re
import runpy
import sys
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest

import build

CATALOG = "https://juandavidalvarez9.github.io/colombia-medicines-catalog/"
NORMALIZER = "https://juandavidalvarez9.github.io/colombia-medicines-normalizer/"
Entry = dict[str, Any]


def entries() -> list[Entry]:
    """A fresh copy of the real products, to change in a test."""
    data: list[Entry] = json.loads(build.PRODUCTS.read_text(encoding="utf-8"))[
        "products"
    ]
    return data


def write(folder: Path, products: list[Entry]) -> Path:
    path = folder / "products.json"
    path.write_text(json.dumps({"products": products}), encoding="utf-8")
    return path


class Reader(HTMLParser):
    """The tags of a page, and the text under each h2."""

    def __init__(self, html: str) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.sections: dict[str, str] = {}
        self._title = ""
        self._in_h2 = False
        self.feed(html)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, dict(attrs)))
        self._in_h2 = tag == "h2"

    def handle_data(self, data: str) -> None:
        if self._in_h2:
            self._title, self._in_h2 = data, False
            self.sections[data] = ""
        elif self._title:
            self.sections[self._title] += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "main":
            self._title = ""

    def values(self, tag: str, name: str) -> list[str | None]:
        return [attrs.get(name) for found, attrs in self.tags if found == tag]


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    dest = tmp_path_factory.mktemp("portal") / "site"
    build.build(dest)
    return dest


@pytest.fixture(scope="module")
def index(site: Path) -> Reader:
    return Reader((site / "index.html").read_text(encoding="utf-8"))


def test_the_plan_has_nine_products_in_their_real_status() -> None:
    products = build.load()

    assert [p.status for p in products] == ["available", "in_progress"] + [
        "planned"
    ] * 7


def test_each_product_is_under_its_status(index: Reader) -> None:
    titles = {
        "available": "Ready to use",
        "in_progress": "Being built",
        "planned": "Planned",
    }

    assert list(index.sections) == list(titles.values())
    names = index.values("h3", "id")
    assert len(names) == 9
    for product in build.load():
        assert product.name in index.sections[titles[product.status]]
        assert product.summary in index.sections[titles[product.status]]


def test_only_what_exists_has_a_link(index: Reader) -> None:
    allowed = {build.SITE, build.PROFILE}
    for product in build.load():
        allowed |= {u for u in (product.page, product.repository, product.package) if u}
        allowed.add(f"#{product.slug}")

    assert set(index.values("a", "href")) == allowed
    assert index.values("form", "action") == [CATALOG, NORMALIZER]


def test_each_link_inside_the_page_has_its_product(index: Reader) -> None:
    places = index.values("li", "id")

    for product in build.load():
        assert places.count(product.slug) == 1
        # At least the blister pack leads to it.
        assert f"#{product.slug}" in index.values("a", "href")


def test_the_details_say_both_ends_of_a_connection(index: Reader) -> None:
    ready = index.sections["Ready to use"]

    assert "Builds on" not in ready  # the catalog uses no other product
    assert "the CUM of INVIMA" in ready
    used_by = ready.split("Used by")[1]
    for product in build.load():
        uses = "Colombian medicines catalog" in product.builds_on
        assert (product.name in used_by) == uses, product.name


def test_the_page_loads_only_its_own_files(site: Path, index: Reader) -> None:
    """No tracker and nothing from another site."""
    tags = {tag for tag, _ in index.tags}
    assert not tags & {"img", "iframe", "object", "embed", "video", "audio"}
    styles = [
        attrs["href"]
        for tag, attrs in index.tags
        if tag == "link" and attrs["rel"] == "stylesheet"
    ]
    assert styles == ["portfolio.css", "style.css", "menu.css"]
    scripts = index.values("script", "src")
    assert scripts == ["menu.js", "portal.js"]
    for name in [*styles, *scripts]:
        assert name is not None
        assert (site / name).is_file()
        text = (site / name).read_text(encoding="utf-8")
        assert "http" not in text
        assert "@import" not in text
        for used in re.findall(r"url\(\"([^\"]+)\"\)", text):
            assert (site / used).is_file(), used


def test_the_page_works_without_its_scripts(index: Reader) -> None:
    """The controls that need a script are hidden until it shows them."""
    tools = next(attrs for _, attrs in index.tags if attrs.get("id") == "tools")

    assert "hidden" in tools
    assert index.values("details", "open") == [None] * 9
    assert not any("hidden" in a for tag, a in index.tags if tag in ("section", "li"))


def test_the_search_opens_the_catalog_with_the_words(index: Reader) -> None:
    form = next(attrs for tag, attrs in index.tags if tag == "form")
    field = next(attrs for tag, attrs in index.tags if tag == "input")

    assert form["method"] == "get"
    assert field["name"] == "q"  # the search page reads ?q=
    assert field["id"] in index.values("label", "for")


def test_the_menu_has_every_product_and_links_only_the_pages(
    site: Path, index: Reader
) -> None:
    menu = json.loads((site / "menu.json").read_text(encoding="utf-8"))

    assert menu["home"] == {"name": build.OWNER, "href": build.SITE}
    products = build.load()
    assert [(p["name"], p["status"]) for p in menu["products"]] == [
        (p.menu, p.status) for p in products
    ]
    assert [p["href"] for p in menu["products"] if "href" in p] == [CATALOG, NORMALIZER]
    shown = [attrs for tag, attrs in index.tags if tag == "a"][:2]
    assert [attrs["href"] for attrs in shown] == [build.SITE, CATALOG]
    assert [attrs.get("aria-current") for attrs in shown] == ["page", None]


def test_the_site_has_no_folder_of_a_product(site: Path) -> None:
    """github.io/<name>/ belongs to the repository <name>, never to the portal."""
    assert sorted(path.name for path in site.iterdir()) == [
        "atkinson-license.txt",
        "atkinson.woff2",
        "index.html",
        "menu.css",
        "menu.js",
        "menu.json",
        "portal.js",
        "portfolio.css",
        "portfolio.js",
        "style.css",
    ]
    assert all(path.is_file() for path in site.iterdir())


def test_a_new_page_only_needs_products_json(tmp_path: Path) -> None:
    products = entries()
    page = f"{build.SITE}shortages/"
    products[3] |= {
        "status": "in_progress",
        "page": page,
        "repository": f"{build.PROFILE}/shortages",
    }

    build.build(tmp_path / "site", write(tmp_path, products))

    menu = json.loads((tmp_path / "site" / "menu.json").read_text(encoding="utf-8"))
    assert menu["products"][3] == {
        "name": "Shortages",
        "status": "in_progress",
        "href": page,
    }
    index = Reader((tmp_path / "site" / "index.html").read_text(encoding="utf-8"))
    assert index.values("a", "href").count(page) == 3  # the menu, its name, Open
    assert "This is a test page" in index.sections["Being built"]


def test_the_counts_follow_the_products(tmp_path: Path) -> None:
    products = entries()[:1]

    text = build.page(build.load(write(tmp_path, products)))

    assert "One is ready to use.\n" in text
    assert "Planned" not in text
    assert "Being built" not in text
    assert "Used by" not in text


def test_a_second_search_goes_with_its_product(tmp_path: Path) -> None:
    """The first search opens the page; any other one is in its product."""
    products = entries()
    products[1]["page"] = f"{build.SITE}normalizer/"
    products[1]["search"] = {"label": "Normalize", "placeholder": "x"}

    text = build.page(build.load(write(tmp_path, products)))

    assert text.index(CATALOG + '" method') < text.index("<main")
    assert text.index('normalizer/" method') > text.index("Being built</h2>")
    # The button of a test page does not promise a search that is ready.
    assert text.count('type="submit">Search</button>') == 1
    assert text.count('type="submit">Try it</button>') == 1


def test_text_is_escaped(tmp_path: Path) -> None:
    products = entries()
    products[1]["summary"] = '<script>alert("x")</script>'

    text = build.page(build.load(write(tmp_path, products)))

    assert "<script>" not in text
    assert "&lt;script&gt;" in text


@pytest.mark.parametrize(
    ("number", "change", "problem"),
    [
        (1, {"page": None}, "is available but has no page"),
        (2, {"repository": None}, "has no repository"),
        (2, {"status": "done"}, "status is not one of"),
        (2, {"summary": None}, "no summary"),
        (2, {"summary": " "}, "summary is empty"),
        (2, {"colour": "red"}, "unknown field colour"),
        (2, {"name": "Colombian medicines catalog"}, "the name is repeated"),
        (2, {"builds_on": ["Platform"]}, "which is not before it"),
        (2, {"page": None}, "a search but no page"),
        (1, {"search": {"label": "x"}}, "search needs a label and a placeholder"),
        (1, {"page": "https://example.com/"}, "page does not start with"),
        (1, {"page": f"{build.SITE}catalog"}, "page does not end with /"),
        (1, {"package": "http://pypi.org/x"}, "package does not start with"),
        (4, {"page": f"{build.SITE}shortages/"}, "is planned but has a page"),
        (4, {"data": None}, "neither its data nor what it builds on"),
    ],
)
def test_a_wrong_product_is_refused(
    tmp_path: Path, number: int, change: Entry, problem: str
) -> None:
    """`None` takes the field out. The old site stays when a product is wrong."""
    products = entries()
    entry = {**products[number - 1], **change}
    products[number - 1] = {k: v for k, v in entry.items() if v is not None}
    dest = tmp_path / "site"
    dest.mkdir()
    (dest / "old.html").write_text("old", encoding="utf-8")

    with pytest.raises(build.ProductsError) as error:
        build.build(dest, write(tmp_path, products))

    assert any(
        text.startswith(f"product {number} (") and problem in text
        for text in error.value.problems
    ), error.value.problems
    assert (dest / "old.html").exists()


def test_building_twice_gives_the_same_bytes(site: Path, tmp_path: Path) -> None:
    build.build(tmp_path / "site")

    for path in site.iterdir():
        assert (tmp_path / "site" / path.name).read_bytes() == path.read_bytes()
        if path.suffix != ".woff2":
            assert b"\r" not in path.read_bytes()


def test_the_command_builds_the_site(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    dest = tmp_path / "site"
    monkeypatch.setattr(sys, "argv", ["build.py", str(dest)])

    with pytest.raises(SystemExit) as end:
        runpy.run_path(str(build.ROOT / "build.py"), run_name="__main__")

    assert end.value.code == 0
    assert (dest / "index.html").is_file()
    assert capsys.readouterr().out == f"9 products written to {dest}\n"


def test_the_command_lists_every_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(dest: Path) -> list[build.Product]:
        raise build.ProductsError(["one", "two"])

    monkeypatch.setattr(build, "build", broken)

    assert build.main([str(tmp_path / "site")]) == 1
    assert capsys.readouterr().out == "products.json has problems:\n  - one\n  - two\n"


# The menu is loaded by pages of other repositories, so it must not touch them.


def test_every_menu_rule_is_only_for_the_menu() -> None:
    css = (build.STATIC / "menu.css").read_text(encoding="utf-8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    selectors = [s.strip() for s in re.findall(r"([^{}]+)\{", css)]

    assert selectors
    for selector in selectors:
        assert all(
            part.strip().startswith(".portfolio-menu") for part in selector.split(",")
        ), selector


# The pages are always light. Colors: WCAG 2.2 AA asks for a contrast of 4.5
# for text and 3 for the edge of a control.


def css() -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in build.STATIC.glob("*.css")}


def tokens() -> dict[str, str]:
    (root,) = re.findall(r":root \{(.*?)\}", css()["portfolio.css"], flags=re.DOTALL)
    return dict(re.findall(r"--([a-z-]+): (#[0-9a-f]{6});", root))


def test_there_is_no_dark_theme(index: Reader) -> None:
    assert "color-scheme: only light;" in css()["portfolio.css"]
    metas = {attrs.get("name"): attrs.get("content") for _, attrs in index.tags}
    assert metas["color-scheme"] == "only light"
    for name, text in css().items():
        assert "prefers-color-scheme" not in text, name
        assert "light-dark(" not in text, name


def test_every_color_used_exists() -> None:
    text = "".join(css()[name] for name in ("portfolio.css", "style.css"))
    known = set(re.findall(r"(--[a-z-]+):", text))

    assert set(re.findall(r"var\((--[a-z-]+)", text)) <= known


def luminance(color: str) -> float:
    parts = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (
        part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4
        for part in parts
    )
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(one: str, two: str) -> float:
    high, low = sorted((luminance(one), luminance(two)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize(
    ("front", "back", "least"),
    [
        ("ink", "page", 4.5),
        ("ink", "foil", 4.5),
        ("ink", "sun", 4.5),
        ("muted", "page", 4.5),
        ("muted", "foil", 4.5),
        ("accent", "page", 4.5),
        ("accent", "foil", 4.5),
        ("accent-deep", "accent-soft", 4.5),
        ("on-accent", "accent", 4.5),
        ("on-accent", "accent-deep", 4.5),
        ("good", "good-soft", 4.5),
        ("bad", "bad-soft", 4.5),
        ("edge", "page", 3),
        ("edge", "foil", 3),
        ("accent", "sun", 3),
    ],
)
def test_colors_can_be_read(front: str, back: str, least: float) -> None:
    colors = tokens()

    assert contrast(colors[front], colors[back]) >= least
