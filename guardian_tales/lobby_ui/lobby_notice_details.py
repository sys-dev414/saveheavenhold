# SPDX-License-Identifier: Apache-2.0
"""The read-only, self-contained mode guide opened by the lobby's Move button."""

import base64
from html import escape
from io import BytesIO

from guardian_tales.content.reference import TEMPLATES

from .lobby_notice_art import attack_label, client_label, face_image, mode_illustration, panel_image

STYLES = TEMPLATES / "lobby_details.css"
SHORT_NAMES = {"Guild Raid": "Raid", "Dungeon Kingdom Arena": "DKA"}


def image_tag(image, kind, **options):
    encoded = BytesIO()
    image.save(encoded, **options)
    mime = "jpeg" if options["format"] == "JPEG" else "png"
    data = base64.b64encode(encoded.getvalue()).decode("ascii")
    return f'<img class="{kind}" alt="" src="data:image/{mime};base64,{data}">'


def portrait(refs, path):
    if not path:
        return ""
    try:
        image = panel_image(refs, path)
    except ImportError:
        return ""
    if image is None or not (bounds := image.getbbox()):
        return ""
    image = image.crop(bounds)
    image.thumbnail((96, 96))
    return image_tag(image, "portrait", format="PNG")


def heading_art(refs, card):
    try:
        tile, illustrated = mode_illustration(refs, card)
    except ImportError:
        return ""
    return image_tag(tile.convert("RGB"), "scene", format="JPEG", quality=84) if illustrated else ""


def facts(rows):
    entries = "".join(
        f"<div><dt>{escape(key)}</dt><dd>{escape(value)}</dd></div>" for key, value in rows
    )
    return f'<dl class="facts">{entries}</dl>'


def group(title, contents):
    return f'<section class="group"><h3>{escape(title)}</h3>{contents}</section>'


def lineup(refs, card, raid):
    tiles = []
    art_keys = card.get("portraits" if raid else "slimeElements", [])
    for index, (label, value) in enumerate(card["details"]):
        key = art_keys[index] if index < len(art_keys) else None
        path = f"/raid/bosses/{key}.png" if raid else f"/dka/slimes/{key}.png"
        active = not raid and index + 1 == card.get("selectedDay")
        if raid:
            slot, name = f"Encounter {index + 1:02}", label
            note = " · ".join(filter(None, [value, attack_label(card, index)]))
        else:
            name, _, note = value.partition(" · ")
            slot = label
        selected = '<span class="current">Selected</span>' if active else ""
        sprite = portrait(refs, path) if key else ""
        tiles.append(
            f'<li class="{"active" if active else ""}"><div class="slot">{escape(slot)}{selected}</div>'
            f'<div class="unit">{sprite}<div><strong>{escape(name)}</strong>'
            f'<span class="note">{escape(note)}</span></div></div></li>'
        )
    return group(
        "Boss lineup" if raid else "Weekly rotation",
        '<ol class="lineup">' + "".join(tiles) + "</ol>",
    )


def stage_groups(rows):
    areas = {}
    for label, value in rows:
        area, separator, name = label.partition(" · ")
        if not separator or not area.startswith("Area "):
            area, name = "Other stages", label
        stage, _, ident = name.rpartition(" (")
        if not stage:
            stage = name
        if stage.isdecimal():
            stage = "Stage " + stage
        ident = ident.removesuffix(")")
        areas.setdefault(area, []).append(
            f"<div><dt>{escape(stage)}<small>{escape(ident)}</small></dt><dd>{escape(value)}</dd></div>"
        )
    sections = []
    for area, entries in areas.items():
        count = len(entries)
        sections.append(
            f'<details><summary>{escape(area)}<span>{count} {"stage" if count == 1 else "stages"}</span></summary>'
            f'<dl class="facts">{"".join(entries)}</dl></details>'
        )
    return group("Stage levels", "".join(sections))


def faces(refs, frames):
    output = []
    for frame in frames[:4]:
        try:
            image = face_image(refs, frame)
        except ImportError:
            image = None
        if image is None:
            output.append('<span class="no-face" aria-label="Hero">◆</span>')
        else:
            image.thumbnail((96, 96))
            output.append(image_tag(image, "face", format="PNG"))
    return '<div class="faces">' + "".join(output) + "</div>"


def rivals(refs, teams):
    entries = []
    for i, team in enumerate(teams, 1):
        slot = f"Opponent {i:02}" if len(teams) > 1 else "Defense"
        if team["auto"]:
            slot += " · Auto"
        entries.append(
            f'<li><span class="slot">{slot}</span><strong>{escape(team["name"])}</strong>{faces(refs,team["faces"])}</li>'
        )
    return group("Practice opponents", '<ol class="lineup rivals">' + "".join(entries) + "</ol>")


def record(refs, card):
    best = card.get("best")
    if not best:
        return group("Personal best", '<p class="empty">No record for this rotation and day.</p>')
    return group(
        "Personal best",
        '<div class="best">'
        + facts([("Score", f"{best['score']:,}"), ("Damage", f"{best['damage']:,}")])
        + faces(refs, best["portraits"])
        + "</div>",
    )


