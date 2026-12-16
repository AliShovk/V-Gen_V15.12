"""Smoke-test an installed, unpacked engine, with actual offline narration."""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    root = parser.parse_args().package.resolve()
    engine = root / "генератор"
    env = dict(os.environ, PYTHONUTF8="1")
    bin_dir = engine / "product/assets/bin"
    if bin_dir.is_dir():
        env["PATH"] = str(bin_dir) + os.pathsep + env["PATH"]
    ffprobe = shutil.which("ffprobe", path=env["PATH"])
    if not ffprobe:
        raise FileNotFoundError("ffprobe: run setup before the smoke test")

    def episode(*args):
        return subprocess.check_output([sys.executable, engine / "tools/episode.py", *args],
                                       cwd=engine, env=env, encoding="utf-8")

    slug = "release_smoke"
    print(episode("new", slug), end="")
    source = engine / "episodes" / slug
    plan = {"hook": "Почему чай остывает?", "hook_type": "вопрос",
            "character": "чашка", "location": "кухня", "music": "без музыки",
            "scenes": ["остывание"], "visual_devices": ["титр"],
            "payoff": "Чай отдаёт тепло воздуху.", "start_mode": "cold", "profile": "short"}
    (source / "lines.txt").write_text(plan["hook"] + "\n", encoding="utf-8")
    (source / "plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    print(episode("check", slug), end="")
    print(episode("build", slug), end="")
    result = engine / "out" / slug
    meta = json.loads((result / "voice/lines.json").read_text(encoding="utf-8"))
    assert meta[0]["text"] == plan["hook"] and meta[0]["dur"] > .3, meta
    info = json.loads(subprocess.check_output(
        [ffprobe, "-v", "error", "-show_streams", "-of", "json", result / "out.mp4"], env=env))
    video, audio = info["streams"]
    assert (video["codec_name"], video["width"], video["height"], video["r_frame_rate"]) == (
        "h264", 1080, 1920, "30/1"), video
    assert audio["codec_name"] == "aac", audio
    settings = json.loads((result / "settings.json").read_text(encoding="utf-8"))
    assert settings["timeline"]["start"] == .05
    assert abs(float(video["duration"]) - (.05 + meta[0]["dur"] + .18)) <= 1 / 30
    assert not (result / "hook.mp4").exists() and (result / "preview_cover.jpg").is_file()
    card = json.loads((result / "meta.json").read_text(encoding="utf-8"))
    assert card["voice_provider"] == "piper" and plan["payoff"] in card["youtube_description"]
    history = json.loads((result.parent / "history.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert history["first_line"] == plan["hook"] and len(history["opening_hashes"]) >= 2
    second = episode("build", slug, "--preview")
    assert "voice: reuse 1 lines" in second, second
    assert all((result / "preview/safe-zones" / f"opening-{platform}.png").is_file()
               for platform in ("shorts", "reels"))
    print(f"Archive smoke: Piper, H.264 1080×1920 30 fps / AAC, cold start .05 s, "
          f"short video {video['duration']} s, safe zones, card, history and voice reuse OK")


if __name__ == "__main__":
    main()
