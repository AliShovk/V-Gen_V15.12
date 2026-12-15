"""Download the exact product assets and check their SHA-256 sums."""
import argparse
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1] / "генератор"
sys.path.insert(0, str(ENGINE))

from product.resources import ASSETS, MODEL_HASHES, MODEL_REVISION, checksum  # noqa: E402

VOICE_URL = ("https://huggingface.co/rhasspy/piper-voices/resolve/"
             f"{MODEL_REVISION}/ru/ru_RU/dmitri/medium")
FONT_URL = "https://raw.githubusercontent.com/notofonts/noto-fonts/ffebf8c1ee449e544955a7e813c54f9b73848eac"
FONT_FILES = {
    "NotoSans-Regular.ttf": "b85c38ecea8a7cfb39c24e395a4007474fa5a4fc864f6ee33309eb4948d232d5",
    "NotoSans-Bold.ttf": "c976e4b1b99edc88775377fcc21692ca4bfa46b6d6ca6522bfda505b28ff9d6a",
}
FFMPEG_URL = ("https://github.com/GyanD/codexffmpeg/releases/download/8.0.1/"
              "ffmpeg-8.0.1-essentials_build.zip")


def fetch(url, dest, expected):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file():
        stat = dest.stat()
        if checksum(dest, stat.st_size, stat.st_mtime_ns) == expected:
            return
    temporary = dest.with_suffix(".download")
    try:
        with urllib.request.urlopen(url, timeout=60) as response, temporary.open("wb") as output:
            shutil.copyfileobj(response, output)
        stat = temporary.stat()
        if checksum(temporary, stat.st_size, stat.st_mtime_ns) != expected:
            raise ValueError(f"SHA-256 не совпал: {dest.name}")
        temporary.replace(dest)
        print(f"Verified: {dest.name}", flush=True)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--assets", type=Path, default=ASSETS)
    parser.add_argument("--windows", action="store_true")
    args = parser.parse_args()
    output = args.assets
    for name, digest in MODEL_HASHES.items():
        fetch(f"{VOICE_URL}/{name}", output / "models" / name, digest)
    if not args.windows:
        return
    for name, digest in FONT_FILES.items():
        fetch(f"{FONT_URL}/hinted/ttf/NotoSans/{name}", output / "fonts" / name, digest)
    fetch(f"{FONT_URL}/LICENSE", output / "fonts/OFL.txt",
          "0dab92d0544f7b233403f14b84a663bdbfa746982eda629e7f4f9ffe1b036feb")
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "ffmpeg.zip"
        fetch(FFMPEG_URL, archive, "e2aaeaa0fdbc397d4794828086424d4aaa2102cef1fb6874f6ffd29c0b88b673")
        destination = output / "bin"
        destination.mkdir(exist_ok=True)
        with zipfile.ZipFile(archive) as zipped:
            for name in ("ffmpeg.exe", "ffprobe.exe", "LICENSE"):
                entry = next(p for p in zipped.namelist() if Path(p).name == name)
                with zipped.open(entry) as source, (destination / name).open("wb") as target:
                    shutil.copyfileobj(source, target)


if __name__ == "__main__":
    main()
