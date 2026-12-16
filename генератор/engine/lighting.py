"""Deterministic material maps for the realistic 2D preset."""
import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

_AXIS = np.linspace(-1, 1, 128, dtype=np.float32)
_X, _Y = _AXIS[None, :], _AXIS[:, None]
_R2 = _X * _X + _Y * _Y
_NORMAL = np.sqrt(np.maximum(0, 1 - _R2))
_NOISE = np.random.default_rng(602).normal(0, 1, _R2.shape).astype(np.float32)
_SOFT = np.exp(-2.5 * _R2) * np.maximum(0, 1 - _R2)


def _noise(size):
    rng = np.random.default_rng(602 + size)
    tile = Image.fromarray(rng.integers(0, 256, (size, size), dtype=np.uint8))
    return np.asarray(tile.resize(_NOISE.shape, Image.Resampling.BICUBIC), dtype=np.float32) / 128 - 1


_MOTTLE, _CLOUD = _noise(28), _noise(8)
_CLOUD_DETAIL = _noise(16)
_GRAIN = np.sin(58 * _Y + 7 * _X + 3 * np.sin(5 * _X + 3 * _Y) + 4 * _CLOUD)
_MATERIALS = {
    "wood": 15 * _GRAIN + 7 * _MOTTLE,
    "concrete": 17 * _MOTTLE + 7 * _NOISE - 17 * (_NOISE > 1.8),
    "fabric": 5 * np.cos(105 * _X) * np.cos(98 * _Y) + 9 * _MOTTLE + 4 * _NOISE,
    "skin": 5 * _MOTTLE + 2 * _NOISE,
    "metal": 3 * _NOISE + 12 * np.sin(79 * _Y) * _MOTTLE,
    "gloss": 2 * _NOISE,
    "matte": 3 * _NOISE,
}


def _image(rgb):
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))


@lru_cache(maxsize=128)
def material(color, form, finish="matte", key=-1):
    x = _X if key <= 0 else -_X
    y = _Y
    if form == "sphere":
        facing = -.69 * x - .60 * y + .40 * _NORMAL
        spec = np.exp(-((x + .43) ** 2 + (y + .40) ** 2) / (.028 if finish == "gloss" else .11))
        bounce = np.clip((x + y) * .7, 0, 1) * np.exp(-((_R2 - .94) / .29) ** 2)
        occlusion = np.clip(y, 0, 1) ** 5
    elif form == "cylinder":
        facing = -(.3 + .55 * abs(key)) * x + .55 * np.sqrt(np.maximum(0, 1 - x * x))
        spec = np.exp(-((x + .43) / (.12 if finish in ("gloss", "metal") else .4)) ** 2)
        bounce = np.clip((x - .54) * 2.2, 0, 1)
        occlusion = np.exp(-((y + 1) / .24) ** 2) * .64 + np.maximum(0, y) ** 5 * .3
    else:
        facing = .48 - .65 * x - .52 * y
        spec = np.exp(-((x + .54) ** 2 + (y + .58) ** 2) / .32)
        bounce = np.clip((x + y) * .35, 0, 1)
        occlusion = np.maximum(0, y) ** 4 * .45
    key_light = np.clip(facing, 0, 1)
    terminator = np.clip((facing + .075) / .20, 0, 1)
    gloss = {"gloss": 112, "metal": 115, "skin": 26, "fabric": 13}.get(finish, 23)
    rgb = np.asarray(color) * (.47 + .83 * key_light - .13 * occlusion)[..., None]
    rgb = rgb + (1 - terminator)[..., None] * (9, 17, 44) + bounce[..., None] * (37, 43, 54)
    rgb = rgb + (key_light * 26 + gloss * spec)[..., None] * (1, .89, .66)
    if finish == "skin":
        rgb += (np.exp(-(facing / .24) ** 2) * 24)[..., None] * (1, .17, .08)
    if finish == "metal":
        bands = 34 * np.exp(-((x - .38) / .18) ** 2) - 22 * np.exp(-((x - .04) / .11) ** 2)
        rgb += bands[..., None] * (.67, .82, 1)
    return _image(rgb + _MATERIALS[finish][..., None])


def _target(draw):
    image = getattr(draw, "_image", None)
    return image if image is not None and image.mode in ("RGB", "RGBA") else None


def _region(draw, box, min_edge=12):
    image = _target(draw)
    if image is None:
        return None
    x0, y0, x1, y1 = map(math.floor, box)
    width, height = x1 - x0 + 1, y1 - y0 + 1
    if (width < min_edge or height < min_edge or width * height > image.width * image.height * 2
            or x1 < 0 or y1 < 0 or x0 >= image.width or y0 >= image.height):
        return None
    return image, (x0, y0), (width, height)


def _mask(size, kind, geom):
    mask = Image.new("L", size)
    pen = ImageDraw.Draw(mask)
    bounds = (0, 0, size[0] - 1, size[1] - 1)
    if kind == "ellipse":
        pen.ellipse(bounds, fill=255)
    elif kind == "round":
        pen.rounded_rectangle(bounds, radius=geom, fill=255)
    else:
        pen.polygon(geom, fill=255)
    return mask


