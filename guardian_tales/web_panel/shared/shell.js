import { guardNavigation, preference, savePreference } from "/panel.js";

const header = document.querySelector(".dashboard-header");

const sectionPaths = {
  modes: ["/raid", "/dka", "/colosseum", "/guild-war", "/meteor", "/kamazone", "/expedition", "/towers", "/orbital-lift", "/tetis"],
  inventory: ["/equipment", "/card", "/costume", "/relics", "/merch", "/heroes", "/consumables", "/mastery", "/account"],
};

function navigation() {
  const tabs = header.querySelector(".dashboard-tabs");
  const current = tabs.querySelector("[aria-current]");
  for (const link of header.querySelectorAll(".dashboard-sections a")) {
    const section = link.pathname === "/raid" ? "modes" : "inventory";
    try {
      const key = "dashboard.last." + section;
      if (link.hasAttribute("aria-current")) sessionStorage.setItem(key, current.pathname);
      const last = sessionStorage.getItem(key);
      if (sectionPaths[section].includes(last)) link.href = last;
    } catch { /* Section links still work when browser storage is disabled. */ }
  }

  const before = document.createElement("button"), after = document.createElement("button");
  const resize = () => {
    before.disabled = tabs.scrollLeft < 1;
    after.disabled = tabs.scrollWidth - tabs.clientWidth - tabs.scrollLeft < 1;
    tabs.parentElement.classList.toggle("scrollable", tabs.scrollWidth > rail.clientWidth + 1);
  };
  for (const [button, direction] of [[before, -1], [after, 1]]) {
    button.type = "button";
    button.className = "tab-scroll";
    button.textContent = direction < 0 ? "‹" : "›";
    button.setAttribute("aria-label", direction < 0 ? "Scroll tabs left" : "Scroll tabs right");
    button.onclick = () => tabs.scrollBy({left: direction * tabs.clientWidth * .72});
  }
  const rail = document.createElement("div");
  rail.className = "dashboard-rail";
  tabs.replaceWith(rail);
  rail.append(before, tabs, after);
  const reveal = () => {
    const rect = current.getBoundingClientRect(), viewport = tabs.getBoundingClientRect();
    if (rect.left < viewport.left || rect.right > viewport.right) {
      tabs.scrollLeft += rect.left - viewport.left - (viewport.width - rect.width) / 2;
    }
  };
  tabs.addEventListener("scroll", resize);
  new ResizeObserver(() => { resize(); reveal(); }).observe(rail);
  resize();
  reveal();
  guardNavigation(header);
}
function displayOptions() {
  const button = header.querySelector(".density-switch");
  if (!button) return;
  function setCompact(active) {
    document.documentElement.classList.toggle("compact-view", active);
    button.setAttribute("aria-pressed", String(active));
  }
  setCompact(preference("density") === "compact");
  button.onclick = () => {
    const active = button.getAttribute("aria-pressed") !== "true";
    setCompact(active);
    savePreference("density", active ? "compact" : "normal");
    window.dispatchEvent(new Event("densitychange"));
  };
}

function clearableSearch(input) {
  const field = document.createElement("span");
  field.className = "search-field";
  const clear = document.createElement("button");
  clear.className = "clear-search";
  clear.type = "button";
  clear.textContent = "×";
  clear.setAttribute("aria-label", "Clear search");
  clear.onmousedown = event => event.preventDefault();
  clear.onclick = event => {
    event.preventDefault();
    input.focus();
    input.value = "";
    input.dispatchEvent(new Event("input", {bubbles: true}));
  };
  input.replaceWith(field);
  field.append(input, clear);
}

// Use one floating hint, including inside modal dialogs. Never parse catalog text as HTML.
function itemHints() {
  const hint = document.createElement("div");
  hint.className = "item-hint";
  hint.setAttribute("aria-hidden", "true");
  const heading = document.createElement("strong"), detail = document.createElement("span");
  hint.append(heading, detail);
  const selector = ".tile[title], #cards button[title], .colo .item[title], #choices button[title], [data-hint]";
  let current, title, timer;
  function hide() {
    clearTimeout(timer);
    if (current && title && !current.title) current.title = title;
    current = null;
    hint.remove();
  }
  function show(event) {
    if (event.pointerType === "touch" || (event.type === "focusin" && !event.target.matches(":focus-visible"))) return;
    const target = event.target.closest(selector);
    if (current === target) return;
    hide();
    if (!target || (!target.dataset.hint && !target.title)) return;
    current = target;
    title = target.title;
    if (title) target.title = "";
    timer = setTimeout(() => {
      if (!target.getClientRects().length) return hide();
      const [name, ...lines] = (target.dataset.hint || title).split(" · ");
      heading.textContent = name;
      detail.textContent = lines.join(" · ");
      (target.closest("dialog") || document.body).append(hint);
      const rect = target.getBoundingClientRect();
      const x = rect.left + (rect.width - hint.offsetWidth) / 2;
      const above = rect.top - hint.offsetHeight - 8;
      hint.style.left = Math.max(8, Math.min(x, innerWidth - hint.offsetWidth - 12)) + "px";
      hint.style.top = (above >= 8 ? above : rect.bottom + 8) + "px";
    }, event.type === "focusin" ? 0 : 280);
  }
  document.addEventListener("pointerover", show);
  document.addEventListener("focusin", show);
  document.addEventListener("pointerout", event => {
    if (current && (!(event.relatedTarget instanceof Node) || !current.contains(event.relatedTarget))) hide();
  });
  document.addEventListener("focusout", hide);
  document.addEventListener("pointerdown", hide);
  document.addEventListener("keydown", hide);
  document.addEventListener("scroll", hide, true);
  window.addEventListener("resize", hide);
  window.addEventListener("blur", hide);
}

if (header) {
  navigation();
  displayOptions();
  document.querySelectorAll('input[type="search"]').forEach(clearableSearch);
  itemHints();
}
