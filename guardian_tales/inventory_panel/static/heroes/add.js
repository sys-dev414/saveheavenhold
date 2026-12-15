import { $ } from "/inventory-dom.js";

export function heroCatalog(json, heroTile, onChanged) {
  const dialog = $("hero-catalog"), grid = $("missing-heroes"), add = $("recruit-hero");
  const search = $("missing-search");
  const api = "/api/game/heroes";
  let candidates = [], selected = null, version = null, writable = false;
  let busy = false, generation = 0, message = "";
  let experimental = false;

  function controls() {
    const removing = !!selected?.owned;
    add.disabled = busy || !writable || !version || !selected || !!selected.blocked;
    add.className = removing ? "delete-copy-button" : "apply-button";
    add.textContent = selected ? (removing ? "Remove " : "Add ") + selected.name.trim()
      : experimental ? "Select a hero" : "Add to roster";
    $("catalog-close").disabled = busy;
    grid.inert = busy;
    search.disabled = busy;
    $("hero-catalog-status").textContent = message || selected?.blocked ||
      (version && !candidates.length ? (experimental ? "No supported special characters in this catalog." : "No heroes left to add to this roster.") :
        version && !grid.childElementCount ? "No missing heroes match this search." :
        !writable ? "Close Guardian Tales and stop the backend to edit the roster." : "");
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
    controls();
  }
  search.oninput = filter;

  async function refresh(afterConflict = false) {
    const ticket = ++generation;
    candidates = [];
    selected = version = null;
    grid.replaceChildren();
    message = "Loading heroes…";
    controls();
    try {
      const result = await json(api + (experimental ? "/experimental" : "/catalog"));
      if (ticket !== generation || !dialog.open) return;
      candidates = result.heroes.sort((a, b) => a.name.localeCompare(b.name));
      version = result.version;
      writable = result.writable;
      message = afterConflict && candidates.length ? "The roster changed. Select a hero again." : "";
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
