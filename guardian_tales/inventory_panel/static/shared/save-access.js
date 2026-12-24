import { readState } from "/dashboard-api.js";

// Heroes and collections have their own refresh policies, but share the same triggers.
export function scheduleAccessCheck(check, {interval = 2500, onVisibility = true} = {}) {
  window.setInterval(check, interval);
  window.addEventListener("focus", check);
  if (onVisibility) document.addEventListener("visibilitychange", check);
}

export async function readSaveAccess(url = "/api/game/status") {
  const response = await readState(url, {signal: AbortSignal.timeout(4000)});
  if (!response.ok) throw new Error("Cannot verify save access.");
  return (await response.json()).writable;
}

// A save, a reload or a newer check supersedes any earlier status response.
export function watchSaveAccess({paused, update, unavailable, url}) {
  let generation = 0;
  function invalidate() {
    generation++;
  }

  async function check() {
    if (document.hidden || paused()) return;
    const request = ++generation;
    try {
      const writable = await readSaveAccess(url);
      if (request === generation) update(writable);
    } catch {
      if (request === generation) update(false, unavailable);
    }
  }

  scheduleAccessCheck(check);
  return {check, invalidate};
}
