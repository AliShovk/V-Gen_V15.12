"""Deterministic material maps for the realistic 2D preset."""
import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw

_AXIS = np.linspace(-1, 1, 128, dtype=np.float32)
_X, _Y = _AXIS[None, :], _AXIS[:, None]
_R2 = _X * _X + _Y * _Y
_NORMAL = np.sqrt(np.maximum(0, 1 - _R2))
_DIFFUSE = np.maximum(0, -.45 * _X - .54 * _Y + .71 * _NORMAL)
_GLINT = np.exp(-((_X + .34) ** 2 + (_Y + .43) ** 2) / .045)
_RIM = np.exp(-((_R2 - .86) / .12) ** 2) * np.clip((_X - _Y) * .6, 0, 1)
_TEXTURE = np.random.default_rng(602).normal(0, .014, _R2.shape).astype(np.float32)
_SOFT = np.exp(-4.5 * _R2) * np.maximum(0, 1 - _R2)


def _image(rgb):
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))


@lru_cache(maxsize=128)
def material(color, rounded):
    if rounded:
        light = .72 + .42 * _DIFFUSE - .10 * np.maximum(0, _Y) + _TEXTURE
        sparkle = 39 * _GLINT + 17 * _RIM
    else:
        light = .95 - .14 * _Y - .11 * _X - .08 * np.maximum(0, _Y) ** 2 + _TEXTURE
        sparkle = 17 * _GLINT
    return _image(np.asarray(color) * light[..., None] + sparkle[..., None] * (1, .94, .85))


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


def _surface(size, kind, geom, color):
    texture = material(color, kind == "ellipse").resize(size, Image.Resampling.BILINEAR)
    return texture, _mask(size, kind, geom)


_small_surface = lru_cache(maxsize=256)(_surface)
_large_surface = lru_cache(maxsize=3)(_surface)


def paint(draw, kind, box, fill, geometry=None):
    if not isinstance(fill, tuple) or len(fill) != 3:
        return False
    region = _region(draw, box)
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
    texture, mask = surface(size, kind, geometry, fill)
    image.paste(texture, xy, mask)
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
    sprite = _shadow(size, color, opacity)
    if image.mode == "RGBA":
        image.alpha_composite(sprite, xy)
    else:
        image.paste(sprite, xy, sprite)
    return True


@lru_cache(maxsize=5)
def _backdrop(size, near, far):
    blend = (_Y[..., None] + 1) * .5
    rgb = np.asarray(near) * (1 - blend) + np.asarray(far) * blend
    light_pool = np.exp(-((_X + .42) ** 2 + (_Y + .38) ** 2) / .58)
    vignette = np.maximum(0, _R2 - .25)
    rgb = rgb * (1 - .13 * vignette[..., None])
    rgb = rgb + (22 * light_pool + 50 * _TEXTURE)[..., None] * (1, .92, .78)
    return _image(rgb).resize(size, Image.Resampling.BILINEAR)


def backdrop(draw, box, top, bottom):
    region = _region(draw, box)
    if region is None:
        return False
    image, xy, size = region
    image.paste(_backdrop(size, top, bottom), xy)
    return True
