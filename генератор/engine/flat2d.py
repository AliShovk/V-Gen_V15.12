"""Flat 2D cartoon: «Что, если ты станешь размером с муравья?» 1080x1920, 30 fps.

Everything is drawn with flat fills + ink outlines on a supersampled canvas,
posed from a tiny FK rig. Scene = pure function of time.
"""
import json
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import settings as S  # noqa: E402
from engine.safe_zones import caption_center, caption_width  # noqa: E402

CFG = S.CFG
W = int(S.get("video.width", 1080))
H = int(S.get("video.height", 1920))
U = float(S.get("video.supersample", 1.5))   # supersample factor
CW, CH = int(W * U), int(H * U)
FPS = int(S.get("video.fps", 30))
REALISTIC = S.get("video.quality", "realistic") == "realistic"

if REALISTIC:
    from engine import lighting

INK = tuple(S.rgb("ink") or (28, 34, 38))
CREAM = tuple(S.rgb("cream") or (247, 233, 212))
CREAM_D = tuple(S.rgb("cream_d") or (236, 218, 192))
FLOOR = tuple(S.rgb("floor") or (226, 203, 170))
CORAL = tuple(S.rgb("coral") or (241, 106, 78))
MUSTARD = tuple(S.rgb("mustard") or (244, 181, 65))
TEAL = tuple(S.rgb("teal") or (47, 163, 155))
TEAL_D = tuple(S.rgb("teal_d") or (36, 128, 122))
SKY = tuple(S.rgb("sky") or (191, 226, 236))
WHITE = tuple(S.rgb("white") or (255, 250, 242))
BLUE = tuple(S.rgb("blue") or (127, 200, 232))
SAND = tuple(S.rgb("sand") or (232, 199, 143))
GREEN = tuple(S.rgb("green") or (58, 122, 92))

FONT_B = S.get("fonts.bold")
FONT_R = S.get("fonts.regular")
_fonts = {}


def font(size, bold=True):
    key = (round(size, 1), bold)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(FONT_B if bold else FONT_R, max(6, int(size * U)))
    return _fonts[key]


def shade(c, k=0.84):
    """One flat shadow tone for a material (no gradients, flat-vector style)."""
    return tuple(max(0, min(255, int(v * k))) for v in c[:3])


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_in(x):
    x = clamp(x)
    return x * x


def back_out(x, s=2.0):
    x = clamp(x)
    return 1 + (s + 1) * (x - 1) ** 3 + s * (x - 1) ** 2


def lerp(a, b, u):
    return a + (b - a) * u


def P(x, y):
    return (x * U, y * U)


def L(v):
    return max(1, int(round(v * U)))


# ------------------------------------------------------------------ primitives
def line(d, pts, fill=INK, w=6, joint="curve"):
    d.line([P(*p) for p in pts], fill=fill, width=L(w), joint=joint)


def circle(d, xy, r, fill, outline=INK, w=6, *, finish="matte"):
    ellipse(d, xy, r, r, fill, outline, w, finish=finish)


def ellipse(d, xy, rx, ry, fill, outline=INK, w=6, *, finish="matte"):
    x, y = xy
    box = *P(x - rx, y - ry), *P(x + rx, y + ry)
    if REALISTIC and lighting.paint(d, "ellipse", box, fill, finish=finish):
        if outline:
            edge, width = lighting.stroke(outline, fill, L(w))
            d.ellipse(box, outline=edge, width=width)
    else:
        d.ellipse(box, fill=fill, outline=outline, width=L(w))


def rrect(d, box, r, fill, outline=INK, w=6, *, finish="matte", form=None):
    x0, y0, x1, y1 = box
    box = *P(x0, y0), *P(x1, y1)
    radius = L(r)
    if REALISTIC and lighting.paint(d, "round", box, fill, radius, form=form, finish=finish):
        if outline:
            edge, width = lighting.stroke(outline, fill, L(w))
            d.rounded_rectangle(box, radius=radius, outline=edge, width=width)
    else:
        d.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=L(w) if outline else 0)


