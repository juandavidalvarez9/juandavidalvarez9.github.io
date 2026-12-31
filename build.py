"""Build the portal: one page and one menu for every product.

`products.json` is the only file to edit when a product changes. This script
checks it and writes to `site/`:

- index.html: the page, complete without JavaScript;
- menu.json: every product with its status, which `menu.js` reads on every page;
- the files of `static/`, copied as they are.

Usage: python build.py [folder]
"""

import json
import re
import shutil
import sys
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
PRODUCTS = ROOT / "products.json"
STATIC = ROOT / "static"

OWNER = "Juan David Alvarez Gamez"
SITE = "https://juandavidalvarez9.github.io/"
PROFILE = "https://github.com/juandavidalvarez9"
PYPI = "https://pypi.org/project/"

STATUSES = ("available", "in_progress", "planned")
REQUIRED = {"name", "menu", "status", "summary", "builds_on"}
TO_OPEN = {"page", "repository", "package", "search"}
ALLOWED = REQUIRED | TO_OPEN | {"data"}
SAID = {
    "available": "Ready to use",
    "in_progress": "Being built",
    "planned": "Planned",
}
NUMBERS = [
    "no",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
]


class ProductsError(Exception):
    """products.json breaks a rule. `problems` lists every one."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Product:
    """One product, as products.json describes it."""

    number: int
    name: str
    menu: str
    status: str
    summary: str
    data: str | None
    builds_on: tuple[str, ...]
    page: str | None
    repository: str | None
    package: str | None
    search: dict[str, str] | None

    @property
    def slug(self) -> str:
        """The product's place in the page, for links such as #label-search."""
        return re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-")


def check(entries: list[dict[str, Any]]) -> list[str]:
    """Every problem in the products. An empty list means none."""
    problems: list[str] = []
    seen: list[str] = []
    for number, entry in enumerate(entries, start=1):
        where = f"product {number} ({entry.get('name', 'no name')})"
        keys = set(entry)
        problems += [f"{where}: no {key}" for key in sorted(REQUIRED - keys)]
        problems += [f"{where}: unknown field {key}" for key in sorted(keys - ALLOWED)]
        if REQUIRED - keys:
            continue
        for key in ("name", "menu", "summary", "data"):
            if key in keys and not str(entry[key]).strip():
                problems.append(f"{where}: {key} is empty")
        if entry["name"] in seen:
            problems.append(f"{where}: the name is repeated")
        for name in entry["builds_on"]:
            if name not in seen:
                problems.append(f"{where}: builds on {name}, which is not before it")
        if "data" not in keys and not entry["builds_on"]:
            problems.append(f"{where}: says neither its data nor what it builds on")
        seen.append(entry["name"])

        status = entry["status"]
        if status not in STATUSES:
            problems.append(f"{where}: status is not one of {', '.join(STATUSES)}")
        # A product that is not started has nothing to open, and one that is
        # available must have it. One in progress may have a test page.
        if status == "planned":
            problems += [
                f"{where}: is planned but has a {key}" for key in sorted(TO_OPEN & keys)
            ]
        if status == "available" and "page" not in keys:
            problems.append(f"{where}: is available but has no page")
        if status in ("available", "in_progress") and "repository" not in keys:
            problems.append(f"{where}: has no repository")
        if "search" in keys and "page" not in keys:
            problems.append(f"{where}: has a search but no page")
        if "search" in keys and set(entry["search"]) != {"label", "placeholder"}:
            problems.append(f"{where}: search needs a label and a placeholder")
        for key, start in (
            ("page", SITE),
            ("repository", f"{PROFILE}/"),
            ("package", PYPI),
        ):
            if key in keys and not str(entry[key]).startswith(start):
                problems.append(f"{where}: {key} does not start with {start}")
        if "page" in keys and not str(entry["page"]).endswith("/"):
            problems.append(f"{where}: page does not end with /")
    return problems


def load(path: Path = PRODUCTS) -> list[Product]:
    """The products of the file, in order. Raises `ProductsError`."""
    entries = json.loads(path.read_text(encoding="utf-8"))["products"]
    problems = check(entries)
    if problems:
        raise ProductsError(problems)
    return [
        Product(
            number=number,
            name=entry["name"],
            menu=entry["menu"],
            status=entry["status"],
            summary=entry["summary"],
            data=entry.get("data"),
            builds_on=tuple(entry["builds_on"]),
            page=entry.get("page"),
            repository=entry.get("repository"),
            package=entry.get("package"),
            search=entry.get("search"),
        )
        for number, entry in enumerate(entries, start=1)
    ]


