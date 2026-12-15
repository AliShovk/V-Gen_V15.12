"""Preview-hook generator: a bold 1080x1920 cover + an animated intro hook clip.

The hook is a 2-3 s "cold open" built from ONE strong frame of the episode:
the frame slams in, the title lines thock on screen, a badge pops, an arrow
points at the action, a riser leads into a hard cut to the episode. Everything
is drawn with Pillow and the SFX are synthesised with numpy — no external assets.

Cover / hook copy lives in ``episodes/<slug>/preview.json`` (optional, every key
has a default). Without that file the title is derived from the first line of
``voice/lines.json``.

Public API (used by tools/build.py and tools/make_preview.py):
    spec        = resolve_spec(episode_dir, lines_path, t=..., hook_seconds=...)
    base, t     = find_base_frame(frames_dir, fps, spec["t"])
    base        = frame_from_video("episode.mp4", t)          # no frames needed
    cover_img   = compose_cover(base, spec)                   # PIL RGB 1080x1920
    paths       = save_cover(cover_img, out_dir)              # png + jpg
    hook_mp4    = render_hook(base, spec, "hook.mp4")         # video + sfx
    prepend_hook(hook_mp4, "episode.mp4", "out.mp4")
    attach_cover("out.mp4", "preview_cover.jpg", "out.mp4")   # embedded poster
"""
import json
import math
import os
import re
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.signal import butter, lfilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
import settings as S  # noqa: E402

W = int(S.get("video.width", 1080))
H = int(S.get("video.height", 1920))
FPS = int(S.get("video.fps", 30))
R = 2                                  # supersample for every vector layer
FONT_B = S.get("fonts.bold", "C:/Windows/Fonts/segoeuib.ttf")
FONT_R = S.get("fonts.regular", "C:/Windows/Fonts/segoeui.ttf")

INK = tuple(S.rgb("ink") or (45, 45, 45))
CREAM = tuple(S.rgb("cream") or (245, 240, 230))
WHITE = tuple(S.rgb("white") or (255, 251, 244))
CORAL = tuple(S.rgb("coral") or (224, 122, 95))
MUSTARD = tuple(S.rgb("mustard") or (242, 204, 143))
TEAL = tuple(S.rgb("teal") or (129, 178, 154))
TEAL_D = tuple(S.rgb("teal_d") or (98, 146, 124))

PALETTE = {"ink": INK, "cream": CREAM, "white": WHITE, "coral": CORAL,
           "mustard": MUSTARD, "teal": TEAL, "teal_d": TEAL_D}

SR = 44100

PREVIEW_DEFAULTS = {
    "enabled": True,
    "hook": True,
    "hook_seconds": 2.2,
    "cover_png": "preview_cover.png",
    "cover_jpg": "preview_cover.jpg",
    "hook_file": "hook.mp4",
    "kicker": "ЧТО, ЕСЛИ",
    "cta": None,
    "zoom": 1.06,
    "focus": [0.5, 0.58],
    "ring": {"center": [0.5, 0.60], "rx": 0.30, "ry": 0.17},
    "arrow": None,
    "badge_pos": [0.80, 0.45],
    "badge_rot": -7,
    "badge_size": None,
    "accent_color": "coral",
    "ring_color": None,
    "sfx_rms": 0.10,
}

# ------------------------------------------------------------------ helpers


def _col(cid, fallback=INK):
    if isinstance(cid, (list, tuple)):
        return tuple(int(v) for v in cid[:3])
    return PALETTE.get(str(cid).lower(), fallback)


def _clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def _ease_out(x):
    x = _clamp(x)
    return 1 - (1 - x) ** 3


def _smooth(x):
    x = _clamp(x)
    return x * x * (3 - 2 * x)


def _back_out(x, s=2.2):
    x = _clamp(x)
    return 1 + (s + 1) * (x - 1) ** 3 + s * (x - 1) ** 2


def _font(size, bold=True):
    return ImageFont.truetype(FONT_B if bold else FONT_R, max(6, int(round(size * R))))


_PROBE = ImageDraw.Draw(Image.new("RGB", (8, 8)))


# ------------------------------------------------------------------ layers
def text_line(text, size, fill, stroke=0.105, extrude=0.05, rot=0.0):
    """One title line: ink 3D extrusion + thick ink stroke + flat fill."""
    f = _font(size)
    bbox = _PROBE.textbbox((0, 0), text, font=f, anchor="ls")
    sw = max(3, int(size * R * stroke))
    ex = max(3, int(size * R * extrude))
    pad = sw + ex + 10
    w = (bbox[2] - bbox[0]) + pad * 2
    h = (bbox[3] - bbox[1]) + pad * 2
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    ox, oy = pad - bbox[0], pad - bbox[1]
    steps = 5
    for k in range(steps, 0, -1):
        d.text((ox + ex * 0.42 * k / steps, oy + ex * 0.80 * k / steps), text, font=f, fill=INK,
               anchor="ls", stroke_width=sw, stroke_fill=INK)
    d.text((ox, oy), text, font=f, fill=fill, anchor="ls", stroke_width=sw, stroke_fill=INK)
    if rot:
        im = im.rotate(rot, expand=True, resample=Image.BICUBIC)
    return im


