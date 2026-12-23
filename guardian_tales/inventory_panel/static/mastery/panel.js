import { confirmAction, setPending, notify, withLoading } from "/panel.js";
import { $, el, readOnlyMessage } from "/inventory-dom.js";

const api = "/api/game/mastery";
const number = new Intl.NumberFormat("en-GB");
const fields = new Map(), groups = new Map();
let collections;
let costs, available;
let state, writable = false, busy = false, stale = false;
let previewBody, timer, generation = 0, statusRequest = 0;

function show(id, text = "") {
  if (id === "message" || id === "issue") notify(text, id === "issue");
  $(id).textContent = text;
  $(id).hidden = !text;
}

function buttons() {
  $("apply").disabled = busy || stale || !writable || !previewBody;
}

function access(allowed, reason = readOnlyMessage) {
  writable = allowed === true;
  show("access", writable ? "" : reason);
  buttons();
  collections?.updateAccess();
}

async function checkAccess() {
  if ((!state && !collections) || busy || document.hidden) return;
  const request = ++statusRequest;
  try {
    const res = await fetch("/api/game/status", {cache: "no-store", signal: AbortSignal.timeout(4000)});
    if (!res.ok) throw new Error();
    const data = await res.json();
    if (request === statusRequest) access(data.writable);
  } catch {
    if (request === statusRequest) access(false, "Cannot check the game save. Apply is locked until the panel reconnects.");
  }
}

async function json(url, body) {
  const options = {cache: "no-store"};
  if (body) Object.assign(options, {method: "POST", headers: {"Content-Type": "application/json"}, body});
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.error || "Cannot read mastery data.");
    error.status = response.status;
    throw error;
  }
  return data;
}

function problem(error) {
  $("review").hidden = false;
  show("issue", error.message);
  if (error.status === 409) {
    stale = true;
    $("reload").hidden = false;
  }
  if (error.status === 423) access(false);
  buttons();
}

const classArt = {Warrior: "warrior", Ranged: "ranged", Tank: "tank", Support: "support"};
const skillIcons = {ATK: "⚔", HP: "♥", DEF: "⛨", "Skill damage": "✦"};

function addClass(skill) {
  const name = skill.className, panel = el("section", "class-skills");
  const header = el("header"), icon = el("span", "class-icon", name.slice(0, 1));
  icon.setAttribute("aria-hidden", "true");
  if (classArt[name]) {
    const sprite = el("img");
    sprite.alt = "";
    sprite.onload = () => icon.replaceChildren(sprite);
    sprite.src = "/type-icon/" + classArt[name] + ".png";
  }
  const text = el("div"), total = el("span", "class-total");
  text.append(el("h2", "", name), total);
  const copy = el("button", "copy", "Copy to all");
  copy.type = "button";
  copy.title = "Copy " + name + " skill levels to every class";
  copy.setAttribute("aria-label", copy.title);
  header.append(icon, text, copy);
  panel.append(header);
  panel.id = "class-" + skill.group;
  const jump = el("button", "", name);
  jump.type = "button";
  jump.setAttribute("aria-controls", panel.id);
  jump.onclick = () => {
    panel.querySelector("input").focus({preventScroll: true});
    panel.style.scrollMarginTop = (document.querySelector(".plan-guide").offsetHeight + 8) + "px";
    panel.scrollIntoView({block: "start"});
  };
  panel.addEventListener("focusin", () => {
    for (const button of $("role-jumps").children) {
      if (button === jump) button.setAttribute("aria-current", "true");
      else button.removeAttribute("aria-current");
    }
  });
  $("role-jumps").append(jump);
  $("classes").append(panel);
  groups.set(skill.group, {name, panel, total, copy, skills: []});
}

function stepButton(label, step, input, name) {
  const button = el("button", "level-step", label);
  button.type = "button";
  button.setAttribute("aria-label", (step > 0 ? "Increase " : "Decrease ") + name);
  button.onclick = () => {
    if (step > 0) input.stepUp();
    else input.stepDown();
    input.dispatchEvent(new Event("input", {bubbles: true}));
  };
  return button;
}

