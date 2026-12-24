import { readState, postJson } from "/dashboard-api.js";
import { $, confirmAction, feedback, setPending, withLoading } from "/panel.js";
import { el } from "/inventory-dom.js";
import { button, description, image, itemArt, portrait, sprite } from "/colosseum-art.js";
import { createPicker, fields } from "/colosseum-picker.js";

const cellDragType = "application/x-colosseum-cell";
const roles = { projectile: "ranged", tanker: "tank", supporter: "support", melee: "warrior" };
const heroes = new Map(), items = new Map();
let data, draft, source, selected, dirty, busy, initialDefense;
const savedId = () => source?.startsWith("s:") ? source.slice(2) : null;
const teamById = id => data.teams.find(t => t.id === id);
const memberAt = pos => draft.positions.indexOf(pos);

const {accepted, choose} = createPicker({heroes, items, getDraft: () => draft, change});

async function request(body) {
  const url = "/api/colosseum";
  const resp = await (body ? postJson(url, {...body, version: data.version}) : readState(url));
  const result = await resp.json();
  if (!resp.ok) throw new Error(result.error || "Could not load Colosseum.");
  return result;
}

function mark() {
  dirty = JSON.stringify(draft) !== initialDefense;
  setPending("Defense team", dirty);
  $("status").textContent = dirty ? "Unsaved changes" : savedId() ? "Saved defense" : "New defense";
  $("save").disabled = !draft.members.length || !draft.name.trim();
  $("duplicate").disabled = $("save").disabled;
}

function load(value) {
  source = value;
  const preset = savedId() ? teamById(savedId()) : data.presets.find(p => "p:" + p.id === value);
  draft = {
    name: preset?.name || "New defense", positions: [...(preset?.positions || [])],
    members: (preset?.members || []).map(m => {
      const row = {Id:m.Id};
      for (const k in fields) if (m[k]) row[k] = m[k];
      return row;
    }),
    maxAccessories: preset?.maxAccessories ?? true, maxWeapons: preset?.maxWeapons ?? false
  };
  selected = null;
  initialDefense = JSON.stringify(draft);
  dirty = false;
  setPending("Defense team", false);
  $("name").value = draft.name;
  for (const key of ["maxAccessories","maxWeapons"]) $(key).checked = draft[key];
  $("save").textContent = savedId() ? "Save changes" : "Save defense";
  $("delete").hidden = $("duplicate").hidden = !savedId();
  $("status").textContent = savedId() ? "Saved defense" : "New defense";
  $("source").value = source;
  feedback(preset?.available === false ? "This team has missing heroes or gear. Replace them before assigning it." : "", true);
  render();
}

function teamLabel(t) {
  const same = data.teams.filter(row => row.name === t.name);
  const suffix = same.length > 1 ? " (" + (same.indexOf(t)+1) + ")" : "";
  return t.name + suffix + (t.available ? "" : " · Needs repair");
}

// Shared by the editor and the small opponent previews.
const rivalPosition = i => i - 2 * (i % 4) + 4;

function opponentPreview(team) {
  const preview = el("div", "opponent-preview");
  if (!team) return preview;
  const formation = el("div", "mini-formation");
  formation.setAttribute("aria-hidden", "true");
  for (let i = 0; i < 20; i++) {
    const member = team.positions?.indexOf(rivalPosition(i)) ?? -1;
    formation.append(el("span", member === 0 ? "leader" : member > 0 ? "occupied" : ""));
  }
  for (const member of team.members) {
    const hero = heroes.get(member.Id);
    if (!hero) continue;
    const face = portrait(hero);
    face.title = face.alt = hero.name;
    preview.append(face);
  }
  if (team.positions?.length) preview.append(formation);
  return preview;
}

