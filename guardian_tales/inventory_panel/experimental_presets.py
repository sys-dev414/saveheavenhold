# SPDX-License-Identifier: Apache-2.0
"""Preview and remove only the saved presets that reference departing experimental heroes."""

import hashlib
import json
from collections import Counter

from guardian_tales.accounts.snapshots import PRESET_OVERLAYS, preserved_read
from guardian_tales.core.limits import MAX_REVISION
from guardian_tales.core.validation import integer
from guardian_tales.modes.expedition.coop_presets import ROLES

COOP = "CoopExpeditionSlots"
LEGACY = "UserPartyPreset"


def member_ids(key, preset):
    if key == COOP:
        members = [(preset or {}).get(role) for role in ROLES]
    else:
        members = [
            member
            for party in preset.get("Parties", [preset])
            for member in party.get("Characters") or []
        ]
    return {m.get("Id") if isinstance(m, dict) else m for m in members}


def linked_presets(db, profile, targets, *, delete=False):
    """Read imported and local groups. Writes share the caller's offline transaction."""
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    captured = preserved_read(db, "/preset/get-presets") or {}
    links = []
    for table, key in (*PRESET_OVERLAYS, (None, LEGACY)):
        group = profile.get(key) if key == LEGACY else captured.get(key)
        if table in tables:
            row = db.execute(f"SELECT value FROM {table} WHERE id=1").fetchone()
            if row:
                group = json.loads(row[0])
        if not group:
            continue
        presets = (
            list(group.items()) if key == COOP else [(p.get("Id"), p) for p in group["Presets"]]
        )
        counts = Counter(i for i, _ in presets)
        removed = set()
        for ident, preset in presets:
            affected = targets.intersection(member_ids(key, preset))
            if not affected:
                continue
            if key == COOP:
                if ident not in ("0", "1", "2", "3", "4", "5"):
                    raise ValueError("Invalid Co-op Expedition slot.")
                label = f"Co-op Expedition slot {int(ident) + 1}"
            else:
                if not integer(ident) or counts[ident] != 1:
                    raise ValueError("Invalid or ambiguous saved preset.")
                label = f"{preset.get('Name') or 'Preset'} (#{ident})"
                if key != LEGACY and ident in profile["User"].get("SelectedPresetId", {}).values():
                    label += " · selected"
            signature = json.dumps([key, ident, preset, label], sort_keys=True).encode()
            links.append(
                dict(
                    label=label,
                    token=hashlib.sha256(signature).hexdigest(),
                    members=sorted(affected),
                )
            )
            removed.add(ident)
        if not removed or not delete:
            continue

        if key == COOP:
            # Slots are fixed. Clear the complete loadout but retain the slot identity.
            for slot in removed:
                group[slot].update(dict.fromkeys(ROLES))
        else:
            group["Presets"] = [p for ident, p in presets if ident not in removed]
            if key != LEGACY or "Cas" in group:
                if not integer(group.get("Cas"), MAX_REVISION - 1):
                    raise ValueError("Invalid preset group revision.")
                group["Cas"] += 1
            if key != LEGACY:
                selected = profile["User"].get("SelectedPresetId", {})
                for mode, current in selected.items():
                    if current and current in removed:
                        selected[mode] = 0
            if key == "UserPartyPreset2":
                formations = profile.get("UserColosseum", {}).get("Formations") or {}
                for ident in removed:
                    if 600 <= ident < 700:
                        formations.pop(str(ident), None)
                        if "colosseum_attack_formations" in tables:
                            db.execute(
                                "DELETE FROM colosseum_attack_formations WHERE preset_id=?",
                                (ident,),
                            )
        if table:
            # Preserve the immutable imported seed, including when its last team is removed.
            db.execute(
                f"CREATE TABLE IF NOT EXISTS {table} (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL)"
            )
            db.execute(
                f"INSERT INTO {table} VALUES(1,?) ON CONFLICT(id) DO UPDATE SET value=excluded.value",
                (json.dumps(group, separators=(",", ":")),),
            )
    return links