function renderSkills() {
  fields.clear(); groups.clear();
  $("classes").replaceChildren();
  $("role-jumps").replaceChildren();
  for (const skill of state.skills) {
    if (!groups.has(skill.group)) addClass(skill);
    const group = groups.get(skill.group);
    group.skills.push(skill);
    const row = el("div", "skill-row");
    const text = el("div", "skill-copy"), icon = el("span", "skill-icon", skillIcons[skill.name] || "◆");
    icon.setAttribute("aria-hidden", "true");
    const title = el("h3", "", skill.name);
    const bonus = el("span"), change = el("span", "bonus-change");
    const description = el("p"); description.append(bonus, change);
    text.append(title, description);
    const cost = el("span", "skill-cost"), costText = el("span");
    const point = el("span", "point-icon"); point.setAttribute("aria-hidden", "true");
    cost.append(point, costText);
    const name = skill.className + " " + skill.name;
    const input = el("input");
    input.type = "number"; input.required = true; input.min = 0; input.max = state.maxLevel; input.step = 1;
    input.inputMode = "numeric"; input.value = skill.level; input.setAttribute("aria-label", name);
    input.onfocus = () => input.select();
    input.oninput = () => { show("message"); edit(); };
    const down = stepButton("−", -1, input, name), up = stepButton("+", 1, input, name);
    const controls = el("div", "level-control");
    const stepper = el("div", "stepper"); stepper.append(down, input, up);
    controls.append(stepper, cost);
    row.append(icon, text, controls);
    group.panel.append(row);
    fields.set(skill.id, {input, bonus, change, down, up, cost, costText});
  }

  // Match by stat, never by row position if a catalog orders skills differently.
  const stats = groups.values().next().value.skills.map(skill => skill.name);
  const shared = new Set(stats).size === stats.length && [...groups.values()].every(group =>
    group.skills.length === stats.length && stats.every(name => group.skills.some(s => s.name === name)));
  for (const group of groups.values()) {
    group.copy.hidden = !shared;
    group.copy.onclick = () => {
      const byName = new Map(group.skills.map(s => [s.name, fields.get(s.id).input.valueAsNumber]));
      setDraft(s => byName.get(s.name));
    };
  }
}

function displayLevel(skill, field) {
  const {input} = field;
  const value = input.valueAsNumber, valid = input.validity.valid;
  input.classList.toggle("modified", value !== skill.level);
  input.setAttribute("aria-invalid", String(!valid));
  input.dataset.hint = "Saved level " + skill.level + " · Current " + input.value + " · Level 0–" + state.maxLevel;
  field.down.disabled = value <= 0;
  field.up.disabled = value >= state.maxLevel;
  const saved = skill.bonuses?.[skill.level], projected = skill.bonuses?.[value];
  field.bonus.textContent = valid && projected != null
    ? "+" + number.format(projected) + "%"
    : "Saved Lv. " + skill.level;
  const difference = valid && projected != null && saved != null ? projected - saved : 0;
  field.change.textContent = difference ? " (" + (difference > 0 ? "+" : "") + number.format(difference) + "%)" : "";
  field.change.classList.toggle("decrease", difference < 0);
  const cost = valid ? state.levelCosts[value] : null;
  field.costText.textContent = cost != null ? number.format(cost) : (value === state.maxLevel ? "Max" : "—");
  field.cost.title = cost != null ? "Next level: " + number.format(cost) + " mastery points" : (value === state.maxLevel ? "Maximum level" : "Next level cost unavailable");
  field.cost.setAttribute("aria-label", field.cost.title);
}

function requestedBudget() {
  let text = $("budget").value.trim();
  if (!text) return available;
  if (/^\d{1,3}([.,])\d{3}(?:\1\d{3})*$/.test(text)) text = text.replace(/[.,]/g, "");
  const match = /^(\d+)(?:[.,](\d+))?\s*([km]?)$/i.exec(text);
  if (!match) return null;
  const places = {k: 3, m: 6, "": 0}[match[3].toLowerCase()];
  const fraction = match[2] || "";
  if (fraction.length > places) return null;
  const points = Number(match[1] + fraction.padEnd(places, "0"));
  return Number.isSafeInteger(points) ? points : null;
}

