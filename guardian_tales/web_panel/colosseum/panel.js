import { $, confirmAction, feedback, listFilters, rememberFilters, restoreChoice, setPending, withLoading } from "/panel.js";
import { equipmentColor, sizeItemSprite } from "/inventory-dom.js";

const fields = { Weapon1: "Weapon", Weapon2: "Shield", Orb1: "Card", Orb2: "Card", Accessory: "Acc.", Merch: "Merch", Relic: "Relic" };
const types = { Orb1: "orb", Orb2: "orb", Accessory: "accessory", Merch: "merch", Relic: "relic" };
const relicFamilies = { Scripture:"Books", Grail:"Grails", Candelabrum:"Candelabra", Bell:"Bells" };
const cellDragType = "application/x-colosseum-cell";
const roles = { projectile: "ranged", tanker: "tank", supporter: "support", melee: "warrior" };
const heroes = new Map(), items = new Map();
let data, draft, source, selected, dirty, busy, picker, initialDefense;
const savedId = () => source?.startsWith("s:") ? source.slice(2) : null;
const teamById = id => data.teams.find(t => t.id === id);
const memberAt = pos => draft.positions.indexOf(pos);

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = text;
  return node;
}

function button(label, cls, action, title = label) {
  const b = el("button", cls, label);
  b.onclick = action;
  b.title = title;
  b.setAttribute("aria-label", title);
  return b;
}

function image(src, cls, fallback) {
  const img = el("img", cls);
  img.alt = "";
  img.decoding = "async";
  img.onerror = () => {
    if (fallback) { img.src = fallback; fallback = null; }
    else img.remove();
  };
  img.src = src;
  return img;
}

function itemArt(item, lazy = false) {
  const img = image("/icon/" + item.spec + ".png");
  if (lazy) img.loading = "lazy";
  if (item.kind === "orb" || item.kind === "relic") return img;

  const art = el("span", "item-art");
  const merch = item.kind === "merch";
  // Older running panels only report the current star count.
  if (merch) art.dataset.baseStars = Math.min(3, (item.grade ?? item.stars - 1) + 1);
  else art.dataset.equipmentColor = equipmentColor(item, item.grade ?? item.stars - 1);
  img.onload = () => sizeItemSprite(img, merch ? 0.8 : 1);
  art.append(img);
  return art;
}

function portrait(h) {
  return h.raidBoss ? sprite(h) : image("/hero-face/" + h.spec + ".png", "", h.sprite);
}

function sprite(h) {
  return image(h.sprite || "/hero-face/" + h.spec + ".png", "sprite", h.spriteFallback || "/hero-face/" + h.spec + ".png");
}

