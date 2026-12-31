# juandavidalvarez9.github.io

[![Site](https://github.com/juandavidalvarez9/juandavidalvarez9.github.io/actions/workflows/site.yml/badge.svg)](https://github.com/juandavidalvarez9/juandavidalvarez9.github.io/actions/workflows/site.yml)

The home page of my data and AI products, and the menu they share.

Each product lives in its own repository and publishes its own page, so an
error in one does not break the others. This repository only presents them:
what each one does, and whether it is ready to use, being built or planned.

## Add or change a product

Edit [`products.json`](products.json) and open a pull request. It is the only
file to change: the page, the counts and the menu of every product follow it.

| Field | What it is |
| --- | --- |
| `name`, `menu` | The full name, and a short one for the menu |
| `status` | `available`, `in_progress` or `planned` |
| `summary` | One to three sentences on what it does |
| `data` | Where its data comes from. Leave it out if it only uses other products |
| `builds_on` | Names of the products it uses, which must be above it in the list |
| `page` | Its page, under `https://juandavidalvarez9.github.io/` |
| `repository`, `package` | Its code on GitHub and its package on PyPI |
| `search` | The label and the example of a search box that opens `page` with `?q=` |

The build refuses a planned product with links, and an available one without a
page. A product being built can have a page: it is shown as a test page.

## Give a product page the shared style

Copy these files of [`static/`](static) next to the page, without changes:
`portfolio.css`, `portfolio.js`, `atkinson.woff2` and `atkinson-license.txt`.
What only that page needs goes in its own `style.css`.

Each repository carries its copy, so a page looks right even if this site
fails, and its tests run on what it publishes. When the style changes here,
raise the version at the top of both `portfolio` files and copy them again.

The pages are always light: there is no dark theme.

## Give a product page the menu

The page must be published under `https://juandavidalvarez9.github.io/`. Add
this to its `<head>`:

```html
<link rel="stylesheet" href="/menu.css">
<script type="module" src="/menu.js"></script>
```

And this at the start of its `<body>`, with its own name and address:

```html
<nav class="portfolio-menu" aria-label="Products">
  <a href="https://juandavidalvarez9.github.io/">Juan David Alvarez Gamez</a>
  <a href="https://juandavidalvarez9.github.io/colombia-medicines-catalog/"
     aria-current="page">Medicines catalog</a>
</nav>
```

The script then adds a button that opens the list of every product, with its
status. Only a product with a page is a link. If this site fails, the product
page keeps the two links it came with and works as before.

## Run it

You need [uv](https://docs.astral.sh/uv/).

```console
uv sync
uv run poe build
uv run python -m http.server --directory site
```

## How it is tested

`uv run poe check` runs the format check, the linter, the type checker and the
tests, and fails if branch coverage is under 90%. The tests check the rules of
`products.json`, that the page links only to what exists, that it loads nothing
from another site, that it has no dark theme and that its colors can be read.

`uv run poe test-browser` opens the site in headless Chrome, from 320 to 1280
pixels wide, and uses its filters, details and menu, also with the keyboard and
without JavaScript. It needs Google Chrome.

GitHub runs both on each pull request. A merge to `main` publishes the site
only if both pass.

## Limits

- The page does not check that the links answer.
- Without JavaScript the page has no filters, and a product page shows only the
  portal and itself in its menu.
- The copies of the shared style in the other repositories are not compared
  with this one.

## License

[MIT](LICENSE). The typeface, Atkinson Hyperlegible Next, is under the
[SIL Open Font License](static/atkinson-license.txt).
