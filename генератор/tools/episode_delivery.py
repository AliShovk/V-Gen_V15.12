"""Review artifacts for the exported video; no upload or network operations."""
import json
import subprocess

from PIL import Image, ImageDraw

from engine.safe_zones import ZONES


def opening_hashes(video):
    width, height = 9, 8
    data = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(video), "-map", "0:v:0", "-t", "2",
        "-vf", "fps=2:start_time=0:round=up,scale=9:8:flags=area,format=gray",
        "-threads", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-",
    ])
    hashes = []
    for offset in range(0, len(data), width * height):
        frame = data[offset:offset + width * height]
        bits = sum((frame[y * width + x] > frame[y * width + x + 1]) << (y * 8 + x)
                   for y in range(height) for x in range(width - 1))
        hashes.append(f"{bits:016x}")
    return hashes


def preview_zones(directory):
    output = directory / "safe-zones"
    for frame in sorted(directory.glob("*.png")):
        with Image.open(frame) as src:
            image = src.convert("RGBA")
        image.thumbnail((540, 960), Image.Resampling.LANCZOS)
        w, h = image.size
        output.mkdir(exist_ok=True)
        for platform, bounds in ZONES.items():
            left, top, right, bottom = [round(a * b) for a, b in zip(bounds, (w, h, w, h))]
            overlay = Image.new("RGBA", image.size, (224, 35, 53, 96))
            draw = ImageDraw.Draw(overlay)
            draw.rectangle((left, top, right, bottom), fill=(0, 0, 0, 0),
                           outline=(52, 242, 111, 255), width=2)
            draw.text((5, 5), f"{platform.upper()} — approximate UI zones", fill="white")
            Image.alpha_composite(image, overlay).convert("RGB").save(output / f"{frame.stem}-{platform}.png")


def publish_card(plan, first_line, provider, *, audio_signature=None):
    synthetic = provider in ("piper", "azure", "edge")
    card = {
        "youtube_title": plan["hook"][:100].rstrip(),
        "youtube_description": f"{first_line}\n\n{plan['payoff']}",
        "reels_caption": f"{first_line}\n\n{plan['payoff']}",
        "voice_provider": provider,
        "ai_voice_checklist": {
            "synthetic_narration": True if synthetic else None,
            "youtube": "Проверьте: требуется раскрытие реалистичного синтетического материала; "
                       "не полагайтесь только на мультяшность кадра при передаче чужого голоса.",
            "instagram": "Проверьте: для реалистично звучащего ИИ-аудио может требоваться отметка AI info, "
                         "даже если изображение — мультфильм.",
            "confirmed": False,
        },
        "music_rights": {
            "plan": plan["music"],
            "note": "Проверьте право на используемые музыку и SFX для каждой площадки; "
                    "отметьте источник и условия лицензии либо подтвердите, что звук свой.",
            "confirmed": False,
        },
    }
    if audio_signature is not None:
        card["music_rights"]["audio_signature"] = audio_signature
    return card


def fill_missing(existing, defaults):
    for key, value in defaults.items():
        if key not in existing:
            existing[key] = value
        elif isinstance(existing[key], dict) and isinstance(value, dict):
            fill_missing(existing[key], value)
    return existing


def merge_publish_card(path, defaults):
    try:
        existing = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return defaults
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"{path}: некорректный JSON ({exc})") from exc
    if not isinstance(existing, dict):
        raise ValueError(f"{path}: нужен JSON-объект")
    provider_changed = existing.get("voice_provider") != defaults["voice_provider"]
    music = existing.get("music_rights")
    music_defaults = defaults["music_rights"]
    music_fields = tuple(key for key in ("plan", "audio_signature") if key in music_defaults)
    music_changed = isinstance(music, dict) and any(
        key in music and music[key] != music_defaults[key] for key in music_fields
    )
    fill_missing(existing, defaults)
    existing["voice_provider"] = defaults["voice_provider"]
    checklist = existing["ai_voice_checklist"]
    if not isinstance(checklist, dict):
        checklist = existing["ai_voice_checklist"] = dict(defaults["ai_voice_checklist"])
    checklist["synthetic_narration"] = defaults["ai_voice_checklist"]["synthetic_narration"]
    if provider_changed:
        checklist["confirmed"] = False
    music = existing["music_rights"]
    if not isinstance(music, dict):
        music = existing["music_rights"] = dict(music_defaults)
    for key in music_fields:
        music[key] = music_defaults[key]
    if music_changed:
        music["confirmed"] = False
    return existing
