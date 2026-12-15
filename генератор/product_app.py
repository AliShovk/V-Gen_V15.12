"""Start the local V-Gen app or check its runtime."""
import argparse
import json
import multiprocessing
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "engine")]

from product import pipeline, resources, web  # noqa: E402
from product.project import user_folder  # noqa: E402


def main():
    parser = argparse.ArgumentParser(prog="vgen")
    parser.add_argument("--data-dir", type=Path, default=user_folder(), help="папка проектов и результатов")
    commands = parser.add_subparsers(dest="command")
    serve = commands.add_parser("serve", help="открыть редактор")
    serve.add_argument("--port", type=int, default=0)
    serve.add_argument("--no-browser", action="store_true")
    commands.add_parser("doctor", help="проверить FFmpeg, шрифты и Piper")
    worker = commands.add_parser("worker", help=argparse.SUPPRESS)
    worker.add_argument("id")
    worker.add_argument("mode", choices=("preview", "render"))
    args = parser.parse_args()
    root = args.data_dir.expanduser().resolve()
    if args.command == "doctor":
        result = resources.doctor(root)
        print(json.dumps({key: value or "OK" for key, value in result.items()}, ensure_ascii=False, indent=2))
        return int(any(result.values()))
    if args.command == "worker":
        try:
            pipeline.run(root, args.id, args.mode)
        except (OSError, ValueError) as exc:
            parser.exit(1, f"V-Gen: {exc}\n")
    else:
        command = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, __file__]
        web.serve(root, command, getattr(args, "port", 0), not getattr(args, "no_browser", False))
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
