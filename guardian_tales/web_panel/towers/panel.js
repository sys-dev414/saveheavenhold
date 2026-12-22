import { $, confirmDiscard, feedback, listFilters, rememberFilters, setArtwork, setPending } from "/panel.js";

function towerPath() { return $("tower").value === "normal" ? "/towers" : "/towers/" + $("tower").value; }
const types = {elite: "Elite", boss: "Boss", puzzle: "Puzzle", battle: "Battle", run: "Run", battlepuzzle: "Battle & puzzle"};
let data, selected;
let busy = false;
const filters = listFilters("bosses");
$("boss-search").value = filters.get("q") || "";
let bossCategory = filters.get("category") || "All";
let customView = location.hash === "#custom";
let activeTower = $("tower").value;

function bossName(boss) {
  return boss.name + (boss.phase ? " · Phase " + boss.phase : "");
}

const elements = {water: "Water", dark: "Dark", light: "Light", fire: "Fire", earth: "Earth", basic: "Basic", space: "Space"};
const defaultWarning = $("boss-warning").textContent;
const bossWarnings = {
  101096: "This selection includes only the dragon head. Attacks that need the separate arms may fail.",
  101123: "This phase relies on a story script. Beth may stay idle or the fight may not end.",
};
const originalBoss = {id: 100142, name: "Evil Fairy", element: "dark"};

function bossSprite(image, boss) {
  setArtwork(image, "/towers/bosses/" + boss.id + ".png");
  image.onerror = () => setArtwork(image, "/elements/" + boss.element + ".png");
}

function bossCard(boss) {
  const card = document.createElement("label");
  const active = data.customBoss.active === boss.id;
  const name = bossName(boss);
  card.dataset.element = boss.element;
  card.boss = boss;
  card.title = name + " · " + elements[boss.element];
  const radio = document.createElement("input");
  radio.type = "radio";
  radio.name = "boss";
  radio.value = boss.id;
  radio.checked = active;
  radio.setAttribute("aria-label", card.title + (active ? " · Active" : ""));
  const icon = document.createElement("img");
  icon.alt = "";
  icon.className = "boss-element";
  setArtwork(icon, "/elements/" + boss.element + ".png");
  const sprite = document.createElement("img");
  sprite.className = "boss-sprite";
  sprite.alt = "";
  const count = variants.get(boss.family).length;
  const title = document.createElement("span");
  title.className = "boss-name";
  title.textContent = boss.name;
  card.append(radio, icon, sprite, title);
  if (count > 1) {
    const total = document.createElement("span");
    total.className = "variant-count";
    total.textContent = "×" + count;
    card.title += " · " + count + " variants";
    card.append(total);
  }
  if (active) {
    const badge = document.createElement("span");
    badge.className = "boss-active";
    badge.textContent = "Active";
    card.append(badge);
  }
  if (boss.phase) {
    const phase = document.createElement("small");
    phase.textContent = "P" + boss.phase;
    card.append(phase);
  }
  return card;
}

let families = new Map();
let variants = new Map();
const spriteLoader = new IntersectionObserver(entries => {
  for (const {target, isIntersecting} of entries) {
    if (!isIntersecting) continue;
    spriteLoader.unobserve(target);
    bossSprite(target.querySelector(".boss-sprite"), target.boss);
  }
}, {root: $("boss-options"), rootMargin: "160px"});

function buildGallery(choices) {
  families = new Map();
  const totals = new Map();
  for (const boss of choices) {
    boss.search = [boss.name, elements[boss.element], boss.category, boss.id, boss.key,
      boss.phase ? "p" + boss.phase : ""].join(" ").toLowerCase();
    if (!families.has(boss.family)) {
      families.set(boss.family, []);
      totals.set(boss.category, (totals.get(boss.category) || 0) + 1);
    }
    families.get(boss.family).push(boss);
  }
  if (!totals.has(bossCategory)) bossCategory = "All";
  const categories = $("boss-categories");
  categories.replaceChildren(new Option("All categories · " + families.size, "All"));
  for (const [category, total] of totals) {
    categories.add(new Option(category + " · " + total, category));
  }
  categories.value = bossCategory;
  const element = $("boss-element"), previous = filters.get("element") ?? element.value;
  filters.delete("element");
  const available = new Set(choices.map(boss => boss.element));
  element.replaceChildren(new Option("All elements", ""));
  for (const [key, name] of Object.entries(elements)) {
    if (available.has(key)) element.add(new Option(name, key));
  }
  if (available.has(previous)) element.value = previous;
}

