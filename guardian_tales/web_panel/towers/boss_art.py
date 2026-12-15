# SPDX-License-Identifier: Apache-2.0
"""Static previews assembled from the installed character atlases."""

import re
from functools import lru_cache
from io import BytesIO
from math import ceil, cos, floor, radians, sin
from struct import unpack
from threading import Lock

from guardian_tales.modes import tower_boss
from guardian_tales.panel_common.art_cache import cached_art
from guardian_tales.web_panel.artwork import BOSSES, CHARACTERS, ELEMENT_FRAMES, UI

_lock = Lock()
_FRAMES = {
    100942: (BOSSES, "boss_demon"),
    100081: (BOSSES, "boss_sapa"),
    102038: (BOSSES, "boss_invader_b"),
    101948: (BOSSES, "boss_snowman_general_b"),
    100846: (BOSSES, "boss_invader_director_b"),
    101099: (BOSSES, "boss_invader_terrorist_b"),
    110843: (BOSSES, "boss_carmen_b"),
    104125: (BOSSES, "boss_portrait_b"),
    105446: (CHARACTERS, "dokkaebi_myth"),
    105471: (CHARACTERS, "wrestler_myth"),
    105514: (CHARACTERS, "summer_android_myth"),
    105544: (CHARACTERS, "villain_redhood_myth"),
    101078: (CHARACTERS, "invader_knight_5"),
    102905: (BOSSES, "boss_magwi_enhanced_b"),
    100140: (BOSSES, "boss_wolf"),
    100154: (BOSSES, "boss_mech"),
    100177: (BOSSES, "boss_lava_slime_king"),
    100789: (BOSSES, "boss_nine_tailed_fox_b"),
    100818: (BOSSES, "boss_minister_b"),
    100841: (BOSSES, "boss_robot_knight_b"),
    100842: (BOSSES, "boss_harvester"),
    100943: (BOSSES, "boss_minotaurs_b"),
    100978: (BOSSES, "boss_graboid_b"),
    101324: (CHARACTERS, "admiral_3"),
    101326: (BOSSES, "boss_shadow_beast_b"),
    102366: (CHARACTERS, "vampire_lord_3"),
    102776: (BOSSES, "exp_boss_balock"),
    102801: (BOSSES, "exp_boss_salamandra"),
    103295: (BOSSES, "exp_boss_ungoliant"),
    103712: (BOSSES, "boss_fallen_queen_p2"),
    100142: (BOSSES, "boss_evil_fairy_b"),
    100855: (BOSSES, "dark_magician"),
    101806: (BOSSES, "cyborg_erina"),
    103296: (BOSSES, "exp_boss_arachne"),
    104150: (CHARACTERS, "priestess_5"),
    104968: (CHARACTERS, "wrestler_5"),
    105664: (CHARACTERS, "first_bishop_myth"),
}
_DRAGON = "ondemand/v2_10_futurecastle_part2/characters/boss_invader_dragon"
_BUNDLES = {
    101096: _DRAGON,
    101123: _DRAGON,
    100844: "characters/sapa_executive_male",
    100845: "characters/sapa_executive_female",
    101384: "ondemand/v2_15_demonworld/characters/android_mafia_boss",
    103749: "ondemand/v2_65_queencastle/characters/qc_tanker",
    104319: "ondemand/v2_75_civilwar/characters/boss_symptom",
    104695: "ondemand/v3_05_nightmare_queenship/characters/boss_ammi_nightmare",
    100945: "ondemand/v2_3_futurecastle/characters/super_invader",
    102495: "ondemand/v2_39_demonshire/characters/boss_governor_daughter",
    103642: "ondemand/expedition/characters/exp_boss_icedragon",
    104146: "ondemand/expedition/characters/exp_boss_inquisitor",
    104148: "ondemand/expedition/characters/exp_boss_clara_phase1",
    104149: "ondemand/expedition/characters/exp_boss_clara_phase2",
    104317: "ondemand/v2_75_civilwar/characters/boss_blackflower",
    104481: "ondemand/short_story_shuran/characters/sr_boss_jungpa_master",
    104491: "ondemand/short_story_shuran/characters/sr_boss_jungpa_master",
    104482: "characters/knight_male_fake_android",
    104483: "characters/knight_male_fake_android",
    104484: "characters/knight_male_fake_android",
    104718: "ondemand/v3_10_dreamvillage/characters/boss_dreamer",
    104719: "ondemand/v3_10_dreamvillage/characters/boss_dreamer",
    101878: "ondemand/castletown/characters/seigram",
    101881: "ondemand/castletown/characters/gaav",
    101882: "ondemand/castletown/characters/phibrizzo",
    104591: "ondemand/short_story_slime/characters/boss_clayman",
    103381: "ondemand/short_story_dai/characters/dq_hyunckel_armored",
    103382: "ondemand/short_story_dai/characters/dq_boss_chouma",
    102494: "ondemand/v2_39_demonshire/characters/boss_half_vampire",
    103515: "ondemand/expedition/characters/exp_boss_frostqueen",
    103711: "ondemand/v2_65_queencastle/characters/boss_fallen_queen_p1",
    104503: "ondemand/v2_86_laboseworld/characters/boss_plaguedoctor_phase1",
    104504: "ondemand/v2_86_laboseworld/characters/boss_plaguedoctor_phase2",
    104505: "ondemand/v2_86_laboseworld/characters/boss_plaguedoctor_phase3",
    104608: "ondemand/v2_94_nightmare_demonshire/characters/anubis_werebeast",
    104640: "ondemand/v3_00_pixyworld/characters/boss_oberon_phase1",
    104641: "ondemand/v3_00_pixyworld/characters/boss_oberon_phase2",
    104966: "ondemand/v3_21_waterworld/characters/boss_calypso",
    105019: "ondemand/v3_18_nightmare_queencastle/characters/qc_nightmare_boss_kaden_ai",
}

