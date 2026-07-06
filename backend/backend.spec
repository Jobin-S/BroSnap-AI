from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_dynamic_libs, collect_submodules

ROOT = Path(SPECPATH).parent
datas = [(str(ROOT / "VERSION"), "."), (str(ROOT / "backend" / "brosnap" / "migrations"), "brosnap/migrations")]
binaries = []
hiddenimports = ["brosnap.api", "brosnap.sidecar", *collect_submodules("insightface")]
for package in ("insightface", "onnxruntime", "sklearn", "cv2"):
    package_datas, package_binaries, package_hidden = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden
binaries += collect_dynamic_libs("onnxruntime")

analysis = Analysis(
    [str(ROOT / "backend" / "brosnap" / "sidecar.py")],
    pathex=[str(ROOT / "backend")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "IPython", "jupyter", "notebook"],
    noarchive=False,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz, analysis.scripts, analysis.binaries, analysis.datas, [],
    name="brosnap-backend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
)
