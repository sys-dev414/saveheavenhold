# SPDX-License-Identifier: Apache-2.0
"""Public diagnostic codes for rejected game requests, independent of game responses."""

import re
import zlib

# Each entry pairs a public label with exact validation messages from the handlers.
# Never interpolate exception or request data into either the code or its reference.
_REASONS = {
    "sign_in": ("Sign-in required", "Local guest sign-in required"),
    "auth_fields": ("Invalid sign-in fields", "Malformed local authentication request"),
    "header": ("Unsupported request header", "Unsupported API request header"),
    "body": (
        "Invalid or unsupported request body",
        "Invalid bootstrap JSON",
        "Unsupported bootstrap body type",
        "Truncated compressed JSON body",
        "Bootstrap JSON exceeds limit",
    ),
    "unimplemented": ("Operation not implemented", "API operation not implemented"),
    "import": (
        "Operation not supported on imported saves",
        "Imported-account operation requires its own validated contract",
    ),
    "campaign": (
        "Campaign test mode required",
        "Imported account requires campaign test mode for story feature rewards",
    ),
    "preset_slot": (
        "Invalid preset slot for this mode",
        "Use an available preset slot for this mode and preset type",
        "Select an existing supported preset within its mode's slots",
    ),
    "preset_order": (
        "Invalid preset name or order",
        "Invalid preset name or unsupported preset reordering",
    ),
    "preset_match": (
        "Missing or ambiguous preset",
        "Saved party preset is missing or ambiguous",
        "Saving requires an unambiguous party preset",
        "Deletion requires one existing unambiguous preset",
    ),
    "preset_size": (
        "Invalid party size for this mode",
        "Saved preset has an invalid number of characters",
        "Preset exceeds the roster size for this mode",
    ),
    "preset_fields": ("Unsupported hero fields", "Unsupported character preset fields"),
    "preset_hero": (
        "Invalid or duplicate hero",
        "Saved preset references an invalid or repeated owned character",
    ),
    "expedition_duplicate": (
        "Hero assigned to multiple slots",
        "An Expedition hero may occupy only one party slot",
    ),
    "equipment": (
        "Invalid or missing inventory equipment",
        "Saved preset references unowned equipment",
        "Option changes require one owned equipment item",
    ),
    "options_locked": (
        "Requires configured options and an unlocked option",
        "Target requires configured options and at least one unlocked option",
    ),
    "options_range": (
        "Saved options outside configured ranges",
        "Saved option does not match the configured public range",
        "Saved options do not match configured public weapon ranges",
    ),
    "options_stale": (
        "Pending options no longer match equipment",
        "Pending option proposal no longer matches the saved equipment",
    ),
    "options_missing": (
        "No pending options for this equipment",
        "No pending option proposal for this equipment",
    ),
    "calendar": (
        "Invalid or incomplete reward calendar",
        "Invalid native attendance reward calendar",
        "Incomplete native attendance reward calendar",
    ),
    "attendance_date": (
        "Invalid or future attendance date",
        "Invalid saved attendance date",
        "Saved attendance date is in the future",
    ),
    "attendance_count": (
        "Invalid attendance count for this calendar",
        "Saved attendance count is outside the reward calendar",
        "Invalid saved attendance count",
    ),
    "guild": ("Guild membership required", "Guild attendance requires guild membership"),
    "challenge": (
        "Incomplete challenge in batch",
        "Complete every requested challenge before claiming the batch",
    ),
    "challenge_group": (
        "Challenge group not configured",
        "Only configured challenge groups can be claimed",
    ),
    "raid_season": (
        "Boss does not match raid season",
        "Requested raid boss must belong to the requested season",
    ),
    "selection": ("Selection does not meet requirements",),
    "prerequisite": ("Required step not completed",),
    "catalog": ("Missing or invalid catalog",),
    "revision": ("Invalid or exhausted save revision",),
    "retry": ("Conflicting retry",),
    "saved_state": ("Saved data failed validation",),
    "resources": ("Insufficient resources",),
    "parameters": ("Unexpected request parameters",),
    "unsupported": ("Unsupported request or data",),
    "validation": ("Validation failed",),
    "unknown": ("Reason unavailable",),
}
_EXACT = {message: code for code, (_, *messages) in _REASONS.items() for message in messages}