# Beth's last two story phases share a bundle but use separate atlases.
_SHEETS = {101123: "boss_invader_dragon_main"}
_SKINS = {
    103749: "qc_tanker_helmet",
    104319: "boss_symptom_enhanced",
    104718: "boss_dreamer_phase1",
    104719: "boss_dreamer_phase2",
}

_REGION = re.compile(
    r"^(\S+)\n  rotate: (true|false|90|180|270)\n  xy: (\d+), (\d+)\n  size: (\d+), (\d+)\n"
    r"  orig: (\d+), (\d+)\n  offset: (\d+), (\d+)",
    re.M,
)


def _transform(parent, rotation, x, y, sx, sy, shear_x=0, shear_y=0):
    origin, horizontal, vertical = parent

    def axis(angle, scale):
        angle = radians(angle)
        return scale * (cos(angle) * horizontal + sin(angle) * vertical)

    return (
        origin + x * horizontal + y * vertical,
        axis(rotation + shear_x, sx),
        axis(rotation + 90 + shear_y, sy),
    )


def _point(matrix, x, y):
    return matrix[0] + x * matrix[1] + y * matrix[2]


def _cross(a, b):
    return a.real * b.imag - a.imag * b.real


def _mesh(uv, points):
    # The undeformed setup pose maps the original texture to the skeleton plane.
    # Choose well-spaced anchors to keep small, thin pieces stable.
    a = uv[0]
    j = max(range(len(uv)), key=lambda i: abs(uv[i] - a))
    b = uv[j] - a
    k = max(range(len(uv)), key=lambda i: abs(_cross(b, uv[i] - a)))
    c = uv[k] - a
    det = _cross(b, c)
    if abs(det) < 1e-10:
        return None
    h, v = points[j] - points[0], points[k] - points[0]
    dx = (c.imag * h - b.imag * v) / det
    dy = (b.real * v - c.real * h) / det
    return (points[0] - dx * a.real - dy * a.imag, dx, dy)