def plate(text, size, fill, fg=WHITE, rot=0.0, pad=(0.60, 0.30), bw=0.075, radius=0.30,
          shadow=0.07, alpha=255):
    """Rounded badge/plate with ink border and hard shadow; text centred inside."""
    f = _font(size)
    bb = _PROBE.textbbox((0, 0), text, font=f, anchor="mm")
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    px_, py_ = size * R * pad[0], size * R * pad[1]
    bwp = max(3, int(size * R * bw))
    sh = max(2, int(size * R * shadow))
    w = int(tw + 2 * px_ + 2 * bwp + 2 * sh)
    h = int(th + 2 * py_ + 2 * bwp + 2 * sh)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = int(size * R * radius)
    box = [sh, sh, w - 1, h - 1]
    d.rounded_rectangle([box[0] + sh, box[1] + sh, box[2], box[3]], radius=r,
                        fill=(*INK, 85))
    d.rounded_rectangle(box, radius=r, fill=fill, outline=INK, width=bwp)
    d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2 - th * 0.03), text, font=f, fill=fg,
           anchor="mm")
    if alpha < 255:
        im.putalpha(im.split()[3].point(lambda v: int(v * alpha / 255)))
    if rot:
        im = im.rotate(rot, expand=True, resample=Image.BICUBIC)
    return im


