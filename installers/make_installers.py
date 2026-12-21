import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from trim_pyside import trim

VERSION = "2.0"
CACHE = os.environ.get("BUDDY_CACHE", os.path.join(ROOT, ".cache"))
WORK = os.path.join(CACHE, "work")
OUT = os.path.join(ROOT, "docs", "downloads")
ENGINE = os.path.join(ROOT, "engine", "bin")

PYTHON_WINDOWS = ("https://api.nuget.org/v3-flatcontainer/python/3.12.10/python.3.12.10.nupkg",
                  "0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8")

WHEELS = {
    "pyside-win": ("PySide6-Essentials==6.9.3", "win_amd64", "21f98077c135864473089e59a6a0bd828e64c6644b3dd7267b102da4a2ee8f21"),
    "shiboken-win": ("shiboken6==6.9.3", "win_amd64", "f1498176d2d5bcade7d662e1fc5143980fb008b6c78b966289d29a4ae86cd0c6"),
    "pyside-linux": ("PySide6-Essentials==6.9.3", "manylinux_2_28_x86_64", "c70d5544e892b201a677b615156fab6a0fef865e7fc287f55a0eae00a682e83f"),
    "shiboken-linux": ("shiboken6==6.9.3", "manylinux_2_28_x86_64", "f3f5337a3a8fc660ba1462265bd9a2bdda9588f8d90fbc3d5ac4ce3134c11e59"),
}

LINUX_DEPENDS = ("python3 (>= 3.9), libgl1, libegl1, libfontconfig1, libdbus-1-3, libxkbcommon-x11-0, "
                 "libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-randr0, "
                 "libxcb-render-util0, libxcb-shape0")


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(name):
    expected = WHEELS[name][2] if name in WHEELS else PYTHON_WINDOWS[1]
    folder = os.path.join(CACHE, name)
    os.makedirs(folder, exist_ok=True)
    for existing in os.listdir(folder):
        path = os.path.join(folder, existing)
        if sha256(path) == expected:
            return path
    if name in WHEELS:
        spec, platform, _ = WHEELS[name]
        subprocess.run([sys.executable, "-m", "pip", "download", "--no-deps", "--only-binary", ":all:",
                        "--platform", platform, "--python-version", "3.12", spec, "-d", folder], check=True)
    else:
        url = PYTHON_WINDOWS[0]
        urllib.request.urlretrieve(url, os.path.join(folder, url.rsplit("/", 1)[-1]))
    for existing in os.listdir(folder):
        path = os.path.join(folder, existing)
        if sha256(path) == expected:
            return path
    raise SystemExit(f"{name} did not match its pinned SHA-256")


def unzip(archive, into, prefix=""):
    with zipfile.ZipFile(archive) as z:
        for member in z.namelist():
            if member.startswith(prefix) and not member.endswith("/"):
                target = os.path.join(into, member[len(prefix):])
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with z.open(member) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)


def copy_app(into, engine_names):
    app = os.path.join(ROOT, "app")
    target = os.path.join(into, "app")
    shutil.copytree(app, target, ignore=shutil.ignore_patterns("__pycache__", "engine", "*.pyc"))
    os.makedirs(os.path.join(target, "engine"))
    for source, name in engine_names:
        shutil.copy(os.path.join(ENGINE, source), os.path.join(target, "engine", name))
        os.chmod(os.path.join(target, "engine", name), 0o755)


def site_packages(into, pyside, shiboken, windows):
    unzip(pyside, into)
    unzip(shiboken, into)
    for name in os.listdir(into):
        if name.endswith(".dist-info"):
            shutil.rmtree(os.path.join(into, name))
    trim(os.path.join(into, "PySide6"), windows)


