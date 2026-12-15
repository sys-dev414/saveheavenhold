# SPDX-License-Identifier: Apache-2.0
"""Static previews assembled from the installed character atlases."""

import re
from io import BytesIO
from math import ceil, cos, floor, radians, sin
from struct import unpack
from threading import Lock

from guardian_tales.panel_common.art_cache import cached_art
from guardian_tales.web_panel.artwork import BOSSES, CHARACTERS

_lock = Lock()
_FRAMES = {
    100142: (BOSSES, "boss_evil_fairy_b"),
    100855: (BOSSES, "dark_magician"),
    101806: (BOSSES, "cyborg_erina"),
    103296: (BOSSES, "exp_boss_arachne"),
    104150: (CHARACTERS, "priestess_5"),
    104968: (CHARACTERS, "wrestler_5"),
    105664: (CHARACTERS, "first_bishop_myth"),
}
_BUNDLES = {
    102494: "v2_39_demonshire/characters/boss_half_vampire",
    103515: "expedition/characters/exp_boss_frostqueen",
    103711: "v2_65_queencastle/characters/boss_fallen_queen_p1",
    104503: "v2_86_laboseworld/characters/boss_plaguedoctor_phase1",
    104504: "v2_86_laboseworld/characters/boss_plaguedoctor_phase2",
    104505: "v2_86_laboseworld/characters/boss_plaguedoctor_phase3",
    104608: "v2_94_nightmare_demonshire/characters/anubis_werebeast",
    104640: "v3_00_pixyworld/characters/boss_oberon_phase1",
    104641: "v3_00_pixyworld/characters/boss_oberon_phase2",
    104966: "v3_21_waterworld/characters/boss_calypso",
    105019: "v3_18_nightmare_queencastle/characters/qc_nightmare_boss_kaden_ai",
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


def _layers(raw):
    """Read the default skin and setup pose from a local Spine 3.8 character."""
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
            if key == visible and alpha and matrix:
                layers[index] = (path, matrix, mesh)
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


def _render(path):
    import UnityPy
    from PIL import Image

    assets = UnityPy.load(str(path)).objects
    texts = {o.peek_name(): o.read().m_Script for o in assets if o.type.name == "TextAsset"}
    texture = next(o.read().image.convert("RGBA") for o in assets if o.type.name == "Texture2D")
    sheet = texts[path.name + ".atlas"].replace("\r", "")
    raw = texts.get(path.name + "_front.skel") or texts[path.name + ".skel"]
    pieces = {m[1]: m for m in _REGION.finditer(sheet)}
    result = Image.new("RGBA", (768, 768))
    for name, matrix, mesh in _layers(raw.encode("utf-8", "surrogateescape")):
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


def read(references, *, ident):
    if ident in _FRAMES:
        atlas, frame = _FRAMES[ident]
        return atlas.read(references, frame=frame)
    if ident not in _BUNDLES:
        raise FileNotFoundError("Unknown boss")
    base = references.directory.parent / "resources/files/AssetBundles/Android/ondemand"
    path = base / _BUNDLES[ident]
    with _lock:
        try:
            return cached_art(
                path,
                "tower-boss",
                (path.stat().st_mtime_ns, path.stat().st_size),
                lambda: _render(path),
            )
        except (ImportError, IndexError, KeyError, StopIteration, ValueError) as exc:
            raise FileNotFoundError("Boss preview unavailable") from exc
