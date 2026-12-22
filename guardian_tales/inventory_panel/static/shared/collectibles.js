import { confirmAction, listFilters, notify, rememberFilters, withLoading } from "/panel.js";
import { $, el, image, renderTypeFilters, selectTypeFilter, readOnlyMessage } from "/inventory-dom.js";

function cardSearchText(card) {
  const bonuses = card.bonuses.map(b => b.name + " " + b.value).join(" ").toLowerCase();
  const aliases = bonuses.replace(/\batk\b/g, "attack").replace(/\bdef\b/g, "defense")
    .replace(/\bdamage\b/g, "dmg").replace(/\bcritical hit chance\b/g, "crit chance crit rate");
  return [card.name, card.spec, card.heroName, bonuses, aliases].join(" ").toLowerCase();
}

export function collection({ noun, groups }) {
  $("access").textContent = readOnlyMessage;
  const api = "/api/game/" + noun;
  const plural = noun + "s";
  const costumes = noun === "costume";
  const saved = listFilters();
  let kind = Object.hasOwn(groups, saved.get("kind")) ? saved.get("kind") : Object.keys(groups)[0];
  const filters = {
    all: () => true,
    owned: card => card.owned,
    equipped: card => !!card.hero,
    missing: card => !card.owned,
  };
  let entries = [], cards = [], missing = [], selected, version, filter = "all";
  if (Object.hasOwn(filters, saved.get("filter"))) filter = saved.get("filter");
  $("search").value = saved.get("q") || "";
  let saving = false, writable = false, checking = false;

  function note(text, error = false) {
    notify(text, error);
    $("message").textContent = text;
    $("message").classList.toggle("error", error);
    $("message").hidden = !text;
  }

  function controls() {
    $("access").hidden = writable;
    const removable = selected?.hidden && selected.owned;
    $("actions").hidden = !selected || (selected.owned && !removable);
    $("add").hidden = !!selected?.owned;
    $("add").disabled = saving || !writable || !selected || selected.owned;
    $("remove").hidden = !removable;
    $("remove").disabled = saving || !writable || !removable;
    $("all-missing").hidden = kind === "hidden";
    $("all-missing").disabled = saving || !writable || !missing.length || kind === "hidden";
    $("all-missing").textContent = missing.length ? "Add all missing (" + missing.length + ")" : "Add all missing";
  }

  function artwork(card, lazy = false) {
    const img = el("img");
    img.alt = "";
    img.decoding = "async";
    img.loading = lazy ? "lazy" : "eager";
    img.onerror = () => img.replaceWith(el("small", "", "#" + card.spec));
    img.src = "/icon/" + card.spec + ".png";
    return img;
  }

  function state(card) {
    return card.hero ? "Equipped" : card.owned ? "Owned" : "Missing";
  }

  function illustration(card) {
    return card.kind === "supercostume" ? (card.special ? "special" : "standard") : "";
  }

  function inspect(card) {
    selected = card;
    $("detail").hidden = !card;
    $("placeholder").hidden = !!card;
    $("copy-id").textContent = card ? "#" + card.spec : "";
    controls();
    if (!card) return;
    $("name").textContent = card.name;
    $("state").textContent = state(card);
    $("state").classList.toggle("missing", !card.owned);
    $("portrait").replaceChildren(artwork(card));
    if (costumes) {
      $("portrait").dataset.illustration = illustration(card);
      const label = card.kind === "equipcostume" ? "Equipment type" : "Compatible heroes";
      $("targets").replaceChildren(el("small", "", label), card.targets.join(", ") || "Unknown");
    } else {
      $("bonuses").replaceChildren();
      for (const bonus of card.bonuses) {
        const row = el("p", "", bonus.name);
        row.append(el("strong", "", bonus.value));
        $("bonuses").append(row);
      }
    }
    $("holder").hidden = !card.hero;
    if (card.hero) {
      const hero = image("/hero-face/" + card.hero + ".png");
      hero.onerror = () => hero.remove();
      $("holder").replaceChildren(hero, "Equipped by " + card.heroName);
    }
  }

  function tile(card) {
    const button = el("button", card.owned ? "card" : "card missing");
    button.type = "button";
    button.dataset.spec = card.spec;
    button.title = [card.name, ...(card.targets || card.bonuses.map(b => b.name + " " + b.value)),
      state(card), card.heroName].filter(Boolean).join(" · ");
    button.setAttribute("aria-label", button.title);
    button.setAttribute("aria-pressed", String(selected === card));
    button.append(artwork(card, true));
    if (costumes) {
      button.dataset.illustration = illustration(card);
      if (card.hero) button.classList.add("equipped");
      const icon = image("/type-icon/" + card.kind + ".png");
      icon.className = "kind-icon";
      icon.onerror = () => icon.remove();
      button.append(icon);
    }
    if (card.hero || !card.owned) button.append(el("span", "badge", card.hero ? "E" : "+"));
    button.onclick = () => {
      $("cards").querySelector('[aria-pressed="true"]')?.setAttribute("aria-pressed", "false");
      button.setAttribute("aria-pressed", "true");
      inspect(card);
    };
    return button;
  }

  function choices(card) {
    return card.targets || card.bonuses.map(b => b.name);
  }

  function groupOf(card) {
    return card.hidden ? "hidden" : (card.kind || "orb");
  }

  function showGroup(reset = false) {
    cards = entries.filter(c => groupOf(c) === kind);
    if (kind === "supercostume") cards.sort((a, b) => Number(b.special) - Number(a.special));
    let all = "All bonuses";
    $("collection-heading").textContent = groups[kind];
    const hidden = kind === "hidden";
    $("hidden-info").hidden = !hidden;
    if (costumes) {
      const weapon = kind === "equipcostume";
      $("target-type").textContent = hidden ? "Target" : weapon ? "Type" : "Hero";
      all = hidden ? "All targets" : weapon ? "All types" : "All heroes";
    }
    const names = new Set(cards.flatMap(choices));
    const bonus = reset ? "" : saved.get("bonus") ?? $("bonus").value;
    saved.delete("bonus");
    $("bonus").replaceChildren(new Option(all, ""));
    for (const name of [...names].sort()) $("bonus").add(new Option(name, name));
    if (names.has(bonus)) $("bonus").value = bonus;
    render(reset);
  }

  function render(reset = true) {
    const counts = Object.entries(groups).map(([key, name]) => {
      const group = entries.filter(c => groupOf(c) === key);
      const count = group.filter(filters.owned).length + "/" + group.length;
      const icon = !costumes && key === "hidden" ? "hidden-card" : key;
      return {key, name, count, iconUrl: "/type-icon/" + icon + ".png"};
    });
    renderTypeFilters($("types"), $("mobile-types"), counts);
    selectTypeFilter($("types"), $("mobile-types"), kind);
    missing = cards.filter(filters.missing);
    $("progress").textContent = (cards.length - missing.length) + " / " + cards.length + " owned";
    const query = $("search").value.trim().toLowerCase();
    const terms = query.split(/\s+/);
    const bonus = $("bonus").value;
    const matches = cards.filter(card => {
      if (bonus && !choices(card).includes(bonus)) return false;
      if (!query) return true;
      if (costumes) return [card.name, card.spec, card.heroName, ...(card.targets || [])].join(" ").toLowerCase().includes(query);
      const text = cardSearchText(card);
      return terms.every(term => text.includes(term));
    });
    for (const button of $("filters").children) {
      const key = button.dataset.filter;
      button.setAttribute("aria-pressed", String(key === filter));
      button.querySelector("span").textContent = matches.filter(filters[key]).length;
    }
    rememberFilters({kind, filter, q: $("search").value, bonus});
    const visible = matches.filter(filters[filter]);
    inspect(visible.find(c => c.spec === selected?.spec) || visible[0]);
    $("cards").replaceChildren(...visible.map(tile));
    if (reset) $("cards").scrollTop = 0;
    $("empty").hidden = !!visible.length;
    $("empty").textContent = !cards.length ? "No " + plural + " available for this catalog."
      : filter === "missing" && !missing.length ? "Collection complete. You own every available " + noun + "."
      : "No " + plural + " match these filters.";
    $("placeholder").textContent = "Select a " + noun + " to view its details.";
  }

  async function load() {
    const response = await fetch(api, {cache: "no-store"});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not load " + plural + ".");
    entries = data[plural];
    version = data.version;
    writable = data.writable;
    showGroup();
  }

  async function add(targets, all) {
    if (saving || !writable || !targets.length || (kind === "hidden" && all)) return;
    const description = costumes ? groups[kind].toLowerCase() + "s" : plural;
    const target = costumes ? " for " + targets[0].targets.join(", ") : "";
    const question = kind === "hidden"
      ? "Add " + targets[0].name + target + " to your local save? You can remove this hidden " + noun + " later."
      : all
      ? "Add all " + targets.length + " missing " + description + " to the game save, including those outside your filters?"
      : "Add " + targets[0].name + " to the game save?";
    if (await confirmAction(all ? "Add all missing" : "Add " + noun, question, all ? "Add all" : "Add")) save(targets, false);
  }

  async function remove() {
    if (saving || !writable || !selected?.hidden || !selected.owned) return;
    const question = "Remove " + selected.name + " from your local save? This will also unequip it " +
      "and clear it from saved presets. Other " + plural + " will stay in your inventory.";
    if (await confirmAction("Remove " + noun, question, "Remove", true)) save([selected], true);
  }

  async function save(targets, removing) {
    const item = targets[0];
    const body = removing ? {version, spec: item.spec}
      : {version, specs: targets.map(c => c.spec), hidden: item.hidden || undefined};
    saving = true;
    document.querySelector(".workspace").inert = true;
    controls();
    note(removing ? "Removing " + noun + "…" : "Adding " + plural + "…");
    try {
      const response = await fetch(api + (removing ? "/remove" : "/add"), {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body),
      });
      const data = await response.json();
      if (!response.ok) {
        if (response.status === 423) writable = false;
        if (response.status === 409) await load();
        throw new Error(data.error || "Could not update " + plural + ".");
      }
      version = data.version;
      if (removing) {
        await load();
        note("Removed " + item.name + " from inventory.");
        return;
      }
      for (const card of targets) card.owned = true;
      render(false);
      note("Added " + (targets.length === 1 ? targets[0].name : data.added + " " + plural) + " to inventory.");
    } catch (error) {
      note(error.message, true);
    } finally {
      saving = false;
      document.querySelector(".workspace").inert = false;
      controls();
    }
  }

  async function checkAccess() {
    if (checking || saving || !version || document.hidden) return;
    checking = true;
    try {
      const response = await fetch("/api/game/status", {cache: "no-store", signal: AbortSignal.timeout(4000)});
      const allowed = response.ok && (await response.json()).writable;
      if (saving) return;
      if (allowed && !writable) await load();
      else writable = !!allowed;
    } catch {
      writable = false;
    } finally {
      checking = false;
      controls();
    }
  }

  function choose(key) {
    if (!key || kind === key) return;
    kind = key;
    filter = "all";
    $("search").value = "";
    note("");
    showGroup(true);
  }
  $("types").onclick = event => choose(event.target.closest("button")?.dataset.type);
  $("mobile-types").onchange = () => choose($("mobile-types").value);
  $("remove").onclick = remove;
  for (const button of $("filters").children) {
    button.onclick = () => { filter = button.dataset.filter; render(); };
  }
  $("search").oninput = () => render();
  $("bonus").onchange = () => render();
  $("add").onclick = () => add([selected], false);
  $("all-missing").onclick = () => add(missing, true);
  withLoading("cards", load()).catch(error => {
    $("placeholder").textContent = "Collection unavailable";
    note(error.message, true);
  });
  window.setInterval(checkAccess, 2500);
  window.addEventListener("focus", checkAccess);
  document.addEventListener("visibilitychange", checkAccess);
}
