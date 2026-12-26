# SPDX-License-Identifier: Apache-2.0
"""Render a published game mode snapshot as a lobby banner or a scrollable detail page."""

import json
import logging
from functools import lru_cache
from io import BytesIO

from guardian_tales.content.pixel_banner import PixelBanner
from guardian_tales.content.reference import ReferenceData

# Registered web-panel resources, with the horizontal focal point for each scene.
MODE_ART = {
    "Guild Raid": ("/map.png", None, 0.5),
    "Dungeon Kingdom Arena": ("/dka/arena-backdrop.jpg", None, 0.5),
    "Account": ("/expedition/forest.jpg", None, 0.6),
    "Colosseum": (None, "/orbital-lift/boss-crown.png", 0.6),
    "Towers": (None, "/towers/room_boss.png", 0.5),
    "Meteor Excavation": ("/meteor/excavation.webp", None, 0.7),
    "Kama-ZONE": ("/kamazone/lobby.jpg", None, 0.82),
    "Expedition": ("/expedition/world-map.webp", "/expedition/emblem.png", 0.64),
    "Guild Wars": ("/guild-war/troops.jpg", "/guild-war/fortress.png", 0.5),
    "Orbital Lift": ("/orbital-lift/elevator.jpg", None, 0.93),
    "Tetis": ("/tetis/skill-tree.jpg", None, 0.78),
}


@lru_cache(maxsize=64)
def font(size, bold=False):
    from PIL import ImageFont

    names = (
        ("segoeuib.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf")
        if bold
        else ("segoeui.ttf", "DejaVuSans.ttf", "Arial.ttf")
    )
    if bold == "display":
        names = ("seguibli.ttf", "DejaVuSans-BoldOblique.ttf", "Arial Bold Italic.ttf", *names)
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def panel_image(refs, path):
    from PIL import Image

    from guardian_tales.web_panel.routes import media_resource

    if path == "/map.png":
        root = refs.directory.parent / "resources/files/media/guildraid"
        for name in ("raid_bg_02.png", "v2.64_raid_bg_51.png", "v2.55_raid_bg_43.png"):
            try:
                with Image.open(root / name) as image:
                    return image.convert("RGBA")
            except (OSError, ValueError):
                continue
        return None
    if path:
        source = media_resource(path)
        if source and source[1].startswith("image/"):
            try:
                with Image.open(BytesIO(source[0](refs))) as image:
                    return image.convert("RGBA")
            except (OSError, ValueError, KeyError, ImportError):
                pass
    return None


def face_image(refs, frame):
    if not frame:
        return None
    from PIL import Image

    from guardian_tales.inventory_panel.hero_portraits import PORTRAITS

    try:
        with Image.open(BytesIO(PORTRAITS.read(refs, frame=frame))) as image:
            return image.convert("RGBA")
    except (OSError, ValueError, KeyError, ImportError):
        return None


def mode_illustration(refs, mode, size=(489, 165)):
    from PIL import Image, ImageDraw, ImageOps

    background, sprite, focus = MODE_ART.get(mode["name"], (None, None, 0.5))
    scene = panel_image(refs, mode.get("backdrop"))
    if scene is None:
        scene = panel_image(refs, background)
    actor = panel_image(refs, mode.get("sprite") or sprite)
    width, height = size
    if mode.get("teams") and mode["teams"][0].get("faces"):
        face = face_image(refs, mode["teams"][0]["faces"][0])
        if face:
            scene = Image.new("RGB", size, "#1c2e41")
            portrait = ImageOps.fit(face.convert("RGB"), (height, height))
            edge = Image.frombytes(
                "L", (height, 1), bytes(min(i * 4, 255) for i in range(height))
            ).resize(portrait.size)
            scene.paste(portrait, (width - height, 0), edge)
            actor = None
    tile = Image.new("RGB", (width, height), "#1c2e41")
    if scene is not None:
        # Let the illustration show on the right while preserving contrast under the labels.
        fitted = ImageOps.fit(
            scene.convert("RGB"), tile.size, Image.Resampling.LANCZOS, centering=(focus, 0.5)
        )
        ramp = bytes(
            round(244 * min(1, max(0, (x - width * 0.22) / (width * 0.61))) ** 1.9)
            for x in range(width)
        )
        tile.paste(fitted, mask=Image.frombytes("L", (width, 1), ramp).resize(tile.size))
    if actor is not None and (bounds := actor.getbbox()):
        box = (104, 112) if size[0] < 400 else (126, 132)
        actor = ImageOps.contain(actor.crop(bounds), box, Image.Resampling.NEAREST)
        tile.paste(
            actor,
            (width - (67 if width < 400 else 77) - actor.width // 2, (height - actor.height) // 2),
            actor,
        )
    mask = Image.new("L", tile.size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), radius=14, fill=255)
    tile.putalpha(mask)
    return tile, scene is not None or actor is not None


