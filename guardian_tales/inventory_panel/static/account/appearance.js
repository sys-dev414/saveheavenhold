import { $, el, image } from "/inventory-dom.js";

const noFrame = {id: null, name: "No frame", owned: true};
const grid = $("look-grid"), search = $("look-search"), missing = $("look-missing");
const tabs = document.querySelectorAll("#appearance [data-kind]");

function artwork(url, className) {
  const img = image(url);
  img.className = className;
  img.onerror = () => img.replaceWith(el("span", "look-fallback", "?"));
  return img;
}

export function profileAppearance(onChange) {
  let data, selected, kind = "frames", frame;
  const badges = new Set();

  function portrait(id) {
    const box = el("span", "look-portrait");
    if (data.portrait) box.append(artwork("/hero-face/" + data.portrait + ".png", "look-face"));
    if (id) box.append(artwork("/icon/" + id + ".png", "look-border"));
    return box;
  }

  function count() {
    return data ? Number(frame !== data.frame) + badges.size : 0;
  }

  function edits() {
    const result = {};
    if (frame !== data.frame) result.frame = frame;
    if (badges.size) result.badges = [...badges];
    return result;
  }

  function frameName(id) {
    return id ? data.frames.find(item => item.id === id)?.name || "Frame #" + id : noFrame.name;
  }

  function pending(item) {
    return kind === "frames" ? item.id === frame && frame !== data.frame : badges.has(item.id);
  }

  function preview() {
    const isFrame = kind === "frames";
    const item = selected;
    const queued = item && pending(item);
    const active = isFrame && item && item.id === data.frame;
    const action = $("look-select");
    action.hidden = !item || (isFrame ? active && frame === data.frame : item.owned);
    action.textContent = queued || active ? "Undo selection" : !isFrame ? "Add badge"
      : !item?.id ? "Clear frame" : item.owned ? "Use frame" : "Add & equip";
    $("look-art").replaceChildren();
    if (item) $("look-art").append(isFrame ? portrait(item.id) : artwork("/icon/" + item.id + ".png", "look-badge"));
    $("look-name").textContent = item?.name || "No selection";
    const state = queued ? "Pending" : active ? "Equipped" : item?.owned ? "Owned" : "Missing";
    $("look-state").textContent = item ? [state, item.id && "#" + item.id].filter(Boolean).join(" · ") : "";
    $("look-note").textContent = !item ? "" : item.experimental
      ? "Experimental · China exclusive. Global may show a placeholder name or display it incorrectly."
      : !isFrame ? "Choose your active badge in the in-game profile. The selection is saved on your device."
      : !item.owned ? "Apply to add this frame to your inventory and equip it." : "";
    $("look-note").classList.toggle("experimental", !!item?.experimental);
    for (const tile of grid.children) {
      tile.setAttribute("aria-pressed", String(tile.dataset.id === String(item?.id)));
    }
  }

  function draw() {
    const query = search.value.trim().toLowerCase().replace(/^#/, "");
    const isFrame = kind === "frames";
    const list = isFrame ? [noFrame, ...data.frames] : data.badges;
    const visible = list.filter(item => (!missing.checked || !item.owned)
      && (item.name.toLowerCase().includes(query) || (item.id && String(item.id).includes(query))));
    if (!visible.includes(selected)) {
      selected = (isFrame && visible.find(item => item.id === frame)) || visible[0];
    }
    const position = grid.scrollTop;
    grid.replaceChildren(...visible.map(item => {
      const tile = el("button", "look-tile");
      tile.type = "button";
      tile.dataset.id = item.id;
      const active = isFrame && item.id === data.frame;
      const state = pending(item) ? "Pending" : active ? "Equipped" : item.owned ? "Owned" : "Missing";
      tile.title = [item.name, state, item.id && "#" + item.id].filter(Boolean).join(" · ");
      tile.setAttribute("aria-label", tile.title);
      tile.append(item.id ? artwork("/icon/" + item.id + ".png", "look-icon") : el("span", "look-none", "None"));
      if (item.experimental) tile.append(el("span", "look-cn", "CN"));
      if (pending(item) || active || !item.owned) {
        tile.append(el("span", "look-mark " + state.toLowerCase(), pending(item) ? "✓" : active ? "E" : "+"));
      }
      tile.onclick = () => { selected = item; preview(); };
      return tile;
    }));
    grid.scrollTop = position;
    $("look-empty").hidden = visible.length > 0;
    preview();
    const changes = [];
    if (frame !== data.frame) changes.push(frameName(frame));
    for (const badge of data.badges) if (badges.has(badge.id)) changes.push(badge.name);
    $("look-pending").hidden = !changes.length;
    $("look-pending").querySelector("span").textContent = "Pending · " + changes.join(" · ");
  }

  function reset() {
    frame = data.frame;
    badges.clear();
    selected = null;
    draw();
  }

  function render(value) {
    data = value;
    $("appearance").hidden = !data || !(data.frames.length + data.badges.length);
    if ($("appearance").hidden) return;
    $("profile-thumb").replaceChildren(portrait(data.frame));
    $("current-look").textContent = frameName(data.frame);
    const owned = items => items.filter(item => item.owned).length + "/" + items.length;
    $("look-counts").textContent = owned(data.frames) + " frames · " + owned(data.badges) + " badges";
    reset();
  }

  for (const tab of tabs) tab.onclick = () => {
    kind = tab.dataset.kind;
    for (const button of tabs) button.setAttribute("aria-pressed", String(button === tab));
    selected = null;
    search.value = "";
    missing.checked = false;
    grid.scrollTop = 0;
    draw();
  };
  search.oninput = missing.onchange = () => { grid.scrollTop = 0; draw(); };
  search.onkeydown = event => { if (event.key === "Enter") event.preventDefault(); };
  $("look-select").onclick = () => {
    if (!selected) return;
    if (kind === "frames") frame = pending(selected) ? data.frame : selected.id;
    else if (pending(selected)) badges.delete(selected.id);
    else badges.add(selected.id);
    draw();
    onChange();
  };
  $("look-undo").onclick = () => { reset(); onChange(); };
  return {render, count, edits};
}
