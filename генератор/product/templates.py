"""Draw a validated project using the shared Pillow scene primitives."""
import math
import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

from .project import read


@lru_cache(maxsize=1)
def project():
    return read(Path(os.environ["VGEN_PRODUCT_PROJECT"]))


def wrapped(F, draw, label, x, y, width, size, fill):
    lines = F.wrap(draw, label, F.font(size), width)
    for i, line in enumerate(lines):
        F.text_c(draw, (x, y + (i - (len(lines) - 1) / 2) * (size + 8)), line, size, fill)


def character(F, draw, scene, p, t):
    F.circle(draw, (540, 780), 349, F.SKY, outline=None)
    F.line(draw, [(120, 1250), (960, 1250)], w=8)
    action = scene == "action"
    x = F.lerp(300, 725, F.smooth(p)) if action else 505 + 9 * math.sin(t * 4)
    swing = (25 if action else 8) * math.sin(t * (12 if action else 5))
    F.hero(draw, x, 1251, 630, {
        "lean": -9 if action else 0,
        "head": 5 * math.sin(t * 5),
        "front_arm": (swing - 24, 63),
        "back_arm": (-swing, 38),
        "front_leg": (swing, 10),
        "back_leg": (-swing, 9),
    })
    if not action:
        for i, radius in enumerate((16, 27, 17)):
            F.circle(draw, (810 + 52 * i, 670 - 10 * math.sin(t * 5 + i)), radius,
                     F.CORAL, outline=None)


def comparison(F, draw, scene, p, params):
    values = [params["left_value"], params["right_value"]]
    peak = max(values) or 1
    for index, side in enumerate(("left", "right")):
        x = 315 + index * 450
        color = F.CORAL if index == 0 else F.TEAL
        value = values[index]
        if scene == "bars":
            height = 630 * (value / peak) * F.ease_out(p)
            if height >= 1:
                F.rrect(draw, (x - 145, 1210 - height, x + 145, 1210),
                        min(24, height / 2), color, outline=None)
            F.text_c(draw, (x, 1165 - height), f"{value:g}", 60, F.WHITE)
        else:
            offset = 85 * (1 - F.ease_out(p))
            F.plate(draw, (x - 195, 640 + offset, x + 195, 1190 + offset),
                    fill=color, border=None)
            F.text_c(draw, (x, 910 + offset), f"{value:g}", 102)
        wrapped(F, draw, params[side], x, 1310, 365, 43, F.WHITE)
    if scene == "bars":
        F.line(draw, [(100, 1210), (980, 1210)], F.WHITE, w=4)


def frame_at(t):
    import flat2d as F

    data = project()
    i = next((i for i, (_, end) in enumerate(F.SCENES) if t < end), len(F.SCENES) - 1)
    start, end = F.SCENES[i]
    p = F.clamp((t - start) / max(end - start, 0.1))
    line = data["lines"][i]
    params = line["params"]
    is_character = data["template"] == "character"
    frame = Image.new("RGBA", (F.CW, F.CH), F.CREAM if is_character else (24, 34, 58))
    draw = ImageDraw.Draw(frame)
    wrapped(F, draw, params["heading"] or data["title"], 540, 310, 895, 62,
            F.INK if is_character else F.WHITE)
    if is_character:
        character(F, draw, line["scene"], p, t)
    else:
        comparison(F, draw, line["scene"], p, params)
    caption = F.caption(draw, t, start, end, line["text"], y=1550)
    if caption is not None:
        frame.alpha_composite(caption)
    return frame.convert("RGB").resize((F.W, F.H), Image.Resampling.LANCZOS)


def frame_worker(job):
    import flat2d as F
    from frame_cache import save_frame

    return save_frame(job, frame_at, F.FPS)