def poly(d, pts, fill, outline=INK, w=6, close=True, *, finish="matte", form=None):
    pp = [P(*p) for p in pts]
    if REALISTIC and len(pp) >= 3:
        xs, ys = zip(*pp)
        painted = lighting.paint(d, "polygon", (min(xs), min(ys), max(xs), max(ys)), fill, pp,
                                 finish=finish, form=form)
    else:
        painted = False
    if not painted:
        d.polygon(pp, fill=fill)
    if outline:
        edge, width = lighting.stroke(outline, fill, L(w)) if painted else (outline, L(w))
        d.line(pp + [pp[0]] if close else pp, fill=edge, width=width, joint="curve")


def capsule(d, p1, p2, w, fill, outline=INK, ow=6, w2=None, flat_shadow=False, *, finish="matte"):
    """Limb segment with round caps, optional taper and a flat-mode shadow bevel."""
    r1 = w / 2
    r2 = (w2 if w2 is not None else w) / 2
    if REALISTIC and isinstance(fill, tuple) and len(fill) == 3:
        if lighting.capsule(d, P(*p1), P(*p2), r1 * U, r2 * U, fill, outline, L(ow), finish):
            return
    x1, y1 = p1
    x2, y2 = p2
    if flat_shadow:
        ox, oy = 0.10 * w, 0.12 * w
        capsule(d, (x1 + ox, y1 + oy), (x2 + ox, y2 + oy), w, shade(fill),
                None, 0, w2=w2)
    ang = math.atan2(y2 - y1, x2 - x1)
    nx, ny = -math.sin(ang), math.cos(ang)
    quad = [(x1 + nx * r1, y1 + ny * r1), (x2 + nx * r2, y2 + ny * r2),
            (x2 - nx * r2, y2 - ny * r2), (x1 - nx * r1, y1 - ny * r1)]
    poly(d, quad, fill, outline, ow, close=True)
    circle(d, p1, r1, fill, outline, ow)
    circle(d, p2, r2, fill, outline, ow)
    poly(d, quad, fill, None, 0, close=True)


def shadow_blob(d, xy, rx, ry, a=42):
    x, y = xy
    if REALISTIC:
        lighting.cast_shadow(d, [(P(x - rx * .25, y), P(x + rx * .40, y - rx * .72), ry * U * 2.2)],
                             y * U, min(255, a * 2))
        contact = (*P(x - rx, y - ry), *P(x + rx, y + ry))
        if lighting.contact_shadow(d, contact, (36, 26, 50), min(255, a * 3)):
            return
    d.ellipse([P(x - rx, y - ry), P(x + rx, y + ry)], fill=(INK[0], INK[1], INK[2], a))


def backdrop(d, box, top, bottom=None, *, flat=None, surface="gradient"):
    """Paint a textured depth gradient in a logical-pixel box; flat uses one color."""
    x0, y0, x1, y1 = box
    bounds = *P(x0, y0), *P(x1, y1)
    if not (REALISTIC and lighting.backdrop(d, bounds, top, bottom or top, surface)):
        d.rectangle(bounds, fill=flat if flat is not None else top)


def glow(d, xy, rx, ry, color, opacity=120):
    if REALISTIC:
        x, y = xy
        lighting.contact_shadow(d, (*P(x - rx, y - ry), *P(x + rx, y + ry)), color, opacity)


def cast_shadow(d, segments, ground, opacity=120):
    """Project (start, end, radius) silhouette segments down-right onto ground."""
    if REALISTIC:
        lighting.cast_shadow(d, [(P(*a), P(*b), r * U) for a, b, r in segments], ground * U, opacity)


def grade(scene):
    return lighting.grade(scene) if REALISTIC else scene


def scene_frame(scene, view, hud=None):
    """Grade the world, then composite ungraded graphics through the same camera."""
    frame = grade(scene.crop(view).resize((CW, CH), Image.LANCZOS)).convert("RGBA")
    bounds = hud.getbbox() if hud is not None else None
    if bounds is not None:
        x0, y0, x1, y1 = view
        sx, sy = (x1 - x0) / CW, (y1 - y0) / CH
        bx0, by0, bx1, by1 = bounds
        left = max(0, math.floor((bx0 - x0) / sx) - 3)
        top = max(0, math.floor((by0 - y0) / sy) - 3)
        right = min(CW, math.ceil((bx1 - x0) / sx) + 3)
        bottom = min(CH, math.ceil((by1 - y0) / sy) + 3)
        if left < right and top < bottom:
            box = (x0 + left * sx, y0 + top * sy, min(x1, x0 + right * sx), min(y1, y0 + bottom * sy))
            panel = hud.resize((right - left, bottom - top), Image.LANCZOS, box=box)
            frame.alpha_composite(panel, (left, top))
    return frame


