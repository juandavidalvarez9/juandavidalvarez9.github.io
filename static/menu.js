// Fills the shared menu of a product page.
//
// The page brings its own short menu: a link to the portal and one to itself.
// This script replaces it with the list in menu.json, so a new product shows
// in every menu without a change in the other repositories. If anything
// fails, the page keeps the menu it came with.

const LIST = new URL("menu.json", import.meta.url);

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

export async function fill(menu) {
  try {
    const response = await fetch(LIST);
    if (!response.ok) {
      return;
    }
    const links = (await response.json()).map(link);
    if (links.length) {
      menu.replaceChildren(...links);
    }
  } catch {
    // The menu that the page came with stays.
  }
}

const menu = document.querySelector(".portfolio-menu");
if (menu) {
  await fill(menu);
}