async function request(body) {
  const resp = await fetch("/api/colosseum", body ? {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({...body, version: data.version})
  } : {cache:"no-store"});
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

function accepted(h,m,key) {
  if (!h) return [];
  if (key === "Weapon1") return h.weapons;
  if (key === "Weapon2") return h.shields.includes(items.get(m.Weapon1)?.kind) ? ["shield"] : [];
  return [types[key]];
}

function change() {
  selected = null;
  $("picker").close();
  mark();
  render();
}

function description(item) {
  return [item.name, item.stars + "★", "#" + item.id, item.detail].filter(Boolean).join(" · ");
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

function gearChoices(i, hero, key) {
  const kinds = accepted(hero, draft.members[i], key);
  const taken = new Set();
  draft.members.forEach((row, index) => {
    for (const field in fields) {
      if (index !== i || field !== key) taken.add(row[field]);
    }
  });
  const choices = [...items.values()].filter(it => kinds.includes(it.kind) && !taken.has(it.id));
  if (key === "Weapon1" && hero?.weaponFamily) {
    const exclusive = item => item.exclusiveFor === hero.weaponFamily;
    choices.sort((a,b) => Number(exclusive(b)) - Number(exclusive(a)) ||
      (exclusive(a) ? b.stars - a.stars || (b.level || 0) - (a.level || 0) : 0));
  }
  if (key === "Relic") {
    const order = Object.keys(relicFamilies);
    const rank = it => order.includes(it.family) ? order.indexOf(it.family) : order.length;
    choices.sort((a,b) => Number(b.pvpDamage > 0) - Number(a.pvpDamage > 0) ||
      rank(a) - rank(b) || b.pvpDamage - a.pvpDamage || b.stars - a.stars);
  }
  return choices;
}

function cardFilters(choices, refresh) {
  const select = $("card-bonus"), quick = $("quick-bonuses");
  $("card-filters").hidden = !choices;
  select.replaceChildren(new Option("All bonuses", ""));
  quick.replaceChildren();
  if (!choices) return;
  const names = new Set(choices.flatMap(item => item.bonuses || []));
  for (const name of [...names].sort()) select.add(new Option(name, name));
  const labels = {"ATK":"ATK", "Skill damage":"Skill DMG", "Critical hit chance":"Crit", "DEF":"DEF", "HP":"HP", "Heal":"Heal"};
  for (const [name,label] of Object.entries(labels)) {
    if (!names.has(name)) continue;
    const chip = button(label, "", () => {
      select.value = select.value === name ? "" : name;
      select.onchange();
    }, name);
    chip.value = name;
    chip.setAttribute("aria-pressed", "false");
    quick.append(chip);
  }
  select.onchange = () => {
    for (const chip of quick.children) chip.setAttribute("aria-pressed", String(chip.value === select.value));
    refresh();
  };
}

function choose(i,key=null,pos=null) {
  const m = draft.members[i], h = heroes.get(m?.Id);
  const current = key ? m[key] : m?.Id;
  const choices = key ? gearChoices(i,h,key) : [...heroes.values()]
    .filter(hero => hero.id === current || !draft.members.some(row => row.Id === hero.id))
    .sort((a,b) => Number(b.stars === 6) - Number(a.stars === 6));
  // Weapons depend on the current hero. Keep those searches temporary.
  const scope = !key ? "heroes" : key === "Relic" ? "relics" : types[key] === "orb" ? "cards" : null;
  const saved = scope ? listFilters(scope) : null;
  cardFilters(types[key] === "orb" ? choices : null, filter);
  picker = choices.map(it=>({
    it, info:key ? description(it) : [it.name,it.element,it.stars && it.stars + "★","Lv. "+it.level,it.form,"#"+it.spec].filter(Boolean).join(" · ")
  }));
  $("pick-title").textContent = key ? (h?.name || "Missing hero") + " · " + fields[key] : m ? "Replace hero" : "Add hero";
  $("search").value = saved?.get("q") || "";
  $("search").placeholder = key ? "Search by name, bonus or ID" : "Search by hero name or ID";
  let category = "";
  const bar = $(key === "Relic" ? "relic-filters" : "hero-elements");
  $("hero-elements").hidden = Boolean(key);
  $("relic-filters").hidden = key !== "Relic";
  bar.replaceChildren();
  if (!key || key === "Relic") {
    const groups = key ? Object.keys(relicFamilies).filter(name => choices.some(it => it.family === name))
      : [...new Set(choices.map(hero => hero.element).filter(Boolean))].sort();
    if (groups.includes(saved.get("category"))) category = saved.get("category");
    for (const name of ["", ...groups]) {
      const label = key ? relicFamilies[name] || "All relics" : name || "All elements";
      const chip = button("", "", () => {
        category = name;
        for (const entry of bar.children) entry.setAttribute("aria-pressed", String(entry === chip));
        filter();
      }, label);
      chip.setAttribute("aria-pressed", String(category === name));
      if (!name) chip.textContent = "All";
      else if (key) {
        const sample = choices.find(it => it.family === name);
        chip.append(image("/icon/" + sample.spec + ".png"), label);
      } else {
        chip.dataset.element = name.toLowerCase();
        chip.append(image("/elements/" + chip.dataset.element + ".png", "element-icon"), el("span", "", name));
      }
      bar.append(chip);
    }
  }
  $("clear").hidden = !key || !current;
  $("clear").onclick = () => pick(null);
  function pick(id) {
    if (key) {
      if (id) m[key] = id; else delete m[key];
      if (key === "Weapon1" && !accepted(h,m,"Weapon2").length) delete m.Weapon2;
    } else if (current !== id || !m?.Weapon1) {
      const next = heroes.get(id);
      const member = {...m,Id:id};
      const signature = next.weaponFamily && gearChoices(i, next, "Weapon1")
        .find(item => item.exclusiveFor === next.weaponFamily);
      if (signature) member.Weapon1 = signature.id;
      for (const k in fields) {
        if (!accepted(next,member,k).includes(items.get(member[k])?.kind)) delete member[k];
      }
      draft.members[i] = member;
      if (!m) draft.positions.push(pos || [12,3,19,9,...Array.from({length:20},(_,j)=>j+1)].find(n=>memberAt(n)===-1));
    }
    change();
  }
  function filter() {
    const q = $("search").value.trim().toLowerCase();
    const bonus = $("card-bonus").value;
    if (scope) rememberFilters({q: $("search").value, category, bonus}, scope);
    const list = $("choices");
    list.replaceChildren();
    let previousGroup, count = 0;
    for (const {it,info} of picker) {
      if (category && (key ? it.family : it.element) !== category) continue;
      if (bonus && !it.bonuses?.includes(bonus)) continue;
      if (!info.toLowerCase().includes(q)) continue;
      if (key === "Relic") {
        const pvp = it.pvpDamage > 0;
        const group = (pvp ? "PvP damage" : "Other relics") + " · " + (relicFamilies[it.family] || it.family || "Relics");
        if (group !== previousGroup) {
          list.append(el("h3",pvp ? "pvp" : "",group));
          previousGroup = group;
        }
      }
      count++;
      const b = button("", "", ()=>pick(it.id),info);
      const art = key ? itemArt(it, true) : portrait(it);
      if (!key) art.loading = "lazy";
      const text = el("div","",it.name);
      if (key === "Weapon1" && h?.weaponFamily && it.exclusiveFor === h.weaponFamily) {
        text.append(el("span", "gear-tag", "Exclusive"));
      }
      text.append(el("small","",info.slice(it.name.length+3)));
      b.append(art,text);
      b.setAttribute("aria-pressed",String(current===it.id));
      list.append(b);
    }
    $("pick-count").textContent = count + " / " + picker.length;
    if (!count) list.append(el("p", "no-matches", "No compatible matches. Try another filter or search."));
    list.scrollTop = 0;
  }
  if (scope === "cards") {
    restoreChoice($("card-bonus"), saved.get("bonus"));
    for (const chip of $("quick-bonuses").children) chip.setAttribute("aria-pressed", String(chip.value === $("card-bonus").value));
  }
  $("search").oninput = filter;
  filter();
  $("picker").showModal();
  $("search").focus();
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
