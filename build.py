"""
Build a FULLY portable Lead Generator package.
Includes embedded Python + all packages + Chromium.
Brother just unzips and clicks START.bat — nothing to install.

Usage: py -3 build.py
"""
import subprocess
import sys
import shutil
import zipfile
import urllib.request
import os
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).parent
DIST = ROOT / "dist"
PACKAGE = DIST / "LeadGenerator"

# Embedded Python (no install needed)
PY_VERSION = "3.11.9"
PY_ZIP_URL = f"https://www.python.org/ftp/python/{PY_VERSION}/python-{PY_VERSION}-embed-amd64.zip"
PY_DIR_NAME = "python"


def run(cmd, **kwargs):
    print(f"  > {cmd}")
    result = subprocess.run(cmd, shell=True, **kwargs)
    if result.returncode != 0:
        print(f"  [!] Command failed with code {result.returncode}")
    return result


def download(url, dest):
    """Download file with progress"""
    print(f"  Downloading {url.split('/')[-1]}...")
    urllib.request.urlretrieve(url, dest)
    size = dest.stat().st_size / (1024 * 1024)
    print(f"  Downloaded: {size:.1f} MB")


def main():
    print("=" * 55)
    print("  Lead Generator — Build Portable Package")
    print("=" * 55)

    # Clean
    if PACKAGE.exists():
        print("\nCleaning old build...")
        shutil.rmtree(PACKAGE)
    PACKAGE.mkdir(parents=True)

    # ─── 1. Download embedded Python ───
    py_dir = PACKAGE / PY_DIR_NAME
    py_zip = DIST / f"python-embed.zip"

    print(f"\n[1/5] Embedded Python {PY_VERSION}...")
    if not py_zip.exists():
        download(PY_ZIP_URL, py_zip)
    else:
        print("  Using cached download")

    py_dir.mkdir(exist_ok=True)
    with zipfile.ZipFile(py_zip, "r") as zf:
        zf.extractall(py_dir)
    print(f"  Extracted to {PY_DIR_NAME}/")

    # Enable pip: edit python311._pth to add Lib\site-packages
    pth_files = list(py_dir.glob("python*._pth"))
    if pth_files:
        pth = pth_files[0]
        content = pth.read_text()
        # Uncomment "import site" line and add site-packages
        content = content.replace("#import site", "import site")
        if "Lib\\site-packages" not in content:
            content += "\nLib\\site-packages\n"
        # Add parent dir (so our .py files are importable)
        content += "..\n"
        pth.write_text(content)
        print(f"  Configured {pth.name}")

    # ─── 2. Install pip into embedded Python ───
    print("\n[2/5] Installing pip...")
    get_pip = DIST / "get-pip.py"
    if not get_pip.exists():
        download("https://bootstrap.pypa.io/get-pip.py", get_pip)

    py_exe = py_dir / "python.exe"
    run(f'"{py_exe}" "{get_pip}" --no-warn-script-location', cwd=str(py_dir))

    # ─── 3. Install packages ───
    print("\n[3/5] Installing Python packages...")
    packages = [
        "playwright", "openpyxl", "beautifulsoup4",
        "requests", "lxml", "aiohttp",
    ]
    run(
        f'"{py_exe}" -m pip install {" ".join(packages)} --no-warn-script-location --quiet',
        cwd=str(py_dir),
    )
    print("  Packages installed")

    # ─── 4. Install Chromium via Playwright ───
    print("\n[4/5] Installing Chromium browser (~150 MB)...")
    # Set PLAYWRIGHT_BROWSERS_PATH so browsers go into our package
    browsers_dir = PACKAGE / "browsers"
    env = os.environ.copy()
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers_dir)
    run(
        f'"{py_exe}" -m playwright install chromium',
        cwd=str(py_dir),
        env=env,
    )
    print(f"  Chromium installed to browsers/")

    # ─── 5. Copy source files + create launchers ───
    print("\n[5/5] Copying source files...")

    source_files = [
        "gui.py", "scraper.py", "analyzer.py", "main.py",
        "messenger.py", "config.py",
    ]
    for f in source_files:
        src = ROOT / f
        if src.exists():
            shutil.copy2(src, PACKAGE / f)
            print(f"  + {f}")

    if (ROOT / "app.ico").exists():
        shutil.copy2(ROOT / "app.ico", PACKAGE / "app.ico")
        print("  + app.ico")

    (PACKAGE / "output").mkdir(exist_ok=True)

    # START.bat — the only thing brother needs to click
    (PACKAGE / "START.bat").write_text(
        '@echo off\r\n'
        'chcp 65001 >nul\r\n'
        'cd /d "%~dp0"\r\n'
        'set PLAYWRIGHT_BROWSERS_PATH=%~dp0browsers\r\n'
        'start "" "%~dp0python\\python.exe" gui.py\r\n',
        encoding="utf-8",
    )
    print("  + START.bat")

    # README
    (PACKAGE / "README.txt").write_text(
        'Lead Generator\r\n'
        '==============\r\n'
        '\r\n'
        'Just double-click START.bat\r\n'
        '\r\n'
        'Nothing else to install!\r\n',
        encoding="utf-8",
    )

    # ─── Done: create ZIP ───
    print("\n" + "=" * 55)
    timestamp = datetime.now().strftime("%Y%m%d")
    zip_name = f"LeadGenerator_{timestamp}.zip"
    zip_path = DIST / zip_name

    print(f"Creating {zip_name}...")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for file in sorted(PACKAGE.rglob("*")):
            if file.is_file():
                arcname = file.relative_to(DIST)
                zf.write(file, arcname)

    zip_size = zip_path.stat().st_size / (1024 * 1024)

    print(f"\n  Package ready: {zip_path}")
    print(f"  Size: {zip_size:.0f} MB")
    print(f"\n  Send ZIP to brother. He just:")
    print(f"    1. Unzips the folder")
    print(f"    2. Double-clicks START.bat")
    print(f"    That's it!")


if __name__ == "__main__":
    main()
