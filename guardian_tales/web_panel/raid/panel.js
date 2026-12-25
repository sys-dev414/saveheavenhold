import { readState, postJson } from "/dashboard-api.js";
import { $, setPending, elementIcon, feedback, setArtwork, withLoading } from "/panel.js";

const editor = $("editor");
const number = new Intl.NumberFormat("en-US");
let data;
let selectedEncounter = 0;

function title(name) {
  return name.replace(/\b\w/g, char => char.toUpperCase());
}

function bossName(slot) {
  if (slot.boss) return title(slot.boss);
  return slot.stage ? "Stage " + slot.stage : "Choose a boss";
}

function slotNumber(index) {
  return String(index + 1).padStart(2, "0");
}

function seasonLabel(season) {
  const count = season.bosses.filter(slot => slot.jp).length;
  return "Season " + season.id + (count ? " · JP " + count + "/4" : "");
}

function showBossStats(container, slot) {
  container.hidden = !slot.attack && !slot.jp;
  container.textContent = slot.attack ? "ATK " + number.format(slot.attack) : "";
  if (slot.jp) {
    const badge = document.createElement("span");
    badge.className = "jp-badge";
    badge.textContent = "JP";
    badge.title = "Japanese Raid variant";
    container.append(badge);
  }
}

function showPortrait(image, boss) {
  const frame = data.bossPortraits[boss];
  setArtwork(image, frame ? "/raid/bosses/" + encodeURIComponent(frame) + ".png" : null);
}

function showElement(container, element) {
  if (container.dataset.element === element) return;
  container.dataset.element = element || "";
  container.replaceChildren();
  if (element) container.append(elementIcon(element, data.hasElementIcons), title(element));
}

function isCustom() {
  return editor.elements.mode.value === "custom";
}

function chosenSeason() {
  return isCustom() ? data.seasons[0] : data.seasons.find(season => season.id === Number($("season").value));
}

function customLineup() {
  return [...$("slots").children].map(card => ({
    boss: card.querySelector('[name="boss"]').value,
    element: card.querySelector('[name="element"]').value,
    attack: Number(card.querySelector('[name="attack"]').value) || null
  }));
}

function sameEncounter(a, b) {
  return a.boss === b.boss && a.element === b.element;
}

function attackLabel(mode, attack, source) {
  const value = number.format(attack);
  if (source === "shared") return value + " · Std = JP";
  return mode + " · " + value + (source === "jp" ? " · JP" : "");
}

function renderAttacks(bosses) {
  const hint = $("attack-hint");
  hint.hidden = !isCustom();
  if (hint.hidden) return;
  const stock = data.seasons.findLast(season =>
    season.bosses.every(original => bosses.some(slot => sameEncounter(slot, original))));
  let outdated = false;
  bosses.forEach((slot, index) => {
    const select = $("slots").children[index].querySelector('[name="attack"]');
    const values = data.attackVariants[slot.boss]?.[slot.element] || [];
    const sources = data.attackSources?.[slot.boss]?.[slot.element] || {};
    const auto = stock?.bosses.find(other => sameEncounter(slot, other))?.attack ?? values[0];
    select.disabled = values.length < 2;
    select.replaceChildren(new Option(auto ? attackLabel("Auto", auto, sources[auto]) : "Default", ""));
    if (!select.disabled) {
      for (const value of values) {
        select.add(new Option(attackLabel("Fixed", value, sources[value]), value));
      }
      if (values.includes(slot.attack)) select.value = String(slot.attack);
    }
    const active = data.active.bosses[index];
    if (data.custom && auto && sameEncounter(slot, active) && active.attack !== auto &&
        !data.customAttacks[index] && !select.value) outdated = true;
  });
  hint.classList.toggle("refresh", outdated);
  hint.textContent = stock
    ? "Auto uses the original boss ATK from Season " + stock.id + ", regardless of slot order."
    : "Auto uses the lowest available Raid ATK for each boss and element. Single variants keep their default.";
  if (outdated) hint.textContent += " Apply the rotation to update the saved ATK.";
}

function draftBosses() {
  return isCustom() ? customLineup() : chosenSeason().bosses;
}