GOLD = "#ffcf70"
WHITE = "#f4f8ff"
MUTED = "#bfd0e6"
ACCENTS = {
    "Custom": "#72ddff",
    "Experimental": "#ffac96",
    "Active": "#78edd0",
    "Practice": "#cdb4ff",
    "Original": MUTED,
    "Unavailable": "#ffac96",
}
ELEMENTS = {
    "Light": "#ffe991",
    "Basic": "#f8eadd",
    "Dark": "#d8aaff",
    "Earth": "#ffb879",
    "Fire": "#ff998c",
    "Water": "#8cddff",
    "Space": "#f3a5ff",
}


def client_label(refs):
    info = refs.client
    return ("KR" if info["region"] == "kr" else "Global") + "  " + info["version"]


def overview(cards):
    # Old snapshots can still be requested while the next notice is being published.
    return [c for c in cards if c["name"] != "Account"][:10]


def compact(mode):
    title = mode["name"]
    summary, caption = mode["summary"], mode["caption"]
    if title == "Dungeon Kingdom Arena":
        title = "DKA"
        if best := mode.get("best"):
            caption = f"Best  {best['score']:,} pts"
    if title == "Towers" and mode.get("status") != "Unavailable":
        caption = ("F40 · " + mode["boss"]) if mode.get("boss") else "F40 · Original boss"
    if title == "Orbital Lift" and mode.get("currentFloor"):
        caption = f"Enemy Lv. {mode['currentFloor']['level']}"
        if "edited" in mode["caption"]:
            caption += " · " + mode["caption"].split(" · ")[-1]
    if title == "Tetis":
        caption = caption.replace("No floors cleared", "Floor 0")
    if title == "Guild Wars" and summary == "Practice disabled":
        summary = "Practice off"
    if title == "Expedition" and summary == "Original enemy levels":
        summary = "Original levels"
    if title == "Colosseum" and len(mode.get("teams", [])) == 3:
        caption = "3 practice slots"
    return title, summary, caption


def attack_label(card, index):
    attacks = card.get("attacks", [])
    if index >= len(attacks):
        return ""
    attack, jp = attacks[index]
    return " · ".join(filter(None, [f"{attack:,} ATK" if attack else "", "JP" if jp else ""]))


