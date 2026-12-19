import { $, feedback } from "/panel.js";

const endpoint = "/api/mods";
let state, preview;

function card(pack, active) {
  const row = $("pack").content.firstElementChild.cloneNode(true);
  const imported = pack === preview;
  row.classList.toggle("preview", imported);
  row.querySelector(".source").textContent = imported ? "File preview" : active ? "Applied" : "Built in";
  row.querySelector("h3").textContent = pack.name;
  row.querySelector(".pack-id").textContent = pack.id;
  const variant = pack.changes.raidPartySwitch;
  if (variant === "hell4-first") {
    row.querySelector(".source").textContent = pack.changes.raidMusic ? "Music only" : "Disabled";
  }
  row.querySelector(".switch").hidden = variant !== true;
  row.querySelector(".local-client").hidden = variant !== "local-client";
  row.querySelector(".hell-four").hidden = variant !== "hell4";
  row.querySelector(".hell-first").hidden = variant !== "hell4-first";
  if (pack.changes.raidMusic) {
    row.querySelector(".music").hidden = false;
    row.querySelector(".music code").textContent = pack.changes.raidMusic;
  }
  const action = row.querySelector(".primary-action");
  if (active) action.className = "secondary";
  const replace = !active && variant && !pack.changes.raidMusic &&
    state.active.some(p => p.changes.raidPartySwitch && !p.changes.raidMusic);
  action.textContent = active ? "Remove pack" : replace ? "Replace current switch test" : "Apply pack";
  action.setAttribute("aria-label", action.textContent + " · " + pack.name);
  action.onclick = () => save(pack, active ? "remove" : replace ? "replaceSwitch" : "apply");
  if (imported) {
    const discard = row.querySelector(".discard");
    discard.hidden = false;
    discard.onclick = () => {
      preview = null;
      render();
      feedback("");
      $("load-pack").focus();
    };
  }
  return row;
}

function render() {
  const available = state.available.filter(pack =>
    pack.changes.raidPartySwitch !== "hell4-first" &&
    pack.id !== preview?.id && !state.active.some(active => active.id === pack.id)
  );
  if (preview) available.unshift(preview);
  $("active-count").textContent = state.active.length;
  function show(id, packs, empty) {
    const list = $(id);
    list.replaceChildren(...packs.map(pack => card(pack, id === "active")));
    if (!packs.length) {
      const message = document.createElement("p");
      message.className = "empty";
      message.textContent = empty;
      list.append(message);
    }
  }
  show("available", available, "All built-in packs are active. Load a JSON file to preview another pack.");
  show("active", state.active, "No packs applied. Your usual Raid settings are in effect.");
}

function busy(value) {
  for (const button of document.querySelectorAll(".mods-page button")) {
    button.disabled = value || (!state && button.id !== "reload");
  }
}

async function reload(message = "", error = false) {
  busy(true);
  feedback(message, error);
  try {
    const response = await fetch(endpoint, {cache: "no-store"});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not load mod packs.");
    state = result;
    render();
  } catch (error) {
    state = null;
    $("active-count").textContent = "";
    $("active").replaceChildren();
    $("available").replaceChildren();
    feedback([message, error.message, "Reload mod packs to try again."].filter(Boolean).join(" "), true);
  } finally {
    busy(false);
  }
}

async function save(pack, action) {
  busy(true);
  feedback("");
  const remove = action === "remove";
  const change = remove ? {action, id: pack.id} : {action, pack};
  try {
    const response = await fetch(endpoint, {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({revision: state.revision, ...change})
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not update mod packs.");
    if (pack === preview) preview = null;
  } catch (error) {
    return reload(error.message, true);
  }
  await reload(pack.name + (remove ? " removed." : " applied.") + " Fully close and relaunch Guardian Tales.");
}

function validPack(pack) {
  const changes = pack?.changes;
  return pack?.format === 1 && Object.keys(pack).length === 4 &&
    typeof pack.id === "string" && pack.id.trim() && typeof pack.name === "string" && pack.name.trim() &&
    changes && Object.keys(changes).length > 0 && Object.entries(changes).every(([key, value]) =>
      (key === "raidPartySwitch" && [true, "hell4", "local-client"].includes(value)) ||
      (key === "raidMusic" && typeof value === "string" && value.trim())
    );
}

$("pack-file").onchange = async event => {
  const file = event.target.files[0];
  if (!file) return;
  event.target.value = "";
  busy(true);
  try {
    if (file.size > 3072) throw new Error("Choose a JSON pack of 3,072 bytes or less.");
    const pack = JSON.parse(await file.text());
    if (pack?.changes?.raidPartySwitch === "hell4-first") {
      throw new Error("Hell first is disabled because it prevents Raid battles from starting.");
    }
    if (!validPack(pack)) throw new Error("Choose a format 1 mod pack with Raid music or hero switching.");
    preview = pack;
    render();
    feedback("Review the changes below. Apply the pack when you’re ready.");
  } catch (error) {
    preview = null;
    render();
    feedback(error instanceof SyntaxError ? "The file contains invalid JSON." : error.message, true);
  } finally {
    busy(false);
  }
};
$("load-pack").onclick = () => $("pack-file").click();
$("reload").onclick = () => reload();
reload();
