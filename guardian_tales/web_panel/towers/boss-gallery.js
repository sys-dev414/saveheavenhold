import { $, listFilters, rememberFilters, setArtwork, setPending } from "/panel.js";

export function bossName(boss) {
  return boss.name + (boss.phase ? " · Phase " + boss.phase : "");
}

export function createBossGallery({getConfig, getLevel, isBusy}) {
  const filters = listFilters("bosses");
  $("boss-search").value = filters.get("q") || "";
  let bossCategory = filters.get("category") || "All";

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
    const active = getConfig().active === boss.id;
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
        matches.find(row => row.id === getConfig().active) || matches[0];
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
    select.disabled = isBusy();
  }

  $("boss-variant").onchange = () => {
    const card = $("boss-choices").querySelector("input:checked")?.parentElement;
    const boss = variants.get(card?.boss.family)?.find(row => row.id === Number($("boss-variant").value));
    if (!boss || isBusy()) return;
    const next = bossCard(boss);
    spriteLoader.unobserve(card);
    card.replaceWith(next);
    spriteLoader.observe(next);
    next.querySelector("input").checked = true;
    checkBoss();
  };

  function render() {
    const config = getConfig();
    const scroll = $("boss-options").scrollTop;
    buildGallery(config.choices);
    $("boss-categories").disabled = $("boss-element").disabled = $("boss-search").disabled = $("boss-options").disabled = isBusy();
    $("boss-restore").disabled = isBusy() || !config.active;
    filterBosses(config.active);
    $("boss-options").scrollTop = scroll;
  }

  function checkBoss() {
    const {active, choices} = getConfig();
    const radio = $("boss-choices").querySelector("label:not([hidden]) input:checked");
    const current = choices.find(boss => boss.id === active);
    const preview = choices.find(boss => boss.id === Number(radio?.value)) || current || originalBoss;
    showVariants(preview, radio);
    const pending = preview !== current && preview !== originalBoss;
    const activeName = active ? (current ? bossName(current) : "Unavailable boss") : originalBoss.name;
    $("boss-warning").textContent = bossWarnings[preview.id] || defaultWarning;
    $("boss-context").textContent = pending ? "Preview · Floor 40" : "Active · Floor 40 · Lv. " + getLevel();
    $("boss-title").textContent = pending ? bossName(preview) : activeName;
    $("boss-details").textContent = elements[preview.element]
      + " · " + (preview.category || "Original") + " · #" + preview.id
      + (pending ? " · Active: " + activeName : "");
    $("boss-stage").dataset.element = preview.element;
    bossSprite($("boss-preview"), preview);
    setPending("Custom boss", pending);
    $("boss-apply").disabled = isBusy() || !pending;
    $("boss-apply").textContent = pending ? "Apply " + bossName(preview) : "Apply boss";
  }

  $("boss-search").oninput = $("boss-element").onchange = () => filterBosses();
  $("boss-categories").onchange = () => {
    bossCategory = $("boss-categories").value;
    filterBosses();
  };
  $("boss-options").onchange = checkBoss;

  function restoreSelection(id) {
    const scroll = $("boss-options").scrollTop;
    filterBosses(Number(id));
    $("boss-options").scrollTop = scroll;
  }

  return {render, restoreSelection};
}