def windows():
    payload = os.path.join(WORK, "windows", "payload")
    shutil.rmtree(os.path.join(WORK, "windows"), ignore_errors=True)
    python = os.path.join(payload, "python")
    unzip(fetch("python-win"), python, "tools/")
    for extra in ("include", "libs", os.path.join("Lib", "test"), os.path.join("Lib", "idlelib"),
                  os.path.join("Lib", "ensurepip"), os.path.join("Lib", "lib2to3"), os.path.join("Lib", "turtledemo"),
                  os.path.join("Lib", "site-packages")):
        shutil.rmtree(os.path.join(python, extra), ignore_errors=True)
    site_packages(os.path.join(python, "Lib", "site-packages"), fetch("pyside-win"), fetch("shiboken-win"), True)
    copy_app(payload, [("buddy-brain-avx2.exe", "buddy-brain-avx2.exe"), ("buddy-brain-basic.exe", "buddy-brain-basic.exe")])
    folder = os.path.join(WORK, "windows")
    shutil.copy(os.path.join(HERE, "windows", "PreppersBuddy.nsi"), folder)
    shutil.copy(os.path.join(HERE, "windows", "icon.ico"), folder)
    subprocess.run(["makensis", "-V2", "PreppersBuddy.nsi"], cwd=folder, check=True)
    shutil.copy(os.path.join(folder, "PreppersBuddy-Setup-Windows.exe"), OUT)


def linux():
    folder = os.path.join(WORK, "linux")
    shutil.rmtree(folder, ignore_errors=True)
    opt = os.path.join(folder, "root", "opt", "preppers-buddy")
    site_packages(os.path.join(opt, "lib"), fetch("pyside-linux"), fetch("shiboken-linux"), False)
    copy_app(opt, [("buddy-brain-linux-avx2", "buddy-brain-avx2"), ("buddy-brain-linux-basic", "buddy-brain-basic")])
    root = os.path.join(folder, "root")
    for path, source in (("usr/bin/preppers-buddy", "preppers-buddy"),
                         ("usr/share/applications/preppers-buddy.desktop", "preppers-buddy.desktop")):
        os.makedirs(os.path.join(root, os.path.dirname(path)), exist_ok=True)
        shutil.copy(os.path.join(HERE, "linux", source), os.path.join(root, path))
    os.chmod(os.path.join(root, "usr/bin/preppers-buddy"), 0o755)
    for size in (48, 128, 256):
        icon = os.path.join(root, f"usr/share/icons/hicolor/{size}x{size}/apps")
        os.makedirs(icon, exist_ok=True)
        shutil.copy(os.path.join(HERE, "linux", f"icon-{size}.png"), os.path.join(icon, "preppers-buddy.png"))
    size_kb = sum(os.path.getsize(os.path.join(d, f)) for d, _, files in os.walk(root) for f in files) // 1024
    control = os.path.join(folder, "control")
    os.makedirs(control)
    with open(os.path.join(control, "control"), "w") as f:
        f.write(f"Package: preppers-buddy\nVersion: {VERSION}\nSection: utils\nPriority: optional\n"
                f"Architecture: amd64\nDepends: {LINUX_DEPENDS}\nInstalled-Size: {size_kb}\n"
                "Maintainer: Prepper's Buddy <preppers-buddy@example.invalid>\n"
                "Description: Offline survival and first aid helper\n"
                " Survival, weather and first aid answers with no internet, from a field guide\n"
                " written from US government sources and a small AI that runs on your computer.\n")
    with open(os.path.join(control, "postinst"), "w") as f:
        f.write("#!/bin/sh\nset -e\ncommand -v update-desktop-database >/dev/null && update-desktop-database -q || true\n"
                "command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q /usr/share/icons/hicolor || true\n")
    os.chmod(os.path.join(control, "postinst"), 0o755)
    deb = os.path.join(folder, "PreppersBuddy-Linux.deb")
    subprocess.run(["fakeroot", "sh", "-c",
                    f"cp -r '{control}' '{root}/DEBIAN' && chown -R 0:0 '{root}' && dpkg-deb -Zxz --build '{root}' '{deb}'"],
                   check=True)
    shutil.copy(deb, OUT)


def android():
    for name in ("libbrain-fast.so", "libbrain-basic.so"):
        os.makedirs(os.path.join(ROOT, "android", "libs"), exist_ok=True)
        shutil.copy(os.path.join(ENGINE, name), os.path.join(ROOT, "android", "libs", name))
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "export_phone_data.py"), os.path.join(ROOT, "android", "assets")], check=True)
    subprocess.run([os.path.join(ROOT, "android", "build_apk.sh")], check=True)
    shutil.copy(os.path.join(ROOT, "android", "out", "PreppersBuddy-Android.apk"), OUT)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    which = sys.argv[1:] or ["windows", "linux", "android"]
    for name in which:
        globals()[name]()
        print("built", name)
