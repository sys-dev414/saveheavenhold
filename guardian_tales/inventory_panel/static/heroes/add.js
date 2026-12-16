import { $, el, image } from "/inventory-dom.js";

export function heroCatalog(json, heroTile, onChanged) {
  const dialog = $("hero-catalog"), grid = $("missing-heroes"), add = $("recruit-hero");
  const search = $("missing-search");
  const api = "/api/game/heroes";
  let candidates = [], selected = null, version = null, writable = false;
  let busy = false, generation = 0, message = "";
  let experimental = false;
  const gear = $("experimental-gear"), apply = $("weapon-apply"), unequip = $("weapon-unequip");
  const query = $("weapon-search"), include = $("weapon-equipped"), list = $("weapon-choices");
  const types = { onehandsword: "One-handed sword", twohandsword: "Two-handed sword",
    assaultrifle: "Rifle", bow: "Bow", basket: "Basket" };
  let weapons = [], choice = null;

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
    gear.hidden = apply.hidden = !(experimental && selected?.owned);
    choice = null;
    query.value = "";
    include.checked = false;
    if (gear.hidden) return;
    $("weapon-hero").textContent = selected.name;
    const slot = $("weapon-current");
    slot.replaceChildren();
    const current = weapons.find(w => w.id === selected.weapon);
    if (current) describe(slot, current);
    else slot.textContent = selected.weapon ? "Copy #" + selected.weapon : "No weapon equipped";
    drawWeapons();
  }

  function drawWeapons() {
    const term = query.value.trim().toLowerCase().replace(/^#/, "");
    const available = weapons.filter(w => w.selectable && selected.types.includes(w.kind)
      && w.id !== selected.weapon && (!w.owner || include.checked)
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
    $("weapon-empty").textContent = term ? "No compatible weapons match your search." :
      include.checked ? "No other compatible weapons in inventory." : "No other free weapons. Try Include equipped.";
    controls();
  }

  query.oninput = include.onchange = drawWeapons;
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
      current: selected.weapon, version};
    if (weapon) {
      if (weapon.owner && !window.confirm("Move " + weapon.name + " (#" + weapon.id + ") from " +
          weapon.wearer + " to " + selected.name + "? " + weapon.wearer + " will lose their main weapon. Saved presets stay unchanged.")) return;
      Object.assign(body, {weapon: weapon.id, item: weapon.spec, fromHero: weapon.owner});
    }
    busy = true;
    message = "Saving weapon…";
    controls();
    try {
      await json(api + "/experimental", body);
      await refresh(false, body.spec);
      if (version) message = weapon ? weapon.name + " equipped." : "Weapon returned to inventory.";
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
    add.disabled = busy || !writable || !version || !selected || !!selected.blocked;
    add.className = removing ? "delete-copy-button" : "apply-button";
    add.textContent = selected ? (removing ? "Remove " : "Add ") + selected.name.trim()
      : experimental ? "Select a hero" : "Add to roster";
    gear.inert = busy;
    apply.disabled = busy || !writable || !version || !choice;
    apply.textContent = choice ? (choice.owner ? "Transfer " : "Equip ") + choice.name : "Equip weapon";
    unequip.disabled = busy || !writable || !version || !selected?.weapon;
    $("catalog-close").disabled = busy;
    grid.inert = busy;
    search.disabled = busy;
    $("hero-catalog-status").textContent = message || (selected?.blocked && writable ? "Hero removal locked. " + selected.blocked : "") ||
      (version && !candidates.length ? (experimental ? "No supported special characters in this catalog." : "No heroes left to add to this roster.") :
        version && !grid.childElementCount ? "No missing heroes match this search." :
        !writable ? "Close Guardian Tales, then stop the game backend in Services to make changes." : "");
  }

  function filter() {
    const query = search.value.trim().toLowerCase().replace(/^#/, "");
    const matches = candidates.filter(h => h.name.toLowerCase().includes(query) || String(h.spec).includes(query));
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
    showWeapons();
    controls();
  }
  search.oninput = filter;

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
        selected = candidates.find(h => h.spec === focusSpec) || candidates.find(h => h.owned) || null;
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
    dialog.classList.toggle("experimental", special);
    $("hero-catalog-heading").textContent = special ? "Experimental heroes" : "Missing heroes";
    $("experimental-warning").hidden = !special;
    search.closest("label").hidden = special;
    search.value = "";
    dialog.showModal();
    if (!special) search.focus();
    refresh();
  }
  $("open-hero-catalog").onclick = () => openCatalog(false);
  $("open-experimental").onclick = () => openCatalog(true);
  $("catalog-close").onclick = () => dialog.close();
  dialog.addEventListener("cancel", event => { if (busy) event.preventDefault(); });
  grid.onclick = event => {
    const button = event.target.closest("button[data-id]");
    if (!button || busy) return;
    selected = candidates.find(h => h.spec === Number(button.dataset.id));
    message = "";
    showWeapons();
    for (const card of grid.children) card.setAttribute("aria-pressed", String(card === button));
    controls();
  };
  add.onclick = async () => {
    if (add.disabled) return;
    const body = {spec: selected.spec, version};
    if (experimental) {
      body.action = selected.owned ? "remove" : "add";
      if (selected.owned) body.id = selected.id;
      const prompt = selected.owned
        ? "Remove " + selected.name + "? This deletes their progress without a refund. Equipment stays in your inventory."
        : "Add " + selected.name + " at level 1? This experimental hero may behave unexpectedly in game.";
      if (!window.confirm(prompt)) return;
    }
    busy = true;
    message = (selected.owned ? "Removing " : "Adding ") + selected.name.trim() + "…";
    controls();
    try {
      const result = await json(api + (experimental ? "/experimental" : "/add"), body);
      dialog.close();
      await onChanged(result.id ?? null);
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
  };
  return { setWritable(value) { writable = value; if (dialog.open) controls(); } };
}
