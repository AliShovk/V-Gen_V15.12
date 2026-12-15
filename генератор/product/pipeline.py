"""Render a saved product project in an isolated worker process."""
import os
import sys
from pathlib import Path

from . import resources, templates, voices
from .project import plan, read, slug, write

VERSION = "0.1.0"


def mix_audio(run_dir, data, timeline, duration):
    import wave

    import numpy as np

    sample_rate = 44100
    mix = np.zeros((round(duration * sample_rate), 2), np.float32)
    if data["music"] != "none":
        t = np.arange(len(mix), dtype=np.float32) / sample_rate
        if data["music"] == "soft":
            bed = sum(np.sin(2 * np.pi * frequency * t) for frequency in (130.81, 164.81, 196.0))
            bed *= 0.007 * (0.85 + 0.15 * np.sin(t * np.pi / 2))
        else:
            phase = t % 0.52
            bed = 0.022 * np.sin(2 * np.pi * 130.81 * t) * np.exp(-phase * 9)
        mix[:] = (32767 * bed * np.clip(np.minimum(t, duration - t) / 0.4, 0, 1))[:, None]
    for line in timeline:
        with wave.open(line["file"], "rb") as recording:
            samples = np.frombuffer(recording.readframes(recording.getnframes()), "<i2").reshape(-1, 2)
        offset = round(sample_rate * line["start"])
        samples = samples[:len(mix) - offset]
        mix[offset:offset + len(samples)] += samples
    path = run_dir / "audio" / "mix.wav"
    path.parent.mkdir(exist_ok=True)
    peak = np.abs(mix).max()
    if duration < 3 and peak > 32767 * 10 ** (-1.5 / 20):
        mix *= 32767 * 10 ** (-1.5 / 20) / peak
    with wave.open(str(path), "wb") as f:
        f.setparams((2, 2, sample_rate, 0, "NONE", "not compressed"))
        f.writeframes(mix.clip(-32768, 32767).astype("<i2").tobytes())


def run(root, project_id, mode):
    from episode_history import append_plan, check_plan

    project_id = slug(project_id)
    project_dir = root / "projects" / project_id
    project_path = project_dir / "project.json"
    data = read(project_path)
    summary = plan(data)
    history = root / "history.jsonl"
    check_plan(history, project_id, summary)
    checks = resources.doctor(root, data["voice"]["provider"])
    if any(checks.values()):
        raise ValueError("; ".join(message for message in checks.values() if message))
    run_dir = project_dir / "result"
    run_dir.mkdir(exist_ok=True)
    settings_path = run_dir / "settings.json"
    write(settings_path, {
        "fonts": resources.fonts(),
        "video": {"width": 1080, "height": 1920, "fps": 30, "supersample": 1.5, "crf": 18},
        "timeline": {"min_duration": 2.0, "tail": 0.35},
        "audio": {"preserve_short_clips": True},
        "preview": {"hook": False, "kicker": None, "ring": None},
        "voice": {"engine": data["voice"]["provider"], "piper_model": "", "piper_bin": ""},
    })
    write(run_dir / "preview.json", {"title": data["title"]})
    os.environ.update(VIDEO_MULT_SETTINGS=str(settings_path), VGEN_EPISODE_ID=project_id,
                      VGEN_PRODUCT_PROJECT=str(project_path))
    os.chdir(run_dir)
    voices.prepare(root, project_dir, run_dir, data)
    os.environ.pop("VGEN_AZURE_SPEECH_KEY", None)

    import flat2d as F

    if mode == "preview":
        preview = run_dir / "preview"
        preview.mkdir(exist_ok=True)
        for old in preview.glob("scene_*.png"):
            old.unlink()
        for i, (start, end) in enumerate(F.SCENES):
            templates.frame_at((start + end) / 2).save(preview / f"scene_{i:02d}.png")
        return
    from frame_cache import render_frames
    import build

    mix_audio(run_dir, data, F.T, F.DUR)
    render_frames(templates.__file__, templates.frame_worker, F.DUR, F.FPS, 3,
                  inputs={"version": VERSION, "title": data["title"], "template": data["template"],
                          "lines": data["lines"]})
    sys.argv = ["build", "--episode", str(run_dir)]
    build.main()
    append_plan(history, project_id, summary)