# ------------------------------------------------------------------ hero rig
def rot(p, ang, origin=(0, 0)):
    a = math.radians(ang)
    x, y = p[0] - origin[0], p[1] - origin[1]
    return (origin[0] + x * math.cos(a) - y * math.sin(a),
            origin[1] + x * math.sin(a) + y * math.cos(a))


HERO_H = 300.0
HIP_Y, SH_Y, HEAD_Y = -112.0, -206.0, -252.0
SH_X = 36.0
HIP_X = 19.0
UP_ARM, FORE_ARM = 47.0, 45.0
THIGH, SHIN = 56.0, 52.0


def hero(d, x, y, h, pose, flip=False, alpha=255, *, ground=None):
    """Draw the flat 2D character with feet at (x, y); h = full height."""
    k = h / HERO_H
    sgn = -1 if flip else 1

    def T(p):
        return (x + p[0] * k * sgn, y + p[1] * k)

    ang = pose
    lean = ang.get("lean", 0)
    sq = ang.get("squash", 1.0)

    def joints(origin, a0, a1, l0, l1):
        a = math.radians(a0)
        p1 = (origin[0] + math.sin(a) * l0, origin[1] + math.cos(a) * l0)
        a2 = math.radians(a0 + a1)
        p2 = (p1[0] + math.sin(a2) * l1, p1[1] + math.cos(a2) * l1)
        return p1, p2

    def limb(origin, a0, a1, l0, l1, w, fill, finish):
        p1, p2 = joints(origin, a0, a1, l0, l1)
        capsule(d, T(origin), T(p1), w * k, fill, w2=(w - 4) * k, flat_shadow=True, finish=finish)
        capsule(d, T(p1), T(p2), (w - 4) * k, fill, w2=(w - 9) * k, flat_shadow=True, finish=finish)
        return p2

    # ---- legs (back leg first, darker)
    back_leg = ang.get("back_leg", (4, 8))
    b_arm = ang.get("back_arm", (8, 12))
    f_leg = ang.get("front_leg", (-4, 6))
    f_arm = ang.get("front_arm", (-8, 10))
    if REALISTIC and ground is not None:
        head = T(rot((0, HEAD_Y), lean + ang.get("head", 0), (0, SH_Y)))
        segments = [(head, head, 44 * k), (T(rot((0, SH_Y), lean)), T(rot((0, HIP_Y), lean)), 29 * k)]
        for origin, angles, lengths, r in (
                ((HIP_X, HIP_Y - 4), back_leg, (THIGH, SHIN), 13),
                ((-HIP_X, HIP_Y), f_leg, (THIGH, SHIN), 14),
                ((SH_X - 4, SH_Y + 6), b_arm, (UP_ARM, FORE_ARM), 12),
                ((-SH_X + 4, SH_Y + 6), f_arm, (UP_ARM, FORE_ARM), 12)):
            joint, end = joints(origin, *angles, *lengths)
            segments.extend(((T(origin), T(joint), r * k), (T(joint), T(end), r * .78 * k)))
            ex, ey = T(end)
            if origin[1] >= HIP_Y - 4 and abs(ground - ey) < 34 * k:
                glow(d, (ex, ground + 5 * k), 31 * k, 12 * k, (31, 20, 44),
                     int(160 * clamp(1 - abs(ground - ey) / (36 * k))))
        cast_shadow(d, segments, ground, int(148 * clamp(1 - max(0, ground - y) / (h * 1.4))))

    p_back = limb((HIP_X, HIP_Y - 4), *back_leg, THIGH, SHIN, 27, SKIN_D, "skin")
    _shoe(d, T(p_back), k, flip, shade=True)
    # ---- back arm
    circle(d, T((SH_X - 2, SH_Y + 8)), 14 * k, TEAL_D, INK, 5, finish="fabric")
    p_ba = limb((SH_X - 4, SH_Y + 6), *b_arm, UP_ARM, FORE_ARM, 24, TEAL_D, "fabric")
    _hand(d, T(p_ba), 11 * k, SKIN_D, mirrored=False)

    # ---- neck (behind the torso and the collar)
    hx0, hy0 = rot((0, HEAD_Y), lean + ang.get("head", 0), (0, SH_Y))
    if not REALISTIC:
        d.polygon([P(x + (hx0 - 15) * k, y + (hy0 + 30) * k), P(x + (hx0 + 15) * k, y + (hy0 + 30) * k),
                   P(x + (hx0 + 17) * k, y + (SH_Y + 6) * k), P(x + (hx0 - 17) * k, y + (SH_Y + 6) * k)],
                  fill=shade(SKIN), outline=INK, width=L(5))

    # ---- torso
    hipL, hipR = (-HIP_X, HIP_Y), (HIP_X, HIP_Y)
    shL, shR = (-SH_X, SH_Y), (SH_X, SH_Y)
    torso = [hipL, shL, (0, SH_Y - 16), shR, hipR]
    torso = [rot(p, lean) for p in torso]
    if not REALISTIC:
        poly(d, [T((p[0] + 4, p[1] + 5)) for p in torso], shade(MUSTARD), None, 0)
    poly(d, [T(p) for p in torso], MUSTARD, INK, 6, finish="fabric", form="cylinder")
    # shirt detail: collar + pocket
    collar = [rot(p, lean) for p in [(-14, SH_Y - 6), (0, SH_Y + 18), (14, SH_Y - 6)]]
    poly(d, [T(p) for p in collar], CORAL, INK, 5, close=True)
    rrect_box = [rot(p, lean) for p in [(-16, SH_Y + 34), (-2, SH_Y + 62)]]
    poly(d, [T(p) for p in rrect_box] + [T(rot((16, SH_Y + 62), lean)), T(rot((2, SH_Y + 34), lean))],
         TEAL, INK, 4)

    # ---- front leg
    p_front = limb((-HIP_X, HIP_Y), *f_leg, THIGH, SHIN, 28, SKIN, "skin")
    kx = -HIP_X + math.sin(math.radians(f_leg[0])) * THIGH * 1.0
    ky = HIP_Y + math.cos(math.radians(f_leg[0])) * THIGH * 1.0
    if not REALISTIC:
        circle(d, T((kx, ky)), 12 * k, SKIN, INK, 4)
    _shoe(d, T(p_front), k, flip)

    # ---- head
    head_tilt = ang.get("head", 0)
    hx, hy = rot((0, HEAD_Y), lean + head_tilt, (0, SH_Y))
    hx += 0
    if REALISTIC:
        capsule(d, T((hx, hy + 30)), T((0, SH_Y + 7)), 24 * k, SKIN_D, INK, 3, finish="skin")
    else:
        d.rectangle([P(x + (-13) * k, y + (hy + 30) * k), P(x + 13 * k, y + (SH_Y + 8) * k)],
                    fill=SKIN_D, outline=INK, width=L(5))
    circle(d, T((hx - 45, hy + 7)), 9 * k, shade(SKIN), INK, 4, finish="skin")
    if not REALISTIC:
        circle(d, T((hx + 5, hy + 6)), 41 * k, shade(SKIN), None, 0)
    circle(d, T((hx, hy + 2)), 43 * k, SKIN, INK, 6, finish="skin")
    # hair: flat cap shape
    hair = [(hx - 44, hy - 6), (hx - 34, hy - 40), (hx + 34, hy - 40), (hx + 44, hy - 6),
            (hx + 26, hy - 16), (hx - 26, hy - 16)]
    poly(d, [T(p) for p in hair], (54, 44, 40), INK, 6)
    _face(d, T((hx, hy)), abs(k), ang)

    # shoulder cap so the sleeve meets the body
    if REALISTIC:
        glow(d, T((-SH_X + 3, SH_Y + 12)), 24 * k, 23 * k, (67, 34, 58), 168)
    circle(d, T((-SH_X + 2, SH_Y + 8)), 15 * k, TEAL, INK, 5, finish="fabric")
    # ---- front arm
    p_fa = limb((-SH_X + 4, SH_Y + 6), *f_arm, UP_ARM, FORE_ARM, 25, TEAL, "fabric")
    _hand(d, T(p_fa), 12 * k, SKIN, mirrored=True)
    return {"hands": [T(p_ba), T(p_fa)], "head": T((hx, hy)),
            "waist": T((0, HIP_Y)), "feet": (x, y)}


