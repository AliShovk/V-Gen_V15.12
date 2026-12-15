"""Resume an episode only when the inputs to its frames have not changed."""
import hashlib
import json
import os
import re
from multiprocessing import Pool
from pathlib import Path

import settings as S

FRAME = re.compile(r"f(\d{4,})\.png")
ENGINE = Path(__file__).resolve().parent


def fingerprint(source, inputs=None):
    source = Path(source).resolve()
    timings = Path(S.get("paths.voice_dir", "voice")) / "lines.json"
    files = sorted(source.parent.rglob("*.py")) + sorted(ENGINE.glob("*.py"))
    fonts = (Path(path) for path in S.get("fonts", {}).values() if path)
    data = {
        "episode": os.environ.get("VGEN_EPISODE_ID", source.parent.name),
        "entry": source.name,
        "settings": S.CFG,
        "timings": hashlib.sha256(timings.read_bytes()).hexdigest(),
        "code": [(str(p.relative_to(source.parent) if p.is_relative_to(source.parent)
                     else Path("engine") / p.name), hashlib.sha256(p.read_bytes()).hexdigest())
                 for p in files],
        "fonts": [(str(p), hashlib.sha256(p.read_bytes()).hexdigest()) for p in fonts if p.is_file()],
    }
    if inputs is not None:
        data["inputs"] = inputs
    digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    return {"episode": data["episode"], "fingerprint": digest}


def frame_files(directory):
    return {int(m[1]): p for p in Path(directory).iterdir()
            if p.is_file() and (m := FRAME.fullmatch(p.name))
            and p.name == f"f{int(m[1]):04d}.png"}


def prepare_frames(directory, source, count, inputs=None):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    manifest = directory / "inputs.json"
    expected = fingerprint(source, inputs)
    existing = frame_files(directory)
    try:
        actual = json.loads(manifest.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        actual = None
    if actual != expected:
        for frame in existing.values():
            frame.unlink()
        existing = {}
        temp = manifest.with_suffix(".tmp")
        temp.write_text(json.dumps(expected, indent=2) + "\n", encoding="utf-8")
        temp.replace(manifest)
    for i, frame in existing.items():
        if i >= count or frame.stat().st_size == 0:
            frame.unlink()
    return [i for i in range(count) if i not in existing or not existing[i].exists()]


def save_frame(job, frame_at, fps):
    i, filename = job
    temp = filename.with_suffix(".tmp")
    frame_at(i / fps).save(temp, format="PNG", compress_level=1)
    temp.replace(filename)


def render_frames(source, worker, duration, fps, workers, inputs=None):
    directory = Path(S.get("paths.frames_dir", "frames"))
    count = round(duration * fps)
    todo = prepare_frames(directory, source, count, inputs)
    print(f"frames {count - len(todo)}/{count}, todo {len(todo)}, DUR={duration:.2f}", flush=True)
    if not todo:
        return
    jobs = ((i, directory / f"f{i:04d}.png") for i in todo)
    with Pool(workers) as pool:
        for k, _ in enumerate(pool.imap_unordered(worker, jobs, chunksize=4)):
            if k % 60 == 0:
                print(f"{k}/{len(todo)}", flush=True)
    print("frames done", flush=True)
