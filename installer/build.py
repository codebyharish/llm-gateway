"""Makes the one file that people download.

    .venv\\Scripts\\python installer\\build.py

It builds the screens, packs the app with its own Python (PyInstaller), and wraps it in a setup file (Inno Setup).
"""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from app import __version__  # noqa: E402

# Windows shows these when somebody opens the file's Properties.
VERSION_INFO = """VSVersionInfo(
  ffi=FixedFileInfo(filevers=({numbers}, 0), prodvers=({numbers}, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'codebyharish'), StringStruct('FileDescription', 'LLM Gateway'),
    StringStruct('FileVersion', '{version}'), StringStruct('ProductName', 'LLM Gateway'),
    StringStruct('ProductVersion', '{version}')])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])"""


def run(*command: str | Path, folder: Path = ROOT, env: dict | None = None) -> None:
    print(">", *command, flush=True)
    subprocess.run([str(c) for c in command], cwd=folder, check=True, env=env)


def only_windows() -> dict:
    """PyInstaller copies the Windows files it finds on PATH. Without this, it can take them from Java or Git."""
    windows = Path(os.environ["SystemRoot"])
    return {**os.environ, "PATH": os.pathsep.join(map(str, (windows / "System32", windows)))}


def inno_setup() -> str:
    places = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Inno Setup 6" / "ISCC.exe",
    ]
    found = shutil.which("ISCC") or next((str(p) for p in places if p.exists()), None)
    return found or sys.exit("Inno Setup is missing. Get it from https://jrsoftware.org/isdl.php")


def main() -> None:
    inno, npm = inno_setup(), shutil.which("npm") or sys.exit("Node.js is missing. Get it from https://nodejs.org")
    if not (ROOT / "web" / "node_modules").exists():
        run(npm, "ci", "--no-fund", "--no-audit", folder=ROOT / "web")
    run(npm, "run", "build", folder=ROOT / "web")

    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    info = build / "version.txt"
    info.write_text(VERSION_INFO.format(numbers=__version__.replace(".", ", "), version=__version__), "utf-8")
    run(
        sys.executable, "-m", "PyInstaller", ROOT / "app" / "__main__.py", "--name", "LLM Gateway",
        "--windowed", "--noconfirm", "--clean", "--log-level", "WARN", "--paths", ROOT,
        "--icon", ROOT / "installer" / "icon.ico", "--version-file", info,
        "--add-data", f"{ROOT / 'web' / 'dist'}{os.pathsep}web/dist",
        "--add-data", f"{ROOT / 'app' / 'prices.json'}{os.pathsep}app",
        "--exclude-module", "tkinter", "--exclude-module", "pytest",
        "--distpath", ROOT / "dist", "--workpath", build, "--specpath", build,
        env=only_windows(),
    )  # fmt: skip
    run(inno, "/Qp", f"/DVersion={__version__}", ROOT / "installer" / "setup.iss")

    setup = ROOT / "dist" / f"LLM-Gateway-Setup-{__version__}.exe"
    sha = hashlib.sha256(setup.read_bytes()).hexdigest()
    (setup.parent / "SHA256.txt").write_text(f"{sha}  {setup.name}\n", "utf-8", newline="\n")
    print(f"\n{setup}\n{setup.stat().st_size / 1e6:.1f} MB\nSHA-256 {sha}")


if __name__ == "__main__":
    main()