def menu(products: list[Product]) -> dict[str, Any]:
    """The portal and every product. Only a product with a page has a link."""
    return {
        "home": {"name": OWNER, "href": SITE},
        "products": [
            {"name": p.menu, "status": p.status} | ({"href": p.page} if p.page else {})
            for p in products
        ],
    }


def link(href: str, text: str) -> str:
    return f'<a href="{escape(href)}">{escape(text)}</a>'


def in_words(number: int) -> str:
    return NUMBERS[number] if number < len(NUMBERS) else str(number)


def counted(products: list[Product]) -> str:
    """How many products there are in each status, as a sentence."""
    said = {
        "available": "ready to use",
        "in_progress": "being built",
        "planned": "planned",
    }
    parts = []
    for status in STATUSES:
        count = sum(p.status == status for p in products)
        if count:
            verb = "is" if count == 1 else "are"
            parts.append(f"{in_words(count)} {verb} {said[status]}")
    sentence = listed(parts)
    return f"{sentence[0].upper()}{sentence[1:]}."


def listed(names: tuple[str, ...] | list[str]) -> str:
    """The names as a phrase: "a", "a and b", "a, b and c"."""
    return " and ".join([", ".join(names[:-1]), names[-1]] if names[1:] else names)


def links_to(products: list[Product]) -> str:
    """Links to the products, each to its place in this page."""
    items = "".join(f"<li>{link(f'#{p.slug}', p.name)}</li>" for p in products)
    return f'<ul class="names">{items}</ul>'


def details(product: Product, products: list[Product]) -> str:
    """What opens under a product: its data, and how it joins the others."""
    uses = [p for p in products if p.name in product.builds_on]
    used_by = [p for p in products if product.name in p.builds_on]
    said = []
    if product.data:
        said.append(("Data", f'<p class="data">{escape(product.data)}</p>'))
    if uses:
        said.append(("Builds on", links_to(uses)))
    if used_by:
        said.append(("Used by", links_to(used_by)))
    items = "".join(
        f"""
                <div><dt>{title}</dt><dd>{text}</dd></div>"""
        for title, text in said
    )
    return f"""
            <details>
              <summary class="button small arrow">Data and connections
                <span class="sr-only">of {escape(product.name)}</span></summary>
              <dl>{items}
              </dl>
            </details>"""


def search_form(product: Product) -> str:
    """A search that opens the product's own page with ?q=, without a script."""
    if not product.search or not product.page:
        return ""
    name = f"q{product.number}"
    button = "Search" if product.status == "available" else "Try it"
    return f"""
          <form action="{escape(product.page)}" method="get" role="search">
            <label class="label" for="{name}">{escape(product.search["label"])}</label>
            <div class="search">
              <input id="{name}" name="q" type="search" autocomplete="off" required
                     placeholder="{escape(product.search["placeholder"])}">
              <button class="button primary" type="submit">{button}</button>
            </div>
          </form>"""


def entry(product: Product, products: list[Product], in_header: bool) -> str:
    """One product of the list."""
    name = escape(product.name)
    title = link(product.page, product.name) if product.page else name
    links = [
        (product.page, "Open", "button small primary"),
        (product.repository, "Code", "button small"),
        (product.package, "Python package", "button small"),
    ]
    buttons = "".join(
        f"""
              <a class="{look}" href="{escape(href)}"
                 aria-label="{text}: {name}">{text}</a>"""
        for href, text, look in links
        if href
    )
    if buttons:
        buttons = f"""
            <div class="row">{buttons}
            </div>"""
    test = ""
    if product.page and product.status == "in_progress":
        test = """
            <p class="note">This is a test page. It can be wrong.</p>"""
    search = "" if in_header else search_form(product)
    return f"""
          <li class="product" id="{product.slug}">
            <span class="capsule {product.status}" aria-hidden="true"></span>
            <div class="about">
              <h3>{title}</h3>
              <p>{escape(product.summary)}</p>{test}{search}
            </div>{buttons}{details(product, products)}
          </li>"""


def section(status: str, products: list[Product], first: Product | None) -> str:
    shown = [p for p in products if p.status == status]
    if not shown:
        return ""
    entries = "".join(entry(p, products, p is first) for p in shown)
    note = ""
    if status == "planned":
        note = """
        <p class="note">
          Not started. The plan is reviewed every three months, so these can
          change.
        </p>"""
    return f"""
      <section data-status="{status}">
        <h2>{SAID[status]}</h2>{note}
        <ul class="products">{entries}
        </ul>
      </section>"""


