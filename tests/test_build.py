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

    assert set(index.values("a", "href")) == allowed
    assert index.values("form", "action") == [CATALOG]


def test_the_page_loads_only_its_own_files(index: Reader) -> None:
    """No script, no tracker and nothing from another site."""
    tags = {tag for tag, _ in index.tags}
    assert not tags & {"script", "img", "iframe", "object", "embed", "video", "audio"}
    loaded = [
        attrs["href"]
        for tag, attrs in index.tags
        if tag == "link" and attrs["rel"] != "canonical"
    ]
    assert loaded == ["data:,", "style.css", "menu.css"]
    for name in ("style.css", "menu.css"):
        css = (build.STATIC / name).read_text(encoding="utf-8")
        assert "url(" not in css
        assert "@import" not in css


def test_the_search_opens_the_catalog_with_the_words(index: Reader) -> None:
    form = next(attrs for tag, attrs in index.tags if tag == "form")
    field = next(attrs for tag, attrs in index.tags if tag == "input")

    assert form["method"] == "get"
    assert field["name"] == "q"  # the search page reads ?q=
    assert field["id"] in index.values("label", "for")


def test_the_menu_has_the_portal_and_each_page(site: Path, index: Reader) -> None:
    links = json.loads((site / "menu.json").read_text(encoding="utf-8"))

    assert links == [
        {"name": build.OWNER, "href": build.SITE},
        {"name": "Medicines catalog", "href": CATALOG},
    ]
    shown = [attrs for tag, attrs in index.tags if tag == "a"][: len(links)]
    assert [attrs["href"] for attrs in shown] == [item["href"] for item in links]
    assert [attrs.get("aria-current") for attrs in shown] == ["page", None]


def test_the_site_has_no_folder_of_a_product(site: Path) -> None:
    """github.io/<name>/ belongs to the repository <name>, never to the portal."""
    assert sorted(path.name for path in site.iterdir()) == [
        "index.html",
        "menu.css",
        "menu.js",
        "menu.json",
        "style.css",
    ]
    assert all(path.is_file() for path in site.iterdir())


def test_a_new_page_only_needs_products_json(tmp_path: Path) -> None:
    products = entries()
    page = f"{build.SITE}colombia-medicines-normalizer/"
    products[1]["page"] = page

    build.build(tmp_path / "site", write(tmp_path, products))

    links = json.loads((tmp_path / "site" / "menu.json").read_text(encoding="utf-8"))
    assert links[-1] == {"name": "Normalizer", "href": page}
    index = Reader((tmp_path / "site" / "index.html").read_text(encoding="utf-8"))
    assert index.values("a", "href").count(page) == 2  # the menu and its card
    assert "This is a test page" in index.sections["Being built"]


def test_the_counts_follow_the_products(tmp_path: Path) -> None:
    products = entries()[:1]

    text = build.page(build.load(write(tmp_path, products)))

    assert "One is ready to use.\n" in text
    assert "Planned" not in text
    assert "Being built" not in text


def test_text_is_escaped(tmp_path: Path) -> None:
    products = entries()
    products[1]["summary"] = '<script>alert("x")</script>'

    text = build.page(build.load(write(tmp_path, products)))

    assert "<script" not in text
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
        (2, {"search": {"label": "x", "placeholder": "y"}}, "a search but no page"),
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


# Colors: WCAG 2.2 AA asks for a contrast of 4.5 for text.


def tokens() -> dict[str, dict[str, str]]:
    css = (build.STATIC / "style.css").read_text(encoding="utf-8")
    light, dark = (
        dict(re.findall(r"--([a-z-]+): (#[0-9a-f]{6});", block))
        for block in re.findall(r":root \{(.*?)\}", css, flags=re.DOTALL)
    )
    assert light.keys() == dark.keys()
    return {"light": light, "dark": dark}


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


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize(
    ("front", "back", "least"),
    [
        ("text", "page", 4.5),
        ("text", "surface", 4.5),
        ("muted", "page", 4.5),
        ("muted", "surface", 4.5),
        ("accent", "page", 4.5),
        ("accent", "surface", 4.5),
        ("on-accent", "accent", 4.5),
    ],
)
def test_colors_can_be_read(theme: str, front: str, back: str, least: float) -> None:
    colors = tokens()[theme]

    assert contrast(colors[front], colors[back]) >= least
