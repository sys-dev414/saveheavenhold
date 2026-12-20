import { $, el } from "/inventory-dom.js";

const endpoint = "/api/game/equipment/custom";
const pageSize = 8;

export function customWeapons(types, tile, drawArt, created, reload) {
  const dialog = $("custom-weapon"), mixed = $("custom-mixed"), submit = $("custom-create");
  let data, catalog, base, look, writable, busy = false, error = "";
  const labels = {hidden: "Hidden", npc: "Boss & NPC", sprite: "Sprite"};
  const type = row => types.get(row.kind) || labels[row.source] || row.kind;
  const pages = {base: 0, look: 0};
  const match = (row, q) => !q || [row.name, row.exclusiveHeroName, row.spec, row.id, row.frame, type(row)]
    .join(" ").toLowerCase().includes(q);
  const bases = () => data.rows.filter(row => catalog.bases[row.spec]);
  function choices(key) {
    const query = $(key + "-search").value.trim().toLowerCase().replace(/^#/, "");
    const kind = $(key + "-kind").value;
    if (key === "base") return bases().filter(row => (kind === "all" || row.kind === kind) && match(row, query))
      .sort((a,b) => b.stars - a.stars || b.level - a.level || a.name.localeCompare(b.name));
    if (!base) return [];
    return catalog.looks.filter(row => row.frame !== catalog.bases[base.spec] &&
      (mixed.checked || row.kind === base.kind || kind === "npc" || kind === "sprite") &&
      (kind === "all" || row.source === kind) &&
      match(row, query)).sort((a,b) => Number(b.hidden) - Number(a.hidden) ||
        Number(b.kind === base.kind) - Number(a.kind === base.kind) || a.name.localeCompare(b.name));
  }
  function grid(key) {
    const rows = choices(key), start = pages[key] * pageSize, isBase = key === "base";
    const rack = $(key + "-grid");
    rack.replaceChildren();
    for (const row of rows.slice(start, start + pageSize)) {
      const current = isBase ? row.id === base?.id : row.spec === look?.spec;
      const button = isBase ? tile(row, current)
        : tile({...row, id: row.spec}, current, row.source === "sprite" ? "Sprite " : "Catalog #");
      if (!isBase && row.hidden) button.querySelector(".tile-header").append(el("span", "look-hidden", labels[row.source]));
      button.title += " · " + type(row);
      button.onclick = () => {
        if (isBase && base?.id !== row.id) {
          base = row;
          look = null;
          pages.look = 0;
          grid("look");
        } else if (!isBase) look = row;
        error = "";
        for (const other of rack.children) other.setAttribute("aria-pressed", String(button === other));
        summary();
      };
      rack.append(button);
    }
    if (!rows.length) rack.append(el("p", "", isBase && !bases().length ?
      "Add an exclusive weapon to your inventory first." : "No matches. Try another filter."));
    $(key + "-range").textContent = rows.length ? (start+1) + "–" + Math.min(rows.length,start+pageSize) + " of " + rows.length : "0 items";
    $(key + "-prev").disabled = !start;
    $(key + "-next").disabled = start + pageSize >= rows.length;
  }
  function summary() {
    const wrap = $("custom-preview");
    wrap.replaceChildren();
    const result = base && look;
    const art = el("div", "hero-art");
    if (base) drawArt(art, {...base, appearance: look?.spec});
    const details = el("div");
    details.append(el("strong", "", base ? base.name + (look ? " · " + look.name : "") : "Select an exclusive weapon"));
    if (base) details.append(el("div", "", [base.exclusiveHeroName, type(base), "Lv. " + base.level,
      base.stars + "★", "Copy #" + base.id].filter(Boolean).join(" · ")));
    details.append(el("div", "", !look ? "Choose an appearance to preview the copy."
      : look.source === "sprite" ? "Sprite only · The copy uses the base weapon’s item details."
      : "Appearance from " + type(look) + " · #" + look.spec));
    wrap.append(art, details);
    const cross = result && base.kind !== look.kind;
    const notice = "Creates a locked copy with the same stats, skill and engraving. The original stays in your inventory.";
    $("custom-warning").textContent = cross ? notice :
      "Experimental · A weapon costume can hide the new look. Remove it in game to see the weapon.";
    const message = error || (!writable ? "Close Guardian Tales and stop the game backend to create a copy."
      : !data.spaceAvailable ? "Free an equipment slot first."
      : cross && !mixed.checked ? "Enable Mix types to use this appearance. Its weapon type is unconfirmed." : "");
    $("custom-status").classList.toggle("mixed", !!cross || !!error);
    $("custom-status").textContent = message || (cross ?
      "Experimental mix · The sprite may clip, disappear or animate incorrectly. The attack type stays the same." : notice);
    submit.disabled = !!message || busy || !result;
    submit.textContent = busy ? "Creating…" : "Create copy";
    $("custom-close").disabled = busy;
    dialog.querySelector(".custom-columns").inert = busy;
  }
  for (const key of ["base", "look"]) {
    for (const field of ["search", "kind"]) $(key + "-" + field).oninput = () => {
      pages[key] = 0;
      const rows = choices(key);
      if (key === "base" && !rows.includes(base)) {
        base = rows[0];
        look = null;
        pages.look = 0;
        grid("look");
      } else if (key === "look" && !rows.includes(look)) look = null;
      error = "";
      grid(key);
      summary();
    };
    $(key + "-prev").onclick = () => { pages[key]--; grid(key); };
    $(key + "-next").onclick = () => { pages[key]++; grid(key); };
  }
  mixed.onchange = () => {
    error = "";
    if (look && !choices("look").includes(look)) look = null;
    pages.look = 0;
    grid("look");
    summary();
  };
  $("custom-close").onclick = () => dialog.close();
  dialog.oncancel = event => { if (busy) event.preventDefault(); };
  submit.onclick = async () => {
    if (busy || submit.disabled) return;
    busy = true;
    summary();
    try {
      const res = await fetch(endpoint, {method: "POST", headers: {"Content-Type":"application/json"},
        body: JSON.stringify({id:base.id, look:look.spec, mixed:mixed.checked, version:data.inventoryVersion})});
      const result = await res.json();
      if (res.status === 409) {
        dialog.close();
        await reload();
        $("open-custom").click();
        return;
      }
      if (!res.ok) throw new Error(result.error || "Could not create this weapon.");
      dialog.close();
      await created(result.id);
    } catch (e) {
      error = e.message;
      if (!dialog.open) {
        $("message").textContent = "Reload Equipment to check the inventory.";
        $("message").hidden = false;
      }
    } finally { busy = false; summary(); }
  };
  return {
    setWritable(allowed) {
      if (writable === allowed) return;
      writable = allowed;
      if (dialog.open) summary();
    },
    async open(listing, selected, allowed) {
      if (!catalog) {
        const response = await fetch(endpoint);
        if (!response.ok) throw new Error("Cannot load weapon appearances.");
        catalog = await response.json();
      }
      data = listing;
      writable = allowed;
      error = "";
      mixed.checked = false;
      $("base-search").value = $("look-search").value = "";
      $("look-kind").value = "all";
      const available = new Set(bases().map(r => r.kind));
      $("base-kind").replaceChildren(new Option("All types", "all"));
      for (const [k,v] of types) if (available.has(k)) $("base-kind").add(new Option(v,k));
      const rows = choices("base");
      const index = Math.max(0,rows.findIndex(r => r.id === selected));
      base = rows[index];
      look = null;
      pages.base = Math.floor(index / pageSize);
      pages.look = 0;
      grid("base");
      grid("look");
      summary();
      dialog.showModal();
      dialog.scrollTop = 0;
    }
  };
}
