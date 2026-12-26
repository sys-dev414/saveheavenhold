// Pin writes to the document that opened the editor, even after a service refresh.
const panelInstance = document.body.dataset.panelInstance;
const warning = document.getElementById("session-warning");

async function panelRequest(url, options) {
  const response = await fetch(url, options);
  const instance = response.headers.get("X-Panel-Instance");
  if (instance && instance !== panelInstance) {
    warning.hidden = false;
    // Let restart polling finish. Editors must never refresh drafts from a different save.
    if (url !== "/api/services") throw new Error(warning.textContent.trim());
  }
  return response;
}

export function readState(url, options = {}) {
  return panelRequest(url, {cache: "no-store", ...options});
}

// Mastery applies the exact serialized draft it previewed.
export function postBody(url, body, options = {}) {
  if (!panelInstance) throw new Error("Restart the dashboard and reload this page before saving.");
  return panelRequest(url, {
    ...options,
    method: "POST",
    headers: {"Content-Type": "application/json", "X-Panel-Instance": panelInstance},
    body,
  });
}

export function postJson(url, payload, options) {
  return postBody(url, JSON.stringify(payload), options);
}
