import { el, equipmentColor, sizeItemSprite } from "/inventory-dom.js";

export function button(label, cls, action, title = label) {
  const b = el("button", cls, label);
  b.onclick = action;
  b.title = title;
  b.setAttribute("aria-label", title);
  return b;
}

export function image(src, cls, fallback) {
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

export function itemArt(item, lazy = false) {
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

export function portrait(h) {
  return h.raidBoss ? sprite(h) : image("/hero-face/" + h.spec + ".png", "", h.sprite);
}

export function sprite(h) {
  return image(h.sprite || "/hero-face/" + h.spec + ".png", "sprite", h.spriteFallback || "/hero-face/" + h.spec + ".png");
}

export function description(item) {
  return [item.name, item.stars + "★", "#" + item.id, item.detail].filter(Boolean).join(" · ");
}