function classCap(totals) {
  // Same shared ten-level gate as settlement.mastery.class_limits.
  const maximum = Math.max(...[...groups.values()].map(g => g.skills.length)) * state.maxLevel;
  return Math.min(maximum, (Math.floor(Math.min(...totals.values()) / 10) + 1) * 10);
}

function setDraft(levelFor) {
  for (const skill of state.skills) fields.get(skill.id).input.value = levelFor(skill);
  show("message");
  edit();
}

function generate() {
  const budget = requestedBudget();
  if (budget === null) return;
  let remaining = Math.min(budget, available);
  const levels = Object.fromEntries(state.skills.map(s => [s.id, 0]));
  const totals = new Map([...groups.keys()].map(id => [id, 0]));
  // Prefer inexpensive upgrades, breaking ties in favour of the lowest class.
  while (remaining > 0) {
    const cap = classCap(totals);
    let best, lowestCost = Infinity;
    for (const skill of state.skills) {
      const cost = state.levelCosts[levels[skill.id]];
      if (cost == null || cost > remaining || totals.get(skill.group) >= cap) continue;
      if (cost < lowestCost || (cost === lowestCost && totals.get(skill.group) < totals.get(best.group))) {
        best = skill;
        lowestCost = cost;
      }
    }
    if (!best) break;
    remaining -= state.levelCosts[levels[best.id]];
    levels[best.id]++;
    totals.set(best.group, totals.get(best.group) + 1);
  }
  setDraft(skill => levels[skill.id]);
}

function edit() {
  clearTimeout(timer);
  const request = ++generation;
  previewBody = null;
  const levels = {}, totals = new Map();
  const budget = requestedBudget();
  const limit = budget === null ? null : Math.min(budget, available);
  let dirty = false, valid = true, invested = 0;
  for (const [id, group] of groups) {
    let total = 0;
    for (const skill of group.skills) {
      const field = fields.get(skill.id);
      displayLevel(skill, field);
      const value = field.input.valueAsNumber;
      dirty ||= value !== skill.level;
      if (!field.input.validity.valid) {
        total = NaN;
        valid = false;
        continue;
      }
      levels[skill.id] = value;
      total += value;
      invested += costs[value];
    }
    group.copy.disabled = !Number.isFinite(total);
    totals.set(id, total);
    group.total.textContent = (Number.isFinite(total) ? total : "—") + " / " + group.skills.length * state.maxLevel;
  }
  const cap = classCap(totals);
  const highest = Math.max(...totals.values());
  const minimum = (Math.ceil(highest / 10) - 1) * 10;
  const low = [];
  for (const [id, group] of groups) {
    const behind = totals.get(id) < minimum;
    group.panel.classList.toggle("behind", behind);
    const max = group.skills.length * state.maxLevel;
    const completion = Number.isFinite(totals.get(id)) && max ? totals.get(id) / max : 0;
    group.panel.style.setProperty("--completion", (completion * 100) + "%");
    if (behind) low.push(group.name + " (+" + (minimum - totals.get(id)) + ")");
  }
  $("limit").textContent = valid ? "Current class limit · " + cap : "";
  const left = valid && limit !== null ? limit - invested : null;
  $("invested").textContent = valid ? number.format(invested) : "—";
  $("left-label").textContent = left < 0 ? "Over by" : budget > available ? "Left of available points" : "Left";
  $("left").textContent = left === null ? "—" : number.format(Math.abs(left));
  $("meter").max = limit || 1;
  $("meter").value = left === null ? 0 : invested;
  $("meter").parentElement.classList.toggle("over", left < 0);
  $("budget").setAttribute("aria-invalid", String(limit === null));
  $("generate").disabled = limit === null;
  let warning = "";
  if (limit === null) warning = "Enter a whole number of points. You can also use K or M.";
  else if (!valid) warning = "Enter a whole level from 0 to " + state.maxLevel + " in every skill.";
  else if (low.length) warning = "Raise " + low.join(", ") + " to " + minimum + " total levels or lower the highest classes to " + cap + ".";
  else if (left < 0) warning = invested > available
    ? "This plan costs more than your balance and invested points combined."
    : "Over budget. Reduce levels or generate a new plan within the budget.";
  show("warning", warning);
  $("level-range").hidden = !!warning;
  $("compact-left").textContent = warning ? "" : number.format(left) + " left";
  setPending("Guardian Mastery", dirty || !valid);
  document.querySelector('[aria-controls="mastery-plan"]').classList.toggle("pending", dirty || !valid);
  $("review").hidden = !dirty && !stale;
  $("reset").disabled = valid && invested === 0;
  $("max").disabled = valid && invested === state.maxInvestment;
  $("undo").disabled = !dirty && !$("budget").value;
  $("save").disabled = stale || !!warning;
  $("delta-label").textContent = "Point change";
  $("delta").textContent = dirty ? "—" : "0";
  $("after").textContent = dirty ? "—" : number.format(state.balance);
  show("excess");
  if (!stale) show("issue");
  buttons();
  if (stale || !dirty || warning) return;
  const body = JSON.stringify({version: state.version, levels});
  timer = setTimeout(async () => {
    try {
      const result = await json(api + "/preview", body);
      if (request !== generation) return;
      $("delta-label").textContent = result.delta > 0 ? "Points to spend" : "Points credited";
      $("delta").textContent = number.format(Math.abs(result.balance - state.balance));
      $("after").textContent = number.format(result.balance);
      if (result.excess) show("excess", number.format(result.excess) + " refund points exceed the ceiling and will be discarded if you apply.");
      previewBody = result.changed ? body : null;
      buttons();
    } catch (error) { if (request === generation) problem(error); }
  }, 150);
}

