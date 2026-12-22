import { confirmAction, confirmDiscard, listFilters, notify, rememberFilters, restoreChoice, withLoading } from "/panel.js";
import { bulkSelection } from "/bulk-selection.js";
import { copyProtection } from "/copy-protection.js";
import { copyDeletion } from "/delete-copy.js";
import { $, el, image, inventoryTile, renderTypeFilters, selectTypeFilter, equipmentColor, sizeItemSprite, watchGridPageSize } from "/inventory-dom.js";
import { equipmentOptions, showLimitBreakFact } from "/equipment-options.js";
import { quantityEditor, quantityFormat } from "/quantity-editor.js";

const preview = location.pathname === "/equipment/preview";
const hammerEditor = preview ? null : quantityEditor($("hammer-editor"), {
  api: "/api/game/equipment/hammers", accessId: "equipment-access",
  lock: () => editor.lock(), reload: load, saved: () => draw(),
});
let grantDialog, creator, listing, writable = false;
function protectionChanged(result) {
  listing.revision = result.revision;
  listing.inventoryVersion = result.inventoryVersion;
  draw();
}
const equipmentApi = "/api/game/equipment";
const protection = preview ? null : copyProtection(equipmentApi, () => listing.inventoryVersion, protectionChanged, load, note);
const bulk = preview ? null : bulkSelection({
  api: equipmentApi, version: () => listing.inventoryVersion, focusId: () => selected,
  describe: row => row, onProtection: protectionChanged, reload: load,
});
const deletion = preview ? null : copyDeletion(equipmentApi, () => {
  const index = visible.findIndex(row => row.id === selected);
  if (index < 0 || kind === "enhance") return null;
  return {...visible[index], version: listing.inventoryVersion, nextId: visible[index + 1]?.id ?? visible[index - 1]?.id};
}, async nextId => {
  if (nextId != null) selected = nextId;
  await load();
}, note);
const editor = preview ? null : equipmentOptions(load, allowed => {
  writable = allowed;
  hammerEditor.setWritable(allowed);
  deletion.setWritable(allowed);
  protection.setWritable(allowed);
  bulk.setWritable(allowed);
  grantDialog?.setWritable(allowed);
  creator?.setWritable(allowed);
  collectionAccess();
});
document.body.classList.toggle("live-equipment", !preview);
if (preview) {
  document.querySelector(".temporary").textContent = "Temporary save copy";
  $("end").hidden = false;
  $("preview-link").textContent = "Game save editor";
  $("preview-link").href = "/equipment";
}
const types = new Map(Object.entries({
  onehandsword: "One-Handed Sword", twohandsword: "Two-Handed Sword", assaultrifle: "Rifle",
  bow: "Bow", basket: "Basket", staff: "Staff", gauntlet: "Gauntlet",
  claw: "Claw", shield: "Shield", accessory: "Accessory",
}));
const typeName = key => types.get(key) || key || "Other equipment";
const ribbonLabels = {
  "book-complete": "Book complete", exclusive: "Exclusive weapon", "exclusive-collab": "Exclusive collaboration weapon",
  engraved: "Engraved", "engraved-max": "Maximum engraving bonus", "engraved-collab": "Engraved collaboration weapon",
};
const params = location.hash || location.search ? new URLSearchParams(location.hash.slice(1)) : listFilters();
// Old necklace bookmarks carry the inventory copy ID as a bare fragment.
const initialSearch = new URLSearchParams(location.search).get("q");
if (initialSearch && /^#\d+$/.test(location.hash)) {
  params.set("id", location.hash.slice(1));
}
restoreChoice($("hidden-filter"), params.get("ownership"));
let pageSize = 24;
const collator = new Intl.Collator("en", {numeric: true, sensitivity: "base"});
let items = [], hammers = [], visible = [], page = 0, hasIcons = false, saving = false;
let hiddenGear = [];
let kind = params.get("type") || "all", selected = Number(params.get("id")) || null;
$("search").value = params.get("q") || initialSearch || "";
if (["rating", "name", "id"].includes(params.get("sort"))) $("sort").value = params.get("sort");