def account_details(card):
    bonuses = card.get("bonuses") or [("Collection data", "Unavailable")]
    content = card.get("experimental") or [("Items and heroes", "None")]
    return (
        group("Progress", facts(card["details"]))
        + group("Custom collection bonuses", facts(bonuses))
        + group("Experimental inventory", facts(content))
    )


def mode_details(refs, card):
    name, rows = card["name"], card["details"]
    if card.get("status") == "Unavailable":
        return '<p class="empty">No settings are available for this mode.</p>'
    if name == "Account":
        return account_details(card)
    if name == "Colosseum" and card.get("teams"):
        return rivals(refs, card["teams"])
    if name == "Towers":
        boss = card.get("boss", "Original boss")
        if card.get("phase"):
            boss += f" · {card['phase']}"
        return group("Normal Tower", facts([("Floor 40", boss)])) + (
            group("Edited floors", facts(rows)) if rows else ""
        )
    if name == "Meteor Excavation":
        return group("Excavation", facts(rows or [("Schedule", "Original calendar")]))
    if name == "Orbital Lift":
        parts = []
        if floor := card.get("currentFloor"):
            enemies = floor["units"] or [("Enemies", "None")]
            parts.append(
                group(
                    "Next floor formation", facts([("Enemy level", str(floor["level"])), *enemies])
                )
            )
        if rows:
            parts.append(group("Edited floors", facts(rows)))
        return "".join(parts)
    if not rows:
        hints = {
            "Expedition": "No custom stage levels are applied.",
            "Guild Wars": "No practice phase is selected.",
            "Kama-ZONE": "The installed regional schedule is in use.",
        }
        return '<p class="empty">' + hints.get(name, "No additional settings.") + "</p>"
    if name == "Dungeon Kingdom Arena":
        return record(refs, card) + lineup(refs, card, False)
    if name == "Guild Raid":
        return lineup(refs, card, True)
    if name == "Expedition":
        return stage_groups(rows)
    if name == "Kama-ZONE":
        calendar = group("Season calendar", facts(rows[:3]))
        return calendar + (group("Benefits", facts(rows[3:])) if len(rows) > 3 else "")
    if name == "Tetis":
        loadout, seasons, specialties = [], [], []
        for key, value in rows:
            if key.removeprefix("Season ").isdecimal():
                seasons.append((key, value))
            elif " · " in key:
                specialties.append((key, value))
            else:
                loadout.append((key, value))
        return "".join(
            group(title, facts(entries))
            for title, entries in (
                ("Loadout", loadout),
                ("Season progress", seasons),
                ("Specialties", specialties),
            )
            if entries
        )
    return group("Practice settings", facts(rows))


def detail_page(refs, cards):
    controls, labels, pages, rules = [], [], [], []
    for index, card in enumerate(cards):
        toggle, panel = f"mode-{index}", f"sheet-{index}"
        name = escape(card["name"])
        short = escape(SHORT_NAMES.get(card["name"], card["name"]))
        controls.append(
            f'<input class="switch" type="radio" id="{toggle}" name="mode" aria-label="{name}" '
            f'aria-controls="{panel}"{" checked" if index == 0 else ""}>'
        )
        status = escape(card.get("status", "Original"))
        badge = "◆" if card["name"] == "Account" else f"{index+1:02}"
        labels.append(f'<label for="{toggle}"><small>{badge}</small>{short}</label>')
        rules.extend(
            (
                f"#{toggle}:checked ~ main #{panel} {{display:block}}",
                f'#{toggle}:checked ~ .modes [for="{toggle}"] {{background:var(--chosen);color:var(--gold);border-color:var(--gold)}}',
                f'#{toggle}:focus-visible ~ .modes [for="{toggle}"] {{outline:2px solid white;outline-offset:2px}}',
            )
        )
        caption = f'<p>{escape(card["caption"])}</p>' if card["caption"] else ""
        hp = f'<p class="hp">{escape(card["hp"])}</p>' if card.get("hp") else ""
        state = f'<span class="state" data-state="{status}">{status}</span>'
        pages.append(
            f'<article id="{panel}" aria-labelledby="{panel}-title"><header class="hero">'
            f'{heading_art(refs, card)}<div class="hero-copy"><h2 id="{panel}-title">{name} {state}</h2>'
            f'<strong>{escape(card["summary"])}</strong>{caption}{hp}</div></header>'
            f"{mode_details(refs, card)}</article>"
        )
    region = escape(client_label(refs))
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>Guardian Tales · Game overview</title><style>"
        + STYLES.read_text(encoding="utf-8")
        + "\n".join(rules)
        + '</style></head><body><div class="reader">'
        f'<header class="mast"><div><b>Guardian Tales</b><h1>Game overview</h1></div><span>{region}</span></header><div class="layout">'
        + "".join(controls)
        + '<div class="modes">'
        + "".join(labels)
        + "</div><main>"
        + "".join(pages)
        + "</main></div></div></body></html>"
    ).encode()