def pack(products: list[Product]) -> str:
    """The products as a blister pack, one capsule each."""
    cells = "".join(
        f"""
          <li><a href="#{p.slug}">
            <span class="bubble"><span class="capsule {p.status}"></span></span>
            {escape(p.menu)}<span class="sr-only">, {SAID[p.status].lower()}</span>
          </a></li>"""
        for p in products
    )
    legend = "".join(
        f'<li><span class="capsule {status}" aria-hidden="true"></span>'
        f"{SAID[status]}</li>"
        for status in STATUSES
        if any(p.status == status for p in products)
    )
    return f"""
      <nav class="pack" aria-label="Products by status">
        <ul class="cells">{cells}
        </ul>
        <ul class="legend">{legend}</ul>
      </nav>"""


def tools(products: list[Product]) -> str:
    """The controls of the list. portal.js shows them, as they need it."""
    choices = [("all", "All", len(products))] + [
        (status, SAID[status], count)
        for status in STATUSES
        if (count := sum(p.status == status for p in products))
    ]
    buttons = "".join(
        f"""
          <button class="button small" type="button" data-show="{status}"
                  aria-pressed="{"true" if status == "all" else "false"}">
            {text} <span>{count}</span></button>"""
        for status, text, count in choices
    )
    return f"""
      <div class="tools" id="tools" hidden>
        <div class="row" role="group" aria-label="Show products by status">{buttons}
        </div>
        <label class="sr-only" for="find">Find a product</label>
        <input class="field" id="find" type="search" autocomplete="off"
               placeholder="Find a product or a data source">
        <button class="button small plain" type="button" id="open-all"
                aria-pressed="false">Open all details</button>
      </div>
      <p class="note" id="shown" role="status"></p>"""


def page(products: list[Product]) -> str:
    """The whole index.html."""
    pages = [(OWNER, SITE), *((p.menu, p.page) for p in products if p.page)]
    links = "\n".join(
        f'      <a href="{escape(href)}"'
        f"{' aria-current="page"' if href == SITE else ''}>{escape(name)}</a>"
        for name, href in pages
    )
    first = next((p for p in products if p.search and p.page), None)
    search = search_form(first) if first else ""
    sections = "".join(section(status, products, first) for status in STATUSES)
    count = in_words(len(products))
    description = f"{count.capitalize()} data and AI products on public data"
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="color-scheme" content="only light">
    <title>Data and AI products on public data | {OWNER}</title>
    <meta name="description" content="{description}, by {OWNER}.">
    <link rel="canonical" href="{SITE}">
    <!-- No icon file: an empty one stops the browser asking for one. -->
    <link rel="icon" href="data:,">
    <link rel="stylesheet" href="portfolio.css">
    <link rel="stylesheet" href="style.css">
    <link rel="stylesheet" href="menu.css">
    <script type="module" src="menu.js"></script>
    <script type="module" src="portal.js"></script>
  </head>
  <body>
    <nav class="portfolio-menu" aria-label="Products">
{links}
    </nav>

    <header class="band wrap top">
      <div class="intro">
        <h1>Data and AI products on public data</h1>
        <p class="lead">
          {count.capitalize()} products, most of them about medicines.
          {counted(products)}
        </p>{search}
      </div>{pack(products)}
    </header>

    <main class="wrap">{tools(products)}{sections}
      <div class="message" id="none" hidden>
        <p>No product matches. Try another word or status.</p>
        <button class="button" type="button" id="clear">Show all products</button>
      </div>
    </main>

    <footer class="wrap site-footer">
      <p>
        These pages are not official information of INVIMA or the FDA, and are
        not medical advice.
      </p>
      <p>
        Made by {OWNER}. {link(PROFILE, "All the code is on GitHub")}.
      </p>
    </footer>
  </body>
</html>
"""


def build(dest: Path, products: Path = PRODUCTS) -> list[Product]:
    """Write the site to `dest`. Nothing is written if a product is wrong."""
    loaded = load(products)
    files = {
        "index.html": page(loaded),
        "menu.json": json.dumps(menu(loaded), ensure_ascii=False, indent=2) + "\n",
    }
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    for name, text in files.items():
        (dest / name).write_text(text, encoding="utf-8", newline="\n")
    for path in sorted(STATIC.iterdir()):
        shutil.copyfile(path, dest / path.name)
    return loaded


def main(arguments: list[str]) -> int:
    dest = Path(arguments[0]) if arguments else ROOT / "site"
    try:
        products = build(dest)
    except ProductsError as error:
        print("products.json has problems:")
        for problem in error.problems:
            print(f"  - {problem}")
        return 1
    print(f"{len(products)} products written to {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