def _surface(size, kind, geom, color, form, finish):
    texture = material(color, form, finish).resize(size, Image.Resampling.BILINEAR)
    return texture, _mask(size, kind, geom)


_small_surface = lru_cache(maxsize=256)(_surface)
_large_surface = lru_cache(maxsize=3)(_surface)


def paint(draw, kind, box, fill, geometry=None, *, form=None, finish="matte"):
    if not isinstance(fill, tuple) or len(fill) != 3:
        return False
    region = _region(draw, box, min_edge=6)
    if region is None:
        return False
    image, xy, size = region
    if kind == "polygon":
        geometry = tuple((math.floor(x) - xy[0], math.floor(y) - xy[1]) for x, y in geometry)
    area = size[0] * size[1]
    surface = _surface
    if kind != "polygon":
        if area <= 32000:
            surface = _small_surface
        elif 250000 <= area <= 10000000:
            surface = _large_surface
    form = form or {"ellipse": "sphere", "round": "cylinder", "polygon": "plane"}[kind]
    texture, mask = surface(size, kind, geometry, fill, form, finish)
    image.paste(texture, xy, mask)
    return True


def stroke(outline, fill, width):
    if not outline or not isinstance(outline, tuple) or len(outline) != 3 or not isinstance(fill, tuple) or len(fill) != 3:
        return outline, width
    return tuple(round(.58 * o + .34 * f + .08 * c) for o, f, c in zip(outline, fill, (41, 57, 100))), max(1, round(width * .52))


_ARC = tuple((math.cos(i * math.pi / 8), math.sin(i * math.pi / 8)) for i in range(9))


def capsule(draw, a, b, r1, r2, fill, outline, width, finish):
    x, y = a
    dx, dy = b[0] - x, b[1] - y
    length = math.hypot(dx, dy)
    if length < 1 or min(r1, r2) < 1:
        return False
    ux, uy = dx / length, dy / length
    nx, ny = uy, -ux
    points = [(x + r1 * (nx * c - ux * s), y + r1 * (ny * c - uy * s)) for c, s in _ARC]
    points += [(b[0] + r2 * (-nx * c + ux * s), b[1] + r2 * (-ny * c + uy * s)) for c, s in _ARC]
    xs, ys = zip(*points)
    region = _region(draw, (min(xs), min(ys), max(xs), max(ys)), min_edge=3)
    if region is None:
        return False
    image, (x0, y0), size = region
    rad = max(r1, r2)
    fx, fy = 63.5 / rad, 127 / (length + r1 + r2)
    side = round((-.76 * nx - .65 * ny) * 3) / 3
    texture = material(fill, "cylinder", finish, side).transform(
        size, Image.Transform.AFFINE,
        (nx * fx, ny * fx, 63.5 + ((x0 - x) * nx + (y0 - y) * ny) * fx,
         ux * fy, uy * fy, ((x0 - x) * ux + (y0 - y) * uy + r1) * fy),
        Image.Resampling.BILINEAR)
    mask = _mask(size, "polygon", tuple((math.floor(px) - x0, math.floor(py) - y0) for px, py in points))
    image.paste(texture, (x0, y0), mask)
    if outline:
        edge, w = stroke(outline, fill, width)
        draw.line(points + points[:1], fill=edge, width=w, joint="curve")
    return True


@lru_cache(maxsize=128)
def _shadow(size, color, opacity):
    mask = Image.fromarray((_SOFT * opacity).astype(np.uint8)).resize(size, Image.Resampling.BILINEAR)
    sprite = Image.new("RGBA", size, color)
    sprite.putalpha(mask)
    return sprite


def contact_shadow(draw, box, color, opacity):
    region = _region(draw, box, min_edge=1)
    if region is None:
        return False
    image, xy, size = region
    _composite(image, _shadow(size, color, opacity), xy)
    return True


def _composite(image, sprite, xy):
    if image.mode == "RGBA":
        image.alpha_composite(sprite, xy)
    else:
        image.paste(sprite, xy, sprite)


