import { confirmAction, notify, setPending } from "/panel.js";
import { $, el } from "/inventory-dom.js";

const endpoint = "/api/game/mastery/collections";
const sources = {
  HeroCollection: ["Hero Collection", "Hero knowledge", "warrior"],
  ItemCollection: ["Item Collection", "Weapons & costumes", "equipment"],
};
const icons = {ATK: "⚔", HP: "♥", DEF: "⛨"};
const percent = value => value == null ? "—" : (value / 10).toFixed(1) + "%";

function read(input, max) {
  const text = input.value.trim().replace(",", ".");
  if (!/^(?:\d+|\d*\.\d)$/.test(text)) return null;
  const value = Math.round(Number(text) * 10);
  return value <= max ? value : null;
}

export function createEditor(json, writable, access) {
  const form = $("bonuses"), apply = $("bonus-apply"), reload = $("bonus-reload");
  const tab = document.querySelector('[aria-controls="collection-editor"]');
  const fields = [], outputs = {};
  let data, busy = false, stale = false, dirty = false;

  function group(key) {
    const [title, subtitle, icon] = sources[key];
    const panel = el("section", "bonus-panel"), header = el("header");
    const art = el("img"), text = el("div"), reset = el("button", "secondary-action", "Restore");
    art.alt = "";
    art.onerror = () => { art.hidden = true; };
    art.src = "/type-icon/" + icon + ".png";
    text.append(el("h2", "", title), el("p", "", subtitle));
    reset.type = "button";
    reset.setAttribute("aria-label", "Restore " + title);
    reset.onclick = () => fill(key);
    header.append(art, text, reset);
    const labels = el("div", "bonus-row bonus-labels");
    for (const name of ["Stat", "Original", "Extra", "Total"]) labels.append(el("span", "", name));
    panel.append(header, labels);
    for (const [stat, glyph] of Object.entries(icons)) {
      const row = el("div", "bonus-row"), label = el("label"), symbol = el("span", "skill-icon", glyph);
      symbol.setAttribute("aria-hidden", "true");
      label.append(symbol, stat);
      const base = el("span"), box = el("div", "bonus-input"), input = el("input"), total = el("strong");
      label.htmlFor = input.id = key + "-" + stat;
      input.inputMode = "decimal";
      input.autocomplete = "off";
      input.setAttribute("aria-label", title + " extra " + stat + " (%)");
      input.oninput = update;
      box.append("+", input, "%");
      row.append(label, base, box, total);
      panel.append(row);
      fields.push({key, stat, base, input, total, reset});
    }
    return panel;
  }

  function fill(key, saved = false) {
    for (const f of fields) {
      if (key && key !== f.key) continue;
      const current = data.groups[f.key][f.stat];
      f.base.textContent = percent(current.base);
      f.input.value = saved ? String(current.extra / 10) : "0";
    }
    update();
  }

  function update() {
    if (!data) return;
    const totals = {ATK: 0, HP: 0, DEF: 0}, changes = [], extras = {};
    let invalid = false;
    for (const f of fields) {
      const {key, stat, input} = f, {base, extra} = data.groups[key][stat];
      const value = read(input, data.maxExtra);
      if (!extras[key]) {
        extras[key] = {};
        f.reset.disabled = true;
      }
      extras[key][stat] = value;
      if (value !== 0) f.reset.disabled = false;
      invalid ||= value === null;
      input.setAttribute("aria-invalid", String(value === null));
      input.classList.toggle("modified", value !== extra);
      f.total.textContent = percent(value === null ? null : base + value);
      totals[stat] = totals[stat] == null || value === null ? null : totals[stat] + base + value;
      if (value !== extra) changes.push(sources[key][0] + " · " + stat + "   " +
        percent(base + extra) + " → " + f.total.textContent);
    }
    for (const stat in totals) outputs[stat].textContent = percent(totals[stat]);
    dirty = changes.length > 0;
    setPending("Collection bonuses", dirty);
    tab.classList.toggle("pending", dirty);
    $("bonus-review").textContent = invalid ? "Use 0–100 with up to one decimal place." :
      dirty ? changes.length + (changes.length === 1 ? " pending change" : " pending changes") :
      fields.some(f => data.groups[f.key][f.stat].extra) ? "Custom bonuses active" : "Original bonuses active";
    $("bonus-review").classList.toggle("attention", invalid || dirty);
    $("bonus-discard").disabled = !dirty;
    $("bonus-restore").disabled = fields.every(f => f.reset.disabled);
    apply.disabled = !dirty || invalid || stale || busy || !writable();
    return {changes, extras};
  }

  function failure(error) {
    stale = true;
    $("bonus-status").textContent = error.message;
    $("bonus-status").hidden = reload.hidden = false;
    if (error.status === 423) access(false);
    notify(error.message, true);
  }

  async function load() {
    if (busy || (dirty && !await confirmAction("Reload bonuses", "Discard pending collection edits?", "Reload", true))) return;
    busy = form.inert = true;
    reload.disabled = true;
    try {
      data = await json(endpoint);
      stale = false;
      $("bonus-status").hidden = reload.hidden = true;
      fill(null, true);
      form.hidden = false;
      access(data.writable);
    } catch (error) {
      failure(error);
    } finally {
      busy = form.inert = reload.disabled = false;
      update();
    }
  }

  form.onkeydown = event => {
    if (event.key === "Enter" && event.target.tagName === "INPUT") event.preventDefault();
  };
  form.onsubmit = async event => {
    event.preventDefault();
    const {changes, extras} = update();
    if (apply.disabled) return;
    if (!await confirmAction("Apply collection bonuses", changes.join("\n"), "Apply bonuses")) return;
    if (apply.disabled) return;
    busy = form.inert = true;
    try {
      data = await json(endpoint, JSON.stringify({version: data.version, extras}));
      fill(null, true);
      notify("Collection bonuses saved.");
    } catch (error) {
      if (error.status === 423) access(false);
      if (error.status === 409) failure(error);
      else notify(error.message, true);
    } finally {
      busy = form.inert = false;
      update();
    }
  };
  for (const key of Object.keys(sources)) $("bonus-groups").append(group(key));
  for (const stat in icons) {
    const tile = el("div");
    outputs[stat] = el("strong");
    tile.append(stat, outputs[stat]);
    $("bonus-totals").append(tile);
  }
  $("bonus-restore").onclick = () => fill();
  $("bonus-discard").onclick = () => fill(null, true);
  reload.onclick = load;
  load();
  return {updateAccess: update};
}
