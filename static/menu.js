// Fills the shared menu of a product page.
//
// The page brings its own short menu: a link to the portal and one to itself.
// This script gives the page its name in menu.json and adds a button that
// opens the list of every product, so a new product shows in every menu
// without a change in the other repositories. A product without a page is in
// the list as text. If anything fails, the page keeps the menu it came with.

const LIST = new URL("menu.json", import.meta.url);
const STATUS = {
  available: "Ready to use",
  in_progress: "Being built",
  planned: "Planned",
};

function link({ name, href }) {
  const node = document.createElement("a");
  const url = new URL(href, LIST);
  node.textContent = name;
  node.href = url.href;
  if (url.origin === location.origin && url.pathname === location.pathname) {
    node.setAttribute("aria-current", "page");
  }
  return node;
}

function item(product) {
  const node = document.createElement("li");
  const status = document.createElement("span");
  status.textContent = STATUS[product.status] ?? "";
  if (product.href) {
    node.append(link(product), status);
  } else {
    const name = document.createElement("span");
    name.textContent = product.name;
    node.append(name, status);
  }
  return node;
}

function dropdown(products) {
  const root = document.createElement("div");
  const button = document.createElement("button");
  const list = document.createElement("ul");
  root.className = "menu-products";
  button.type = "button";
  button.textContent = "Products";
  list.id = "menu-products";
  list.append(...products.map(item));
  button.setAttribute("aria-controls", list.id);
  const show = (open) => {
    list.hidden = !open;
    button.setAttribute("aria-expanded", String(open));
  };
  show(false);
  button.addEventListener("click", () => show(list.hidden));
  root.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !list.hidden) {
      show(false);
      button.focus();
    }
  });
  root.addEventListener("focusout", (event) => {
    if (event.relatedTarget && !root.contains(event.relatedTarget)) {
      show(false);
    }
  });
  document.addEventListener("pointerdown", (event) => {
    if (!root.contains(event.target)) {
      show(false);
    }
  });
  root.append(button, list);
  return root;
}

export async function fill(menu) {
  try {
    const response = await fetch(LIST);
    if (!response.ok) {
      return;
    }
    const { home, products } = await response.json();
    const own = products
      .filter((product) => product.href)
      .map(link)
      .find((node) => node.hasAttribute("aria-current"));
    // A page that the list does not know keeps the name it gave itself.
    const kept = menu.querySelector('a[aria-current="page"]:not(:first-child)');
    const here = own ?? kept;
    menu.replaceChildren(
      link(home), ...(here ? [here] : []), dropdown(products),
    );
  } catch {
    // The menu that the page came with stays.
  }
}

const menu = document.querySelector(".portfolio-menu");
if (menu) {
  await fill(menu);
}