def _hand(d, p, r, fill, mirrored=False):
    """Palm + thumb instead of a plain circle, so grips read at small sizes."""
    x, y = p
    rx, ry = r * 1.05, r * 1.25
    sx = 1 if mirrored else -1
    if REALISTIC:
        capsule(d, (x + sx * rx * .60, y - ry * .2), (x + sx * rx * 1.35, y - ry * .83),
                r * .58, fill, INK, 3, finish="skin")
        ellipse(d, p, rx, ry, fill, INK, 5, finish="skin")
        return
    d.ellipse([P(x - rx, y - ry), P(x + rx, y + ry)], fill=fill, outline=INK, width=L(5))
    d.line([P(x + sx * rx * 0.7, y - ry * 0.2), P(x + sx * rx * 1.5, y - ry * 0.9)],
           fill=fill, width=max(2, L(r * 0.55)))
    d.line([P(x + sx * rx * 0.7, y - ry * 0.2), P(x + sx * rx * 1.5, y - ry * 0.9)],
           fill=INK, width=max(1, L(2)))


SKIN = (243, 202, 162)
SKIN_D = (214, 168, 130)


def _shoe(d, p, k, flip, shade=False):
    x, y = p
    w, h = 30 * k, 15 * k
    box = [x - w * 0.5, y - h * 0.5, x + w * 0.62, y + h * 0.5]
    rrect(d, box, 6 * k, (120, 98, 88) if shade else (86, 68, 60), INK, 5)
    d.line([P(box[0] + w * 0.06, y + h * 0.34), P(box[2] - w * 0.06, y + h * 0.34)],
           (232, 226, 214), max(1, L(3)))


