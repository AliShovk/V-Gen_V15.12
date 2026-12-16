"""Create a blank authoring scaffold without importing a previous episode."""
import json

SCENE = '''"""Оригинальные сцены выпуска: замените демонстрационный кадр."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "engine")]
import flat2d as F
import settings as S
from frame_cache import render_frames, save_frame


def frame_at(t):
    frame = Image.new("RGBA", (F.CW, F.CH), F.CREAM)
    d = ImageDraw.Draw(frame)
    if F.REALISTIC:
        F.backdrop(d, (0, 0, F.W, F.H), F.CREAM, F.FLOOR)
    i = next((i for i, (a, b) in enumerate(F.SCENES) if a <= t < b), 0)
    a, b = F.SCENES[i]
    F.circle(d, (F.W * .48, F.H * .40), F.W * (.10 + .04 * F.ease_out((t - a) / (b - a))), F.CORAL)
    caption = F.caption(d, t, a, b, F.T[i]["line"])
    if F.REALISTIC:
        frame = F.grade(frame.convert("RGB")).convert("RGBA")
    if caption is not None:
        frame.alpha_composite(caption)
    return frame.convert("RGB").resize((F.W, F.H), Image.LANCZOS)


def _work(job):
    return save_frame(job, frame_at, F.FPS)


if __name__ == "__main__":
    if "--preview" in sys.argv:
        Path("preview").mkdir(exist_ok=True)
        frame_at(0).save("preview/opening.png")
        for i, (start, end) in enumerate(F.SCENES):
            frame_at((start + end) / 2).save(f"preview/scene_{i:02d}.png")
    elif "--render" in sys.argv:
        render_frames(__file__, _work, F.DUR, F.FPS, int(S.get("video.workers", 3)))
'''

AUDIO = '''"""Стартовый микс реплик; добавьте подходящие сценам музыку и SFX."""
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "engine")]
import flat2d as F
import settings as S

sr = 44100
mix = np.zeros((round(F.DUR * sr), 2), dtype="<i2")
for line in F.T:
    with wave.open(line["file"], "rb") as voice:
        channels = voice.getnchannels()
        if voice.getframerate() != sr or voice.getsampwidth() != 2 or channels not in (1, 2):
            raise ValueError("Требуется WAV PCM 16 бит, 44100 Гц, моно или стерео")
        samples = np.frombuffer(voice.readframes(voice.getnframes()), dtype="<i2").reshape(-1, channels)
    start = round(line["start"] * sr)
    samples = samples[:len(mix) - start]
    mix[start:start + len(samples)] = samples

out = Path(S.get("paths.audio"))
out.parent.mkdir(parents=True, exist_ok=True)
with wave.open(str(out), "wb") as wav:
    wav.setparams((2, 2, sr, 0, "NONE", "not compressed"))
    wav.writeframes(mix.tobytes())
'''


def scaffold(path):
    path.mkdir(parents=True)
    files = {
        "lines.txt": "",
        "plan.json": json.dumps({"hook": "", "hook_type": "", "scenes": [], "character": "",
                                 "location": "", "visual_devices": [], "music": "", "payoff": "",
                                 "start_mode": "cold", "profile": "short"}, indent=2) + "\n",
        "preview.json": "{}\n",
        f"ep_{path.name}.py": SCENE,
        "audio.py": AUDIO,
    }
    for name, content in files.items():
        (path / name).write_text(content, encoding="utf-8")