def _layers(raw, skin=None):
    """Read the selected skin and setup pose from a local Spine 3.8 character."""
    stream = BytesIO(raw)

    def take(size):
        value = stream.read(size)
        if len(value) != size:
            raise ValueError("Incomplete skeleton")
        return value

    def number():
        result = 0
        for shift in range(0, 35, 7):
            part = take(1)[0]
            result |= (part & 127) << shift
            if part < 128:
                return result
        raise ValueError("Invalid skeleton index")

    def string():
        return take(max(number() - 1, 0)).decode()

    def floats(n):
        return unpack(">" + str(n) + "f", take(4 * n))

    def vertices(n, bone):
        if not take(1)[0]:
            return [_point(bone, *floats(2)) for _ in range(n)]
        points = []
        for _ in range(n):
            point = 0j
            for _ in range(number()):
                matrix = bones[number()]
                x, y, weight = floats(3)
                point += weight * _point(matrix, x, y)
            points.append(point)
        return points

    string()
    if not string().startswith("3.8."):
        raise ValueError("Unsupported skeleton version")
    take(16)
    extra = take(1)[0]
    if extra:
        take(4)
        string()
        string()
    names = [""] + [string() for _ in range(number())]
    bones = []
    for i in range(number()):
        string()
        parent = bones[number()] if i else (0j, 1, 1j)
        transform = floats(8)
        bones.append(_transform(parent, *transform[:7]))
        number()
        take(5 if extra else 1)
    slots = []
    for _ in range(number()):
        string()
        bone = bones[number()]
        alpha = take(8)[3]
        name = names[number()]
        number()
        slots.append((bone, name, alpha))
    # Skip inverse kinematics, transform and path constraints. No animation playback.
    for size in (12, 42, 20):
        for _ in range(number()):
            string()
            number()
            take(1)
            for _ in range(number() + 1):
                number()
            if size == 20:
                for _ in range(3):
                    number()
            take(size)
    layers = {}

    def attachments(keep=True):
        for _ in range(number()):
            index = number()
            bone, visible, alpha = slots[index]
            for _ in range(number()):
                key = names[number()]
                name = names[number()] or key
                kind = take(1)[0]
                mesh = None
                if kind == 0:
                    path = names[number()] or name
                    rotation, x, y, sx, sy, w, h = floats(7)
                    origin, u, v = _transform(bone, rotation, x, y, sx * w, -sy * h)
                    matrix = (origin - (u + v) / 2, u, v)
                    take(4)
                elif kind == 2:
                    path = names[number()] or name
                    take(4)
                    n = number()
                    uv = [complex(*floats(2)) for _ in range(n)]
                    count = number()
                    triangles = unpack(">" + str(count) + "H", take(count * 2))
                    mesh = uv, triangles
                    matrix = _mesh(uv, vertices(n, bone))
                    number()
                    if extra:
                        take(2 * number() + 8)
                elif kind == 5:
                    # AMMI uses point attachments for effects. They have no visible texture.
                    take(12 + (4 if extra else 0))
                    continue
                elif kind in (1, 4, 6):
                    if kind == 4:
                        take(2)
                    if kind == 6:
                        number()
                    n = number()
                    vertices(n, bone)
                    if kind == 4:
                        take(4 * (n // 3))
                    if extra:
                        take(4)
                    continue
                else:
                    raise ValueError("Unsupported attachment")
                if keep and key == visible and alpha and matrix:
                    layers[index] = (path, matrix, mesh)

    attachments()
    if skin:
        # Named Spine 3.8 skins follow the default skin. Skip their bone
        # and constraint indices, then overlay the selected setup attachments.
        for _ in range(number()):
            label = names[number()]
            for _ in range(4):
                for _ in range(number()):
                    number()
            if label == skin:
                attachments()
                break
            attachments(keep=False)
        else:
            raise ValueError("Missing boss skin")
    return [layers[i] for i in sorted(layers)]


def _place(canvas, patch, matrix, ow, oh, dx, dy):
    from PIL import Image

    # Convert the texture's trimmed top left to screen coordinates (positive y down).
    origin, u, v = matrix
    u, v = u / ow, v / oh
    origin += dx * u + (oh - dy - patch.height) * v
    det = _cross(u, v)
    if abs(det) < 1e-6:
        return
    ox = origin.real + canvas.width / 2
    oy = canvas.height / 2 - origin.imag
    # Render only the projected rectangle, not the entire canvas for every layer.
    corners = (0j, patch.width * u, patch.height * v, patch.width * u + patch.height * v)
    left = max(0, floor(ox + min(z.real for z in corners)))
    top = max(0, floor(oy - max(z.imag for z in corners)))
    right = min(canvas.width, ceil(ox + max(z.real for z in corners)))
    bottom = min(canvas.height, ceil(oy - min(z.imag for z in corners)))
    if right <= left or bottom <= top:
        return
    ox -= left
    oy -= top
    transform = (
        v.imag / det,
        v.real / det,
        (-ox * v.imag - oy * v.real) / det,
        -u.imag / det,
        -u.real / det,
        (ox * u.imag + oy * u.real) / det,
    )
    canvas.alpha_composite(
        patch.transform((right - left, bottom - top), Image.Transform.AFFINE, transform),
        (left, top),
    )


def _render(path, skin=None, sheet_name=None):
    import UnityPy
    from PIL import Image

    sheet_name = sheet_name or path.name
    assets = UnityPy.load(str(path)).objects
    texts = {o.peek_name(): o.read().m_Script for o in assets if o.type.name == "TextAsset"}
    # Crossover bundles also contain effect textures before the character.
    texture = (
        next(o for o in assets if o.type.name == "Texture2D" and o.peek_name() == sheet_name)
        .read()
        .image.convert("RGBA")
    )
    sheet = texts[sheet_name + ".atlas"].replace("\r", "")
    raw = texts.get(sheet_name + "_front.skel") or texts[sheet_name + ".skel"]
    pieces = {m[1]: m for m in _REGION.finditer(sheet)}
    # Large winged bosses extend well beyond the usual 384px half-width.
    result = Image.new("RGBA", (1536, 1536))
    for name, matrix, mesh in _layers(raw.encode("utf-8", "surrogateescape"), skin):
        region = pieces.get(name)
        if region is None:
            continue
        x, y, w, h, ow, oh, dx, dy = map(int, region.groups()[2:])
        angle = {"false": 0, "true": 90, "90": 90, "180": 180, "270": 270}[region[2]]
        rotated = angle in (90, 270)
        right, bottom = x + (h if rotated else w), y + (w if rotated else h)
        if not min(w, h, ow, oh) or right > texture.width or bottom > texture.height:
            raise ValueError("Invalid sprite region")
        patch = texture.crop((x, y, right, bottom))
        if angle:
            patch = patch.transpose(
                {
                    90: Image.Transpose.ROTATE_270,
                    180: Image.Transpose.ROTATE_180,
                    270: Image.Transpose.ROTATE_90,
                }[angle]
            )
        if mesh:
            # Several meshes occupy the transparent corners of the same rectangle.
            # Clip the source to the visible triangles before compositing.
            from PIL import ImageDraw

            uv, triangles = mesh
            mask = Image.new("L", (w * 3, h * 3))
            draw = ImageDraw.Draw(mask)
            coords = [((p.real * ow - dx) * 3, (p.imag * oh - oh + dy + h) * 3) for p in uv]
            for i in range(0, len(triangles), 3):
                draw.polygon([coords[j] for j in triangles[i : i + 3]], fill=255)
            patch.paste(
                (0, 0, 0, 0),
                mask=mask.resize((w, h), Image.Resampling.NEAREST).point(lambda v: 255 - v),
            )
        _place(result, patch, matrix, ow, oh, dx, dy)
    if not result.getbbox():
        raise ValueError("Empty sprite")
    out = BytesIO()
    result.crop(result.getbbox()).save(out, format="PNG")
    return out.getvalue()


# A request can only name a monster in the validated local catalog. The URL
# never supplies a file path. Share the parsed index across gallery requests.
@lru_cache(maxsize=2)
def _installed(source, stamp):
    rows = tower_boss.catalog(source.read_bytes())
    existing = {row[2]: i for i, row in rows.items() if i in _FRAMES or i in _BUNDLES}
    return {i: (row[2], existing.get(row[2]), row[3]) for i, row in rows.items()}


def _bundle(path, skin, sheet):
    with _lock:
        try:
            stat = path.stat()
            return cached_art(
                path,
                ("tower-boss", 2, sheet, skin),
                (stat.st_mtime_ns, stat.st_size),
                lambda: _render(path, skin, sheet),
            )
        except (ImportError, IndexError, KeyError, StopIteration, ValueError) as exc:
            raise FileNotFoundError("Boss preview unavailable") from exc


def _preview(references, asset):
    if asset.endswith("/qc_tanker_helmet"):
        asset = asset.removesuffix("_helmet") + "#qc_tanker_helmet"
    part, _, skin = asset.partition("#")
    bundle, _, sheet = part.partition(":")
    root = references.directory.parent / "resources/files/AssetBundles/Android"
    path = root / (bundle[1:] if bundle.startswith("/") else "characters/" + bundle)
    if not path.resolve().is_relative_to(root.resolve()):
        raise FileNotFoundError("Invalid boss bundle")
    sheet = sheet or path.name
    frame = skin or sheet
    for atlas, key in ((BOSSES, frame), (CHARACTERS, frame), (BOSSES, frame + "_b")):
        try:
            return atlas.read(references, frame=key)
        except FileNotFoundError:
            continue
    sheet = {
        "highschool_invader_rotye": "highschool_rotye",
        "constant_boss_invader_director": "boss_invader_director",
        "boss_awceo": "boss_awceo_front",
        "boss_awceo_b": "boss_awceo_front",
    }.get(sheet, sheet)
    try:
        return _bundle(path, skin or None, sheet)
    except FileNotFoundError:
        if sheet == path.name:
            raise
        return _bundle(path, skin or None, path.name)


def read(references, *, ident):
    if ident in _FRAMES:
        atlas, frame = _FRAMES[ident]
        return atlas.read(references, frame=frame)
    if ident in _BUNDLES:
        base = references.directory.parent / "resources/files/AssetBundles/Android"
        path = base / _BUNDLES[ident]
        return _bundle(path, _SKINS.get(ident), _SHEETS.get(ident, path.name))
    source = references.directory / "static_data_get.bin"
    stat = source.stat()
    entry = _installed(source, (stat.st_mtime_ns, stat.st_size)).get(ident)
    if not entry:
        raise FileNotFoundError("Unknown boss")
    asset, known, element = entry
    if known:
        return read(references, ident=known)
    try:
        return _preview(references, asset)
    except FileNotFoundError:
        # Some encounters have only 3D meshes, without a 2D preview.
        return UI.read(references, frame=ELEMENT_FRAMES[element])
