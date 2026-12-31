// The controls of the home page. Without this script the page still lists
// every product, its details open and its links work.

const products = [...document.querySelectorAll(".product")];
const sections = [...document.querySelectorAll("section[data-status]")];
const choices = [...document.querySelectorAll("[data-show]")];
const find = document.getElementById("find");
const shown = document.getElementById("shown");
const none = document.getElementById("none");
const openAll = document.getElementById("open-all");
const pack = document.querySelector(".pack");

// Case and accents do not matter, as in the catalog's search.
function plain(text) {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
}

// What can be found of each product: its name, what it does and its data.
const texts = new Map(products.map((product) => {
  const parts = [...product.querySelectorAll("h3, .about > p, .data")];
  return [product, plain(parts.map((part) => part.textContent).join(" "))];
}));

function status() {
  return choices.find((one) => one.getAttribute("aria-pressed") === "true")
    .dataset.show;
}

function show() {
  const wanted = plain(find.value).split(/\s+/).filter(Boolean);
  const only = status();
  let count = 0;
  for (const section of sections) {
    let any = false;
    for (const product of section.querySelectorAll(".product")) {
      const fits = (only === "all" || only === section.dataset.status) &&
        wanted.every((word) => texts.get(product).includes(word));
      product.hidden = !fits;
      any ||= fits;
      count += fits ? 1 : 0;
    }
    section.hidden = !any;
  }
  none.hidden = count > 0;
  shown.textContent = count === products.length
    ? ""
    : `Showing ${count} of ${products.length} products.`;
}

function choose(value) {
  for (const one of choices) {
    one.setAttribute("aria-pressed", String(one.dataset.show === value));
  }
  show();
}

function clear() {
  find.value = "";
  choose("all");
}

// A link to a product shows it, even if the filters had hidden it, and opens
// its details.
function visit(hash) {
  const product = products.find((one) => `#${one.id}` === hash);
  if (!product) {
    return;
  }
  if (product.hidden) {
    clear();
  }
  product.querySelector("details").open = true;
}

function allOpen(open) {
  openAll.setAttribute("aria-pressed", String(open));
  openAll.textContent = open ? "Close all details" : "Open all details";
}

for (const one of choices) {
  one.addEventListener("click", () => choose(one.dataset.show));
}
find.addEventListener("input", show);
document.getElementById("clear").addEventListener("click", () => {
  clear();
  find.focus();
});
openAll.addEventListener("click", () => {
  const open = openAll.getAttribute("aria-pressed") !== "true";
  for (const product of products) {
    product.querySelector("details").open = open;
  }
  allOpen(open);
});
document.addEventListener("click", (event) => {
  const link = event.target.closest('a[href^="#"]');
  if (link) {
    visit(link.hash);
  }
});
addEventListener("hashchange", () => visit(location.hash));

// In the pack, the products that the one pointed at builds on, or that build
// on it, stay lit. The same links are in the details of each product.
function light(cell) {
  const cells = [...pack.querySelectorAll(".cells a")];
  const joined = new Set();
  if (cell) {
    const product = document.getElementById(cell.hash.slice(1));
    for (const link of product.querySelectorAll(".names a")) {
      joined.add(link.hash);
    }
  }
  pack.classList.toggle("linked", joined.size > 0);
  for (const one of cells) {
    one.classList.toggle("here", one === cell);
    one.classList.toggle("lit", joined.has(one.hash));
  }
}

for (const event of ["pointerover", "focusin"]) {
  pack.addEventListener(event, ({ target }) => {
    light(target.closest(".cells a"));
  });
}
for (const event of ["pointerleave", "focusout"]) {
  pack.addEventListener(event, () => light(null));
}

document.getElementById("tools").hidden = false;
visit(location.hash);
document.body.dataset.state = "ready";