function filterBosses(preferred = Number($("boss-options").querySelector("input:checked")?.value)) {
  const terms = $("boss-search").value.toLowerCase().replace(/\bphase\s*(\d+)\b/g, "p$1")
    .trim().split(/\s+/).filter(Boolean);
  const all = bossCategory === "All";
  const element = $("boss-element").value;
  rememberFilters({q: $("boss-search").value, category: bossCategory, element}, "bosses");
  const groups = new Map();
  variants = new Map();
  spriteLoader.disconnect();
  for (const [family, entries] of families) {
    const category = entries[0].category;
    if (!all && category !== bossCategory) continue;
    const matches = entries.filter(row => (!element || row.element === element) && terms.every(term => row.search.includes(term)));
    if (!matches.length) continue;
    variants.set(family, matches);
    const boss = matches.find(row => row.id === preferred) ||
      matches.find(row => row.id === data.customBoss.active) || matches[0];
    if (!groups.has(category)) groups.set(category, []);
    groups.get(category).push(boss);
  }
  const fragment = document.createDocumentFragment();
  for (const [category, rows] of groups) {
    const group = document.createElement("section");
    const heading = document.createElement("h3");
    heading.textContent = category + " · " + rows.length;
    heading.hidden = !all;
    const grid = document.createElement("div");
    grid.className = "boss-grid";
    rows.sort((a, b) => a.name.localeCompare(b.name, "en", {numeric: true}) || a.phase - b.phase);
    for (const boss of rows) {
      const card = bossCard(boss);
      grid.append(card);
      spriteLoader.observe(card);
    }
    group.append(heading, grid);
    fragment.append(group);
  }
  $("boss-choices").replaceChildren(fragment);
  const draft = $("boss-options").querySelector('input[value="' + preferred + '"]');
  if (draft) draft.checked = true;
  $("boss-count").textContent = variants.size + " / " + families.size;
  $("boss-empty").hidden = variants.size > 0;
  $("boss-options").scrollTop = 0;
  checkBoss();
}

function showVariants(preview, checked) {
  const rows = variants.get(preview.family) || [];
  const select = $("boss-variant");
  $("variant-row").hidden = !checked || rows.length < 2;
  if ($("variant-row").hidden) return;
  const sorted = rows.slice().sort((a, b) => a.element.localeCompare(b.element) || a.id - b.id);
  select.replaceChildren(...sorted.map(row =>
    new Option(elements[row.element] + " · #" + row.id + " · " + row.name + " · " + row.key.replaceAll("_", " "), row.id)));
  select.value = preview.id;
  select.disabled = busy;
}

$("boss-variant").onchange = () => {
  const card = $("boss-choices").querySelector("input:checked")?.parentElement;
  const boss = variants.get(card?.boss.family)?.find(row => row.id === Number($("boss-variant").value));
  if (!boss || busy) return;
  const next = bossCard(boss);
  spriteLoader.unobserve(card);
  card.replaceWith(next);
  spriteLoader.observe(next);
  next.querySelector("input").checked = true;
  checkBoss();
};

function renderBoss() {
  const config = data.customBoss;
  customView = Boolean(customView && config);
  $("tower-views").hidden = !config;
  $("floor-panel").hidden = customView;
  $("scope").hidden = customView;
  $("custom-panel").hidden = !customView;
  $("floors-view").setAttribute("aria-pressed", !customView);
  $("custom-view").setAttribute("aria-pressed", customView);
  $("floors-view").disabled = $("custom-view").disabled = busy;
  if (!customView) { setPending("Custom boss", false); return; }
  const scroll = $("boss-options").scrollTop;
  buildGallery(config.choices);
  $("boss-categories").disabled = $("boss-element").disabled = $("boss-search").disabled = $("boss-options").disabled = busy;
  $("boss-restore").disabled = busy || !config.active;
  filterBosses(config.active);
  $("boss-options").scrollTop = scroll;
}

function checkBoss() {
  const {active, choices} = data.customBoss;
  const radio = $("boss-choices").querySelector("label:not([hidden]) input:checked");
  const current = choices.find(boss => boss.id === active);
  const preview = choices.find(boss => boss.id === Number(radio?.value)) || current || originalBoss;
  showVariants(preview, radio);
  const pending = preview !== current && preview !== originalBoss;
  const activeName = active ? (current ? bossName(current) : "Unavailable boss") : originalBoss.name;
  $("boss-warning").textContent = bossWarnings[preview.id] || defaultWarning;
  $("boss-context").textContent = pending ? "Preview · Floor 40" : "Active · Floor 40 · Lv. " + selected.level;
  $("boss-title").textContent = pending ? bossName(preview) : activeName;
  $("boss-details").textContent = elements[preview.element]
    + " · " + (preview.category || "Original") + " · #" + preview.id
    + (pending ? " · Active: " + activeName : "");
  $("boss-stage").dataset.element = preview.element;
  bossSprite($("boss-preview"), preview);
  setPending("Custom boss", pending);
  $("boss-apply").disabled = busy || !pending;
  $("boss-apply").textContent = pending ? "Apply " + bossName(preview) : "Apply boss";
}