function updateStatus() {
  const custom = isCustom();
  const season = chosenSeason();
  const hp = $("hp");
  const originalHp = hp.value === "" && !hp.validity.badInput;
  const matchesActive = custom === data.custom && season.id === data.active.id && (!custom || (
    customLineup().every((slot, i) => sameEncounter(slot, data.active.bosses[i]) && slot.attack === data.customAttacks[i])
    && !$("attack-hint").classList.contains("refresh")
    && (originalHp ? !data.customHp : data.customHp && hp.valueAsNumber === data.active.hpPerBar)
  ));
  setPending("Raid lineup", !matchesActive);
  const status = matchesActive ? (data.prepared ? "Active lineup" : "Catalog default") : "Lineup preview";
  $("season-status").textContent = status + " · Season " + season.id;
  $("season-status").classList.toggle("preview", !matchesActive);
}

function inspect(index, bosses = draftBosses()) {
  selectedEncounter = index;
  const slot = bosses[index];
  $("encounter-detail").hidden = false;
  document.querySelector(".raid-banner").dataset.element = slot.element || "";
  $("encounter-meta").textContent = "Encounter " + slotNumber(index) + (slot.jp ? " · JP variant" : "");
  $("encounter-name").textContent = bossName(slot);
  showPortrait($("encounter-art"), slot.boss);
  showElement($("encounter-element"), slot.element);
  [...$("slots").children].forEach((card, i) => {
    const selected = i === index;
    card.querySelector(".inspect").setAttribute("aria-pressed", String(selected));
    $("map-pins").children[i].setAttribute("aria-pressed", String(selected));
  });
}

function renderLineup() {
  const custom = isCustom();
  const season = chosenSeason();
  const bosses = draftBosses();
  $("stock").hidden = custom;
  $("season").disabled = custom;
  $("base").hidden = !custom;
  $("hp-field").hidden = !custom;
  $("hp").disabled = !custom;
  $("stock-hp").hidden = custom;
  $("stock-hp").querySelector("strong").textContent = number.format(season.hpPerBar);
  bosses.forEach((slot, index) => {
    const card = $("slots").children[index];
    const pin = $("map-pins").children[index];
    const label = "Encounter " + slotNumber(index) + ", " + bossName(slot) +
      (slot.element ? ", " + title(slot.element) : "") + (slot.jp ? ", Japanese variant" : "") +
      (!custom && slot.attack ? ", ATK " + number.format(slot.attack) : "");
    card.dataset.element = pin.dataset.element = slot.element || "";
    card.querySelector(".inspect").setAttribute("aria-label", label);
    pin.setAttribute("aria-label", label);
    pin.title = label;
    showPortrait(pin.querySelector(".boss-portrait"), slot.boss);
    showPortrait(card.querySelector(".boss-portrait"), slot.boss);
    showElement(card.querySelector(".card-element"), slot.element);
    const name = card.querySelector(".stock-name");
    name.textContent = bossName(slot);
    name.hidden = custom;
    const stats = card.querySelector(".raid-stats");
    if (custom) stats.hidden = true;
    else showBossStats(stats, slot);
    card.querySelector(".slot-fields").hidden = !custom;
    card.querySelectorAll("select").forEach(select => { select.disabled = !custom; });
  });
  renderAttacks(bosses);
  inspect(selectedEncounter, bosses);
  updateStatus();
}

function populate(select, names, value) {
  select.add(new Option("Choose " + select.name, ""));
  names.forEach(name => select.add(new Option(title(name), name)));
  select.value = value || "";
}

function buildEncounters() {
  $("slots").replaceChildren();
  $("map-pins").replaceChildren();
  data.active.bosses.forEach((slot, index) => {
    const order = slotNumber(index);
    const card = $("encounter-card").content.firstElementChild.cloneNode(true);
    card.querySelector(".slot-num b").textContent = order;
    card.querySelector(".card-art").dataset.slot = order;
    card.querySelector(".inspect").addEventListener("click", () => inspect(index));
    const boss = card.querySelector('[name="boss"]');
    const element = card.querySelector('[name="element"]');
    const attack = card.querySelector('[name="attack"]');
    populate(boss, data.bossNames, slot.boss);
    populate(element, data.elementNames, slot.element);
    const fixed = data.customAttacks[index];
    if (fixed) attack.add(new Option(number.format(fixed), fixed, true, true));
    for (const select of [boss, element, attack]) {
      select.setAttribute("aria-label", title(select.name) + " for encounter " + order);
      select.addEventListener("focus", () => inspect(index));
      select.addEventListener("change", () => {
        selectedEncounter = index;
        if (select !== attack) attack.value = "";
      });
    }
    $("slots").append(card);
    const pin = document.createElement("button");
    pin.type = "button";
    pin.className = "map-pin";
    pin.setAttribute("aria-controls", "encounter-detail");
    pin.addEventListener("click", () => inspect(index));
    const image = document.createElement("img");
    image.className = "boss-portrait";
    image.alt = "";
    image.hidden = true;
    const badge = document.createElement("span");
    badge.textContent = order;
    pin.append(image, badge);
    $("map-pins").append(pin);
  });
}

