"""Package the Windows Build Maker worker into the checkout runtime."""

from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="pob-build-maker-package-") as temporary:
        sources = {path.name: hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                   for path in (ROOT / "tools").glob("build_maker*.py")}
        manifest = Path(temporary) / "worker_sources.json"
        manifest.write_text(json.dumps(sources), encoding="utf-8")
        subprocess.run([
            sys.executable, "-m", "PyInstaller", "--onefile", "--noupx", "--noconfirm",
            "--hide-console", "hide-early", "--name", "BuildMakerWorker",
            "--distpath", str(ROOT / "runtime"), "--workpath", str(Path(temporary) / "work"),
            "--specpath", temporary, "--paths", str(ROOT / "tools"),
            "--add-data", str(manifest) + ":.",
            str(ROOT / "tools/build_maker_desktop.py"),
        ], cwd=ROOT, check=True)