def cast_shadow(draw, segments, ground, opacity):
    image = _target(draw)
    if image is None or not opacity:
        return False
    # An oblique light projects height down and to the right onto the ground.
    projected = []
    for a, b, radius in segments:
        pair = []
        for x, y in (a, b):
            height = max(0, ground - y)
            pair.append((x + .80 * height, ground + .23 * height))
        projected.append((*pair, radius))
    x0 = math.floor(min(min(a[0], b[0]) - r for a, b, r in projected) - 16)
    y0 = math.floor(min(min(a[1], b[1]) - r * .38 for a, b, r in projected) - 16)
    x1 = math.ceil(max(max(a[0], b[0]) + r for a, b, r in projected) + 16)
    y1 = math.ceil(max(max(a[1], b[1]) + r * .38 for a, b, r in projected) + 16)
    # Rasterize a small mask; the penumbra is added before scaling up.
    if x1 <= 0 or y1 <= 0 or x0 >= image.width or y0 >= image.height:
        return False
    size = (x1 - x0, y1 - y0)
    if size[0] * size[1] > image.width * image.height:
        return False
    mask = Image.new("L", tuple(max(1, math.ceil(v / 3)) for v in size))
    pen = ImageDraw.Draw(mask)
    for a, b, r in projected:
        ax, ay, bx, by = ((a[0] - x0) / 3, (a[1] - y0) / 3, (b[0] - x0) / 3, (b[1] - y0) / 3)
        rx, ry = r / 3, r * .38 / 3
        pen.polygon([(ax - rx, ay), (ax, ay - ry), (bx, by - ry), (bx + rx, by),
                     (bx, by + ry), (ax, ay + ry)], fill=opacity)
        for px, py in ((ax, ay), (bx, by)):
            pen.ellipse((px - rx, py - ry, px + rx, py + ry), fill=opacity)
    sprite = Image.new("RGBA", size, (35, 29, 63))
    sprite.putalpha(mask.filter(ImageFilter.GaussianBlur(2.5)).resize(size, Image.Resampling.BILINEAR))
    _composite(image, sprite, (x0, y0))
    return True


@lru_cache(maxsize=6)
def _backdrop(size, near, far, surface):
    blend = (_Y[..., None] + 1) * .5
    rgb = np.asarray(near) * (1 - blend) + np.asarray(far) * blend
    light_pool = np.exp(-((_X + .58) ** 2 + (_Y + .46) ** 2) / .58)
    rgb = rgb * (1 - .21 * np.maximum(0, _R2 - .25)[..., None])
    rgb = rgb + (62 * light_pool)[..., None] * (1, .88, .60)
    if surface == "sky":
        clouds = np.clip((_CLOUD + .38 * _CLOUD_DETAIL - .13) * 1.2, 0, .89)
        clouds *= (1 - (_Y + .12) ** 2).clip(0, 1)
        haze = np.exp(-((_Y - .88) / .54) ** 2) * .50
        mix = (clouds * .65 + haze).clip(0, .96)[..., None]
        rgb = rgb * (1 - mix) + np.asarray((250, 222, 184)) * mix
        for level, amp, tint in ((.63, .12, (155, 168, 183)), (.83, .08, (114, 136, 151))):
            ridge = level + amp * np.sin(4.4 * _X + level * 10) + .028 * np.sin(15 * _X)
            fog = (.58 * np.clip((_Y - ridge) / .09, 0, 1))[..., None]
            rgb = rgb * (1 - fog) + np.asarray(tint) * fog
    elif surface in ("wood", "concrete"):
        depth = np.maximum(.08, .14 + blend[..., 0] * .86)
        perspective = _X / depth
        grit = np.sin((9 if surface == "wood" else 4) / depth + 2.1 * _CLOUD)
        seams = np.maximum(0, np.cos(perspective * (13 if surface == "wood" else 5))) ** 26
        joints = np.maximum(0, np.cos(2.1 / depth)) ** 32
        texture = (_MATERIALS[surface] * .9 + grit * 12 - seams * 32 - joints * 16) * depth ** .55
        rgb += texture[..., None]
        rgb += (1 - depth)[..., None] * (7, 14, 26)
    elif surface == "space":
        rgb += np.maximum(0, _CLOUD + .22)[..., None] * (26, 34, 64)
    elif surface == "wall":
        rgb += (np.sin(_X * 45) * 4 + _MOTTLE * 5)[..., None]
    return _image(rgb).resize(size, Image.Resampling.BILINEAR)


def backdrop(draw, box, top, bottom, surface="gradient"):
    region = _region(draw, box)
    if region is None:
        return False
    image, xy, size = region
    image.paste(_backdrop(size, top, bottom, surface), xy)
    return True


_GRADE = [round(min(255, v * (1.03 + .045 * v / 255) + 2)) for v in range(256)]
_GRADE += [round(min(255, v * .99 + 3)) for v in range(256)]
_GRADE += [round(min(255, v * .89 + 12 * (1 - v / 255))) for v in range(256)]


@lru_cache(maxsize=2)
def _vignette(size):
    return Image.fromarray((58 * np.clip((_R2 - .39) / 1.48, 0, 1)).astype(np.uint8)).resize(size, Image.Resampling.BILINEAR)


def grade(scene):
    """Finish the photographed scene before compositing any text overlays."""
    graded = scene.point(_GRADE)
    small = graded.resize((max(1, scene.width // 12), max(1, scene.height // 12)), Image.Resampling.BOX)
    halo = small.point([max(0, v - 187) * 2 for v in range(256)] * 3).filter(ImageFilter.GaussianBlur(1.7))
    graded = ImageChops.screen(graded, halo.resize(scene.size, Image.Resampling.BILINEAR))
    graded.paste((22, 24, 43), (0, 0, *scene.size), _vignette(scene.size))
    return graded
