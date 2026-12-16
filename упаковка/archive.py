"""Build the source-only archive for an agent."""
import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "README.md", "AGENTS.md", "РУКОВОДСТВО_АГЕНТА.md", "VERSION", "CHANGELOG.md",
    "THIRD_PARTY_NOTICES.md", "setup.sh", "setup.ps1", "генератор/LICENSE",
    "генератор/settings.json", "генератор/settings.py", "упаковка/assets.py",
    "упаковка/requirements-product.txt",
)
CODE = ("генератор/engine", "генератор/tools", "генератор/product")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    name = "V-Gen-Engine-" + (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    archive = args.output / f"{name}.zip"
    paths = [ROOT / path for path in FILES]
    paths.extend(path for folder in CODE for path in sorted((ROOT / folder).glob("*.py")))
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
        for path in paths:
            bundle.write(path, (Path(name) / path.relative_to(ROOT)).as_posix())
    print(f"{archive}: {archive.stat().st_size} bytes")


if __name__ == "__main__":
    main()