def _face(d, c, k, pose):
    """k is negative when the hero is flipped, which mirrors the face."""
    x, y = c
    ex = 15 * abs(k)
    ey = -6 * k
    eyes = pose.get("eyes", "open")
    if eyes == "closed":
        line(d, [(x - ex - 5 * abs(k), y + ey), (x - ex + 5 * abs(k), y + ey)], INK, 4.5)
        line(d, [(x + ex - 5 * abs(k), y + ey), (x + ex + 5 * abs(k), y + ey)], INK, 4.5)
    else:
        er = 8.2 * abs(k)
        look = pose.get("look", 0) * abs(k)
        for sx in (-1, 1):
            cx = x + sx * ex
            if REALISTIC:
                ellipse(d, (cx, y + ey), er, er * 1.15, WHITE, INK, 3, finish="gloss")
                circle(d, (cx + look, y + ey), er * .59, (35, 29, 25), None, 0, finish="gloss")
                circle(d, (cx + look - er * .29, y + ey - er * .30), er * .17, WHITE, None, 0)
                continue
            d.ellipse([P(cx - er, y + ey - er * 1.15), P(cx + er, y + ey + er * 1.15)],
                      fill=WHITE, outline=INK, width=L(3))
            d.ellipse([P(cx - er * 0.55 + look, y + ey - er * 0.55), P(cx + er * 0.55 + look, y + ey + er * 0.55)],
                      fill=INK, outline=None, width=0)
            d.ellipse([P(cx - er * 0.55 + look - er * 0.22, y + ey - er * 0.4),
                       P(cx - er * 0.55 + look + er * 0.05, y + ey - er * 0.12)],
                      fill=WHITE, outline=None, width=0)
    b = pose.get("brow", 0)
    line(d, [(x - ex - 8 * abs(k), y + ey - (12 + b) * abs(k)), (x - ex + 6 * abs(k), y + ey - (9 + b * 0.4) * abs(k))], INK, 4.5)
    line(d, [(x + ex - 6 * abs(k), y + ey - (9 + b * 0.4) * abs(k)), (x + ex + 8 * abs(k), y + ey - (12 + b) * abs(k))], INK, 4.5)
    mouth = pose.get("mouth", "smile")
    if mouth == "o":
        ellipse(d, (x, y + 20 * abs(k)), 8 * abs(k), 10 * abs(k), (70, 44, 40), INK, 4)
    elif mouth == "flat":
        line(d, [(x - 10 * abs(k), y + 21 * abs(k)), (x + 10 * abs(k), y + 21 * abs(k))], INK, 4)
    elif mouth == "frown":
        line(d, [(x - 11 * abs(k), y + 24 * abs(k)), (x, y + 17 * abs(k)), (x + 11 * abs(k), y + 24 * abs(k))], INK, 4)
    else:
        line(d, [(x - 11 * abs(k), y + 16 * abs(k)), (x, y + 25 * abs(k)), (x + 11 * abs(k), y + 16 * abs(k))], INK, 4)


