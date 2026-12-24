// Keep the raw Response. Each editor owns its conflict, validation and reload behavior.
export function readState(url, options = {}) {
  return fetch(url, {cache: "no-store", ...options});
}

// Mastery applies the exact serialized draft it previewed.
export function postBody(url, body, options = {}) {
  return fetch(url, {
    ...options,
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body,
  });
}

export function postJson(url, payload, options) {
  return postBody(url, JSON.stringify(payload), options);
}
