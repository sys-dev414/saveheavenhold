import { confirmAction } from "/panel.js";
import { $, el } from "/inventory-dom.js";

// Presets contain only target levels and a budget. Revalidate each loaded draft
// against the current account and catalog before it can be applied.
const storageKey = "guardian-mastery.presets.v1";

export function bindPresets({getPlan, fields, number, show, setDraft}) {
  function readPresets() {
    const presets = JSON.parse(localStorage.getItem(storageKey) ?? "[]");
    if (!Array.isArray(presets)) throw new Error();
    return presets;
  }

  function renderPresets() {
    const {state, costs} = getPlan();
    const list = $("saved");
    list.replaceChildren();
    try {
      const presets = readPresets();
      if (!presets.length) list.append(el("p", "", "No presets saved yet."));
      for (const preset of presets) {
        const row = el("div", "preset"), text = el("div");
        const compatible = preset.levels && Object.keys(preset.levels).length === fields.size &&
          state.skills.every(s => {
            const level = preset.levels[s.id];
            return Number.isInteger(level) && level >= 0 && level <= state.maxLevel;
          });
        const amount = compatible ? Object.values(preset.levels).reduce((sum, level) => sum + costs[level], 0) : 0;
        text.append(el("strong", "", preset.name), el("small", "", compatible
          ? number.format(amount) + " points" + (preset.budget ? " · Budget " + preset.budget : "")
          : "Incompatible skill catalog"));
        const load = el("button", "", "Load"), remove = el("button", "delete-copy-button", "Delete");
        load.disabled = !compatible;
        load.onclick = () => {
          $("budget").value = preset.budget || "";
          setDraft(skill => preset.levels[skill.id]);
          $("setups").close();
        };
        remove.onclick = async () => {
          if (await confirmAction("Delete preset", "Delete preset “" + preset.name + "”?", "Delete", true)) updatePresets(preset.name);
        };
        row.append(text, load, remove);
        list.append(row);
      }
    } catch {
      show("setup-status", "Cannot read presets. Check browser storage.");
    }
  }

  async function updatePresets(name, preset) {
    try {
      const presets = readPresets();
      const others = presets.filter(item => item.name !== name);
      if (preset) {
        if (others.length !== presets.length && !await confirmAction("Replace preset", "Replace preset “" + name + "”?", "Replace", true)) return;
        others.unshift(preset);
      }
      localStorage.setItem(storageKey, JSON.stringify(others));
      $("setup-name").value = "";
      show("setup-status", preset ? "Preset saved." : "Preset deleted.");
      renderPresets();
    } catch {
      show("setup-status", "Cannot update presets. Check browser storage.");
    }
  }

  $("presets").onclick = () => {
    show("setup-status", $("save").disabled ? "Resolve the plan warnings before saving a preset." : "");
    renderPresets();
    $("setups").showModal();
  };
  $("close").onclick = () => $("setups").close();
  $("save-setup").onsubmit = event => {
    event.preventDefault();
    const name = $("setup-name").value.trim();
    if ($("save").disabled) return;
    if (!name) return show("setup-status", "Enter a preset name.");
    const levels = Object.fromEntries([...fields].map(([id, field]) => [id, field.input.valueAsNumber]));
    updatePresets(name, {name, levels, budget: $("budget").value.trim()});
  };
}