# ------------------------------------------------------------------ props
def crumb(d, x, y, s, rot_=0):
    pts = []
    rng = [(0, 0), (0.55, -0.18), (1.0, 0.05), (0.85, 0.55), (0.95, 0.9), (0.45, 1.0), (0.05, 0.82), (-0.08, 0.35)]
    for i, (a, b) in enumerate(rng):
        px = (a - 0.45) * s
        py = (b - 0.5) * s * 0.72
        rt = math.radians(rot_)
        pts.append((x + px * math.cos(rt) - py * math.sin(rt), y + px * math.sin(rt) + py * math.cos(rt)))
    poly(d, pts, (216, 165, 100), INK, 6)
    for i in range(5):
        circle(d, (x + (i - 2) * s * 0.16, y - s * 0.1 + (i % 2) * s * 0.18), s * 0.035,
               (188, 138, 78), None, 0)


def droplet(d, x, y, r, flat=1.0, alpha=205):
    # teardrop: round bottom + pointed top
    d.ellipse([P(x - r, y - r), P(x + r, y + r * flat)],
              fill=(*BLUE, alpha), outline=(*INK, alpha))
    poly(d, [(x - r * 0.62, y - r * 0.55), (x, y - r * 1.9), (x + r * 0.62, y - r * 0.55)],
         (*BLUE, alpha), (*INK, alpha), 5)


def ice_cube(d, x, y, s):
    rrect(d, [x - s / 2, y - s / 2, x + s / 2, y + s / 2], s * 0.12, (190, 226, 240), INK, 6)
    line(d, [(x - s * 0.28, y - s * 0.28), (x - s * 0.05, y - s * 0.05)], (255, 255, 255), 7)
    line(d, [(x - s * 0.36, y + s * 0.1), (x - s * 0.12, y + s * 0.3)], (255, 255, 255), 5)


def ant(d, x, y, s=1.0, flip=False, phase=0.0):
    sg = -1 if flip else 1
    wig = math.sin(phase) * 3

    def T(px, py):
        return (x + px * s * sg, y + py * s)

    # legs
    for i, (lx, ly) in enumerate([(-14, 0), (0, 2), (14, 0)]):
        leg = [T(lx, -8), T(lx - 6 + wig, 8), T(lx - 10 + wig, 14)]
        if REALISTIC:
            for a, b in zip(leg, leg[1:]):
                capsule(d, a, b, max(2, 4 * s), (74, 54, 46), None, finish="gloss")
        else:
            line(d, leg, INK, max(2, 3 * s))
    # body: three blobs
    for (bx, by, r) in [(26, -14, 9), (8, -16, 11), (-12, -14, 12)]:
        circle(d, T(bx, by), r * s, (54, 40, 36) if bx > 0 else (74, 54, 46), INK,
               max(2, 3 * s), finish="gloss")
    # antennae
    line(d, [T(34, -16), T(44, -30)], INK, max(2, 2.5 * s))
    line(d, [T(36, -12), T(48, -22)], INK, max(2, 2.5 * s))


# ------------------------------------------------------------------ text
def plate(d, box, r=26, fill=WHITE, border=INK, bw=6, shadow=10, shadow_a=40):
    x0, y0, x1, y1 = box
    if shadow:
        d.rounded_rectangle([P(x0 + shadow, y0 + shadow), P(x1 + shadow, y1 + shadow)],
                            radius=L(r), fill=(*INK, shadow_a))
    d.rounded_rectangle([P(x0, y0), P(x1, y1)], radius=L(r), fill=fill,
                        outline=border, width=L(bw) if border else 0)


def text_c(d, xy, s, size, fill=INK, fnt=None, stroke=0, stroke_fill=INK):
    d.text(P(*xy), s, font=fnt or font(size), fill=fill, anchor="mm",
           stroke_width=L(stroke), stroke_fill=stroke_fill)


def wrap(d, text, fnt, maxw):
    out = []
    for para in text.split("\n"):
        words, line = para.split(), ""
        for w in words:
            probe = (line + " " + w).strip()
            if d.textlength(probe, font=fnt) <= maxw * U or not line:
                line = probe
            else:
                out.append(line)
                line = w
        out.append(line)
    return out