def ring_layer(rx, ry, color=CORAL, rot=-14.0, w=0.018):
    """Hand-drawn-ish ellipse ring around the action (drawn once, animated later)."""
    wpx_ = w * W * R
    pad = int(wpx_ * 1.6 + 14)
    wpx, hpx = int(rx * 2 * R) + pad * 2, int(ry * 2 * R) + pad * 2
    im = Image.new("RGBA", (wpx, hpx), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([pad, pad, wpx - pad, hpx - pad], outline=INK, width=int(wpx_ * 1.9))
    d.ellipse([pad, pad, wpx - pad, hpx - pad], outline=color, width=int(wpx_))
    return im.rotate(rot, expand=True, resample=Image.BICUBIC)


def _place(canvas, img, cx, cy, scale=1.0, rot=0.0, alpha=1.0):
    """Composite a layer centred at (cx, cy) given in 1080-space coordinates."""
    if scale <= 0.01 or alpha <= 0.01:
        return
    im = img
    if rot:
        im = im.rotate(rot, expand=True, resample=Image.BICUBIC)
    if abs(scale - 1.0) > 0.002:
        nw, nh = max(2, int(im.width * scale)), max(2, int(im.height * scale))
        im = im.resize((nw, nh), Image.LANCZOS)
    if alpha < 0.999:
        im = im.copy()
        im.putalpha(im.split()[3].point(lambda v: int(v * alpha)))
    canvas.alpha_composite(im, (int(round(cx * R - im.width / 2)),
                               int(round(cy * R - im.height / 2))))


def draw_arrow(d, p0, p1, progress=1.0, color=CORAL, w=0.020, bend=0.14):
    """Chunky curved arrow drawn progressively (progress 0..1) in 1080-space points."""
    if progress <= 0.01:
        return
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln, dx / ln
    cx, cy = (p0[0] + p1[0]) / 2 + nx * bend * ln, (p0[1] + p1[1]) / 2 + ny * bend * ln
    n = 30
    pts = []
    for i in range(n + 1):
        u = i / n * progress
        x = (1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * cx + u * u * p1[0]
        y = (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * cy + u * u * p1[1]
        pts.append((x * R, y * R))
    if len(pts) < 2:
        return
    wpx = max(4, int(w * W * R))
    d.line(pts, fill=INK, width=int(wpx * 2.1), joint="curve")
    d.line(pts, fill=color, width=wpx, joint="curve")
    if progress > 0.5:
        hs = (wpx * 3.1) * _ease_out((progress - 0.5) / 0.5)
        tx, ty = pts[-1][0] - pts[-3][0], pts[-1][1] - pts[-3][1]
        tl = math.hypot(tx, ty) or 1.0
        tx, ty = tx / tl, ty / tl
        tip = (pts[-1][0] + tx * hs * 1.15, pts[-1][1] + ty * hs * 1.15)
        bx, by = pts[-1][0] - tx * hs * 0.15, pts[-1][1] - ty * hs * 0.15
        px_, py_ = -ty, tx
        left = (bx + px_ * hs * 0.95, by + py_ * hs * 0.95)
        right = (bx - px_ * hs * 0.95, by - py_ * hs * 0.95)
        d.polygon([tip, left, right], fill=color)
        d.line([tip, left, right, tip], fill=INK, width=int(wpx * 0.55), joint="curve")


# ------------------------------------------------------------------ spec


def _load_lines(lines_path):
    try:
        with open(lines_path, encoding="utf-8") as f:
            data = json.load(f)
        return [{"text": str(x.get("text", "")), "dur": float(x.get("dur", 2.5))} for x in data]
    except (OSError, ValueError):
        return []


def guess_episode_dir(lines_path=None):
    """Find the episode folder whose lines.txt matches voice/lines.json."""
    lines = _load_lines(lines_path or os.path.join(S.get("paths.voice_dir", "voice"), "lines.json"))
    ep_root = os.path.join(ROOT, "episodes")
    if not os.path.isdir(ep_root):
        return None
    wanted = [_norm(x["text"]) for x in lines]
    for name in sorted(os.listdir(ep_root)):
        p = os.path.join(ep_root, name, "lines.txt")
        if not os.path.isfile(p):
            continue
        with open(p, encoding="utf-8") as f:
            got = [_norm(x) for x in f.read().splitlines() if x.strip()]
        if wanted and got == wanted:
            return os.path.join(ep_root, name)
        if os.path.exists(os.path.join(ep_root, name, "preview.json")) and not wanted:
            return os.path.join(ep_root, name)
    return None


def _norm(s):
    return re.sub(r"\s+", " ", s.strip().lower())


def _auto_title(lines):
    text = lines[0]["text"].strip() if lines else "ПРЕВЬЮ"
    kicker = "ЧТО, ЕСЛИ"
    m = re.match(r"^(а\s+)?что\s*(,)?\s*(если|будет)\b[\s,:—–-]*", text, flags=re.I)
    rest = text
    if m:
        rest = text[m.end():].strip() or text
        if "будет" in m.group(0).lower():
            kicker = "ЧТО БУДЕТ, ЕСЛИ"
        m2 = re.match(r"^(ты\s+)?(станешь|стал|будешь)\s+", rest, flags=re.I)
        if m2:
            rest = rest[m2.end():].strip()
    title, _ = _fit_title(rest)
    accent = len(title) - 1
    badge = None
    if m and not rest:
        pass
    pat = re.compile(r"(\d[\d\s.,]*)\s*(раз[а]?|%|км/ч|м/с|км|млн|млрд|тыс\.?|тонн\w*|кг|"
                     r"секунд\w*|минут\w*|градус\w*)", re.I)
    for ln in lines:
        mm = pat.search(ln["text"])
        if mm:
            num = re.sub(r"\s+", " ", mm.group(1)).strip()
            unit = mm.group(2).lower()
            if unit.startswith("раз"):
                badge = "×" + num
            else:
                badge = num + " " + unit.upper()
            break
    return {"kicker": kicker, "title": title, "accent": accent, "badge": badge}


def _fit_title(text, max_w=930, max_size=176, min_size=84, max_lines=3):
    words = [w for w in re.split(r"\s+", text.upper().replace("—", "-")) if w]
    if not words:
        return ["ПРЕВЬЮ"], 120
    for size in range(max_size, min_size - 1, -4):
        f = _font(size)
        rows, cur = [], ""
        for w in words:
            probe = (cur + " " + w).strip()
            if _PROBE.textlength(probe, font=f) / R <= max_w or not cur:
                cur = probe
            else:
                rows.append(cur)
                cur = w
        if cur:
            rows.append(cur)
        if len(rows) <= max_lines:
            return rows, size
    size = min_size
    return [" ".join(words)[:22]], size


def resolve_spec(episode_dir=None, lines_path=None, t=None, hook_seconds=None):
    """Merge settings.preview -> episode preview.json -> auto text from lines.json."""
    cfg = dict(PREVIEW_DEFAULTS)
    user_cfg = S.get("preview", {}) or {}
    if isinstance(user_cfg, dict):
        cfg.update(user_cfg)

    ep = None
    if episode_dir:
        p = os.path.join(episode_dir, "preview.json")
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                ep = json.load(f)

    spec = dict(cfg)
    defaults = dict(PREVIEW_DEFAULTS)
    if ep:
        for k, v in ep.items():
            if k == "ring" and isinstance(v, dict):
                ring = dict(defaults["ring"])
                if isinstance(cfg.get("ring"), dict):
                    ring.update(cfg["ring"])
                ring.update(v)
                spec["ring"] = ring
            else:
                spec[k] = v

    if t is not None:
        spec["t"] = t
    if hook_seconds is not None:
        spec["hook_seconds"] = hook_seconds
    spec["hook_seconds"] = float(spec.get("hook_seconds") or 2.2)
    spec["zoom"] = float(spec.get("zoom") or 1.0)
    spec["focus"] = list(spec.get("focus") or [0.5, 0.58])
    spec["badge_pos"] = list(spec.get("badge_pos") or [0.80, 0.45])

    lines = _load_lines(lines_path or os.path.join(S.get("paths.voice_dir", "voice"), "lines.json"))
    if lines and not spec.get("title"):
        auto = _auto_title(lines)
        spec["title"] = auto["title"]
        spec["accent"] = auto["accent"]
        if not ep or not ep.get("kicker"):
            spec["kicker"] = auto["kicker"]
        if not spec.get("badge"):
            spec["badge"] = auto["badge"]
    spec.setdefault("title", ["ПРЕВЬЮ"])
    if spec.get("accent") is None:
        spec["accent"] = -1
    if spec.get("title"):
        spec["title"] = [str(x).upper() for x in spec["title"]]
    return spec


# ------------------------------------------------------------------ frames


def _frames(frames_dir):
    try:
        names = sorted(f for f in os.listdir(frames_dir)
                       if f.startswith("f") and f.lower().endswith(".png"))
    except OSError:
        return []
    return names


def find_base_frame(frames_dir, fps=FPS, t=None):
    """Return (PIL RGB frame, t_used). Picks t explicitly, or the best-scoring frame."""
    names = _frames(frames_dir)
    if not names:
        raise FileNotFoundError(
            f"no rendered frames in '{frames_dir}' — run the episode --render first "
            "or pass episode.mp4 via --video")
    if t is not None:
        idx = max(0, min(len(names) - 1, int(round(float(t) * fps))))
        return Image.open(os.path.join(frames_dir, names[idx])).convert("RGB"), idx / fps

    best, best_score = None, -1e9
    step = max(1, len(names) // 24)
    for i in range(0, len(names), step):
        im = Image.open(os.path.join(frames_dir, names[i])).convert("RGB")
        sc = _frame_score(im)
        if sc > best_score:
            best, best_score = i, sc
    return Image.open(os.path.join(frames_dir, names[best])).convert("RGB"), best / fps


def _frame_score(im):
    """Heuristic: lots of edges, colour and contrast = a busy, interesting frame."""
    small = im.resize((135, 240), Image.BILINEAR)
    a = np.asarray(small).astype(np.float32) / 255.0
    lum = a @ np.array([0.299, 0.587, 0.114], np.float32)
    sat = a.max(2) - a.min(2)
    gx = np.abs(np.diff(lum, axis=1)).mean()
    gy = np.abs(np.diff(lum, axis=0)).mean()
    edges = gx + gy
    top = lum[: int(240 * 0.22)]          # cover title sits here → prefer a calm top
    calm = 1.0 - min(1.0, float(top.std()) * 4.0)
    return 2.4 * edges + 0.55 * float(sat.mean()) + 0.35 * float(lum.std()) + 1.0 * calm


def frame_from_video(video_path, t):
    out = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{float(t):.3f}", "-i", video_path,
                          "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
                         capture_output=True)
    if out.returncode != 0 or not out.stdout:
        raise RuntimeError(f"ffmpeg could not grab a frame at {t:.2f}s from {video_path}: "
                           f"{out.stderr.decode('utf-8', 'ignore')[:300]}")
    import io
    return Image.open(io.BytesIO(out.stdout)).convert("RGB").resize((W, H), Image.LANCZOS)


def _video_duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


# ------------------------------------------------------------------ compositing


def _bg_view(base, zoom=1.0, focus=(0.5, 0.5), dx=0.0, dy=0.0):
    z = max(1.0, float(zoom))
    cw, ch = W / z, H / z
    cx, cy = focus[0] * W + dx, focus[1] * H + dy
    x0 = min(max(0.0, cx - cw / 2), W - cw)
    y0 = min(max(0.0, cy - ch / 2), H - ch)
    box = (int(round(x0)), int(round(y0)), int(round(x0 + cw)), int(round(y0 + ch)))
    im = base.crop(box)
    if im.size != (W, H):
        im = im.resize((W, H), Image.LANCZOS)
    return im


def _composite_overlay(frame, overlay):
    box = overlay.getbbox()
    if not box:
        return
    # Keep a Lanczos halo outside the composited rectangle for filter normalization.
    x0, y0 = (max(0, coord // R - 3) for coord in box[:2])
    x1, y1 = (min(limit, (coord + R - 1) // R + 3)
              for coord, limit in zip(box[2:], frame.size))
    left, top = max(0, x0 - 3), max(0, y0 - 3)
    right, bottom = min(frame.width, x1 + 3), min(frame.height, y1 + 3)
    src = (left * R, top * R, right * R, bottom * R)
    layer = overlay.crop(src).resize((right - left, bottom - top), Image.LANCZOS)
    layer = layer.crop((x0 - left, y0 - top, x1 - left, y1 - top))
    frame.alpha_composite(layer, (x0, y0))


def _title_layout(spec):
    lines = list(spec.get("title") or [])
    if not lines:
        return [], 0
    max_w, max_block = 840, 540
    size = 96
    for cand in range(188, 80, -4):
        f = _font(cand)
        if all(_PROBE.textlength(t, font=f) / R <= max_w for t in lines) \
                and cand * 1.14 * len(lines) <= max_block:
            size = cand
            break
    lh = size * 1.14
    has_kick = bool(spec.get("kicker"))
    top = 262 if has_kick else 190
    total = lh * len(lines)
    out = []
    for i, t in enumerate(lines):
        out.append({"text": t, "center": (W / 2, top + lh * (i + 0.5)), "size": size})
    return out, total


def _ring_col(spec):
    return _col(spec.get("ring_color") or spec.get("accent_color"), CORAL)


def _ring_geom(spec):
    ring = spec.get("ring")
    if not ring:
        return None
    c = ring.get("center", [0.5, 0.6])
    return {"cx": c[0] * W, "cy": c[1] * H, "rx": float(ring.get("rx", 0.3)) * W,
            "ry": float(ring.get("ry", 0.17)) * H}


def _badge_size(text, max_size=None):
    size = int(max_size or 132)
    while size > 44:
        f = _font(size)
        bb = _PROBE.textbbox((0, 0), text, font=f, anchor="mm")
        w = (bb[2] - bb[0]) + 2 * size * R * 0.60 + 2 * size * R * 0.075 + 2 * size * R * 0.07
        if w / R <= 430:
            return size
        size -= 6
    return size


def compose_cover(base, spec):
    """Static 1080x1920 cover: all layers at rest, no flash/shake."""
    focus = spec.get("focus", [0.5, 0.58])
    zoom = float(spec.get("zoom", 1.0)) * 1.0
    bg = _bg_view(base, zoom, focus)
    over = Image.new("RGBA", (W * R, H * R), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)

    # ring under the text so it never covers the title
    g = _ring_geom(spec)
    if g:
        rl = ring_layer(g["rx"], g["ry"], _ring_col(spec))
        _place(over, rl, g["cx"], g["cy"], scale=1.0, alpha=0.95)

    # arrow
    ar = spec.get("arrow")
    if isinstance(ar, (list, tuple)) and len(ar) == 2:
        ar = {"from": ar[0], "to": ar[1]}
    if ar and ar.get("from") and ar.get("to"):
        p0 = (ar["from"][0] * W, ar["from"][1] * H)
        p1 = (ar.get("to") or [0.5, 0.6])[:2]
        p1 = (p1[0] * W, p1[1] * H)
        draw_arrow(d, p0, p1, 1.0, _col(ar.get("color"), CORAL))

    # kicker chip
    kick = spec.get("kicker")
    if kick:
        chip = plate(kick, 54, MUSTARD, fg=INK, pad=(0.55, 0.28), radius=0.34, rot=-3)
        _place(over, chip, W / 2, 172)

    # title lines
    layout, _ = _title_layout(spec)
    accent = spec.get("accent", -1)
    acc_col = _col(spec.get("accent_color"), CORAL)
    rots = [1.6, -1.4, 1.2, -1.0]
    for i, ln in enumerate(layout):
        fill = acc_col if i == accent else WHITE
        lay = text_line(ln["text"], ln["size"], fill, rot=rots[i % len(rots)])
        _place(over, lay, ln["center"][0], ln["center"][1])

    # badge
    badge = spec.get("badge")
    if badge:
        col = _col(spec.get("badge_color"), CORAL)
        fg = INK if col in (MUSTARD,) else WHITE
        b = plate(str(badge).upper(), _badge_size(str(badge).upper(), spec.get("badge_size")), col,
                  fg=fg, rot=float(spec.get("badge_rot", -7)), pad=(0.58, 0.30))
        _place(over, b, spec["badge_pos"][0] * W, spec["badge_pos"][1] * H)

    # CTA pill
    cta = spec.get("cta")
    if cta:
        c = plate(cta, 38, TEAL_D, fg=WHITE, rot=-2, pad=(0.62, 0.30), radius=0.5)
        _place(over, c, W / 2, H - 430)

    out = bg.convert("RGBA")
    _composite_overlay(out, over)
    return out.convert("RGB")


# ------------------------------------------------------------------ hook


def _grain_field(seed, amount=0.30):
    rng = np.random.default_rng(1000 + seed)
    g = rng.normal(0, 11, (H // 4, W // 4, 1)).astype(np.float32)
    small = Image.fromarray(np.repeat(np.clip(g + 128, 0, 255).astype(np.uint8), 3, axis=2))
    big = np.asarray(small.resize((W, H), Image.NEAREST)).astype(np.float32) - 128.0
    return big * amount


class _HookAssets:
    """All pre-rendered layers for the hook, built once."""

    def __init__(self, spec):
        self.spec = spec
        self.T = float(spec.get("hook_seconds", 2.2))
        self.focus = spec.get("focus", [0.5, 0.58])
        self.zoom = float(spec.get("zoom", 1.0))
        self.acc_col = _col(spec.get("accent_color"), CORAL)

        kick = spec.get("kicker")
        self.chip = plate(kick, 54, MUSTARD, fg=INK, pad=(0.55, 0.28), radius=0.34, rot=-3) if kick else None
        layout, _ = _title_layout(spec)
        accent = spec.get("accent", -1)
        rots = [1.6, -1.4, 1.2, -1.0]
        self.titles = []
        for i, ln in enumerate(layout):
            fill = self.acc_col if i == accent else WHITE
            self.titles.append({
                "img": text_line(ln["text"], ln["size"], fill, rot=rots[i % len(rots)]),
                "x": ln["center"][0], "y": ln["center"][1],
                "delay": 0.16 + i * 0.085, "side": -1 if i % 2 else 1,
            })
        badge = spec.get("badge")
        self.badge = None
        if badge:
            col = _col(spec.get("badge_color"), CORAL)
            fg = INK if col == MUSTARD else WHITE
            self.badge = plate(str(badge).upper(),
                               _badge_size(str(badge).upper(), spec.get("badge_size")),
                               col, fg=fg, pad=(0.58, 0.30))
            self.badge_rot = float(spec.get("badge_rot", -7))
            self.badge_xy = (spec["badge_pos"][0] * W, spec["badge_pos"][1] * H)
        cta = spec.get("cta")
        self.cta = plate(cta, 38, TEAL_D, fg=WHITE, rot=-2, pad=(0.62, 0.30), radius=0.5) if cta else None
        g = _ring_geom(spec)
        self.ring = ring_layer(g["rx"], g["ry"], _ring_col(spec)) if g else None
        self.ring_xy = (g["cx"], g["cy"]) if g else None
        ar = spec.get("arrow")
        if isinstance(ar, (list, tuple)) and len(ar) == 2:
            ar = {"from": ar[0], "to": ar[1]}
        if ar and ar.get("from") and ar.get("to"):
            p0 = (ar["from"][0] * W, ar["from"][1] * H)
            p1 = (ar["to"][0] * W, ar["to"][1] * H)
            self.arrow = (p0, p1, _col(ar.get("color"), CORAL))
        else:
            self.arrow = None
        self.grain = [_grain_field(s) for s in range(3)]

    # timing constants -------------------------------------------------
    T_RING = 0.50
    T_ARROW = (0.52, 1.05)
    T_BADGE = 0.74
    T_CTA = 1.22
    T_SLAM = 0.42

    def events(self):
        """Timeline of the audio hits: [(time, kind, arg), ...]."""
        ev = [(0.0, "impact", 1.0)]
        for i, tl in enumerate(self.titles):
            ev.append((tl["delay"] + 0.05, "thock", 190 + 28 * i))
        if self.ring:
            ev.append((self.T_RING, "swish", 0.0))
        if self.arrow:
            ev.append((self.T_ARROW[0], "whoosh", 0.0))
        if self.badge:
            ev.append((self.T_BADGE + 0.02, "pop", 0.0))
        ev.append((0.44, "kick", 0.45))
        ev.append((0.86, "kick", 0.6))
        if self.cta:
            ev.append((self.T_CTA, "thock", 300))
        ev.append((1.30, "kick", 0.45))
        ev.append((1.25, "riser", 0.0))
        ev.append((max(0.0, self.T - 0.42), "whoosh", 0.0))
        return ev

    def render(self, base):
        """Yield RGB bytes for every hook frame."""
        T = self.T
        nfr = int(round(T * FPS))
        focus = self.focus
        for i in range(nfr):
            t = i / FPS
            # --- background motion: slam in, then slow push
            if t < self.T_SLAM:
                u = _ease_out(t / self.T_SLAM)
                z = 1.0 + (self.zoom * 1.34 - 1.0) * (1 - u)
            else:
                u = _smooth((t - self.T_SLAM) / max(0.01, T - self.T_SLAM))
                z = self.zoom * (1.0 + 0.055 * u)
            amp = 30.0 * math.exp(-t * 8.5)
            dx = amp * math.sin(t * 74 + 0.7)
            dy = amp * math.cos(t * 57 + 0.3)
            frame = _bg_view(base, z, focus, dx, dy).convert("RGBA")

            over = Image.new("RGBA", (W * R, H * R), (0, 0, 0, 0))
            d = ImageDraw.Draw(over)

            # ring pops
            if self.ring:
                u = _back_out((t - self.T_RING) / 0.30)
                if u > 0.02:
                    wob = 2.5 * math.sin((t - self.T_RING) * 9) * math.exp(-(t - self.T_RING) * 4)
                    _place(over, self.ring, self.ring_xy[0], self.ring_xy[1], scale=u,
                           rot=wob, alpha=0.92 * _clamp(u * 1.6))

            # arrow draws on
            if self.arrow:
                p = _clamp((t - self.T_ARROW[0]) / (self.T_ARROW[1] - self.T_ARROW[0]))
                draw_arrow(d, self.arrow[0], self.arrow[1], _ease_out(p), self.arrow[2])

            # kicker chip pops
            if self.chip:
                u = (t - 0.03) / 0.28
                if u > 0:
                    sc = _back_out(u, 2.6)
                    _place(over, self.chip, W / 2, 172, scale=0.35 + 0.65 * sc,
                           rot=-3 + 12 * (1 - _ease_out(u)), alpha=_clamp(u * 3))

            # title lines slam one by one
            for tl in self.titles:
                u = (t - tl["delay"]) / 0.26
                if u <= 0:
                    continue
                ee = _ease_out(u)
                sc = 0.55 + 0.45 * _back_out(u, 2.4) + 0.14 * (1 - ee)
                _place(over, tl["img"], tl["x"], tl["y"], scale=sc,
                       rot=-tl["side"] * 9 * (1 - ee), alpha=_clamp(u * 3.2))

            # badge pops and wobbles
            if self.badge:
                dt = t - self.T_BADGE
                if dt > 0:
                    u = dt / 0.30
                    sc = 0.25 + 0.75 * _back_out(u, 3.0)
                    rot = self.badge_rot - 28 * (1 - _ease_out(u)) + \
                        3.5 * math.sin(dt * 13) * math.exp(-dt * 3.5)
                    _place(over, self.badge, self.badge_xy[0], self.badge_xy[1], scale=sc, rot=rot,
                           alpha=_clamp(dt * 14))

            # CTA pill
            if self.cta:
                u = (t - self.T_CTA) / 0.28
                if u > 0:
                    sc = 0.5 + 0.5 * _back_out(u, 2.4)
                    _place(over, self.cta, W / 2, H - 430, scale=sc,
                           rot=-2 + 4 * (1 - _ease_out(u)), alpha=_clamp(u * 3))

            _composite_overlay(frame, over)

            # white flash on the slam
            if t < 0.26:
                fl = 0.85 * (1 - t / 0.26) ** 1.5
                white = Image.new("RGBA", (W, H), (255, 255, 255, 255))
                frame = Image.blend(frame, white, fl)

            rgb = frame.convert("RGB")
            g = self.grain[(i // 3) % len(self.grain)]
            a = np.asarray(rgb).astype(np.float32) + g
            rgb = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
            yield rgb.tobytes()

    def nframes(self):
        return int(round(self.T * FPS))


# ------------------------------------------------------------------ audio


def _synth_hook_audio(assets, target_rms=None):
    """Synthesise the hook SFX bed; returns stereo int16 PCM bytes."""
    T = assets.T
    n = int(round(T * SR))
    rng = np.random.default_rng(11)
    buf = np.zeros(n, np.float32)

    def add(sig, t0, g=1.0):
        i = int(t0 * SR)
        if i >= n or i < 0:
            return
        m = min(len(sig), n - i)
        buf[i:i + m] += sig[:m] * g

    def noise(nn):
        return rng.normal(0, 1, nn).astype(np.float32)

    def lp(x, fc, order=2):
        b, a = butter(order, min(0.99, fc / (SR / 2)), btype="low")
        return lfilter(b, a, x).astype(np.float32)

    def hp(x, fc, order=2):
        b, a = butter(order, min(0.99, fc / (SR / 2)), btype="high")
        return lfilter(b, a, x).astype(np.float32)

    def kick(dur_=0.42, f0=160, f1=42, g=1.0):
        nn = int(dur_ * SR)
        tt = np.arange(nn) / SR
        f = f1 + (f0 - f1) * np.exp(-tt * 24)
        body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 7)
        click = hp(noise(nn), 1800) * np.exp(-tt * 170) * 0.35
        return np.tanh((body + click) * 1.7) * g

    def thock(f=210, g=0.7):
        nn = int(0.16 * SR)
        tt = np.arange(nn) / SR
        s = np.sin(2 * np.pi * f * tt) * np.exp(-tt * 38) \
            + 0.45 * np.sin(2 * np.pi * f * 2.3 * tt) * np.exp(-tt * 70)
        s += hp(noise(nn), 3000) * np.exp(-tt * 240) * 0.35
        return np.tanh(s * 1.3) * g

    def pop(f=560, g=0.65):
        nn = int(0.15 * SR)
        tt = np.arange(nn) / SR
        fr = f * (1 + 0.9 * np.exp(-tt * 42))
        s = np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-tt * 28)
        return np.tanh(s * 1.5) * g

    def whoosh(dur_, f0, f1, g=0.6):
        nn = int(dur_ * SR)
        x = noise(nn)
        lo = lp(x, min(f0, f1))
        hi = lp(hp(x, min(f0, f1)), max(f0, f1))
        tt = np.arange(nn) / max(1, nn - 1)
        s = lo * (1 - tt) + hi * tt * 1.7
        e = np.sin(np.pi * tt) ** 1.2
        return s * e * g

    def riser(dur_, g=0.55):
        nn = int(dur_ * SR)
        tt = np.arange(nn) / max(1, nn - 1)
        x = noise(nn)
        hi = lp(hp(x, 500), 9000) * (0.25 + 0.75 * tt ** 2)
        f = 150 + 620 * tt ** 2.2
        tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.30 * tt ** 2
        return (hi * 0.8 + tone) * g

    for t0, kind, arg in assets.events():
        if kind == "impact":
            add(kick(0.55, 175, 40, 1.0), t0)
            add(whoosh(0.30, 250, 4200, 0.55), t0)
            add(lp(noise(int(0.35 * SR)), 220) * np.exp(-np.arange(int(0.35 * SR)) / SR * 12) * 0.9, t0)
        elif kind == "kick":
            add(kick(0.38, 130, 46, float(arg) if arg else 0.75), t0)
        elif kind == "thock":
            add(thock(float(arg), 0.62), t0)
        elif kind == "pop":
            add(pop(600, 0.6), t0)
        elif kind == "swish":
            add(whoosh(0.28, 700, 5000, 0.32), t0)
        elif kind == "whoosh":
            add(whoosh(0.55, 320, 3400, 0.5), t0)
        elif kind == "riser":
            add(riser(max(0.3, T - t0 - 0.10), 0.5), t0)

    rms = float(np.sqrt((buf ** 2).mean()) + 1e-9)
    target = float(target_rms if target_rms is not None
                   else (S.get("preview.sfx_rms", 0.085) or 0.085))
    buf = buf * (target / rms)
    buf = np.tanh(buf * 1.15) * 0.93
    fi = int(0.004 * SR)
    buf[:fi] *= np.linspace(0, 1, fi)
    fo = min(n, int(0.035 * SR))
    buf[-fo:] *= np.linspace(1, 0, fo)
    right = np.concatenate([np.zeros(150, np.float32), buf[:-150]]) * 0.985
    st = np.stack([buf, right], axis=1)
    return (np.clip(st, -1, 1) * 32767).astype("<i2").tobytes()


# ------------------------------------------------------------------ encode


def _crf():
    return str(S.get("video.crf", 18))


def _preset():
    return S.get("video.preset", "medium")


def _write_hook_audio(assets, wav_path):
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(_synth_hook_audio(assets))


def write_hook_source(base, spec, raw_path, wav_path):
    assets = _HookAssets(spec)
    _write_hook_audio(assets, wav_path)
    with open(raw_path, "wb") as output:
        for buf in assets.render(base):
            output.write(buf)
    return assets.nframes()


def render_hook(base, spec, out_mp4, fps=FPS):
    """Render the animated hook clip (video + synthesised SFX) to out_mp4."""
    assets = _HookAssets(spec)
    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)) or ".", exist_ok=True)
    wav_path = os.path.splitext(os.path.abspath(out_mp4))[0] + "_sfx.wav"
    _write_hook_audio(assets, wav_path)

    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
           "-i", wav_path,
           "-c:v", "libx264", "-preset", _preset(), "-crf", _crf(), "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2",
           "-shortest", "-movflags", "+faststart", out_mp4]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for buf in assets.render(base):
            proc.stdin.write(buf)
    finally:
        try:
            proc.stdin.close()
        except OSError:
            pass
        rc = proc.wait()
    try:
        os.remove(wav_path)
    except OSError:
        pass
    if rc != 0:
        raise RuntimeError(f"hook encode failed (ffmpeg rc={rc})")
    return out_mp4


def prepend_hook(hook_mp4, video_mp4, out_mp4, fps=FPS):
    """Concatenate hook + episode into out_mp4 (re-encodes video, keeps audio in sync)."""
    fc = ("[0:v]fps={fps},setsar=1[v0];[1:v]fps={fps},setsar=1[v1];"
          "[0:a]aresample=44100,aformat=channel_layouts=stereo[a0];"
          "[1:a]aresample=44100,aformat=channel_layouts=stereo[a1];"
          "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]").format(fps=fps)
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", hook_mp4, "-i", video_mp4,
           "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-preset", _preset(), "-crf", _crf(), "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2",
           "-movflags", "+faststart", out_mp4]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("concat failed: " + r.stderr.decode("utf-8", "ignore")[-400:])
    return out_mp4


def attach_cover(video_mp4, cover_jpg, out_mp4):
    """Embed the cover as the mp4 poster (attached_pic) so Explorer/players show it."""
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", video_mp4, "-i", cover_jpg,
           "-map", "0", "-map", "1", "-c", "copy", "-c:v:1", "mjpeg",
           "-disposition:v:1", "attached_pic", "-movflags", "+faststart", out_mp4]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        # not fatal: keep the video without an embedded poster
        print("preview: could not embed cover —", r.stderr.decode("utf-8", "ignore")[-200:])
        return None
    return out_mp4


def save_cover(img, out_dir=".", png_name="preview_cover.png", jpg_name="preview_cover.jpg"):
    png = os.path.join(out_dir, png_name)
    jpg = os.path.join(out_dir, jpg_name)
    img.save(png, "PNG")
    img.convert("RGB").save(jpg, "JPEG", quality=93, subsampling=0, optimize=True)
    return png, jpg


# ------------------------------------------------------------------ one-call API


def prepare_preview(frames_dir, episode_dir=None, video=None, fps=FPS, t=None,
                    hook_seconds=None, lines_path=None):
    if lines_path is None:
        lines_path = os.path.join(S.get("paths.voice_dir", "voice"), "lines.json")
    spec = resolve_spec(episode_dir, lines_path, t=t, hook_seconds=hook_seconds)
    if video:
        if spec.get("t") is None:
            d = _video_duration(video)
            spec["t"] = round(d * float(S.get("preview.video_t_frac", 0.42)), 2)
        base = frame_from_video(video, spec["t"])
    else:
        base, t_used = find_base_frame(frames_dir, fps, spec.get("t"))
        spec["t"] = round(float(t_used), 3)
    return base, spec


def generate(frames_dir, episode_dir=None, out_dir=".", video=None, fps=FPS, t=None,
             want_cover=True, want_hook=True, hook_seconds=None, lines_path=None):
    """Cover + hook from rendered frames (or from an existing video's frame)."""
    base, spec = prepare_preview(frames_dir, episode_dir, video, fps, t, hook_seconds, lines_path)
    res = {"cover_png": None, "cover_jpg": None, "hook": None, "spec": spec, "t": float(spec["t"]),
           "hook_seconds": float(spec["hook_seconds"]) if want_hook else 0.0}

    os.makedirs(out_dir or ".", exist_ok=True)
    if want_cover:
        cover = compose_cover(base, spec)
        res["cover_png"], res["cover_jpg"] = save_cover(cover, out_dir)
    if want_hook:
        res["hook"] = render_hook(base, spec, os.path.join(out_dir, "hook.mp4"), fps=fps)
    return res


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Preview cover + hook generator")
    ap.add_argument("--frames", default=S.get("paths.frames_dir", "frames"))
    ap.add_argument("--episode", default=None, help="episodes/<slug> with preview.json")
    ap.add_argument("--video", default=None, help="grab the base frame from an mp4")
    ap.add_argument("--t", type=float, default=None, help="frame time, sec")
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--no-hook", action="store_true")
    ap.add_argument("--no-cover", action="store_true")
    a = ap.parse_args()
    r = generate(a.frames, a.episode, a.out_dir, a.video, t=a.t,
                 want_cover=not a.no_cover, want_hook=not a.no_hook)
    print(json.dumps({k: v for k, v in r.items() if k != "spec"}, ensure_ascii=False, indent=1))