$("boss-search").oninput = $("boss-element").onchange = () => filterBosses();
$("boss-categories").onchange = () => {
  bossCategory = $("boss-categories").value;
  filterBosses();
};
$("boss-options").onchange = checkBoss;
$("boss-apply").onclick = () => {
  const choice = $("boss-choices").querySelector("label:not([hidden]) input:checked");
  if (choice && customView) save({boss: Number(choice.value)});
};
$("boss-restore").onclick = () => save({boss: 0});
$("custom-view").onclick = () => {
  if (busy || customView) return;
  choose(data.floors.find(row => row.id === data.customBoss.stage), true);
};
$("floors-view").onclick = () => {
  if (busy || !customView) return;
  choose(selected, false);
};

function art(row) {
  const tower = $("tower").value;
  if (tower.startsWith("hero/")) return "/heroes/sprites/" + $("tower").selectedOptions[0].dataset.sprite + ".png";
  if (tower.startsWith("horizon/")) return "/elements/" + tower.split("/")[1] + ".png";
  return towerPath() + "/" + (Object.hasOwn(types, row.kind) ? row.kind : "stage") + ".png";
}

async function choose(row, custom = false) {
  if (!row || busy) return;
  if (row === selected && custom === customView && $("scope-floor").checked) return;
  if (!await confirmDiscard()) {
    $("jump").value = String(selected.id);
    return;
  }
  if (custom !== customView) {
    customView = custom;
    history.replaceState(null, "", custom ? "#custom" : location.pathname);
  }
  $("scope-floor").checked = true;
  selected = row;
  feedback("");
  render();
}

function step(offset) {
  if (selected) choose(data.floors[data.floors.indexOf(selected) + offset]);
}

function roomImage(kind) {
  if (kind === "elite") return "puzzle";
  if (kind === "boss" || kind === "start" || kind === "end") return kind;
  return ["puzzle", "run", "battlepuzzle"].includes(kind) ? "puzzle" : "battle";
}

function rewardIcon(drop) {
  const icon = document.createElement("img");
  icon.alt = "";
  const directory = drop.itemType === "costume" ? "/heroes/sprites/" : "/towers/rewards/";
  setArtwork(icon, drop.sprite ? directory + encodeURIComponent(drop.sprite) + ".png" : "");
  return icon;
}

function roomNode(index, center) {
  const row = data.floors[index];
  const kind = row?.kind || (index < 0 ? "start" : "end");
  const section = document.createElement("div");
  section.className = "room";
  section.style.setProperty("--offset", index - center);
  section.style.zIndex = 5 - (index - center);
  const scene = document.createElement("img");
  scene.alt = "";
  scene.draggable = false;
  setArtwork(scene, towerPath() + "/room_" + roomImage(kind) + ".png");
  section.append(scene);
  if (!row) return section;
  const target = document.createElement("button");
  target.type = "button";
  target.className = "room-target";
  target.setAttribute("aria-label", "Floor " + row.floor + ", " + (types[row.kind] || "Stage") +
    ", level " + row.level + (row.custom ? ", customized" : ""));
  target.setAttribute("aria-pressed", index === center);
  target.tabIndex = index === center ? 0 : -1;
  target.disabled = busy;
  target.onclick = () => {
    choose(row);
    $("board").focus({preventScroll: true});
  };
  const plaque = document.createElement("b");
  plaque.className = "number-plaque";
  plaque.textContent = row.floor;
  target.append(plaque);
  const drop = row.rewards?.[0];
  if (drop) {
    const reward = document.createElement("span");
    reward.className = "reward";
    const quantity = "×" + drop.amount.toLocaleString("en-US");
    reward.append(rewardIcon(drop), quantity);
    reward.title = drop.name + " " + quantity;
    target.setAttribute("aria-label", target.getAttribute("aria-label") + ", " + reward.title);
    target.append(reward);
  }
  section.append(target);
  return section;
}

