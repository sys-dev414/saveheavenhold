import { el, image, inventoryTile, equipmentColor, sizeItemSprite } from "/inventory-dom.js";
import { quantityFormat } from "/quantity-editor.js";

const ribbonLabels = {
  "book-complete": "Book complete", exclusive: "Exclusive weapon", "exclusive-collab": "Exclusive collaboration weapon",
  engraved: "Engraved", "engraved-max": "Maximum engraving bonus", "engraved-collab": "Engraved collaboration weapon",
};

// The list, detail pane and lazy dialogs share these renderers across inventory reloads.
export function createEquipmentArt(types, hasIcons) {
  function art(item, className) {
    const wrap = el("span", className);
    const fallback = el("span", "fallback", item.name.split(/\s+/u).slice(0, 2).map(w => w[0]).join("").toUpperCase());
    wrap.append(fallback);
    if (hasIcons()) {
      const visual = item.appearance || item.spec;
      const path = typeof visual === "string" ? "/weapon-sprite/" : "/icon/";
      const img = image(path + encodeURIComponent(visual) + ".png");
      img.hidden = true;
      img.onload = () => {
        if (types.has(item.kind) || item.kind === "custom") sizeItemSprite(img);
        fallback.hidden = true;
        img.hidden = false;
      };
      img.onerror = () => img.remove();
      wrap.append(img);
    }
    return wrap;
  }

  function decorateEquipment(square, item) {
    const labels = [];
    const color = equipmentColor(item);
    if (item.exclusiveHero) {
      const label = "Exclusive to " + (item.exclusiveHeroName || "hero #" + item.exclusiveHero);
      const face = image("/hero-face/" + item.exclusiveHero + ".png");
      face.className = "exclusive-portrait";
      face.alt = label;
      face.title = label;
      face.onerror = () => face.remove();
      square.append(face);
      labels.push(label);
    }
    if (types.has(item.kind) && color) square.dataset.equipmentColor = color;
    else delete square.dataset.equipmentColor;
    if (item.ribbons?.length) {
      const strip = el("span", "equipment-ribbons");
      for (const key of item.ribbons) {
        const icon = image("/type-icon/" + key + ".png");
        icon.alt = ribbonLabels[key] || key;
        icon.title = icon.alt;
        icon.onerror = () => icon.remove();
        strip.append(icon);
        labels.push(icon.alt);
      }
      square.append(strip);
    }
    return labels.join(" · ");
  }
  function tile(item, pressed, idLabel) {
    const button = inventoryTile({ ...item, idLabel, art: art(item, "tile-art"), selected: pressed,
      quantity: item.kind === "enhance" ? quantityFormat.format(item.amount) : null });
    button.dataset.grade = item.grade ?? "";
    const markers = decorateEquipment(button, item);
    if (item.appearance) button.querySelector(".tile-header").prepend(el("span","custom-mark","✦"));
    if (item.missing) {
      button.classList.add("missing");
      button.querySelector(".tile-header").prepend(el("span", "", "+"));
      button.title = item.name + " · Missing · Catalog #" + item.spec;
      button.setAttribute("aria-label", button.title);
    }
    if (markers) {
      button.title += " · " + markers;
      button.setAttribute("aria-label", button.title);
    }
    return button;
  }

  function drawEquipmentArt(target, item) {
    target.replaceChildren(...art(item, "").childNodes);
    target.title = decorateEquipment(target, item);
  }

  return {tile, drawEquipmentArt};
}