def banner(directory, cards):
    from PIL import Image, ImageDraw, ImageOps

    refs = ReferenceData(directory)
    image = Image.new("RGB", (1560, 680), "#0d1728")
    draw = ImageDraw.Draw(image)

    def label(x, y, value, size, color, width, bold=False):
        face = font(size, bold)
        while draw.textlength(value, font=face) > width and size > 15:
            size -= 1
            face = font(size, bold)
        if draw.textlength(value, font=face) > width:
            while value and draw.textlength(value + "…", font=face) > width:
                value = value[:-1]
            value += "…"
        draw.text((x, y), value, font=face, fill=color, anchor="lt")

    def status(x, y, item):
        name = item.get("status", "Original")
        accent = ACCENTS.get(name, MUTED)
        draw.ellipse((x, y + 3, x + 8, y + 11), fill=accent)
        label(x + 16, y, name.upper(), 17, accent, 175, True)

    def inset(tile, x, y, outline):
        mask = Image.new("L", tile.size)
        rect = (0, 0, tile.width - 1, tile.height - 1)
        ImageDraw.Draw(mask).rounded_rectangle(rect, 12, fill=255)
        image.paste(tile, (x, y), mask)
        draw.rounded_rectangle((x, y, x + rect[2], y + rect[3]), 12, outline=outline, width=2)

    # Header uses the same slanted gold rule and condensed title as the web panel.
    for i in range(0, 1624, 64):
        draw.polygon(
            [(i, 0), (i + 63, 0), (i + 5, 95), (i - 58, 95)],
            fill=(
                ("#1d314b" if i < 540 else "#17283e")
                if i % 128
                else ("#192e47" if i < 540 else "#15253a")
            ),
        )
    draw.line((0, 94, 1560, 94), fill="#3e546d")
    draw.rectangle((0, 92, 245, 95), fill=GOLD)
    for x in (259, 283):
        draw.rectangle((x, 92, x + 13, 95), fill=GOLD)
    draw.polygon([(37, 19), (53, 19), (48, 27), (32, 27)], fill=GOLD)
    label(64, 16, "GUARDIAN TALES", 17, GOLD, 250, True)
    label(31, 39, "GAME OVERVIEW", 49, WHITE, 478, "display")
    draw.rounded_rectangle((535, 30, 716, 67), 7, fill="#0b182a", outline="#426181")
    label(566, 40, client_label(refs).upper(), 20, "#b5e5ff", 150, True)
    label(1070, 38, "Select", 21, MUTED, 85)
    draw.rounded_rectangle((1144, 26, 1246, 70), 7, fill=GOLD)
    label(1167, 39, "Move", 22, "#1b2435", 70, True)
    label(1260, 38, "for details and account", 21, WHITE, 273)
    draw.line([(1507, 39), (1516, 48), (1507, 57)], fill=GOLD, width=3)

    raid, *modes = overview(cards)
    x, y = 26, 114
    panel = Image.new("RGB", (380, 544), "#17273d")
    scene = panel_image(refs, "/map.png")
    if scene:
        top = ImageOps.fit(scene.convert("RGB"), (380, 165))
        from PIL import ImageChops

        horizontal = Image.frombytes(
            "L", (380, 1), bytes(int(188 * (i / 379) ** 1.2) for i in range(380))
        )
        vertical = Image.frombytes(
            "L", (1, 165), bytes(round(255 * (1 - j / 165)) for j in range(165))
        )
        mask = ImageChops.multiply(horizontal.resize(top.size), vertical.resize(top.size))
        panel.paste(top, (0, 0), mask)
    inset(panel, x, y, "#997950")
    label(x + 20, y + 18, "GUILD RAID", 21, GOLD, 165, True)
    status(x + 195, y + 21, raid)
    label(x + 19, y + 54, raid["summary"], 36, WHITE, 336, "display")
    for i, (name, element) in enumerate(raid["details"][:4]):
        top = y + 108 + i * 92
        draw.line((x + 18, top, x + 361, top), fill="#344863")
        portrait = None
        frames = raid.get("portraits", [])
        if i < len(frames) and frames[i]:
            portrait = panel_image(refs, f"/raid/bosses/{frames[i]}.png")
        draw.rounded_rectangle(
            (x + 18, top + 12, x + 85, top + 79), 9, fill="#101e33", outline="#455d77"
        )
        if portrait and (bbox := portrait.getbbox()):
            actor = ImageOps.contain(portrait.crop(bbox), (62, 62), Image.Resampling.NEAREST)
            image.paste(actor, (x + 52 - actor.width // 2, top + 46 - actor.height // 2), actor)
        else:
            label(x + 36, top + 34, f"{i+1:02}", 25, GOLD, 44, True)
        label(x + 100, top + 21, name, 23, WHITE, 262, True)
        detail = " · ".join(filter(None, [element, attack_label(raid, i)]))
        label(x + 100, top + 53, detail, 19, ELEMENTS.get(element, MUTED), 263, True)
    draw.rounded_rectangle((x + 16, y + 482, x + 363, y + 526), 7, fill="#233852")
    label(x + 37, y + 495, raid.get("hp") or raid.get("caption", ""), 21, GOLD, 315, True)
    for index, mode in enumerate(modes):
        x, y = 420 + (index % 3) * 376, 114 + (index // 3) * 186
        panel, illustrated = mode_illustration(refs, mode, size=(362, 172))
        state = mode.get("status")
        inset(panel, x, y, {"Custom": "#467fa6", "Experimental": "#b5796d"}.get(state, "#3a526e"))
        title, summary, caption = compact(mode)
        status(x + 18, y + 18, mode)
        label(x + 17, y + 49, title, 28, WHITE, 216 if illustrated else 324, True)
        label(x + 18, y + 96, summary, 23, "#d4e5fb", 213 if illustrated else 324, True)
        if caption:
            label(x + 18, y + 133, caption, 19, MUTED, 218 if illustrated else 324)
    out = BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def text_banner(cards, client=""):
    image = PixelBanner(1560, 680, (13, 23, 40))
    white, light, gold = (244, 247, 250), (189, 208, 220), (255, 206, 114)
    panel = (32, 54, 75)

    def label(value, x, y, width, scale, color):
        value = value.upper().replace("·", "/").replace("–", "-")
        scale = max(2, min(scale, width // max(1, len(value) * 6 - 1)))
        limit = width // (scale * 6)
        image.text(
            value[: limit - 3] + "..." if len(value) > limit else value, y, scale, color, x=x
        )

    label("Guardian Tales / Game overview", 28, 30, 875, 5, white)
    label(client, 931, 36, 190, 3, gold)
    label("Move for details", 1200, 36, 323, 3, light)
    image.box(26, 87, 1508, 3, gold)
    raid, *modes = overview(cards)
    image.box(26, 114, 380, 544, panel)
    label("Guild Raid", 46, 136, 340, 4, gold)
    label(raid["summary"], 46, 184, 340, 5, white)
    for i, (name, element) in enumerate(raid["details"][:4]):
        y = 248 + i * 86
        label(name, 47, y, 335, 3, white)
        label(element + "  " + attack_label(raid, i), 47, y + 35, 335, 2, light)
    label(raid.get("hp", ""), 47, 606, 335, 3, gold)
    for i, mode in enumerate(modes):
        x, y = 420 + (i % 3) * 376, 114 + (i // 3) * 186
        image.box(x, y, 362, 172, panel)
        title, summary, caption = compact(mode)
        label(mode.get("status", "Original"), x + 18, y + 16, 326, 2, gold)
        label(title, x + 18, y + 49, 326, 4, white)
        label(summary, x + 18, y + 100, 326, 3, white)
        label(caption, x + 18, y + 135, 326, 2, light)
    return image.png()


# Change this stamp alongside a visual change so cached client URLs expire.
DESIGN = "game-overview-v1"


def renderer():
    # The backend publishes the URL. Only the CDN needs to load the image libraries.
    from importlib.util import find_spec

    try:
        if find_spec("PIL") is not None:
            return "art" if find_spec("UnityPy") is not None else "labels"
    except (ImportError, OSError, ValueError):
        pass
    return "text"


@lru_cache(maxsize=4)
def _render(directory, data, extension, revision, capabilities):
    cards = json.loads(data)
    if extension == "html":
        from .lobby_notice_details import detail_page

        return detail_page(ReferenceData(directory), cards)
    if capabilities == "text":
        return text_banner(cards, client_label(ReferenceData(directory)))
    return banner(directory, cards)


def render(directory, data, extension, revision=None):
    try:
        return _render(directory, data, extension, revision, renderer())
    except (ImportError, OSError) as exc:
        # A transient image failure must not pin the text version in the illustrated cache.
        if extension != "png":
            raise
        logging.getLogger(__name__).warning(
            "Lobby illustration unavailable (%s)", type(exc).__name__
        )
        return text_banner(json.loads(data), client_label(ReferenceData(directory)))