function renderMap() {
  const center = data.floors.indexOf(selected);
  const sections = [];
  for (let i = Math.max(-1, center - 2); i <= Math.min(data.floors.length, center + 2); i++) {
    sections.push(roomNode(i, center));
  }
  $("rooms").replaceChildren(...sections);
  $("jump").value = String(selected.id);
  $("jump").disabled = busy;
  $("previous").disabled = busy || center === 0;
  $("next").disabled = busy || center === data.floors.length - 1;
  $("position").textContent = "Floor " + selected.floor + " of " + data.floors.at(-1).floor;
}

function checkLevel() {
  const field = $("level");
  const all = $("scope-all").checked;
  const target = all ? "all " + data.floors.length + " floors" : "floor " + selected.floor;
  const value = field.valueAsNumber;
  const valid = field.validity.valid;
  const same = all ? data.floors.every(row => row.level === value) : selected.level === value;
  setPending("Tower level", !same && (field.value !== "" || !all));
  $("apply").disabled = busy || !valid || same;
  $("apply").textContent = valid ? "Set " + target + " to Lv. " + value : "Set enemy level";
  $("restore").disabled = busy || !(all ? data.floors.some(row => row.custom) : selected.custom);
  $("restore").textContent = all ? "Restore each floor’s original level" :
    "Restore floor " + selected.floor + " to Lv. " + selected.original;
  const hint = !valid ? "Enter a whole number from 1 to " + data.maxLevel + "." :
    same ? (all ? "All floors are" : "This floor is") + " already at this level." : "";
  $("level-hint").textContent = hint;
  $("level-hint").hidden = !hint;
}

function levelRange(rows, key) {
  const values = rows.map(row => row[key]);
  const low = Math.min(...values), high = Math.max(...values);
  return low === high ? String(low) : low + "–" + high;
}

function render() {
  renderBoss();
  if (!customView) renderMap();
  const all = $("scope-all").checked;
  const rows = all ? data.floors : [selected];
  const count = data.floors.filter(row => row.custom).length;
  $("summary").textContent = data.floors.length + " floors · " + count + " customized";
  $("scope-floor-label").textContent = "Floor " + selected.floor;
  $("scope-all-label").textContent = "All " + data.floors.length + " floors";
  $("kind").textContent = all ? $("tower").selectedOptions[0].textContent : types[selected.kind] || "Stage";
  $("selected-floor").textContent = all ? "All " + data.floors.length + " floors" : "Floor " + selected.floor;
  setArtwork($("marker"), all ? null : art(selected));
  $("rewards").hidden = all;
  $("rewards").replaceChildren(...(selected.rewards || []).map(drop => {
    const item = document.createElement("li");
    item.append(rewardIcon(drop), drop.name + " ×" + drop.amount.toLocaleString("en-US"));
    return item;
  }));
  $("original").textContent = levelRange(rows, "original");
  $("current").textContent = levelRange(rows, "level");
  $("bounds").textContent = "1–" + data.maxLevel;
  $("level").max = data.maxLevel;
  $("level").value = rows.every(row => row.level === selected.level) ? selected.level : "";
  $("controls").disabled = busy;
  checkLevel();
}

async function refresh(message = "", warning = false) {
  busy = true;
  $("tower").disabled = true;
  $("retry").hidden = true;
  $("floors-view").disabled = $("custom-view").disabled = true;
  try {
    const response = await fetch("/api" + towerPath(), {cache: "no-store"});
    const latest = await response.json();
    if (!response.ok) throw new Error(latest.error || "Could not load floors.");
    data = latest;
    const value = $("tower").value;
    const heroes = $("hero-towers");
    heroes.replaceChildren(...(data.heroTowers || []).map(hero => {
      const option = new Option(hero.name, "hero/" + hero.id);
      option.dataset.sprite = hero.sprite;
      option.dataset.theme = hero.theme;
      return option;
    }));
    heroes.hidden = !heroes.children.length;
    $("tower").value = value;
    $("jump").replaceChildren(...data.floors.map(row => new Option(
      "Floor " + row.floor + (row.custom ? " · Lv. " + row.level : ""), row.id)));
    const target = customView && data.customBoss ? data.customBoss.stage : selected?.id;
    selected = data.floors.find(row => row.id === target) ||
      data.floors.find(row => row.custom) || data.floors[0];
    busy = false;
    render();
    $("tower-layout").hidden = false;
    feedback(message, warning);
  } catch (error) {
    busy = true;
    if (selected) render();
    else $("summary").textContent = "Floors unavailable";
    feedback([message, error.message].filter(Boolean).join(" "), true);
    $("retry").hidden = false;
  } finally {
    $("tower").disabled = false;
  }
}