def rejection_code(error):
    """Classify the outer PacketError, which also wraps handler validation errors."""
    message = error.args[0] if error.args else None
    if type(message) is not str:
        return "unknown"
    if message in _EXACT:
        return _EXACT[message]
    # Shared validation conventions across modes. Keep these labels deliberately broad.
    if message.endswith((" catalog", " catalogs")) and (
        message.startswith(("Invalid ", "Missing ")) or "require" in message
    ):
        return "catalog"
    if message.endswith(
        ("revision overflow", "revision limit reached", "revision exceeds the supported range")
    ) or (message.startswith("Invalid ") and message.endswith(" revision")):
        return "revision"
    if (
        "request identity was reused" in message
        or "retry differs from the saved request" in message
    ):
        return "retry"
    if message.startswith(("Select ", "Choose ")):
        return "selection"
    if message.startswith(("Complete ", "Start ", "Open ")) and " before " in message:
        return "prerequisite"
    if message.startswith("Invalid saved "):
        return "saved_state"
    if message.startswith("Insufficient "):
        return "resources"
    if message.endswith(" accepts no parameters"):
        return "parameters"
    if message.startswith("Unsupported "):
        return "unsupported"
    if message.startswith(("Invalid ", "Malformed ", "Missing ", "Unknown ", "Duplicate ")):
        return "validation"
    return "unknown"


def _module_id(module):
    return f"{zlib.crc32(module.encode('ascii')):08X}"


def rejection_detail(error):
    """Keep only a category and the location of the original project check.

    PacketError often wraps a ValueError. Never keep traceback objects, source
    paths, locals or any digest of exception messages or request contents.
    """
    detail = {"code": rejection_code(error)}
    for _ in range(8):  # Bound traversal even for circular exception chains.
        trace = error.__traceback__
        while trace is not None:
            module = trace.tb_frame.f_globals.get("__name__")
            line = trace.tb_lineno
            if (
                type(module) is str
                and module.startswith("guardian_tales.")
                and module.isascii()
                and line
                and 0 < line < 100000
            ):
                detail["ref"] = f"{_module_id(module)}-{line}"
            trace = trace.tb_next
        if not isinstance(error.__cause__, ValueError):
            break
        error = error.__cause__
    return detail


def rejection_label(detail):
    """Allow only public labels and strictly formatted source references."""
    if not isinstance(detail, dict):
        return _REASONS["unknown"][0]
    code = detail.get("code")
    if type(code) is not str or code not in _REASONS:
        return _REASONS["unknown"][0]
    label = _REASONS[code][0]
    ref = detail.get("ref")
    if isinstance(ref, str) and re.fullmatch(r"[0-9A-F]{8}-[1-9][0-9]{0,4}", ref):
        label += f" [ref {ref}]"
    return label


if __name__ == "__main__":
    # Developer lookup in the source checkout matching the reported release.
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Locate a launcher rejection reference.")
    parser.add_argument("reference")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    matches = []
    for path in root.rglob("*.py"):
        relative = path.relative_to(root.parent)
        module = ".".join(relative.with_suffix("").parts).removesuffix(".__init__")
        if module.isascii() and args.reference.startswith(_module_id(module) + "-"):
            matches.append(relative)
    if len(matches) != 1 or not re.fullmatch(r"[0-9A-F]{8}-[1-9][0-9]{0,4}", args.reference):
        parser.error("Unknown or ambiguous reference. Check the launcher release.")
    print(f"{matches[0].as_posix()}:{args.reference.split('-')[1]}")
