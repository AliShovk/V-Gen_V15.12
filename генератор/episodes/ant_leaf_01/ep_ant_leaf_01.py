"""Episode: «Иногда не стоит торопиться» — осенний лес. Муравей, лист, гусеница.

1080x1920 flat 2D cartoon. Сцены:
  0 — осень: листья падают на тропинку, камера спускается, муравей тащит лист
  1 — муравей: «Эй, подвинься! Спешу!»
  2 — гусеница: «М-м-м… не могу. Я ем» (крупный план, жевание)
  3 — муравей: «Ты тащил лист в три раза тяжелее себя.» (бросок, яма, уход)
  4 — гусеница: «Я запрыгнул в ямку. А ты ушел.»
  5 — гусеница: «А я взял запасной. И продолжил жевать.»
  6 — финал: довольная морда, подмигивание в камеру, «Иногда не стоит торопиться.»
"""
import json
import math
import os
import sys

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (ROOT, os.path.join(ROOT, "engine")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import settings as S  # noqa: E402
import flat2d as F  # noqa: E402
from flat2d import (INK, CREAM, CREAM_D, FLOOR, CORAL, MUSTARD, TEAL, TEAL_D, SKY, WHITE, BLUE, SAND, W, H, U, CW, CH, FPS, DUR, T, SCENES, clamp, smooth, ease_out, ease_in, back_out, lerp, P, L, font)

SC_W, SC_H = 1500, 2500
GROUND = 1830.0
SW, SH = int(SC_W * U), int(SC_H * U)
CAP_Y = 1692
LEAF = (214, 178, 110)
LEAF_D = (176, 138, 82)
CAT_COL = F.GREEN
ANT_COL = (54, 40, 36)
LEAF_COLS = [MUSTARD, CORAL, TEAL, SAND]
CAT_LEN = 110.0


class Cam:
    def __init__(self, cx, cy, z):
        self.cx, self.cy, self.z = cx, cy, z

    def view(self):
        w, h = W / self.z, H / self.z
        x0 = clamp(self.cx - w / 2, 0, SC_W - w)
        y0 = clamp(self.cy - h / 2, 0, SC_H - h)
        return x0, y0, w, h


# ------------------------------------------------------------------ background
def bg_forest(d, t):
    d.rectangle([0, 0, SW, SH], fill=CREAM)
    d.rectangle([0, 0, SW, int(980 * U)], fill=(250, 240, 224))
    F.circle(d, (1230, 330), 112, (250, 214, 132), None, 0)
    for (cx, cy, s) in ((250, 305, 1.0), (520, 205, 0.7)):
        F.ellipse(d, (cx, cy), 108 * s, 50 * s, (255, 252, 244), INK, 5)
        F.ellipse(d, (cx + 76 * s, cy - 16), 62 * s, 40 * s, (255, 252, 244), INK, 5)
    for i in range(8):
        tx = 30 + i * 185
        th = 300 + (i * 53) % 140
        F.poly(d, [(tx - 50, GROUND), (tx, GROUND - th), (tx + 50, GROUND)], (150, 128, 100), INK, 6)
    d.rectangle([0, int(GROUND * U), SW, SH], fill=FLOOR)
    d.line([P(0, GROUND), P(SC_W, GROUND)], INK, 7)
    for i in range(14):
        gx = (i * 131 + 20) % SC_W
        gy = GROUND + 30 + (i * 71) % 240
        F.line(d, [(gx, gy), (gx - 9, gy - 24), (gx, gy - 38), (gx + 9, gy - 24)], F.GREEN, 5)


def falling_leaves(d, t, n=8):
    for i in range(n):
        ph = (t * 0.5 + i * 0.13) % 1.0
        lx = 60 + (i * 211) % 1400
        ly = GROUND - 40 - ph * (GROUND - 240)
        r = 8 + 6 * (i % 3)
        F.circle(d, (lx, ly), r, LEAF_COLS[i % 4], None, 0)


# ------------------------------------------------------------------ characters
def draw_leaf(d, x0, y0, s=1.0):
    pts = [(0, 5), (20, 11), (45, 13), (65, 9), (82, 2), (90, -8), (85, -14), (65, -16), (45, -14), (20, -10), (0, -5)]
    sp = [(x0 + p[0] * s, y0 + p[1] * s) for p in pts]
    F.poly(d, sp, LEAF, INK, L(5))
    F.line(d, [(x0 + 3 * s, y0 + 5 * s), (x0 + 86 * s, y0 - 8 * s)], INK, L(3))


def draw_ant(d, x, y, s, phase, arm=None, flip=False):
    F.ant(d, x, y, s=s, flip=flip, phase=phase)
    if arm is not None:
        F.capsule(d, (x + 6 * s, y - 6 * s), arm, max(2.0, 6 * s), ANT_COL, INK, max(2, 3 * s), flat_shadow=True)


def draw_caterpillar(d, x, y, t, chew_phase=0.0):
    F.capsule(d, (x, y), (x + CAT_LEN, y), 12.0, CAT_COL, INK, 6, flat_shadow=True)
    hx = x + CAT_LEN - 8.0
    hy = y - 3.0 * math.sin(t * 9.0 + chew_phase)
    F.circle(d, (hx, hy), 8.5, CAT_COL, INK, 5)
    for sgn in (-1, 1):
        ex = hx + sgn * 5.0
        F.circle(d, (ex, hy + 1.0), 2.6, WHITE, INK, 2)
        F.circle(d, (ex + (2.2 if sgn > 0 else -2.2), hy - 0.8), 1.3, INK, INK, 0)


# ------------------------------------------------------------------ scene 0: autumn intro
def scene0(d, t):
    bg_forest(d, t)
    a, b = SCENES[0]
    p = clamp((t - a) / max(0.001, b - a))
    falling_leaves(d, t)
    ax = 250 + ((t * 55) % 1100)
    bob = 6 * math.sin(t * 6.0)
    F.ant(d, ax, GROUND - 14 - bob, s=1.0, phase=t * 5)
    draw_leaf(d, ax - 95, GROUND - 6, 1.0)


# ------------------------------------------------------------------ scene 1: ant blocks the trail
def scene1(d, t):
    bg_forest(d, t)
    a, b = SCENES[1]
    p = clamp((t - a) / max(0.001, b - a))
    x = 380.0
    draw_caterpillar(d, x + 120, GROUND - 12, t, chew_phase=2.0)
    F.ant(d, x, GROUND - 14, s=1.0, phase=t * 5)
    draw_leaf(d, x - 95, GROUND - 6, 1.0)
    F.capsule(d, (x + 8, GROUND - 26), (x + 52, GROUND - 130), 6.0, ANT_COL, INK, 3, flat_shadow=True)


# ------------------------------------------------------------------ scene 2: caterpillar chewing calmly
def scene2(d, t):
    bg_forest(d, t)
    a, b = SCENES[2]
    p = clamp((t - a) / max(0.001, b - a))
    cx, cy = 560.0, GROUND - 12
    draw_caterpillar(d, cx, cy, t, chew_phase=1.0)
    F.ellipse(d, (cx + 150, GROUND - 45), 40, 40, (150, 128, 100), INK, 4)
    x = 260.0
    F.ant(d, x, GROUND - 14, s=1.0, phase=t * 5)
    draw_leaf(d, x - 95, GROUND - 6, 1.0)
    F.capsule(d, (x + 8, GROUND - 26), (x + 40, GROUND - 60), 6.0, ANT_COL, INK, 3, flat_shadow=True)


# ------------------------------------------------------------------ scene 3: ant throws the leaf, runs
def scene3(d, t):
    bg_forest(d, t)
    a, b = SCENES[3]
    p = clamp((t - a) / max(0.001, b - a))
    u = clamp((p - 0.30) / 0.45)
    # the ant hurls the leaf away
    draw_leaf(d, 500.0, GROUND - 100 - 90 * u, 1.0)
    ax = 560.0 + 130 * ease_out(u)
    F.ant(d, ax, GROUND - 14 - 10 * ease_out(u), s=1.0, phase=t * 5)
    if u > 0.6:
        F.ellipse(d, (560.0, GROUND - 30), 30, 30, (90, 60, 40), INK, 4)


# ------------------------------------------------------------------ scene 4: caterpillar gets out
def scene4(d, t):
    bg_forest(d, t)
    a, b = SCENES[4]
    p = clamp((t - a) / max(0.001, b - a))
    draw_caterpillar(d, 650.0, GROUND - 12, t, chew_phase=3.0)
    F.ellipse(d, (560.0, GROUND - 30), 30, 30, (90, 60, 40), INK, 4)
    draw_leaf(d, 520.0, GROUND - 6, 1.0)


# ------------------------------------------------------------------ scene 5: backup leaf + big bite
def scene5(d, t):
    bg_forest(d, t)
    a, b = SCENES[5]
    p = clamp((t - a) / max(0.001, b - a))
    draw_caterpillar(d, 560.0, GROUND - 12, t, chew_phase=2.0)
    draw_leaf(d, 430.0, GROUND - 6, 1.0)
    F.circle(d, (560.0 + CAT_LEN - 8.0, GROUND - 46), 8.5, CAT_COL, INK, 5)


# ------------------------------------------------------------------ scene 6: final frame, wink + text
def scene6(d, t):
    bg_forest(d, t)
    a, b = SCENES[6]
    p = clamp((t - a) / max(0.001, b - a))
    hx = 560.0 + CAT_LEN - 8.0
    hy = GROUND - 12 - 34 * ease_out(clamp((p - 0.3) / 0.5))
    F.circle(d, (hx, hy), 8.5, CAT_COL, INK, 5)
    # satisfied closed happy eyes
    F.line(d, [(hx - 8, hy + 2), (hx - 2, hy + 2)], INK, L(4))
    F.line(d, [(hx + 2, hy + 2), (hx + 8, hy + 2)], INK, L(4))
    # big smile
    F.line(d, [(hx - 6, hy + 16), (hx, hy + 24), (hx + 6, hy + 16)], INK, L(4))
    # wink: right eye opens, looks at the camera
    F.circle(d, (hx + 5, hy - 1), 2.2, WHITE, INK, 2)
    F.circle(d, (hx + 7.5, hy - 2.5), 1.1, INK, INK, 0)


# ------------------------------------------------------------------ UI
CAPS = [
    (0, "ОСЕНЬ"),
    (1, "ЭЙ, ПОДВИНЬСЯ!"),
    (2, "М-М-М…"),
    (3, "ЛИСТ ×3"),
    (4, "Я ЗАЛЕЗ В ЯМКУ"),
    (5, "ЗАПАСНОЙ"),
    (6, "ИНОГДА НЕ СТОИТ ТОРОПИТЬСЯ"),
]
STICK = {
    3: ("ЛИСТ ×3", 0.5, CORAL),
    5: ("ЗАПАСНОЙ", 0.5, MUSTARD),
}


def ui_layer(t):
    lay = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for i, text in CAPS:
        a0, b0 = SCENES[i]
        end = min(SCENES[i][1], a0 + (T[i]["end"] - T[i]["start"]) + 0.45)
        cap = F.caption(d, t, a0, end, text, y=CAP_Y, w=900)
        if cap is not None:
            lay.alpha_composite(cap)
    for i, (txt, frac, col) in STICK.items():
        a = SCENES[i][0] + frac * (SCENES[i][1] - SCENES[i][0])
        if a <= t <= SCENES[i][1] + 0.05:
            u = back_out((t - a) / 0.26)
            im = F.sticker(txt, 46, col, rot_=-4 if i % 2 else 3)
            if u < 1:
                im = im.resize((max(2, int(im.width * u)), max(2, int(im.height * u))), Image.LANCZOS)
            lay.alpha_composite(im, (int(CW * 0.5 - im.width / 2), int(300 * U)))
    ec = T[6]["end"] + 0.15
    if t >= ec:
        a = ease_out((t - ec) / 0.4)
        box = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
        bd = ImageDraw.Draw(box)
        bd.rectangle([0, 0, CW, CH], fill=(INK[0], INK[1], INK[2], int(110 * a)))
        F.plate(bd, (80, 620, W - 80, 1000), r=44, fill=(255, 249, 238), bw=7, shadow=12)
        bd.text(P(W / 2, 700), "Иногда", font=font(64), fill=CORAL, anchor="mm")
        bd.text(P(W / 2, 790), "не стоит", font=font(64), fill=INK, anchor="mm")
        bd.text(P(W / 2, 880), "торопиться.", font=font(64), fill=CORAL, anchor="mm")
        if a < 1:
            box.putalpha(box.split()[3].point(lambda v: int(v * a)))
        lay.alpha_composite(box)
    return lay


# ------------------------------------------------------------------ timeline
SCENE_FN = [scene0, scene1, scene2, scene3, scene4, scene5, scene6]
CAMS = [Cam(720, 1300, 0.85), Cam(560, 1260, 1.0), Cam(540, 1280, 1.25),
        Cam(560, 1260, 1.1), Cam(650, 1300, 0.95), Cam(560, 1280, 1.2),
        Cam(560, 1250, 1.15)]


def compose(t):
    scene = Image.new("RGB", (SW, SH), CREAM)
    d = ImageDraw.Draw(scene, "RGBA")
    idx = len(SCENES) - 1
    for i, (aa, bb) in enumerate(SCENES):
        if aa <= t < bb:
            idx = i
    SCENE_FN[idx](d, t)

    aa, bb = SCENES[idx]
    p = clamp((t - aa) / max(0.001, bb - aa))
    base = CAMS[idx]
    cam = Cam(base.cx + 10 * math.sin(2 * math.pi * t / 9.0), base.cy - 18 * p, base.z * (1 + 0.035 * p))
    x0, y0, vw, vh = cam.view()
    crop = scene.crop((int(x0 * U), int(y0 * U), int((x0 + vw) * U), int((y0 + vh) * U)))
    frame = crop.resize((CW, CH), Image.LANCZOS).convert("RGBA")
    frame.alpha_composite(ui_layer(t))
    return frame.convert("RGB").resize((W, H), Image.LANCZOS)


def frame_at(t):
    return compose(t)


def _work(i):
    return i, frame_at(i / FPS).tobytes()


def render_all(workers=3):
    os.makedirs("frames", exist_ok=True)
    n = int(round(DUR * FPS))
    done = {int(f[1:5]) for f in os.listdir("frames") if f.startswith("f")}
    todo = [i for i in range(n) if i not in done]
    print(f"frames {len(done)}/{n}, todo {len(todo)}, DUR={DUR:.2f}", flush=True)
    if not todo:
        return
    from multiprocessing import Pool
    with Pool(workers) as pool:
        for k, (i, buf) in enumerate(pool.imap_unordered(_work, todo, chunksize=4)):
            Image.frombytes("RGB", (W, H), buf).save(f"frames/f{i:04d}.png")
            if k % 60 == 0:
                print(f"{k}/{len(todo)}", flush=True)
    print("frames done", flush=True)


if __name__ == "__main__":
    if "--preview" in sys.argv:
        os.makedirs("preview", exist_ok=True)
        ts = [0.8, 1.6, 2.5, 3.8, 5.6, 7.4, 8.9, 10.2, 11.6, 13.3, 15.2, 17.1,
              18.8, 20.6, 22.6, 24.6]
        sheet = Image.new("RGB", (300 * 4, 533 * 4), (24, 24, 26))
        for i, t in enumerate(ts):
            im = frame_at(t).resize((300, 533), Image.LANCZOS)
            sheet.paste(im, ((i % 4) * 300, (i // 4) * 533))
        sheet.save("preview/sheet.png")
        for t in (1.6, 6.4, 10.2, 13.3, 16.6, 24.6):
            frame_at(t).save(f"preview/full_{t}.png")
        print("preview ok", len(ts))
    elif "--render" in sys.argv:
        workers = int(S.get("video.workers", 3))
        if "--workers" in sys.argv:
            workers = int(sys.argv[sys.argv.index("--workers") + 1])
        render_all(workers)
