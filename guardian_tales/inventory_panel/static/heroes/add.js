import { confirmAction } from "/panel.js";
import { $, el, image } from "/inventory-dom.js";

export function heroCatalog(json, heroTile, onChanged) {
  const dialog = $("hero-catalog"), grid = $("missing-heroes"), add = $("recruit-hero");
  const search = $("missing-search");
  const api = "/api/game/heroes";
  const warning = $("experimental-warning"), defaultWarning = warning.textContent;
  const removeAll = $("remove-all-experimental");
  const groups = $("hero-groups"), typeFilter = $("weapon-type"), preview = $("hero-preview");
  let group = "all";
  const inGroup = h => group === "all" || (group === "bosses" ? h.raidBoss : !h.raidBoss);
  const ownedHeroes = () => candidates.filter(h => h.owned && inGroup(h));
  function linked(heroes) {
    return new Map(heroes.flatMap(h => (h.presets || []).map(p => [p.token, p.label])));
  }
  let candidates = [], selected = null, version = null, writable = false;
  let busy = false, generation = 0, message = "";
  let experimental = false;
  const gear = $("experimental-gear"), apply = $("weapon-apply"), unequip = $("weapon-unequip");
  const query = $("weapon-search"), include = $("weapon-equipped"), list = $("weapon-choices");
  const types = { onehandsword: "One-handed sword", twohandsword: "Two-handed sword",
    assaultrifle: "Rifle", bow: "Bow", basket: "Basket", gauntlet: "Gauntlet", claw: "Claw", staff: "Staff", shield: "Shield" };
  let weapons = [], choice = null, shield = false;
  const equippedId = () => shield ? selected.shield.current : selected.weapon;
  const slotName = () => shield ? "shield" : "weapon";

  function switchSlot(offhand) {
    shield = offhand;
    message = "";
    showWeapons();
  }
  $("slot-main").onclick = () => switchSlot(false);
  $("slot-shield").onclick = () => switchSlot(true);

  function describe(row, weapon) {
    const art = image("/icon/" + weapon.spec + ".png");
    art.onerror = () => { art.onerror = null; art.src = "/type-icon/" + weapon.kind + ".png"; };
    const caption = el("span", "weapon-caption");
    const facts = [weapon.level && "Lv. " + weapon.level, types[weapon.kind], "#" + weapon.id];
    caption.append(el("strong", "", weapon.name), el("small", "", facts.filter(Boolean).join(" · ")));
    row.append(art, caption);
    row.title = weapon.name + " · Item #" + weapon.spec + " · Copy #" + weapon.id;
  }

  function showWeapons() {
    const boss = selected?.raidBoss;
    const caution = selected?.spec === 9502 ? "Harvester had problems in combat. " : "";
    warning.textContent = boss || group === "bosses"
      ? caution + "Experimental AI. Leaders may only use weapon skills. Only staves have been tried in combat. Check equipment in saved presets separately."
      : defaultWarning;
    if (selected?.removalOnly) warning.textContent = "This boss is unavailable in the current catalog. Remove it before playing.";
    preview.hidden = !experimental || !!selected?.owned;
    if (!preview.hidden) {
      preview.replaceChildren();
      if (selected) {
        if (selected.sprite) preview.append(image(selected.sprite));
        preview.append(el("small", "", (boss ? "Raid boss" : "Hero") + " #" + selected.spec),
          el("h3", "", selected.name), el("p", "", "Starts at level 1 with no equipment."));
      } else {
        preview.append(el("p", "", "Select a hero to recruit or manage equipment."));
      }
    }
    gear.hidden = apply.hidden = !(experimental && selected?.owned && !selected.removalOnly);
    choice = null;
    query.value = "";
    include.checked = false;
    if (gear.hidden) return;
    typeFilter.hidden = !boss;
    typeFilter.replaceChildren(new Option("All types", ""),
      ...selected.types.map(kind => new Option(types[kind] || kind, kind)));
    const offhand = selected.shield;
    const canOpen = offhand?.enabled || offhand?.current;
    if (!canOpen) shield = false;
    $("gear-slots").hidden = !offhand;
    $("slot-shield").disabled = !canOpen;
    $("slot-main").setAttribute("aria-pressed", String(!shield));
    $("slot-shield").setAttribute("aria-pressed", String(shield));
    const main = weapons.find(w => w.id === selected.weapon);
    $("shield-hint").textContent = !canOpen ? "Equip a one-handed sword to use a shield." :
      !shield && offhand.current ? "Unequip the shield first to use other weapon types." :
      shield && !offhand.enabled ? "Unequip this shield to fix the incompatible loadout." :
      shield && main ? "Main weapon · " + main.name : "One-handed sword equipped";
    $("weapon-heading").textContent = shield ? "Shield" : "Main weapon";
    $("weapon-hero").textContent = selected.name;
    const slot = $("weapon-current");
    slot.replaceChildren();
    const current = weapons.find(w => w.id === equippedId());
    if (current) describe(slot, current);
    else slot.textContent = equippedId() ? "Copy #" + equippedId() : "No " + slotName() + " equipped";
    drawWeapons();
  }

  function drawWeapons() {
    const term = query.value.trim().toLowerCase().replace(/^#/, "");
    const allowed = shield ? (selected.shield.enabled ? ["shield"] : []) : selected.types;
    const available = weapons.filter(w => w.selectable && allowed.includes(w.kind)
      && (!typeFilter.value || w.kind === typeFilter.value)
      && w.id !== equippedId() && (!w.owner || include.checked)
      && [w.name, w.kind, types[w.kind], w.id, w.spec, w.wearer || ""].some(v => String(v).toLowerCase().includes(term)));
    if (!available.includes(choice)) choice = null;
    list.replaceChildren(...available.map(w => {
      const row = el("button", "weapon-choice");
      row.type = "button";
      row.dataset.copy = w.id;
      row.setAttribute("aria-pressed", String(w === choice));
      describe(row, w);
      if (w.owner || w.hidden) row.lastChild.append(el("small", "weapon-note",
        [w.owner && "Equipped by " + w.wearer, w.hidden && "Hidden"].filter(Boolean).join(" · ")));
      return row;
    }));
    list.scrollTop = 0;
    $("weapon-empty").hidden = available.length > 0;
    const noun = slotName() + "s";
    $("weapon-empty").textContent = shield && !selected.shield.enabled ?
      "Equip a one-handed sword before choosing another shield." : term ? "No compatible " + noun + " match your search." :
      include.checked ? "No other compatible " + noun + " in inventory." : "No other free " + noun + ". Try Include equipped.";
    controls();
  }

  query.oninput = include.onchange = typeFilter.onchange = drawWeapons;
  list.onclick = event => {
    const button = event.target.closest("button[data-copy]");
    if (busy || !button) return;
    choice = weapons.find(w => w.id === Number(button.dataset.copy));
    message = "";
    for (const row of list.children) row.setAttribute("aria-pressed", String(row === button));
    controls();
  };

  async function changeWeapon(weapon) {
    if (busy || !writable || !version || !selected?.owned) return;
    const body = {action: weapon ? "equip" : "unequip", spec: selected.spec, id: selected.id,
      current: equippedId(), version};
    if (shield) body.slot = "shield";
    if (weapon) {
      if (weapon.owner && !await confirmAction("Move equipment", "Move " + weapon.name + " (#" + weapon.id + ") from " +
          weapon.wearer + " to " + selected.name + "? " + weapon.wearer + " will lose their " + (shield ? "shield" : "main weapon") + ". Saved presets stay unchanged.", "Move")) return;
      Object.assign(body, {weapon: weapon.id, item: weapon.spec, fromHero: weapon.owner});
    }
    const removed = shield ? "Shield" : "Weapon";
    busy = true;
    message = "Saving " + slotName() + "…";
    controls();
    try {
      await json(api + "/experimental", body);
      await refresh(false, body.spec);
      if (version) {
        message = weapon ? weapon.name + " equipped." : removed + " returned to inventory.";
        if (selected?.presets?.length) message += " Saved presets keep their own equipment.";
      }
    } catch (error) {
      if (error.status === 409) await refresh(true, body.spec);
      else if (error.status === 423) { writable = false; message = ""; }
      else { version = null; message = error.message + " Reopen the catalog to refresh."; }
    } finally {
      busy = false;
      controls();
    }
  }
  apply.onclick = () => { if (choice) changeWeapon(choice); };
  unequip.onclick = () => changeWeapon(null);


  function controls() {
    const removing = !!selected?.owned;
    const owned = experimental ? ownedHeroes() : [];
    const blocked = owned.find(h => h.blocked);
    const count = linked(owned).size;
    groups.inert = busy;
    $("bulk-hero-removal").hidden = !owned.length || group === "heroes" || !!search.value.trim();
    removeAll.disabled = busy || !writable || !version || !!blocked;
    removeAll.textContent = (group === "bosses" ? "Remove bosses (" : "Remove all (") + owned.length + ")";
    $("bulk-hero-note").textContent = blocked ? blocked.name + " · " + blocked.blocked :
      count ? "Also deletes " + count + " linked preset" + (count === 1 ? "" : "s") + ". Review before confirming." :
      group === "bosses" ? "Remove all owned Raid bosses. Equipment stays in inventory." :
      "Remove all owned experimental heroes. Equipment stays in inventory.";
    add.disabled = busy || !writable || !version || !selected || !!selected.blocked;
    add.className = removing ? "delete-copy-button" : "apply-button";
    add.textContent = selected ? (removing ? "Remove " : "Add ") + selected.name.trim()
      : experimental ? "Select a hero" : "Add to roster";
    gear.inert = busy;
    apply.disabled = busy || !writable || !version || !choice;
    apply.textContent = choice ? (choice.owner ? "Transfer " : "Equip ") + choice.name : "Equip " + slotName();
    unequip.disabled = busy || !writable || !version || !selected?.owned || !equippedId()
      || (!shield && !!selected.shield?.current);
    $("catalog-close").disabled = busy;
    grid.inert = busy;
    search.disabled = busy;
    $("hero-catalog-status").textContent = message || (selected?.blocked && writable ? "Hero removal locked. " + selected.blocked : "") ||
      (version && !candidates.length ? (experimental ? "No supported special characters in this catalog." : "No heroes left to add to this roster.") :
        version && !grid.childElementCount ? "No heroes match this search." :
        !writable ? "Close Guardian Tales, then stop the game backend in Services to make changes." : "");
  }

  function filter() {
    const query = search.value.trim().toLowerCase().replace(/^#/, "");
    const matches = candidates.filter(h => inGroup(h) && (h.name.toLowerCase().includes(query)
      || String(h.spec).includes(query) || (h.spec === 98 && "founder elphaba".includes(query))));
    for (const button of groups.children) {
      const key = button.dataset.group;
      const count = candidates.filter(h => key === "all" || !!h.raidBoss === (key === "bosses")).length;
      button.textContent = ({all: "All", heroes: "Heroes", bosses: "Raid bosses"})[key] + " (" + count + ")";
      button.setAttribute("aria-pressed", String(group === key));
    }
    if (!matches.includes(selected)) selected = null;
    grid.replaceChildren(...matches.map(h => {
      const tile = heroTile({...h, id: h.spec}, h === selected, "Catalog #");
      if (experimental) {
        const status = h.owned ? "Owned" : "Missing";
        tile.dataset.owned = String(h.owned);
        tile.querySelector(".tile-level").textContent = status;
        tile.title += " · " + status;
        tile.setAttribute("aria-label", tile.title);
      }
      return tile;
    }));
    grid.scrollTop = 0;
    grid.querySelector('[aria-pressed="true"]')?.scrollIntoView({block: "nearest"});
    showWeapons();
    controls();
  }
  search.oninput = filter;
  groups.onclick = event => {
    if (busy || !event.target.dataset.group) return;
    group = event.target.dataset.group;
    search.value = "";
    message = "";
    shield = false;
    selected = candidates.find(h => inGroup(h) && h.owned) || null;
    filter();
  };

  async function refresh(afterConflict = false, focusSpec = null) {
    const ticket = ++generation;
    candidates = [];
    selected = version = null;
    grid.replaceChildren();
    showWeapons();
    message = "Loading heroes…";
    controls();
    try {
      const result = await json(api + (experimental ? "/experimental" : "/catalog"));
      if (ticket !== generation || !dialog.open) return;
      candidates = result.heroes.sort((a, b) => a.name.localeCompare(b.name));
      if (experimental) {
        if (!result.weapons) throw new Error("Restart the game backend to load weapon controls.");
        weapons = result.weapons.sort((a, b) => Number(!!a.owner) - Number(!!b.owner)
          || b.level - a.level || a.name.localeCompare(b.name) || a.id - b.id);
        selected = candidates.find(h => h.spec === focusSpec) || candidates.find(h => h.owned && inGroup(h)) || null;
      }
      version = result.version;
      writable = result.writable;
      message = afterConflict && candidates.length ? "The roster changed. Check the refreshed selection." : "";
      filter();
    } catch (error) {
      if (ticket !== generation || !dialog.open) return;
      message = error.message;
    }
    controls();
  }

  function openCatalog(special) {
    if (dialog.open || busy) return;
    experimental = special;
    shield = false;
    dialog.classList.toggle("experimental", special);
    $("hero-catalog-heading").textContent = special ? "Experimental heroes" : "Missing heroes";
    $("experimental-warning").hidden = !special;
    groups.hidden = !special;
    group = "all";
    search.value = "";
    dialog.showModal();
    search.focus();
    refresh();
  }
  $("open-hero-catalog").onclick = () => openCatalog(false);
  $("open-experimental").onclick = () => openCatalog(true);
  $("catalog-close").onclick = () => dialog.close();
  dialog.addEventListener("cancel", event => { if (busy) event.preventDefault(); });
  grid.onclick = event => {
    const button = event.target.closest("button[data-id]");
    if (!button || busy) return;
    shield = false;
    selected = candidates.find(h => h.spec === Number(button.dataset.id));
    message = "";
    showWeapons();
    for (const card of grid.children) card.setAttribute("aria-pressed", String(card === button));
    controls();
  };
  removeAll.onclick = () => {
    if (!removeAll.disabled) confirmRemoval(ownedHeroes(), true);
  };
  async function confirmRemoval(heroes, all) {
    const presets = linked(heroes);
    const names = heroes.map(h => h.name).join(", ");
    const warning = presets.size ? "\n\nThe following presets will be deleted in full. Other heroes in those presets will lose their saved loadouts.\n" +
      [...presets.values()].map(label => "• " + label).join("\n") : "";
    const title = all && heroes.length > 1 ? "Remove all " + heroes.length + " experimental heroes?\n" + names : "Remove " + names + "?";
    if (!await confirmAction("Remove experimental heroes", title + warning + "\n\nHero progress will be lost without a refund. Equipment stays in inventory. This cannot be undone.", all ? "Remove all" : "Remove", true)) return;
    const body = all ? {action: group === "bosses" ? "remove_bosses" : "remove_all", ids: heroes.map(h => h.id).sort((a, b) => a - b)} :
      {action: "remove", spec: heroes[0].spec, id: heroes[0].id};
    saveRoster({...body, version, presets: [...presets.keys()].sort()}, all ? "Removing experimental heroes…" : "Removing " + names + "…");
  }
  add.onclick = async () => {
    if (add.disabled) return;
    const body = {spec: selected.spec, version};
    if (experimental) {
      if (selected.owned) return confirmRemoval([selected], false);
      body.action = "add";
      if (!await confirmAction("Experimental hero", "Add " + selected.name + " at level 1? This experimental hero may behave unexpectedly in game.", "Add hero")) return;
    }
    saveRoster(body, "Adding " + selected.name.trim() + "…");
  };
  async function saveRoster(body, progress) {
    busy = true;
    message = progress;
    controls();
    try {
      const result = await json(api + (experimental ? "/experimental" : "/add"), body);
      if (experimental) {
        await onChanged(result.id ?? null);
        await refresh(false, body.spec);
      } else {
        dialog.close();
        await onChanged(result.id ?? null);
      }
    } catch (error) {
      if (error.status === 409) {
        await refresh(true);
      } else if (error.status === 423) {
        writable = false;
        message = "";
      } else {
        version = null;
        message = error.message + " Reopen the catalog to refresh.";
      }
    } finally {
      busy = false;
      controls();
    }
  }
  return { setWritable(value) { writable = value; if (dialog.open) controls(); } };
}
