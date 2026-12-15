"""Create, check or build one local V-Gen episode."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path, PureWindowsPath

from episode_history import append_plan, check_plan, load_plan
from episode_scaffold import scaffold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import settings as S  # noqa: E402
from product import resources  # noqa: E402
from product.voices import normalize  # noqa: E402


def episode_dir(slug):
    if not re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)*", slug):
        raise ValueError("slug: используйте строчные латинские буквы, цифры и _")
    return ROOT / "episodes" / slug


def run(script, *args, directory, env):
    subprocess.run([sys.executable, str(script), *map(str, args)],
                   cwd=directory, env=env, check=True)


def dump(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def settings_for_run(path):
    path = Path(path or os.environ.get("VIDEO_MULT_SETTINGS") or ROOT / "settings.json").resolve()
    cfg = S.load(path)
    cfg["paths"] = dict(S.DEFAULTS["paths"])
    if sys.platform.startswith("linux"):
        for key, suffix in (("regular", ""), ("bold", "-Bold")):
            default = Path(f"/usr/share/fonts/truetype/dejavu/DejaVuSans{suffix}.ttf")
            if (cfg["fonts"].get(key) == S.DEFAULTS["fonts"][key]
                    and not Path(S.DEFAULTS["fonts"][key]).is_file() and default.is_file()):
                cfg["fonts"][key] = str(default)
    for section, keys in (("fonts", ("bold", "regular")), ("voice", ("piper_bin", "piper_model"))):
        for key in keys:
            value = cfg[section].get(key)
            if not value or Path(value).is_absolute() or PureWindowsPath(value).is_absolute():
                continue
            relative = path.parent / value
            if key != "piper_bin" or value != Path(value).name or relative.is_file():
                cfg[section][key] = str(relative)
    return cfg


def import_voice(source, directory, lines):
    meta = json.loads((source / "lines.json").read_text(encoding="utf-8"))
    if [item["text"] for item in meta] != lines:
        raise ValueError("тексты в --voice-from/lines.json не совпадают с lines.txt")
    out = []
    for i, item in enumerate(meta):
        name = Path(item["file"]).name
        file = source / name
        target = f"line_{i:02d}.wav"
        destination = directory / "voice" / target
        if file.suffix.lower() == ".wav":
            try:
                with wave.open(str(file), "rb") as pcm:
                    compatible = (pcm.getsampwidth() == 2 and pcm.getframerate() == 44100
                                  and pcm.getnchannels() in (1, 2))
            except (wave.Error, EOFError):
                compatible = False
        else:
            compatible = False
        if compatible:
            shutil.copyfile(file, destination)
        else:
            normalize(file, destination)
        with wave.open(str(destination), "rb") as pcm:
            if pcm.getsampwidth() != 2 or pcm.getframerate() != 44100 or pcm.getnchannels() not in (1, 2):
                raise ValueError(f"{file}: нужен WAV PCM 16 бит, 44100 Гц, моно или стерео")
            dur = pcm.getnframes() / pcm.getframerate()
            if dur <= 0:
                raise ValueError(f"{file}: пустая аудиодорожка")
        out.append({"id": i, "text": lines[i], "file": f"voice/{target}", "dur": round(dur, 3)})
    dump(directory / "voice" / "lines.json", out)


def asset_stamp(path):
    try:
        info = os.stat(path)
    except FileNotFoundError:
        return None
    return os.path.realpath(path), info.st_size, info.st_mtime_ns


def prepare_voice(episode, directory, cfg, source, env):
    lines_file = episode / "lines.txt"
    lines = [line.strip() for line in lines_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        raise ValueError(f"{lines_file}: добавьте реплики")
    voice_dir = directory / "voice"
    stamp = voice_dir / "inputs.json"
    if source:
        if source == voice_dir or source.is_relative_to(voice_dir):
            raise ValueError("--voice-from должен быть вне рабочего каталога voice")
        imported = json.loads((source / "lines.json").read_text(encoding="utf-8"))
        signature = [lines, imported, [hashlib.sha256((source / Path(entry["file"]).name).read_bytes()).hexdigest()
                                       for entry in imported]]
    else:
        voice = {key: value for key, value in cfg["voice"].items() if key != "proxy"}
        signature = [lines, voice, hashlib.sha256((ROOT / "tools/make_voice.py").read_bytes()).hexdigest()]
        if voice["engine"] == "azure":
            signature.append(hashlib.sha256((ROOT / "product/voices.py").read_bytes()).hexdigest())
        if cfg["voice"]["engine"] == "piper":
            model = cfg["voice"]["piper_model"]
            signature.extend((asset_stamp(model), asset_stamp(f"{model}.json")))
    signature = hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
    try:
        if json.loads(stamp.read_text(encoding="utf-8")) == signature:
            meta = json.loads((voice_dir / "lines.json").read_text(encoding="utf-8"))
            if [item["text"] for item in meta] == lines and all(
                    (directory / item["file"]).is_file() for item in meta):
                print(f"voice: reuse {len(meta)} lines", flush=True)
                return
    except (FileNotFoundError, ValueError, KeyError):
        pass
    if voice_dir.exists():
        shutil.rmtree(voice_dir)
    voice_dir.mkdir()
    if source:
        import_voice(source, directory, lines)
    else:
        run(ROOT / "tools/make_voice.py", lines_file, directory=directory, env=env)
    dump(stamp, signature)


def build_episode(args, episode, directory, history, plan):
    scenes = sorted(episode.glob("ep_*.py"))
    if len(scenes) != 1 or not (episode / "audio.py").is_file():
        raise ValueError(f"{episode}: нужны ровно один ep_*.py и audio.py")
    directory.mkdir(parents=True, exist_ok=True)
    cfg = settings_for_run(args.settings)
    if args.voice_engine:
        cfg["voice"]["engine"] = args.voice_engine
    if args.azure_region is not None:
        cfg["voice"]["region"] = args.azure_region
    if not args.voice_from and cfg["voice"]["engine"] == "piper" and not cfg["voice"]["piper_model"]:
        binary, model = resources.piper()
        cfg["voice"].update(piper_bin=binary, piper_model=str(model))
    settings = directory / "settings.json"
    dump(settings, cfg)
    env = dict(os.environ, VIDEO_MULT_SETTINGS=str(settings), VGEN_EPISODE_ID=args.slug)
    prepare_voice(episode, directory, cfg, args.voice_from, env)
    if args.preview:
        run(scenes[0], "--preview", directory=directory, env=env)
        print(directory / "preview")
        return
    run(episode / "audio.py", directory=directory, env=env)
    run(scenes[0], "--render", directory=directory, env=env)
    run(ROOT / "tools/build.py", "--episode", episode, directory=directory, env=env)
    append_plan(history, args.slug, plan)
    print(directory / cfg["paths"]["out"])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--work-root", type=lambda s: Path(s).resolve(), default=ROOT / "out")
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="проверить FFmpeg, шрифты и Piper")
    for command in ("new", "check", "build"):
        sub = commands.add_parser(command)
        sub.add_argument("slug")
        if command in ("check", "build"):
            sub.add_argument("--allow-similar", action="store_true")
        if command == "build":
            sub.add_argument("--settings", type=lambda s: Path(s).resolve())
            sub.add_argument("--voice-from", type=lambda s: Path(s).resolve())
            sub.add_argument("--voice-engine", choices=("piper", "azure"))
            sub.add_argument("--azure-region")
            sub.add_argument("--preview", action="store_true")
    args = cli.parse_args()
    try:
        if args.command == "doctor":
            checks = resources.doctor()
            for name, message in checks.items():
                print(f"{name}: {message or 'OK'}")
            return int(any(checks.values()))
        episode = episode_dir(args.slug)
        if args.command == "new":
            scaffold(episode)
            print(episode)
            return
        history = args.work_root / "history.jsonl"
        plan = load_plan(episode / "plan.json")
        check_plan(history, args.slug, plan, args.allow_similar)
        if args.command == "build":
            resources.bundled_path()
            build_episode(args, episode, args.work_root / args.slug, history, plan)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        cli.exit(1, f"V-Gen: {exc}\n")


if __name__ == "__main__":
    sys.exit(main())
