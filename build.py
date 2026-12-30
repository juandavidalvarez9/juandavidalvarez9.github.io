"""Build the portal: one page and one menu for every product.

`products.json` is the only file to edit when a product changes. This script
checks it and writes to `site/`:

- index.html: the page, complete without JavaScript;
- menu.json: the links of the menu, which `menu.js` reads on product pages;
- style.css, menu.css and menu.js: copied as they are.

Usage: python build.py [folder]
"""

import json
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


def menu(products: list[Product]) -> list[dict[str, str]]:
    """The links of the menu: the portal, then each product with a page."""
    pages = [{"name": p.menu, "href": p.page} for p in products if p.page]
    return [{"name": OWNER, "href": SITE}, *pages]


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


def facts(product: Product, total: int) -> str:
    """Where the data comes from and which products it uses."""
    said = []
    if product.data:
        said.append(f"Data: {product.data}.")
    if 1 < len(product.builds_on) == total - 1:
        said.append("Builds on all the others.")
    elif product.builds_on:
        said.append(f"Builds on: {listed(product.builds_on)}.")
    return f'<p class="facts">{escape(" ".join(said))}</p>'


def search_form(product: Product) -> str:
    """A search that opens the product's own page with ?q=, without a script."""
    if not product.search or not product.page:
        return ""
    name = f"q{product.number}"
    return f"""
          <form action="{escape(product.page)}" method="get" role="search">
            <label for="{name}">{escape(product.search["label"])}</label>
            <div class="row">
              <input id="{name}" name="q" type="search" autocomplete="off" required
                     placeholder="{escape(product.search["placeholder"])}">
              <button type="submit">Search</button>
            </div>
          </form>"""


def card(product: Product, total: int) -> str:
    """A product that has something to open."""
    name = escape(product.name)
    title = link(product.page, product.name) if product.page else name
    links = [(product.repository, "Code"), (product.package, "Python package")]
    items = "\n".join(
        f'            <li><a href="{escape(href)}" '
        f'aria-label="{text} of {name}">{text}</a></li>'
        for href, text in links
        if href
    )
    test = ""
    if product.page and product.status == "in_progress":
        test = '\n          <p class="note">This is a test page. It can be wrong.</p>'
    return f"""
        <article class="card">
          <h3>{title}</h3>
          <p>{escape(product.summary)}</p>{test}{search_form(product)}
          {facts(product, total)}
          <ul class="links">
{items}
          </ul>
        </article>"""


def planned(product: Product, total: int) -> str:
    return f"""
          <li>
            <h3>{escape(product.name)}</h3>
            <p>{escape(product.summary)}</p>
            {facts(product, total)}
          </li>"""


def section(title: str, products: list[Product], total: int) -> str:
    cards = "".join(card(p, total) for p in products)
    return (
        f"\n      <section>\n        <h2>{title}</h2>{cards}\n      </section>"
        if products
        else ""
    )


def page(products: list[Product]) -> str:
    """The whole index.html."""
    total = len(products)
    by_status = {s: [p for p in products if p.status == s] for s in STATUSES}
    links = "\n".join(
        f'      <a href="{escape(item["href"])}"'
        f"{' aria-current="page"' if item['href'] == SITE else ''}>"
        f"{escape(item['name'])}</a>"
        for item in menu(products)
    )
    plan = ""
    if by_status["planned"]:
        items = "".join(planned(p, total) for p in by_status["planned"])
        plan = f"""
      <section>
        <h2>Planned</h2>
        <p class="note">
          Not started. The plan is reviewed every three months, so these can
          change.
        </p>
        <ul class="plan">{items}
        </ul>
      </section>"""
    count = in_words(total)
    description = f"{count.capitalize()} data and AI products on public data"
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Data and AI products on public data | {OWNER}</title>
    <meta name="description" content="{description}, by {OWNER}.">
    <link rel="canonical" href="{SITE}">
    <!-- No icon file: an empty one stops the browser asking for one. -->
    <link rel="icon" href="data:,">
    <link rel="stylesheet" href="style.css">
    <link rel="stylesheet" href="menu.css">
  </head>
  <body>
    <nav class="portfolio-menu" aria-label="Products">
{links}
    </nav>

    <header>
      <h1>Data and AI products on public data</h1>
      <p class="lead">
        {count.capitalize()} products, most of them about medicines.
        {counted(products)}
      </p>
    </header>

    <main>{section("Ready to use", by_status["available"], total)}{
        section("Being built", by_status["in_progress"], total)
    }{plan}
    </main>

    <footer>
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
