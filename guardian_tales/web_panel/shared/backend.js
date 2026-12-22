import { guardNavigation, notify } from "/panel.js";

const root = document.getElementById("service-controls");
const header = document.querySelector(".dashboard-header");

const sectionPaths = {
  modes: ["/raid", "/dka", "/colosseum", "/guild-war", "/meteor", "/kamazone", "/expedition", "/towers", "/orbital-lift", "/tetis"],
  inventory: ["/equipment", "/card", "/costume", "/relics", "/merch", "/heroes", "/consumables", "/mastery", "/account"],
};

function navigation() {
  const tabs = header.querySelector(".dashboard-tabs");
  const current = tabs.querySelector("[aria-current]");
  for (const link of header.querySelectorAll(".dashboard-sections a")) {
    const section = link.pathname === "/raid" ? "modes" : "inventory";
    try {
      const key = "dashboard.last." + section;
      if (link.hasAttribute("aria-current")) sessionStorage.setItem(key, current.pathname);
      const last = sessionStorage.getItem(key);
      if (sectionPaths[section].includes(last)) link.href = last;
    } catch { /* Section links still work when browser storage is disabled. */ }
  }

  const before = document.createElement("button"), after = document.createElement("button");
  const resize = () => {
    before.disabled = tabs.scrollLeft < 1;
    after.disabled = tabs.scrollWidth - tabs.clientWidth - tabs.scrollLeft < 1;
    tabs.parentElement.classList.toggle("scrollable", tabs.scrollWidth > rail.clientWidth + 1);
  };
  for (const [button, direction] of [[before, -1], [after, 1]]) {
    button.type = "button";
    button.className = "tab-scroll";
    button.textContent = direction < 0 ? "‹" : "›";
    button.setAttribute("aria-label", direction < 0 ? "Scroll tabs left" : "Scroll tabs right");
    button.onclick = () => tabs.scrollBy({left: direction * tabs.clientWidth * .72});
  }
  const rail = document.createElement("div");
  rail.className = "dashboard-rail";
  tabs.replaceWith(rail);
  rail.append(before, tabs, after);
  const reveal = () => {
    const rect = current.getBoundingClientRect(), viewport = tabs.getBoundingClientRect();
    if (rect.left < viewport.left || rect.right > viewport.right) {
      tabs.scrollLeft += rect.left - viewport.left - (viewport.width - rect.width) / 2;
    }
  };
  tabs.addEventListener("scroll", resize);
  new ResizeObserver(() => { resize(); reveal(); }).observe(rail);
  resize();
  reveal();
  guardNavigation(header);
}
if (header) navigation();

async function services() {
  const response = await fetch("/api/services", {cache: "no-store", signal: AbortSignal.timeout(2500)});
  if (!response.ok) throw new Error("Could not read local services.");
  return (await response.json()).services;
}

const expiryFormat = new Intl.DateTimeFormat(undefined, {
  year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", timeZoneName: "short",
});

function certificateDates(expiry) {
  const dates = document.createElement("dl");
  dates.className = "service-certificates";
  for (const [key, label] of [["server", "Server certificate expires"], ["authority", "Certificate authority expires"]]) {
    const term = document.createElement("dt");
    term.textContent = label;
    const value = document.createElement("dd");
    const timestamp = Date.parse(expiry?.[key]);
    if (Number.isFinite(timestamp)) {
      const time = document.createElement("time");
      time.dateTime = expiry[key];
      time.textContent = expiryFormat.format(timestamp);
      value.append(time);
    } else {
      value.textContent = "Unavailable";
    }
    dates.append(term, value);
  }
  return dates;
}

