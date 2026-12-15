from pathlib import Path

root = Path(SPECPATH).parent
engine = root / "генератор"
product = engine / "product"
data = [
    (str(product / "assets"), "product/assets"),
    (str(product / "index.html"), "product"),
    (str(engine / "LICENSE"), "."),
    (str(root / "THIRD_PARTY_NOTICES.md"), "."),
    (str(root / "CHANGELOG.md"), "."),
    (str(root / "VERSION"), "."),
    (str(product / "USER_GUIDE.md"), "."),
]

analysis = Analysis(
    [str(engine / "product_app.py")],
    pathex=[str(path) for path in (engine, engine / "engine", engine / "tools")],
    datas=data,
    excludes=["edge_tts", "piper", "piper_tts", "onnxruntime"],
)
archive = PYZ(analysis.pure)
app = EXE(archive, analysis.scripts, [], exclude_binaries=True, name="V-Gen", console=True)
bundle = COLLECT(app, analysis.binaries, analysis.datas, name="V-Gen")
