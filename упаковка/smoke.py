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
            "scenes": ["остывание"], "visual_devices": ["титр"]}
    (source / "lines.txt").write_text(plan["hook"] + "\n", encoding="utf-8")
    (source / "plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    profile = source / "smoke-settings.json"
    profile.write_text(json.dumps({"timeline": {"min_duration": 1.6, "tail": 0.3}}), encoding="utf-8")
    print(episode("check", slug), end="")
    print(episode("build", slug, "--settings", profile), end="")
    result = engine / "out" / slug
    meta = json.loads((result / "voice/lines.json").read_text(encoding="utf-8"))
    assert meta[0]["text"] == plan["hook"] and meta[0]["dur"] > .3, meta
    info = json.loads(subprocess.check_output(
        [ffprobe, "-v", "error", "-show_streams", "-of", "json", result / "out.mp4"], env=env))
    video, audio = info["streams"][:2]
    assert (video["codec_name"], video["width"], video["height"], video["r_frame_rate"]) == (
        "h264", 1080, 1920, "30/1"), video
    assert audio["codec_name"] == "aac", audio
    assert (result.parent / "history.jsonl").is_file()
    second = episode("build", slug, "--settings", profile, "--preview")
    assert "voice: reuse 1 lines" in second, second
    print("Archive smoke: Piper, H.264 1080×1920 30 fps / AAC, history and voice reuse OK")


if __name__ == "__main__":
    main()