function library() {
  const list = $("source");
  list.replaceChildren(new Option("Empty team", "new"));
  const saved = el("optgroup"), game = el("optgroup");
  saved.label = "Saved defenses";
  game.label = "In-game teams";
  for (const t of data.teams) saved.append(new Option(teamLabel(t), "s:" + t.id));
  for (const p of data.presets) {
    const leader = heroes.get(p.members[0]?.Id)?.name || "Unknown";
    const name = p.id ? "#" + p.id + " · " + (p.name || "Preset") : "My defense";
    game.append(new Option(name + " · " + leader, "p:" + p.id));
  }
  list.append(saved,game);
  list.value = source;
  const first = data.slots.map(teamById).find(t => t?.available);
  $("live").textContent = first ? "Custom practice active" : "Default practice";
  $("reset").disabled = !data.slots.some(Boolean);
  $("slots").replaceChildren(...data.slots.map((id,i) => {
    const label = el("label", "", "0" + (i+1));
    const select = el("select");
    select.setAttribute("aria-label", "Opponent " + (i+1));
    select.add(new Option(first ? "Auto · " + first.name : "Default defense", ""));
    for (const t of data.teams) {
      const option = new Option(teamLabel(t), t.id);
      option.disabled = !t.available;
      select.add(option);
    }
    select.value = id || "";
    select.onchange = () => write({action:"assign", slot:i, id:select.value || null}, "Opponent updated. Press Refresh in Colosseum.");
    label.append(select);
    const slot = el("div", "opponent-slot");
    const assigned = teamById(id);
    const rival = assigned?.available ? assigned : first || data.presets.find(p => p.id === 0);
    slot.append(label, opponentPreview(rival));
    return slot;
  }));
}

async function write(body,message) {
  if (busy) return;
  busy = $("practice").disabled = $("source").disabled = true;
  try {
    const result = await request(body);
    Object.assign(data,result);
    library();
    if (body.action === "save") load("s:" + result.id);
    if (body.action === "delete") load("new");
    feedback(message);
  } catch (e) {
    library();
    feedback(e.message,true);
  } finally {
    busy = $("practice").disabled = $("source").disabled = false;
  }
}

function move(from,to) {
  selected = null;
  const a = memberAt(from), b = memberAt(to);
  if (a !== -1 && from !== to) {
    draft.positions[a] = to;
    if (b !== -1) draft.positions[b] = from;
    mark();
  }
  board();
  $("grid").querySelector('[data-cell="' + to + '"]').focus({preventScroll:true});
}

function board() {
  const cells = [];
  // The opponent faces left. Each row mirrors the player's four positions.
  for (let i=0; i<20; i++) {
    const pos = rivalPosition(i), idx = memberAt(pos);
    const h = heroes.get(draft.members[idx]?.Id);
    const label = "Cell " + pos + (h ? " · " + h.name : "");
    const cell = button("", idx >= 0 ? "filled" : "", () => {
      if (selected !== null) return move(selected,pos);
      if (idx === -1) {
        if (draft.members.length < 4) choose(draft.members.length,null,pos);
        return;
      }
      selected = pos;
      cell.setAttribute("aria-pressed","true");
      $("move").textContent = "Choose a destination or click again to cancel.";
    },label);
    cell.dataset.cell = pos;
    cell.setAttribute("aria-pressed",String(pos === selected));
    if (h) {
      cell.append(sprite(h));
      if (idx === 0) cell.append(image("/orbital-lift/boss-crown.png","crown"));
      if (h.element) cell.append(image("/elements/" + h.element.toLowerCase() + ".png","element"));
      if (roles[h.role]) cell.append(image("/type-icon/" + roles[h.role] + ".png","role"));
    } else cell.append(image("/orbital-lift/empty-cell.png","empty"));
    cell.draggable = idx !== -1;
    cell.ondragstart = e => { e.dataTransfer.setData(cellDragType, String(pos)); };
    cell.ondragover = e => {
      if (!e.dataTransfer.types.includes(cellDragType)) return;
      e.preventDefault();
      cell.classList.add("over");
    };
    cell.ondragleave = () => cell.classList.remove("over");
    cell.ondrop = e => {
      if (!e.dataTransfer.types.includes(cellDragType)) return;
      e.preventDefault();
      move(Number(e.dataTransfer.getData(cellDragType)),pos);
    };
    cells.push(cell);
  }
  $("grid").replaceChildren(...cells);
  $("move").textContent = "Drag a hero or select two cells to move or swap.";
}

function change() {
  selected = null;
  $("picker").close();
  mark();
  render();
}

function reorder(from, to) {
  if (busy || from === to || !draft.members[from] || !draft.members[to]) return;
  // A hero keeps both their equipment and their cell when the party order changes.
  for (const list of [draft.members, draft.positions]) {
    const [entry] = list.splice(from, 1);
    list.splice(to, 0, entry);
  }
  change();
  $("members").children[to].querySelector(".hero").focus({preventScroll:true});
}

