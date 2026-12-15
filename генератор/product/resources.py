"""Find the shipped runtime, or the Linux equivalents installed separately."""
import hashlib
import os
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "product" / "assets"
MODEL = "ru_RU-dmitri-medium.onnx"
MODEL_REVISION = "58a8b9408e89ae616f72cdef2df05ebce43aa58d"
MODEL_HASHES = {
    MODEL: "9ed9941bac7373f2ec1be36627e0e71a349a59ca5522d4363fd50701db05193a",
    MODEL + ".json": "c3741c9c1558fc38e902fd80d39155c32a7d019d7d17e3a43eac66b7bd3fbe09",
}
FONTS = {
    "regular": "NotoSans-Regular.ttf",
    "bold": "NotoSans-Bold.ttf",
}


def bundled_path():
    bin_path = ASSETS / "bin"
    if bin_path.is_dir():
        os.environ["PATH"] = str(bin_path) + os.pathsep + os.environ.get("PATH", "")


def fonts():
    from PIL import ImageFont

    paths = {}
    for role, name in FONTS.items():
        packaged = ASSETS / "fonts" / name
        suffix = "-Bold" if role == "bold" else ""
        system_font = Path(f"/usr/share/fonts/truetype/dejavu/DejaVuSans{suffix}.ttf")
        path = packaged if packaged.is_file() else system_font
        if not path.is_file():
            raise ValueError("Не найден кириллический шрифт Noto Sans (Linux: установите fonts-dejavu-core)")
        ImageFont.truetype(str(path), 32)
        paths[role] = str(path)
    return paths


@lru_cache(maxsize=4)
def checksum(path, size, mtime_ns):
    with path.open("rb") as file:
        digest = hashlib.sha256()
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def piper(root):
    bundled = Path(sys.executable).parent / "piper" / "piper.exe"
    binary = os.environ.get("VGEN_PIPER_BIN") or (str(bundled) if bundled.is_file() else shutil.which("piper"))
    binary = shutil.which(binary) if binary else None
    if not binary:
        raise ValueError("Не найден Piper: установите piper-tts==1.9.1 или задайте VGEN_PIPER_BIN")
    model_dir = ASSETS / "models" if (ASSETS / "models" / MODEL).is_file() else root / "models"
    for name, expected in MODEL_HASHES.items():
        path = model_dir / name
        if not path.is_file():
            raise ValueError(f"Не найден файл модели {name}: {model_dir}")
        stat = path.stat()
        if checksum(path, stat.st_size, stat.st_mtime_ns) != expected:
            raise ValueError(f"Другая версия модели {name}; см. инструкцию по установке")
    return binary, model_dir / MODEL


def doctor(root, provider=None):
    bundled_path()
    checks = {"ffmpeg": "", "ffprobe": "", "fonts": ""}
    for name in ("ffmpeg", "ffprobe"):
        if shutil.which(name) is None:
            checks[name] = f"Не найден {name}"
    if not checks["ffmpeg"]:
        try:
            encoders = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True,
                                      text=True, check=True, timeout=10).stdout
            if " libx264 " not in encoders or " aac " not in encoders:
                checks["ffmpeg"] = "FFmpeg должен поддерживать libx264 и AAC"
        except (OSError, subprocess.SubprocessError):
            checks["ffmpeg"] = "Не удалось запустить FFmpeg"
    try:
        fonts()
    except (OSError, ValueError) as exc:
        checks["fonts"] = str(exc)
    if provider in (None, "piper"):
        try:
            binary, _ = piper(root)
            subprocess.run([binary, "--version"], capture_output=True, check=True, timeout=15)
            checks["piper"] = ""
        except ValueError as exc:
            checks["piper"] = str(exc)
        except (OSError, subprocess.SubprocessError):
            checks["piper"] = "Piper не запускается"
    return checks