function art(item, className) {
  const wrap = el("span", className);
  const fallback = el("span", "fallback", item.name.split(/\s+/u).slice(0, 2).map(w => w[0]).join("").toUpperCase());
  wrap.append(fallback);
  if (hasIcons) {
    const visual = item.appearance || item.spec;
    const path = typeof visual === "string" ? "/weapon-sprite/" : "/icon/";
    const img = image(path + encodeURIComponent(visual) + ".png");
    img.hidden = true;
    img.onload = () => {
      if (types.has(item.kind) || item.kind === "custom") sizeItemSprite(img);
      fallback.hidden = true;
      img.hidden = false;
    };
    img.onerror = () => img.remove();
    wrap.append(img);
  }
  return wrap;
}
function note(text = "", error = false) {
  notify(text, error);
  $("message").hidden = !text;
  $("message").textContent = text;
  $("message").classList.toggle("error", error);
}
function updateUrl() {
  const query = new URLSearchParams();
  if (selected) query.set("id", selected);
  if (kind !== "all") query.set("type", kind);
  if ($("search").value) query.set("q", $("search").value);
  if ($("sort").value !== "level") query.set("sort", $("sort").value);
  if (kind === "hidden" && $("hidden-filter").value !== "all") query.set("ownership", $("hidden-filter").value);
  rememberFilters(query);
  history.replaceState(null, "", location.pathname + (query.size ? "#" + query : ""));
}
async function applyType(value) {
  if (value !== kind && !await confirmDiscard()) {
    $("mobile-types").value = kind;
    return;
  }
  if ((kind === "enhance") !== (value === "enhance")) $("search").value = "";
  if ((kind === "hidden") !== (value === "hidden")) {
    $("search").value = "";
    $("hidden-filter").value = "all";
  }
  kind = value;
  note();
  filter();
}
function drawTypes() {
  const counts = new Map();
  for (const item of items) counts.set(item.kind, (counts.get(item.kind) || 0) + 1);
  const keys = ["all", ...Array.from(types.keys()).filter(key => counts.has(key)),
    ...Array.from(counts.keys()).filter(key => !types.has(key))];
  const filters = keys.map(key => ({
    key, name: key === "all" ? "All types" : typeName(key),
    count: key === "all" ? items.length : counts.get(key),
    iconUrl: "/type-icon/" + (types.has(key) ? key : "all") + ".png",
  }));
  if (hiddenGear.length) {
    const owned = new Set(hiddenGear.filter(row => !row.missing).map(row => row.spec));
    filters.splice(1, 0, {
      key: "hidden", name: "Hidden Equipment", count: owned.size + "/" + listing.hiddenEquipment.length,
      iconUrl: "/type-icon/equipment.png",
    });
  }
  if (!preview) filters.splice(1, 0, {
    key: "custom", name: "Custom Weapons", count: items.filter(item => item.appearance).length,
    iconUrl: "/type-icon/equipcostume.png",
  });
  if (!preview) filters.push({
    key: "enhance", name: "Enhance", count: hammers.length,
    iconUrl: hammers.length && hasIcons ? "/icon/" + hammers[0].spec + ".png" : null,
  });
  if (!filters.some(f => f.key === kind)) kind = "all";
  renderTypeFilters($("types"), $("mobile-types"), filters);
}
function stars(item) {
  return item.stars >= 1 && item.stars <= 6 ? "★".repeat(item.stars) : "";
}
function decorateEquipment(square, item) {
  const labels = [];
  const color = equipmentColor(item);
  if (item.exclusiveHero) {
    const label = "Exclusive to " + (item.exclusiveHeroName || "hero #" + item.exclusiveHero);
    const face = image("/hero-face/" + item.exclusiveHero + ".png");
    face.className = "exclusive-portrait";
    face.alt = label;
    face.title = label;
    face.onerror = () => face.remove();
    square.append(face);
    labels.push(label);
  }
  if (types.has(item.kind) && color) square.dataset.equipmentColor = color;
  else delete square.dataset.equipmentColor;
  if (item.ribbons?.length) {
    const strip = el("span", "equipment-ribbons");
    for (const key of item.ribbons) {
      const icon = image("/type-icon/" + key + ".png");
      icon.alt = ribbonLabels[key] || key;
      icon.title = icon.alt;
      icon.onerror = () => icon.remove();
      strip.append(icon);
      labels.push(icon.alt);
    }
    square.append(strip);
  }
  return labels.join(" · ");
}
function tile(item, pressed, idLabel) {
  const button = inventoryTile({ ...item, idLabel, art: art(item, "tile-art"), selected: pressed,
    quantity: item.kind === "enhance" ? quantityFormat.format(item.amount) : null });
  button.dataset.grade = item.grade ?? "";
  const markers = decorateEquipment(button, item);
  if (item.appearance) button.querySelector(".tile-header").prepend(el("span","custom-mark","✦"));
  if (item.missing) {
    button.classList.add("missing");
    button.querySelector(".tile-header").prepend(el("span", "", "+"));
    button.title = item.name + " · Missing · Catalog #" + item.spec;
    button.setAttribute("aria-label", button.title);
  }
  if (markers) {
    button.title += " · " + markers;
    button.setAttribute("aria-label", button.title);
  }
  return button;
}
function fact(label, value) {
  const row = el("div", "fact");
  row.append(el("dt", "", label), el("dd", "", value));
  return row;
}
function drawEquipmentArt(target, item) {
  target.replaceChildren(...art(item, "").childNodes);
  target.title = decorateEquipment(target, item);
}
function drawDetails() {
  const item = visible.find(row => row.id === selected);
  const hidden = kind === "hidden";
  $("detail").hidden = !item; $("placeholder").hidden = !!item;
  $("copy-id").textContent = item && !item.missing ? "#" + item.id : "";
  const enhance = kind === "enhance";
  deletion?.show(item && !enhance && !hidden);
  protection?.select(enhance || hidden ? null : item);
  $("details-heading").textContent = enhance ? "Hammer details" : "Equipment details";
  $("collection-heading").textContent = hidden ? "Hidden Equipment" : enhance ? "Enhance" : kind === "custom" ? "Custom Weapons" : "Equipment";
  $("hidden-filter").hidden = !hidden;
  $("equipment-remove-all").hidden = preview || (!hidden && kind !== "custom");
  if (!preview && (hidden || kind === "custom")) collectionAccess();
  $("hidden-actions").hidden = !hidden || !item;
  $("open-equipment-catalog").hidden = preview || hidden || kind === "custom";
  $("open-custom").hidden = preview || enhance || hidden;
  $("empty").textContent = kind === "custom" && !items.some(row => row.appearance)
    ? "Choose Custom weapon to make a copy with a new appearance."
    : enhance ? "No owned hammers match these filters." : "No equipment matches these filters.";
  $("placeholder").querySelector("p").textContent = enhance ? "Select a hammer to see its quantity." : "Select equipment to see its details.";
  $("tiles").setAttribute("aria-label", enhance ? "Owned hammer stacks" : "Equipment copies");
  $("preview-link").hidden = enhance || hidden;
  editor?.select(enhance || hidden ? null : item);
  hammerEditor?.select(enhance ? item : null);
  if (!item) return;
  drawEquipmentArt($("hero-art"), item);
  $("hero-stars").textContent = stars(item);
  $("hero-stars").setAttribute("aria-label", item.stars ? item.stars + " stars" : "Star rating unavailable");
  $("detail-type").textContent = enhance ? item.rarityName : typeName(item.kind);
  $("detail-level").textContent = item.level != null ? "Lv. " + item.level : "";
  $("detail-name").textContent = item.name;
  if (hidden) {
    $("facts").replaceChildren(fact("Catalog ID", item.spec),
      fact("Status", item.missing ? "Missing" : item.equipped ? "Equipped" : "Owned"));
    for (const [stat, value] of Object.entries(item.stats)) {
      $("facts").append(fact("Base " + stat.replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase(), value.toLocaleString("en")));
    }
    if (item.skill) {
      const skill = fact("Skill", item.skill.split(":").pop().replace(/([a-z])([A-Z])/g, "$1 $2"));
      skill.classList.add("skill");
      $("facts").append(skill);
    }
    if (item.locked) $("facts").append(fact("Protection", "Locked"));
    if (item.training) $("facts").append(fact("Training room", "In session"));
    $("hidden-action").textContent = item.missing ? "Add to inventory" : "Remove copy";
    $("hidden-action").classList.toggle("remove", !item.missing);
    return;
  }
  if (enhance) {
    $("facts").replaceChildren(fact("Catalog ID", item.spec), fact("Owned", quantityFormat.format(item.amount)),
      fact("Protection", item.locked ? "Locked" : "Unlocked"));
    if (item.enhanceExp != null) $("facts").append(fact("EXP per hammer", quantityFormat.format(item.enhanceExp)));
    return;
  }
  $("facts").replaceChildren(
    fact("Catalog ID", item.spec), ...(showLimitBreakFact(item) ? [fact("Limit breaks", item.breaks)] : []),
    fact("Equipped", item.equipped ? "Yes" : "No"),
    fact("Protection", item.locked ? "Locked" : "Unlocked"),
  );
  if (preview && item.original !== item.locked) $("facts").append(fact("Original protection", item.original ? "Locked" : "Unlocked"));
  if (item.training) $("facts").append(fact("Training room", "In session"));
  if (item.appearance) $("facts").append(fact("Custom appearance",
    typeof item.appearance === "string" ? item.appearance : "#" + item.appearance));
  $("lock").textContent = item.locked ? "Unlock in preview" : "Lock in preview";
  $("lock").hidden = !preview;
  $("lock").disabled = saving;
  if (!preview) $("preview-link").href="/equipment/preview#id=" + item.id;
}
function draw() {
  const start = page * pageSize;
  const pageRows = visible.slice(start, start + pageSize);
  $("tiles").replaceChildren(...pageRows.map(item => tile(item, item.id === selected)));
  bulk?.page(pageRows, kind !== "enhance" && kind !== "hidden");
  $("empty").hidden = !!visible.length;
  $("range").textContent = visible.length
    ? (start + 1) + "–" + Math.min(start + pageSize, visible.length) + " of " + visible.length + " items"
    : "0 items";
  $("previous").disabled = page === 0; $("next").disabled = start + pageSize >= visible.length;
  selectTypeFilter($("types"), $("mobile-types"), kind);
  drawDetails(); updateUrl();
}
async function filter(fromSearch = false) {
  const search = $("search").value.trim().toLowerCase().replace(/^#(?=\d)/, "");
  const order = $("sort").value;
  const hidden = kind === "hidden";
  $("sort").querySelector('[value="level"]').textContent = hidden ? "Catalog ID" : "Level";
  $("sort").querySelector('[value="id"]').hidden = hidden;
  if (hidden && order === "id") $("sort").value = "level";
  const ownership = $("hidden-filter").value;
  const inventory = hidden ? hiddenGear : kind === "enhance" ? hammers : items;
  const matches = inventory.filter(item => (hidden ? ownership === "all" || ownership === (item.missing ? "missing" : "owned")
    : kind === "custom" ? item.appearance : kind === "all" || item.kind === kind) && (!search ||
    [item.name, item.key, typeName(item.kind), item.rarityName, item.level, item.id, item.spec].join(" ").toLowerCase().includes(search)));
  if (fromSearch && !matches.some(row => row.id === selected) && !await confirmDiscard()) {
    $("search").value = new URLSearchParams(location.hash.slice(1)).get("q") || "";
    return;
  }
  visible = matches;
  visible.sort((a, b) => {
    if (hidden && (order === "level" || order === "id")) return a.spec - b.spec;
    if (order === "name") return collator.compare(a.name, b.name) || a.id - b.id;
    if (order === "id") return a.id - b.id;
    const levels = (b.level ?? -1) - (a.level ?? -1), ratings = (b.stars ?? -1) - (a.stars ?? -1);
    return (order === "level" ? levels || ratings : ratings || levels) || (b.grade ?? -1) - (a.grade ?? -1) || a.id - b.id;
  });
  const index = visible.findIndex(row => row.id === selected);
  if (index < 0) selected = visible[0]?.id ?? null;
  page = Math.floor(Math.max(0, index) / pageSize);
  draw();
}
async function load() {
  const res = await fetch(preview ? "/api/inventory" : "/api/game/equipment", {cache: "no-store"});
  if (!res.ok) throw new Error("Could not load the equipment inventory.");
  const data = await res.json();
  listing = data;
  bulk?.reset();
  hasIcons = data.hasIcons;
  if (!preview) $("open-equipment-catalog").disabled = false;
  items = preview ? data.rows.filter(item => item.group === "Equipment") : data.rows;
  hammers = data.hammers ?? [];
  // Missing variants have no copy ID. Use a negative selection key only in the grid.
  hiddenGear = (data.hiddenEquipment ?? []).flatMap(entry => {
    const copies = items.filter(row => row.spec === entry.spec);
    return copies.length ? copies.map(row => ({...entry, ...row}))
      : [{...entry, id: -entry.spec, missing: true}];
  });
  editor?.load(data);
  drawTypes(); filter();
}
async function paginate(delta) {
  if (!await confirmDiscard()) return;
  page += delta;
  selected = visible[page * pageSize]?.id ?? null;
  note(); draw();
}
function collectionCopies() {
  if (kind === "custom") return items.filter(row => row.appearance);
  if (kind === "hidden") return hiddenGear.filter(row => !row.missing);
  return [];
}
function collectionAccess() {
  const count = collectionCopies().length;
  $("equipment-remove-all").textContent = "Remove all (" + count + ")";
  $("equipment-remove-all").disabled = !writable || saving || !count;
  if (kind !== "hidden") return;
  const item = visible.find(row => row.id === selected);
  const full = item?.missing && !listing.spaceAvailable;
  $("hidden-capacity").hidden = !full;
  $("hidden-action").disabled = !writable || saving || !item || full;
}
$("hidden-filter").onchange = () => { note(); filter(); };
$("equipment-remove-all").onclick = async () => {
  if (preview || !writable || saving) return;
  const copies = collectionCopies().map(({id, spec}) => ({id, spec}));
  if (!copies.length) return;
  const custom = kind === "custom";
  const section = custom ? "Custom Weapons" : "Hidden Equipment";
  const count = copies.length + (copies.length === 1 ? " copy" : " copies");
  const kept = custom ? "Your original weapons and Hidden Equipment will stay in your inventory."
    : "Regular equipment will stay in your inventory.";
  if (!await confirmAction("Remove all · " + section, "Permanently remove " + count + " from " + section + "?\n\n" +
    "This includes locked copies and those hidden by filters. " +
    "They will be unequipped from heroes, presets, Colosseum defenses and the Training Room.\n\n" +
    kept + " This cannot be undone.", "Remove all", true)) return;
  updateCollection("/" + kind + "/remove-all", {copies}, () => null, count + " removed from " + section + ".");
};
$("hidden-action").onclick = async () => {
  const item = visible.find(row => row.id === selected);
  if (kind !== "hidden" || !item || !writable || saving) return;
  const title = item.name + " (" + stars(item) + " · #" + item.spec + ")";
  const prompt = item.missing
    ? "Add " + title + " to your local save? This experimental item may cause errors in game."
    : "Permanently remove " + title + ", copy #" + item.id + "? This unlocks and unequips it, clears its presets and releases it from training. No rewards are granted.";
  if (!await confirmAction("Hidden Equipment", prompt, item.missing ? "Add" : "Remove", !item.missing)) return;
  const body = {spec: item.spec};
  if (!item.missing) body.id = item.id;
  updateCollection(item.missing ? "/hidden/add" : "/force-delete", body,
    result => item.missing ? result.id : -item.spec,
    item.name + (item.missing ? " added to inventory." : " removed."));
};
async function updateCollection(path, body, nextId, message) {
  saving = true;
  $("workspace").inert = true;
  collectionAccess();
  body.version = listing.inventoryVersion;
  try {
    const res = await fetch(equipmentApi + path, {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
    });
    const result = await res.json();
    if (res.status === 423) editor.lock();
    if (res.status === 409) await load();
    if (!res.ok) throw new Error(result.error || "Could not update equipment.");
    selected = nextId(result);
    try { await load(); note(message); }
    catch { note(message + " Reload to refresh the inventory.", true); }
  } catch (error) { note(error.message, true); }
  finally { saving = false; $("workspace").inert = false; collectionAccess(); }
}
if (!preview) {
  $("open-custom").onclick = async () => {
    try {
      const { customWeapons } = await import("/custom-weapons.js");
      creator ??= customWeapons(types, tile, drawEquipmentArt, async id => {
        selected = id;
        kind = "custom";
        $("search").value = "";
        await load();
        note("Custom copy #" + id + " created. Unequip any weapon costume to see its appearance.");
      }, load);
      await creator.open(listing, selected, writable);
    } catch (error) { note(error.message, true); }
  };
  const opener = $("open-equipment-catalog");
  opener.hidden = false;
  opener.onclick = async () => {
    try {
      const { equipmentCatalog } = await import("/equipment-add.js");
      grantDialog ??= equipmentCatalog(types, tile, drawEquipmentArt, async (id, item) => {
        selected = id;
        kind = item.kind;
        $("search").value = "";
        try {
          await load();
          note(item.name + " added to inventory. Copy #" + id + " is selected.");
        } catch {
          note(item.name + " was added as copy #" + id + ". Reload Equipment to see it.", true);
        }
      });
      grantDialog.open(kind, writable);
    } catch {
      note("Could not open the equipment catalog. Reload the dashboard and try again.", true);
    }
  };
}
$("previous").onclick = () => paginate(-1);
$("next").onclick = () => paginate(1);
$("search").oninput = () => { note(); filter(true); };
$("sort").onchange = () => { note(); filter(); };
window.addEventListener("hashchange", () => {
  const query = new URLSearchParams(location.hash.slice(1));
  selected = Number(query.get("id")) || null;
  kind = query.get("type") || "all";
  $("hidden-filter").value = "all";
  restoreChoice($("hidden-filter"), query.get("ownership"));
  $("search").value = query.get("q") || "";
  $("sort").value = ["rating","name","id"].includes(query.get("sort")) ? query.get("sort") : "level";
  if (items.length || hammers.length) { drawTypes(); filter(); }
});
$("types").onclick = e => {
  const btn = e.target.closest("button[data-type]");
  if (btn) applyType(btn.dataset.type);
};
$("mobile-types").onchange = e => applyType(e.target.value);
$("tiles").onclick = async e => {
  const btn = e.target.closest("button[data-id]");
  if (!btn || bulk?.toggle(Number(btn.dataset.id))) return;
  if (selected !== Number(btn.dataset.id) && !await confirmDiscard()) return;
  selected = Number(btn.dataset.id);
  for (const other of $("tiles").children) other.setAttribute("aria-pressed", String(other === btn));
  note(); drawDetails(); updateUrl();
  if (matchMedia("(max-width:680px)").matches) document.querySelector(".inspector").scrollIntoView({block: "start"});
};
$("lock").onclick = async () => {
  if (saving) return;
  const item = visible.find(row => row.id === selected);
  if (!item) return;
  saving = true; $("lock").disabled = true;
  try {
    const res = await fetch("/api/lock", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({id: item.id, locked: !item.locked, revision: listing.revision})});
    const result = await res.json();
    if (res.status === 409) await load();
    if (!res.ok) throw new Error(result.error || "Could not change protection.");
    await load();
    note("Copy #" + item.id + (item.locked ? " unlocked" : " locked") + " in the preview.");
  } catch (error) { note(error.message, true); }
  finally { saving = false; $("lock").disabled = false; }
};
$("end").onclick = async () => {
  if (!await confirmAction("End preview", "Close this preview and discard its temporary changes?", "End preview", true)) return;
  try {
    const res = await fetch("/api/preview/close", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"});
    if (!res.ok) throw new Error("Could not close the preview.");
    location.assign("/equipment");
  } catch (error) { note(error.message, true); }
};
watchGridPageSize($("tiles"), size => {
  pageSize = size;
  if (!visible.length) return;
  page = Math.floor(Math.max(0, visible.findIndex(row => row.id === selected)) / size);
  draw();
});
withLoading("tiles", load()).catch(error => note(error.message, true));