if (root) {
  const menu = document.createElement("details");
  menu.className = "service-menu";
  const heading = document.createElement("summary");
  const indicator = document.createElement("span");
  indicator.className = "service-indicator";
  indicator.textContent = "Checking";
  const label = document.createElement("span");
  label.textContent = "Services";
  heading.setAttribute("aria-label", "Services");
  indicator.id = "backend-state";
  heading.setAttribute("aria-describedby", indicator.id);
  heading.append(indicator, label);
  const popover = document.createElement("div");
  popover.className = "service-popover";
  const list = document.createElement("div");
  const status = document.createElement("p");
  status.setAttribute("role", "status");
  popover.append(list, status);
  menu.append(heading, popover);
  root.append(menu);
  let pending = false;

  let checking = false;
  function showState(rows) {
    const games = rows.filter(row => row.id === "game");
    const state = games.some(row => row.canStop) ? "Running" :
      games.some(row => row.stopped) ? "Stopped" :
      games.some(row => row.instance) ? "Unknown" : "Offline";
    indicator.dataset.state = state;
    indicator.textContent = state;
    indicator.title = "Game backend · " + state;
    heading.title = indicator.title;
  }

  async function checkState() {
    if (document.hidden || checking || pending || menu.open) return;
    checking = true;
    try {
      const rows = await services();
      if (!pending && !menu.open) showState(rows);
    } catch {
      if (!pending && !menu.open) unknown();
    } finally { checking = false; }
  }
  function unknown() {
    indicator.dataset.state = "Unknown";
    indicator.textContent = "Unknown";
    indicator.title = "Cannot reach local services";
    heading.title = indicator.title;
  }
  checkState();
  window.setInterval(checkState, 10000);
  document.addEventListener("visibilitychange", checkState);

  function render(rows) {
    showState(rows);
    list.replaceChildren();
    for (const row of rows) {
      const line = document.createElement("div");
      line.className = "service-row";
      const label = document.createElement("span");
      const repeated = rows.filter(other => other.id === row.id).length > 1;
      label.textContent = row.label + (repeated ? " (" + row.port + ")" : "") +
        (row.stopped ? " (stopped)" : "");
      const actions = document.createElement("div");
      actions.className = "service-actions";
      if (row.id === "game") {
        const stop = document.createElement("button");
        stop.type = "button";
        stop.disabled = pending || !row.canStop;
        stop.textContent = "Stop";
        stop.setAttribute("aria-label", "Stop " + row.label);
        stop.title = "Close Guardian Tales, then stop the backend for inventory edits.";
        stop.onclick = () => control(row, "stop");
        actions.append(stop);
      }
      const action = document.createElement("button");
      action.type = "button";
      action.disabled = pending || !row.instance;
      action.textContent = row.instance ? "Restart" : "Offline";
      action.setAttribute("aria-label", "Restart " + label.textContent);
      action.onclick = () => control(row, "restart");
      actions.append(action);
      line.append(label, actions);
      if (row.id === "game" && row.instance) line.append(certificateDates(row.certificateExpiry));
      list.append(line);
    }
  }

  async function control(row, action) {
    if (pending) return;
    pending = true;
    for (const btn of list.querySelectorAll("button")) btn.disabled = true;
    const stopping = action === "stop";
    if (row.id === "game") {
      indicator.dataset.state = "Pending";
      indicator.textContent = stopping ? "Stopping" : "Restarting";
    }
    status.textContent = (stopping ? "Stopping " : "Restarting ") + row.label + "…";
    try {
      const reply = await fetch("/api/services/" + action, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id: row.id, instance: row.instance}), signal: AbortSignal.timeout(5000),
      });
      if (!reply.ok) throw new Error((await reply.json()).error);
      for (let attempt = 0; attempt < 45; attempt++) {
        await new Promise(resolve => setTimeout(resolve, 750));
        let rows;
        try { rows = await services(); } catch { continue; }
        const ready = rows.find(s => s.id === row.id && s.port === row.port &&
          (stopping ? s.stopped : s.instance && s.instance !== row.instance));
        if (ready) {
          status.textContent = stopping ? "Game backend stopped. Inventory editing is available. " +
            "Choose Restart when finished, then reopen Guardian Tales." : row.label + " restarted.";
          notify(status.textContent);
          return;
        }
      }
      throw new Error(row.label + (stopping ? " has not stopped." : " has not returned.") + " Check its terminal.");
    } catch (error) {
      status.textContent = error.message;
      notify(error.message, true);
    } finally {
      pending = false;
      try { render(await services()); } catch { unknown(); list.replaceChildren(); }
    }
  }

  menu.addEventListener("toggle", async () => {
    if (menu.open && !pending) {
      try { render(await services()); } catch (error) { unknown(); list.replaceChildren(); status.textContent = error.message; }
    }
  });
  menu.addEventListener("keydown", event => {
    if (event.key === "Escape") { menu.open = false; heading.focus(); }
  });
  document.addEventListener("pointerdown", event => {
    if (menu.open && !menu.contains(event.target)) menu.open = false;
  });
}