async function load() {
  clearTimeout(timer); ++generation; ++statusRequest;
  state = null; previewBody = null; stale = false;
  $("allocation").hidden = true;
  $("reload").hidden = true;
  show("loading", "Loading mastery…");
  try {
    state = await json(api);
    costs = [0];
    for (const cost of state.levelCosts) costs.push(costs.at(-1) + cost);
    updateAvailable();
    renderSkills();
    $("level-range").textContent = "Level 0–" + state.maxLevel;
    $("balance").textContent = number.format(state.balance);
    $("ceiling").textContent = "Maxing all skills costs " + number.format(state.maxInvestment) +
      " points. Refunds can bring your balance up to " + number.format(state.refundCeiling) + ".";
    show("message");
    edit(); access(state.writable);
    $("allocation").hidden = false;
    show("loading");
  } catch (error) { show("loading", error.message); }
}

function updateAvailable() {
  available = state.balance + state.skills.reduce((sum, skill) => sum + costs[skill.level], 0);
  $("budget").title = "Up to " + number.format(available) + " points including invested levels. Leave blank for all.";
}

$("budget").oninput = () => { show("message"); edit(); };
$("generate").onclick = generate;
$("reset").onclick = () => setDraft(() => 0);
$("max").onclick = () => setDraft(() => state.maxLevel);
$("undo").onclick = () => {
  $("budget").value = "";
  setDraft(skill => skill.level);
};

// Presets contain only target levels and a budget. Revalidate each loaded draft
// against the current account and catalog before it can be applied.
const storageKey = "guardian-mastery.presets.v1";

function readPresets() {
  const presets = JSON.parse(localStorage.getItem(storageKey) ?? "[]");
  if (!Array.isArray(presets)) throw new Error();
  return presets;
}

function renderPresets() {
  const list = $("saved");
  list.replaceChildren();
  try {
    const presets = readPresets();
    if (!presets.length) list.append(el("p", "", "No presets saved yet."));
    for (const preset of presets) {
      const row = el("div", "preset"), text = el("div");
      const compatible = preset.levels && Object.keys(preset.levels).length === fields.size &&
        state.skills.every(s => {
          const level = preset.levels[s.id];
          return Number.isInteger(level) && level >= 0 && level <= state.maxLevel;
        });
      const amount = compatible ? Object.values(preset.levels).reduce((sum, level) => sum + costs[level], 0) : 0;
      text.append(el("strong", "", preset.name), el("small", "", compatible
        ? number.format(amount) + " points" + (preset.budget ? " · Budget " + preset.budget : "")
        : "Incompatible skill catalog"));
      const load = el("button", "", "Load"), remove = el("button", "delete-copy-button", "Delete");
      load.disabled = !compatible;
      load.onclick = () => {
        $("budget").value = preset.budget || "";
        setDraft(skill => preset.levels[skill.id]);
        $("setups").close();
      };
      remove.onclick = async () => {
        if (await confirmAction("Delete preset", "Delete preset “" + preset.name + "”?", "Delete", true)) updatePresets(preset.name);
      };
      row.append(text, load, remove);
      list.append(row);
    }
  } catch {
    show("setup-status", "Cannot read presets. Check browser storage.");
  }
}

