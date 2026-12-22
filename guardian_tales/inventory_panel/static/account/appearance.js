import { listFilters, rememberFilters } from "/panel.js";
import { $, el } from "/inventory-dom.js";

const noFrame = {id: null, name: "No frame", owned: true};
const grid = $("look-grid"), search = $("look-search"), missing = $("look-missing");
const tabs = document.querySelectorAll("#appearance [data-kind]");

function artwork(url, className, lazy = false) {
  const img = el("img", className);
  img.alt = "";
  img.decoding = "async";
  if (lazy) img.loading = "lazy";
  img.src = url;
  img.onerror = () => img.replaceWith(el("span", "look-fallback", "?"));
  return img;
}

export function profileAppearance(onChange) {
  let data, selected, kind = "portraits", frame, hero, savedHero;
  const badges = new Set();

  function face(item) {
    return "/profile-face/" + item.spec + ".png";
  }

  function portrait(id, subject = hero) {
    const box = el("span", "look-portrait");
    if (subject) box.append(artwork(face(subject), "look-face"));
    else if (data.portrait) box.append(artwork("/hero-face/" + data.portrait + ".png", "look-face"));
    if (id) box.append(artwork("/icon/" + id + ".png", "look-border"));
    return box;
  }

  function changes() {
    const rows = [];
    if (!data) return rows;
    if (hero !== savedHero) rows.push({label: "Portrait", before: savedHero?.name || "Default", after: hero.name});
    if (frame !== data.frame) {
      const missing = data.frames.find(item => item.id === frame)?.owned === false;
      rows.push({label: missing ? "Frame · Add & equip" : "Frame", before: frameName(data.frame), after: frameName(frame)});
    }
    for (const badge of data.badges) {
      if (badges.has(badge.id)) rows.push({label: badge.name + " · Badge", before: "Missing", after: "Owned"});
    }
    return rows;
  }

  function edits() {
    const result = {};
    if (hero !== savedHero) result.representative = hero.id;
    if (frame !== data.frame) result.frame = frame;
    if (badges.size) result.badges = [...badges];
    return result;
  }

  function frameName(id) {
    return id ? data.frames.find(item => item.id === id)?.name || "Frame #" + id : noFrame.name;
  }

  function active(item) {
    return kind === "portraits" ? item.id === data.representative : kind === "frames" && item.id === data.frame;
  }

  function pending(item) {
    if (kind === "badges") return badges.has(item.id);
    return !active(item) && (kind === "frames" ? item.id === frame : item === hero);
  }

  function state(item) {
    if (pending(item)) return "Pending";
    if (active(item)) return "Equipped";
    return item.owned ? "Owned" : "Missing";
  }

  function description(item) {
    return [state(item), item.id && "#" + item.id].filter(Boolean).join(" · ");
  }

  function preview() {
    const isHero = kind === "portraits";
    const isBadge = kind === "badges";
    const item = selected;
    const action = $("look-select");
    const unchanged = isHero ? hero === savedHero : frame === data.frame;
    action.hidden = !item || (isBadge ? item.owned : active(item) && unchanged);
    $("look-art").replaceChildren();
    if (item) {
      action.textContent = pending(item) || active(item) ? "Undo selection" : isHero ? "Use portrait"
        : isBadge ? "Add badge" : !item.id ? "Clear frame" : item.owned ? "Use frame" : "Add & equip";
      const art = isHero ? portrait(frame, item) : isBadge ? artwork("/icon/" + item.id + ".png", "look-badge")
        : portrait(item.id);
      $("look-art").append(art);
    }
    $("look-name").textContent = item?.name || "No selection";
    $("look-state").textContent = item ? description(item) : "";
    $("look-note").textContent = !item ? "" : item.experimental
      ? "Experimental · China exclusive. Global may show a placeholder name or display it incorrectly."
      : isHero ? "Only heroes in your inventory are shown. Your party stays the same."
      : isBadge ? "Choose your active badge in the in-game profile. The selection is saved on your device."
      : !item.owned ? "Apply to add this frame to your inventory and equip it." : "";
    $("look-note").classList.toggle("experimental", !!item?.experimental);
    for (const tile of grid.children) {
      tile.setAttribute("aria-pressed", String(tile.dataset.id === String(item?.id)));
    }
  }

  function draw() {
    const query = search.value.trim().toLowerCase().replace(/^#/, "");
    const isHero = kind === "portraits";
    missing.parentElement.hidden = isHero;
    const list = kind === "frames" ? [noFrame, ...data.frames] : data[kind];
    const visible = list.filter(item => (isHero || !missing.checked || !item.owned)
      && (item.name.toLowerCase().includes(query) || (item.id && String(item.id).includes(query))));
    if (!visible.includes(selected)) {
      selected = (isHero && visible.includes(hero) && hero)
        || (kind === "frames" && visible.find(item => item.id === frame)) || visible[0];
    }
    const position = grid.scrollTop;
    grid.replaceChildren(...visible.map(item => {
      const tile = el("button", "look-tile");
      tile.type = "button";
      tile.dataset.id = item.id;
      tile.title = item.name + " · " + description(item);
      tile.setAttribute("aria-label", tile.title);
      if (isHero) tile.append(artwork(face(item), "look-hero", true));
      else tile.append(item.id ? artwork("/icon/" + item.id + ".png", "look-icon") : el("span", "look-none", "None"));
      if (item.experimental) tile.append(el("span", "look-cn", "CN"));
      if (pending(item) || active(item) || !item.owned) {
        tile.append(el("span", "look-mark " + state(item).toLowerCase(), pending(item) ? "✓" : active(item) ? "E" : "+"));
      }
      tile.onclick = () => { selected = item; preview(); };
      return tile;
    }));
    grid.scrollTop = position;
    $("look-empty").hidden = visible.length > 0;
    $("look-empty").textContent = isHero ? "No matching owned heroes." : "No matching designs.";
    preview();
    const changes = [];
    if (hero !== savedHero) changes.push(hero.name);
    if (frame !== data.frame) changes.push(frameName(frame));
    for (const badge of data.badges) if (badges.has(badge.id)) changes.push(badge.name);
    $("look-pending").hidden = !changes.length;
    $("look-pending").querySelector("span").textContent = "Pending · " + changes.join(" · ");
  }

  function reset() {
    hero = savedHero;
    frame = data?.frame;
    badges.clear();
    selected = null;
    if (!$("appearance").hidden) draw();
  }

  function render(value) {
    data = value;
    // Older running backends may still serve the original frames-only response.
    if (data) data.portraits ??= [];
    savedHero = data?.portraits.find(item => item.id === data.representative);
    $("appearance").hidden = !data || !(data.portraits.length + data.frames.length + data.badges.length);
    reset();
    $("banner-face").hidden = $("player-look").hidden = $("appearance").hidden;
    $("player-badges").hidden = true;
    if ($("appearance").hidden) return;
    $("profile-thumb").replaceChildren(portrait(data.frame, savedHero));
    $("current-look").textContent = [savedHero?.name, frameName(data.frame)].filter(Boolean).join(" · ");
    $("banner-face").replaceChildren(portrait(data.frame, savedHero));
    $("player-look").textContent = $("current-look").textContent;
    // The active badge is a device preference. Show a sample of the collection.
    const ownedBadges = data.badges.filter(item => item.owned);
    $("player-badges").hidden = !ownedBadges.length;
    $("badge-strip").replaceChildren(...ownedBadges.slice(0, 3).map(item => {
      const img = artwork("/icon/" + item.id + ".png", "badge-icon");
      img.title = img.alt = item.name;
      return img;
    }));
    $("badge-count").textContent = ownedBadges.length === 1 ? "1 badge owned" : ownedBadges.length + " badges owned";
    const owned = items => items.filter(item => item.owned).length + "/" + items.length;
    $("look-counts").textContent = data.portraits.length + " portraits · " + owned(data.frames) + " frames · " + owned(data.badges) + " badges";
  }

  function restoreFilters() {
    const saved = listFilters(kind);
    search.value = saved.get("q") || "";
    missing.checked = saved.get("missing") === "true";
  }
  restoreFilters();
  for (const tab of tabs) tab.onclick = () => {
    kind = tab.dataset.kind;
    for (const button of tabs) button.setAttribute("aria-pressed", String(button === tab));
    selected = null;
    restoreFilters();
    grid.scrollTop = 0;
    draw();
  };
  search.oninput = missing.onchange = () => {
    rememberFilters({q: search.value, missing: missing.checked}, kind);
    grid.scrollTop = 0;
    draw();
  };
  search.onkeydown = event => { if (event.key === "Enter") event.preventDefault(); };
  $("look-select").onclick = () => {
    if (!selected) return;
    if (kind === "portraits") hero = pending(selected) ? savedHero : selected;
    else if (kind === "frames") frame = pending(selected) ? data.frame : selected.id;
    else if (pending(selected)) badges.delete(selected.id);
    else badges.add(selected.id);
    draw();
    onChange();
  };
  $("look-undo").onclick = () => { reset(); onChange(); };
  return {render, changes, edits};
}