async function save(change) {
  if (busy || !selected) return;
  busy = true;
  $("boss-categories").disabled = $("boss-element").disabled = $("boss-search").disabled = true;
  $("tower").disabled = true;
  const draftLevel = $("level").value;
  const draftBoss = customView && $("boss-options").querySelector("input:checked")?.value;
  const body = {stage: $("scope-all").checked ? "all" : selected.id, revision: data.revision, ...change};
  $("controls").disabled = true;
  $("floors-view").disabled = $("custom-view").disabled = true;
  $("boss-variant").disabled = $("boss-options").disabled = $("boss-apply").disabled = $("boss-restore").disabled = true;
  if (!customView) renderMap();
  feedback("Saving changes…");
  try {
    const response = await fetch("/api" + towerPath(), {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)
    });
    if (!response.ok) {
      const result = await response.json();
      await refresh(result.error || "Could not save this floor.", true);
      return;
    }
    const scope = body.stage === "all" ? "All " + data.floors.length + " floors in " + $("tower").selectedOptions[0].textContent : "Floor " + selected.floor;
    const message = "boss" in change ?
      (change.boss ? bossName(data.customBoss.choices.find(boss => boss.id === change.boss)) + " applied to floor 40." :
        "Original boss restored on floor 40.") : change.restore ? scope + " restored." : scope + " set to level " + change.level + ".";
    await refresh(message + " Reopen Guardian Tales to load the changes.");
    // Saving one control should not discard a pending edit in the other.
    if (!busy && customView) {
      if ("boss" in change) {
        $("level").value = draftLevel;
        checkLevel();
      } else if (draftBoss) {
        const scroll = $("boss-options").scrollTop;
        filterBosses(Number(draftBoss));
        $("boss-options").scrollTop = scroll;
      }
    }
  } catch (error) {
    await refresh(error.message, true);
  }
}

$("editor").onsubmit = event => {
  event.preventDefault();
  if (!$("apply").disabled) save({level: $("level").valueAsNumber});
};
$("restore").onclick = () => save({restore: true});
$("scope").onchange = async () => {
  if (!await confirmDiscard()) {
    ($("scope-all").checked ? $("scope-floor") : $("scope-all")).checked = true;
    return;
  }
  feedback("");
  render();
};
$("tower").onchange = async () => {
  if (!await confirmDiscard()) {
    $("tower").value = activeTower;
    return;
  }
  activeTower = $("tower").value;
  setPending("Tower level", false);
  setPending("Custom boss", false);
  customView = false;
  history.replaceState(null, "", location.pathname);
  $("tower-views").hidden = true;
  $("scope-floor").checked = true;
  selected = null;
  data = null;
  $("tower-layout").hidden = true;
  const page = $("tower").closest("main");
  page.dataset.tower = $("tower").value;
  page.dataset.heroTheme = $("tower").selectedOptions[0].dataset.theme || "";
  if (page.dataset.heroTheme) page.style.setProperty("--hero-scenery", 'url("' + towerPath() + '/scenery.png")');
  if (page.dataset.tower.startsWith("horizon/")) {
    page.style.setProperty("--horizon-spire", 'url("' + towerPath() + '/bg2.png")');
    page.style.setProperty("--horizon-scenery", 'url("' + towerPath() + '/bg1.png")');
  }
  $("summary").textContent = "Loading floors…";
  feedback("");
  refresh();
};
$("retry").onclick = () => refresh();
$("level").oninput = checkLevel;
$("jump").onchange = () => choose(data.floors.find(row => row.id === Number($("jump").value)));
$("previous").onclick = () => step(-1);
$("next").onclick = () => step(1);
$("board").onkeydown = event => {
  const direction = {ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1}[event.key];
  if (!direction) return;
  event.preventDefault();
  step(direction);
  $("board").focus({preventScroll: true});
};

let drag;
$("board").onpointerdown = event => {
  if (event.isPrimary && event.button === 0) drag = {x: event.clientX, id: event.pointerId};
};
$("board").onpointermove = event => {
  if (drag?.id === event.pointerId && Math.abs(event.clientX - drag.x) > 12) {
    $("board").setPointerCapture(event.pointerId);
  }
};
$("board").onpointercancel = () => { drag = null; };
$("board").onpointerup = event => {
  if (drag?.id !== event.pointerId) return;
  const delta = event.clientX - drag.x;
  drag = null;
  if (Math.abs(delta) > 32) step(delta < 0 ? 1 : -1);
};
refresh();