async function updatePresets(name, preset) {
  try {
    const presets = readPresets();
    const others = presets.filter(item => item.name !== name);
    if (preset) {
      if (others.length !== presets.length && !await confirmAction("Replace preset", "Replace preset “" + name + "”?", "Replace", true)) return;
      others.unshift(preset);
    }
    localStorage.setItem(storageKey, JSON.stringify(others));
    $("setup-name").value = "";
    show("setup-status", preset ? "Preset saved." : "Preset deleted.");
    renderPresets();
  } catch {
    show("setup-status", "Cannot update presets. Check browser storage.");
  }
}

$("presets").onclick = () => {
  show("setup-status", $("save").disabled ? "Resolve the plan warnings before saving a preset." : "");
  renderPresets();
  $("setups").showModal();
};
$("close").onclick = () => $("setups").close();
$("save-setup").onsubmit = event => {
  event.preventDefault();
  const name = $("setup-name").value.trim();
  if ($("save").disabled) return;
  if (!name) return show("setup-status", "Enter a preset name.");
  const levels = Object.fromEntries([...fields].map(([id, field]) => [id, field.input.valueAsNumber]));
  updatePresets(name, {name, levels, budget: $("budget").value.trim()});
};

// Enter while typing a target should never write to the game save.
$("allocation").onkeydown = event => {
  if (event.key === "Enter" && event.target.tagName === "INPUT") {
    event.preventDefault();
    const inputs = [$("budget"), ...Array.from(fields.values(), field => field.input)];
    const next = inputs.indexOf(event.target) + (event.shiftKey ? -1 : 1);
    (inputs[next] ?? event.target).focus();
  }
};
$("reload").onclick = load;
$("allocation").onsubmit = async event => {
  event.preventDefault();
  if ($("apply").disabled) return;
  const body = previewBody;
  busy = true; ++statusRequest; previewBody = null;
  $("allocation").inert = true; buttons();
  try {
    const result = await json(api, body);
    const {levels} = JSON.parse(body);
    state.balance = result.balance;
    state.version = result.version;
    for (const skill of state.skills) skill.level = levels[skill.id];
    $("balance").textContent = number.format(state.balance);
    updateAvailable();
    edit();
    show("message", "Mastery allocation saved.");
  } catch (error) {
    if (error.status !== 409) edit();
    problem(error);
  } finally {
    busy = false; $("allocation").inert = false; buttons();
  }
};

const scene = document.querySelector(".training-scene");
scene.addEventListener("error", () => { scene.hidden = true; });
if (scene.complete && !scene.naturalWidth) scene.hidden = true;

const switches = document.querySelectorAll(".mastery-switch button");
for (const tab of switches) tab.onclick = async () => {
  for (const button of switches) {
    button.setAttribute("aria-pressed", String(button === tab));
    $(button.getAttribute("aria-controls")).hidden = button !== tab;
  }
  const active = !$("collection-editor").hidden;
  document.querySelector(".mastery-heading .rules").hidden = active;
  if (!active || collections) return;
  try {
    const {createEditor} = await import("/collection-bonuses.js");
    collections ??= createEditor(json, () => writable, access);
  } catch {
    show("bonus-status", "Restart the dashboard and refresh this page to load collection bonuses.");
  }
};

withLoading("loading", load());
window.setInterval(checkAccess, 2500);
document.addEventListener("visibilitychange", checkAccess);
window.addEventListener("focus", checkAccess);
