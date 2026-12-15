"""Drive the product's HTTP API like the UI, using actual Piper narration."""
import argparse
import io
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def exercise(address, data_dir, ffprobe):
    html = urllib.request.urlopen(address, timeout=10).read().decode()
    token = re.search(r'name="vgen-token" content="([a-f0-9]+)"', html)[1]

    def api(path, data=None):
        headers = {"X-VGen-Token": token}
        if isinstance(data, dict):
            headers["Content-Type"] = "application/json"
            data = json.dumps(data).encode()
        req = urllib.request.Request(address + path, data=data, headers=headers)
        return urllib.request.urlopen(req, timeout=15).read()

    project = {
        "title": "Пример V-Gen",
        "template": "character",
        "lines": [{"text": "Проверим голос.", "scene": "present"}],
        "music": "soft",
    }
    path = "/api/projects/smoke"
    try:
        urllib.request.urlopen(urllib.request.Request(address + path, data=b"{}"), timeout=10)
    except urllib.error.HTTPError as exc:
        assert exc.code == 403
    else:
        raise AssertionError("The API accepted a write without the session token")
    assert json.loads(api(path, project))["voice"]["provider"] == "piper"
    saved_projects = json.loads(api("/api/projects"))
    assert saved_projects[0]["id"] == "smoke" and saved_projects[0]["title"] == project["title"]
    assert saved_projects[0]["updated_at"].endswith("+00:00")

    def job(project_path, mode, expected_error=None):
        api(project_path + "/" + mode, {})
        for _ in range(180):
            state = json.loads(api(project_path + "/status"))
            if state["status"] == "done":
                assert expected_error is None
                return state["log"]
            if state["status"] != "running":
                if expected_error and state["status"] == "error" and any(expected_error in line for line in state["log"]):
                    return state["log"]
                raise AssertionError(state)
            time.sleep(1)
        raise TimeoutError(f"Timing out in {mode}: {state}")

    job(path, "preview")
    rendered = api(path + "/preview/scene_00.png")
    with Image.open(io.BytesIO(rendered)) as preview:
        assert preview.size == (1080, 1920)
        assert len(preview.getcolors(maxcolors=256) or ()) != 1
    log = job(path, "render")
    assert any("voice: reuse" in line for line in log), log
    assert api(path + "/video")[:32].find(b"ftyp") >= 0
    mp4 = data_dir / "projects/smoke/result/out.mp4"
    result = subprocess.check_output([str(ffprobe), "-v", "error", "-show_entries",
                                     "stream=codec_name,codec_type,width,height,r_frame_rate:format=duration",
                                     "-of", "json", str(mp4)])
    media = json.loads(result)
    video = next(s for s in media["streams"] if s["codec_name"] == "h264")
    assert (video["width"], video["height"], video["r_frame_rate"]) == (1080, 1920, "30/1")
    assert any(s["codec_name"] == "aac" for s in media["streams"])
    ffmpeg = ffprobe.with_name("ffmpeg" + ffprobe.suffix)
    volume = subprocess.run([str(ffmpeg), "-hide_banner", "-i", str(mp4), "-vn", "-af", "volumedetect",
                             "-f", "null", "-"], capture_output=True, check=True, text=True).stderr
    peak = float(re.search(r"max_volume: ([-\d.]+) dB", volume)[1])
    assert peak > -15, volume
    print(f"Narration peak: {peak:g} dBFS")
    assert (data_dir / "history.jsonl").is_file()
    reuse = job(path, "render")
    assert any("todo 0," in line for line in reuse), reuse
    print(json.dumps(media, ensure_ascii=False))

    comparison = {"title": "Два числа", "template": "comparison",
                  "lines": [{"text": "Два разных результата.", "scene": "bars",
                             "params": {"left_value": 20, "right_value": 80}},
                            {"text": "Сравним результаты.", "template": "character", "scene": "present"}],
                  "voice": {"provider": "recording"}}
    other = "/api/projects/comparison"
    saved = json.loads(api(other, comparison))
    first, second = saved["lines"]
    wav = mp4.parent / "voice/line_00.wav"
    api(other + f"/recordings/{first['id']}/wav", wav.read_bytes())
    mp3 = subprocess.check_output([str(ffmpeg), "-v", "error", "-i", str(wav), "-f", "mp3", "pipe:1"])
    api(other + f"/recordings/{second['id']}/mp3", mp3)
    saved["lines"].reverse()
    api(other, saved)
    job(other, "preview")
    assert json.loads(api(other + "/status"))["warning"] == "Проверьте сходство: 56% — smoke"
    timeline = json.loads((data_dir / "projects/comparison/result/voice/lines.json").read_text(encoding="utf-8"))
    assert [line["text"] for line in timeline] == [second["text"], first["text"]]
    with Image.open(io.BytesIO(rendered)) as original, \
         Image.open(io.BytesIO(api(other + "/preview/scene_00.png"))) as character, \
         Image.open(io.BytesIO(api(other + "/preview/scene_01.png"))) as chart:
        assert original.getpixel((0, 0)) == character.getpixel((0, 0)) != chart.getpixel((0, 0))
    saved["lines"][1]["text"] += " Исправлено."
    api(other, saved)
    job(other, "preview", expected_error="Запись для реплики 2 устарела")
    api(other + f"/recordings/{first['id']}/wav", wav.read_bytes())
    job(other, "preview")
    print("Piper render, frame/voice reuse, history, reordered WAV/MP3 import and comparison preview OK")
    print("Edited caption rejects stale recording; uploading it again unblocks preview")
    print("Mixed line templates, similarity warning and dated project listing OK")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--executable", type=Path)
    parser.add_argument("--ffprobe", type=Path, default=Path("ffprobe"))
    parser.add_argument("--data-dir", type=Path)
    args = parser.parse_args()
    command = ([str(args.executable.resolve())] if args.executable else
               [sys.executable, str(ROOT / "генератор/product_app.py")])
    with tempfile.TemporaryDirectory() as tmp:
        data_dir = args.data_dir.resolve() if args.data_dir else Path(tmp)
        service = subprocess.Popen([*command, "--data-dir", str(data_dir), "serve", "--no-browser"],
                                   stdout=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            url = service.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:"), url
            exercise(url, data_dir, args.ffprobe)
        finally:
            service.terminate()
            service.wait(timeout=10)
            service.stdout.close()


if __name__ == "__main__":
    main()
