export const $ = id => document.getElementById(id);

export function feedback(message, error = false, info = false) {
  notify(message, error, info);
  const node = $("feedback");
  node.textContent = message;
  node.dataset.error = String(error);
  node.hidden = !message;
}

export function setArtwork(image, url) {
  if (image.getAttribute("src") === url) return;
  image.decoding = "async";
  image.hidden = !url;
  image.style.visibility = "hidden";
  if (!url) {
    image.removeAttribute("src");
    return;
  }
  image.onload = () => { image.style.visibility = ""; };
  image.onerror = () => { image.hidden = true; };
  image.src = url;
}

export function elementIcon(element, available) {
  const image = document.createElement("img");
  image.className = "element-icon";
  image.alt = "";
  image.hidden = true;
  if (available && element) setArtwork(image, "/elements/" + encodeURIComponent(element) + ".png");
  return image;
}

// Keep the editor's inline feedback available after the floating notice closes.
let notice, noticeTimer;
export function notify(message, error = false, info = false) {
  if (!message || message.endsWith("…")) return;
  clearTimeout(noticeTimer);
  notice?.remove();
  notice = document.createElement("aside");
  notice.className = "dashboard-notice";
  notice.dataset.tone = error ? "error" : info ? "info" : "success";
  const icon = document.createElement("span");
  icon.setAttribute("aria-hidden", "true");
  icon.textContent = error ? "!" : info ? "i" : "✓";
  const text = document.createElement("p");
  text.textContent = message;
  const close = document.createElement("button");
  close.type = "button";
  close.setAttribute("aria-label", "Dismiss notification");
  close.textContent = "×";
  close.onclick = () => notice.remove();
  notice.append(icon, text, close);
  document.body.append(notice);
  if (!error) noticeTimer = setTimeout(() => notice.remove(), 4800);
}

export function confirmAction(title, message, action, danger = false) {
  if (document.querySelector(".dashboard-confirm[open]")) return Promise.resolve(false);
  const dialog = document.createElement("dialog");
  dialog.className = "dashboard-confirm";
  dialog.dataset.tone = danger ? "danger" : "normal";
  dialog.setAttribute("aria-labelledby", "confirmation-heading");
  dialog.setAttribute("aria-describedby", "confirmation-text");
  const heading = document.createElement("h2");
  heading.id = "confirmation-heading";
  heading.textContent = title;
  const description = document.createElement("p");
  description.id = "confirmation-text";
  description.textContent = message;
  const footer = document.createElement("div");
  const cancel = document.createElement("button");
  cancel.type = "button";
  cancel.autofocus = true;
  cancel.textContent = "Cancel";
  cancel.onclick = () => dialog.close();
  const accept = document.createElement("button");
  accept.type = "button";
  accept.textContent = action;
  accept.onclick = () => dialog.close("accept");
  footer.append(cancel, accept);
  dialog.append(heading, description, footer);
  document.body.append(dialog);
  return new Promise(resolve => {
    dialog.onclose = () => {
      dialog.remove();
      resolve(dialog.returnValue === "accept");
    };
    dialog.showModal();
  });
}

const edits = new Set();
function warnBeforeExit(event) {
  event.preventDefault();
  event.returnValue = true;
}

export function setPending(editor, changed) {
  if (changed) edits.add(editor);
  else edits.delete(editor);
  const header = document.querySelector(".dashboard-header");
  header?.classList.toggle("has-edits", edits.size > 0);
  if (edits.size) window.addEventListener("beforeunload", warnBeforeExit);
  else window.removeEventListener("beforeunload", warnBeforeExit);
}

export function confirmDiscard() {
  if (!edits.size) return true;
  return confirmAction("Unsaved changes",
    "Discard the pending changes in " + [...edits].join(", ") + " before switching selection?",
    "Discard", true);
}

export function guardNavigation(header) {
  header.addEventListener("click", async event => {
    const link = event.target.closest("a[href]");
    if (!link || !edits.size || event.defaultPrevented || event.button || event.metaKey ||
        event.ctrlKey || event.shiftKey || event.altKey || link.target === "_blank") return;
    event.preventDefault();
    const destination = link.href;
    const message = "You have unsaved changes in " + [...edits].join(", ") +
      ". Leave this page and discard them?";
    if (!await confirmAction("Unsaved changes", message, "Discard and leave", true)) return;
    window.removeEventListener("beforeunload", warnBeforeExit);
    location.assign(destination);
  });
  window.addEventListener("pageshow", () => {
    if (edits.size) window.addEventListener("beforeunload", warnBeforeExit);
  });
}

export async function withLoading(id, request) {
  const target = $(id);
  target.setAttribute("aria-busy", "true");
  target.classList.add("loading-cards");
  try {
    return await request;
  } finally {
    target.removeAttribute("aria-busy");
    target.classList.remove("loading-cards");
  }
}

// Store list controls only. Explicit links always win over the last local view.
export function preference(key) {
  try { return localStorage.getItem("dashboard." + key); }
  catch { return null; }
}

export function savePreference(key, value) {
  try { localStorage.setItem("dashboard." + key, value); }
  catch { /* The current view still works without browser storage. */ }
}

export function listFilters(scope = "") {
  return new URLSearchParams(preference("filters." + location.pathname + "." + scope) || "");
}

export function rememberFilters(values, scope = "") {
  const filters = new URLSearchParams(values);
  filters.delete("id");
  savePreference("filters." + location.pathname + "." + scope, filters.toString());
}

export function restoreChoice(select, value) {
  if (Array.from(select.options).some(option => option.value === value)) select.value = value;
}
