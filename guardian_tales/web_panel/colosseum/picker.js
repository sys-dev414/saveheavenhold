import { $, listFilters, rememberFilters, restoreChoice } from "/panel.js";
import { el } from "/inventory-dom.js";
import { button, description, image, itemArt, portrait } from "/colosseum-art.js";

export const fields = { Weapon1: "Weapon", Weapon2: "Shield", Orb1: "Card", Orb2: "Card", Accessory: "Acc.", Merch: "Merch", Relic: "Relic" };
const types = { Orb1: "orb", Orb2: "orb", Accessory: "accessory", Merch: "merch", Relic: "relic" };
const relicFamilies = { Scripture:"Books", Grail:"Grails", Candelabrum:"Candelabra", Bell:"Bells" };

export function createPicker({heroes, items, getDraft, change}) {
  function accepted(h,m,key) {
    if (!h) return [];
    if (key === "Weapon1") return h.weapons;
    if (key === "Weapon2") return h.shields.includes(items.get(m.Weapon1)?.kind) ? ["shield"] : [];
    return [types[key]];
  }

  function gearChoices(i, hero, key) {
    const draft = getDraft();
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
    const draft = getDraft();
    const m = draft.members[i], h = heroes.get(m?.Id);
    const current = key ? m[key] : m?.Id;
    const choices = key ? gearChoices(i,h,key) : [...heroes.values()]
      .filter(hero => hero.id === current || !draft.members.some(row => row.Id === hero.id))
      .sort((a,b) => Number(b.stars === 6) - Number(a.stars === 6));
    // Weapons depend on the current hero. Keep those searches temporary.
    const scope = !key ? "heroes" : key === "Relic" ? "relics" : types[key] === "orb" ? "cards" : null;
    const saved = scope ? listFilters(scope) : null;
    cardFilters(types[key] === "orb" ? choices : null, filter);
    const picker = choices.map(it=>({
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
        if (!m) draft.positions.push(pos || [12,3,19,9,...Array.from({length:20},(_,j)=>j+1)].find(n=>draft.positions.indexOf(n)===-1));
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

  return {accepted, choose};
}