function display(state) {
  data = state;
  const active = data.active;
  $("active-season").textContent = "Season " + active.id + " · " + (data.custom ? "Custom lineup" : "Original season");
  $("active-hp").textContent = number.format(active.hpPerBar);
  $("lineup-art").replaceChildren(...active.bosses.map(slot => {
    const portrait = document.createElement("img");
    portrait.className = "boss-portrait";
    portrait.alt = "";
    portrait.hidden = true;
    showPortrait(portrait, slot.boss);
    return portrait;
  }));
  $("active-bosses").replaceChildren(...active.bosses.map((slot, index) => {
    const item = document.createElement("li");
    const name = document.createElement("strong");
    name.textContent = bossName(slot);
    const element = document.createElement("span");
    element.className = "element";
    showElement(element, slot.element);
    item.append(slotNumber(index), name, element);
    const stats = document.createElement("span");
    stats.className = "raid-stats";
    showBossStats(stats, slot);
    item.append(stats);
    return item;
  }));
  setArtwork($("map"), data.hasMap ? "/map.png" : null);
  $("season").replaceChildren(...data.seasons.map(s => new Option(seasonLabel(s), s.id)));
  $("season").value = String(active.id);
  const base = data.seasons[0];
  $("base").querySelector("strong").textContent = "Season " + base.id;
  $("hp").placeholder = "Original values (round 1: " + number.format(base.hpPerBar) + ")";
  $("hp").value = data.customHp ? active.hpPerBar : "";
  editor.elements.mode.value = data.custom ? "custom" : "stock";
  buildEncounters();
  renderLineup();
}

async function readRaid() {
  const response = await readState("/api/raid");
  const state = await response.json();
  if (!response.ok) throw new Error(state.error || "Could not load the Raid catalog.");
  return state;
}

async function reload() {
  $("controls").disabled = true;
  $("reload").disabled = true;
  try {
    display(await readRaid());
    $("controls").disabled = false;
    feedback("");
  } catch (error) {
    feedback(error.message, true);
  } finally {
    $("reload").disabled = false;
  }
}

editor.addEventListener("change", event => {
  if (event.target !== $("hp")) renderLineup();
  feedback("");
});
$("hp").addEventListener("input", () => { updateStatus(); feedback(""); });
$("reload").addEventListener("click", reload);
editor.addEventListener("submit", async event => {
  event.preventDefault();
  if ($("controls").disabled || !data) return;
  const body = {mode: editor.elements.mode.value, revision: data.revision};
  if (isCustom()) {
    const slots = customLineup();
    body.lineup = slots.map(slot => [slot.boss, slot.element]);
    body.attacks = slots.map(slot => slot.attack);
    if (new Set(body.lineup.map(pair => JSON.stringify(pair))).size !== 4) {
      feedback("Each slot needs a different boss and element combination.", true);
      return;
    }
    body.hpPerBar = $("hp").value === "" ? null : $("hp").valueAsNumber;
  } else {
    body.season = Number($("season").value);
  }
  $("controls").disabled = true;
  $("reload").disabled = true;
  feedback("Preparing the Raid tables…");
  let needsReload = false;
  let applied = false;
  try {
    const response = await postJson("/api/raid", body);
    if (!response.ok) {
      needsReload = response.status === 409;
      const answer = await response.json();
      throw new Error(answer.error || "Could not apply the rotation.");
    }
    applied = true;
    display(await readRaid());
    feedback("Rotation applied. Fully close and reopen Guardian Tales.");
  } catch (error) {
    feedback(applied ? "Rotation saved. Reload the panel to see the active lineup." : error.message, true);
  } finally {
    $("controls").disabled = needsReload || (applied && $("feedback").dataset.error === "true");
    $("reload").disabled = false;
  }
});

withLoading("slots", reload());