function enableReordering() {
  let from = null;
  const rows = [...$("members").children].slice(0, draft.members.length);
  if (rows.length < 2) return;
  rows.forEach((row, i) => {
    const hero = row.querySelector(".hero");
    hero.title += " · Drag to reorder or use Alt + Up/Down";
    hero.setAttribute("aria-keyshortcuts", "Alt+ArrowUp Alt+ArrowDown");
    hero.onkeydown = e => {
      if (!e.altKey || !["ArrowUp","ArrowDown"].includes(e.key)) return;
      e.preventDefault();
      reorder(i, i + (e.key === "ArrowUp" ? -1 : 1));
    };
    row.draggable = true;
    row.ondragstart = e => {
      if (busy) return e.preventDefault();
      from = i;
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("application/x-colosseum-member", String(i));
      row.classList.add("dragging");
    };
    row.ondragover = e => {
      if (from === null || from === i) return;
      e.preventDefault();
      row.dataset.insert = from < i ? "after" : "before";
    };
    row.ondragleave = e => {
      if (!row.contains(e.relatedTarget)) delete row.dataset.insert;
    };
    row.ondrop = e => {
      if (from === null) return;
      e.preventDefault();
      reorder(from, i);
    };
    row.ondragend = () => {
      from = null;
      row.classList.remove("dragging");
      for (const target of rows) delete target.dataset.insert;
    };
  });
}

function render() {
  board();
  $("members").replaceChildren();
  $("banner-party").replaceChildren();
  $("save").disabled = !draft.members.length || !draft.name.trim();
  $("duplicate").disabled = $("save").disabled;
  for (let i=0; i<4; i++) {
    const row = el("div","row"), m = draft.members[i];
    $("members").append(row);
    if (!m) {
      row.append(button("+ Add hero","add",()=>choose(draft.members.length)));
      continue;
    }
    const h = heroes.get(m.Id);
    const hero = button("", "hero", () => choose(i), "Replace " + (h?.name || "missing hero"));
    if (h) {
      $("banner-party").append(sprite(h));
      hero.append(portrait(h));
    }
    const caption = el("div","",h?.name || "Missing hero");
    caption.append(el("span","", (i ? "" : "Leader · ") + "Lv. " + (h?.level ?? "–")));
    hero.append(caption);
    row.append(hero);
    for (const [k,label] of Object.entries(fields)) {
      const item = items.get(m[k]);
      const slot = button(item ? "" : m[k] ? "Missing" : label, item ? "item gear" : "item", () => choose(i,k),
        label + (item ? " · " + description(item) : ""));
      slot.dataset.field = k;
      slot.disabled = !m[k] && !accepted(h,m,k).length;
      if (item) {
        slot.append(itemArt(item));
        slot.dataset.stars = item.stars;
      }
      row.append(slot);
    }
    const tools = el("div","tools");
    if (i) tools.append(button("♛","lead",()=>{
      for (const a of [draft.members,draft.positions]) [a[0],a[i]]=[a[i],a[0]];
      change();
    },"Make leader"));
    tools.append(button("×","remove",()=>{ draft.members.splice(i,1); draft.positions.splice(i,1); change(); },"Remove from team"));
    row.append(tools);
  }
  enableReordering();
}

$("source").onchange = async e => {
  if (dirty && !await confirmAction("Switch defense", "Discard unsaved changes to this defense?", "Discard", true)) e.target.value = source;
  else load(e.target.value);
};
$("close").onclick = () => $("picker").close();
$("name").oninput = e => { draft.name = e.target.value; mark(); };
for (const k of ["maxAccessories","maxWeapons"]) $(k).onchange = e => { draft[k]=e.target.checked; mark(); };
function save(id) {
  if (!draft.name.trim() || !draft.members.length) return;
  const active = id && data.slots.includes(id);
  write({action:"save",id,draft},active ? "Defense updated. Press Refresh in Colosseum." : "Defense saved. Choose it in a practice slot below.");
}
$("save").onclick = () => save(savedId());
$("duplicate").onclick = () => save(null);
$("delete").onclick = async () => {
  if (await confirmAction("Delete defense", "Delete this saved defense and remove it from all practice slots?", "Delete", true)) write({action:"delete",id:savedId()},"Defense deleted.");
};
$("reset").onclick = () => write({action:"reset"},"Custom opponents disabled. Refresh in Colosseum to return to your usual defense.");
withLoading("members", request()).then(result=>{
  data = result;
  for (const h of data.heroes) heroes.set(h.id,h);
  for (const item of data.items) items.set(item.id,item);
  library();
  const first = data.slots.map(teamById).find(t=>t?.available) || data.teams[0];
  const preset = data.presets.find(p=>p.id===0) || data.presets.find(p=>p.id===data.selected) || data.presets[0];
  load(first ? "s:"+first.id : preset ? "p:"+preset.id : "new");
  $("practice").disabled = $("source").disabled = false;
}).catch(e=>feedback(e.message,true));