def caption(d, t, t0, t1, text, hl=(), y=1560, w=880):
    if not (t0 <= t <= t1):
        return
    a = min(1.0, (t - t0) / 0.18, (t1 - t) / 0.18)
    if a <= 0:
        return
    fnt = font(52)
    tmp = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    w = caption_width(W, w)
    lines = wrap(td, text, fnt, w - 70)
    lh = 66
    h = lh * len(lines) + 52
    cx, y = caption_center(W, H, y, h)
    x0 = cx - w / 2
    pop = 0.97 + 0.03 * ease_out((t - t0) / 0.18)
    lay = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lay)
    plate(ld, (x0, y - h / 2, x0 + w, y + h / 2), r=30, fill=(255, 249, 238), bw=6)
    for i, ln in enumerate(lines):
        yy = y - h / 2 + 26 + lh * i + lh / 2
        ld.text(P(cx, yy), ln, font=fnt, fill=(*INK, 255), anchor="mm")
    if a < 1:
        al = lay.split()[3].point(lambda v: int(v * a))
        lay.putalpha(al)
    if pop != 1.0:
        lay = lay.resize((int(CW * pop), int(CH * pop)), Image.LANCZOS)
        tmp.alpha_composite(lay, ((CW - lay.width) // 2, (CH - lay.height) // 2))
    else:
        tmp.alpha_composite(lay)
    return tmp


STICKERS = {}


def sticker(text, size, fill, rot_=0, pad=20):
    key = (text, size, fill, rot_, pad)
    if key in STICKERS:
        return STICKERS[key]
    f = font(size)
    tmp = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    tw = d.textlength(text, font=f) / U
    w, h = tw + 2 * pad, size + 2 * pad
    im = Image.new("RGBA", (L(w) + 4, L(h) + 4), (0, 0, 0, 0))
    dd = ImageDraw.Draw(im)
    dd.rounded_rectangle([L(2), L(2), L(w + 2), L(h + 2)], radius=L(18), fill=fill,
                         outline=INK, width=L(6))
    dd.text((im.width / 2, im.height / 2), text, font=f, anchor="mm", fill=(255, 255, 255))
    if rot_:
        im = im.rotate(rot_, expand=True, resample=Image.BICUBIC)
    STICKERS[key] = im
    return im


# ------------------------------------------------------------------ timeline
VOICE_DIR = S.get("paths.voice_dir", "voice")
LINES_PATH = os.path.join(VOICE_DIR, "lines.json")
LINES = json.load(open(LINES_PATH, encoding="utf-8"))
GAP = float(S.get("timeline.gap", 0.26))
T = []
_t = float(S.get("timeline.start", 0.35))
for i, ln in enumerate(LINES):
    T.append({"start": _t, "end": _t + ln["dur"], "line": ln["text"], "file": ln["file"]})
    _t += ln["dur"] + GAP
SPEECH_END = T[-1]["end"]
DUR = max(float(S.get("timeline.min_duration", 25.0)),
          SPEECH_END + float(S.get("timeline.tail", 2.0)))
for i in range(len(T)):
    if i + 1 < len(T):
        T[i]["gap_end"] = T[i + 1]["start"]
    else:
        T[i]["gap_end"] = DUR


def scene_span(i, pad=0.18):
    a = T[i]["start"] - pad
    b = (T[i + 1]["start"] - pad) if i + 1 < len(T) else DUR
    return max(0.0, a), min(DUR, b)


SCENES = [scene_span(i) for i in range(len(T))]


# ------------------------------------------------------------------ grain
_GRAIN = {}


def grain(img_rgb, seed=0, amount=0.35):
    """Film grain so flat fills do not look like plastic."""
    import numpy as np
    key = (seed, img_rgb.size)
    if key not in _GRAIN:
        rng = np.random.default_rng(100 + seed)
        g = rng.normal(0, 11, (H // 4, W // 4)).astype(np.float32)
        small = Image.fromarray(np.clip(g + 128, 0, 255).astype(np.uint8))
        big = small.resize(img_rgb.size, Image.NEAREST)
        _GRAIN[key] = np.asarray(big).astype(np.float32)[..., None] - 128.0
    a = np.asarray(img_rgb).astype(np.float32)
    a += _GRAIN[key] * amount
    np.clip(a, 0, 255, out=a)
    return Image.fromarray(a.astype(np.uint8))
