"""Build the three Prepper's Buddy downloads into docs/downloads (the website's Download buttons link there):

  PreppersBuddy-Setup-Windows.exe   setup wizard (needs: apt install nsis)
  PreppersBuddy-Linux.deb           double-click to install on Mint/Ubuntu/Debian
  PreppersBuddy-Portable.zip        unzip and run anywhere (also for Android/Termux)

and the phone web app into docs/app (open it in Chrome on the phone, tap Add to home screen).

Run:  python3 installers/make_installers.py   (on Linux: sudo apt install nsis first)
"""
import hashlib
import os
import shutil
import subprocess
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "..", "app")
OUT = os.path.join(HERE, "..", "docs", "downloads")
SKIP = ("__pycache__", ".gguf", ".part")


def app_files():
    for folder, dirs, files in os.walk(APP):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", "bin", ".venv")]
        for name in files:
            if not name.endswith(SKIP) and name != "__pycache__":
                full = os.path.join(folder, name)
                yield full, os.path.relpath(full, APP)


def build_windows():
    subprocess.run(["makensis", "-V2", "PreppersBuddy.nsi"], cwd=os.path.join(HERE, "windows"), check=True)
    shutil.move(os.path.join(HERE, "windows", "PreppersBuddy-Setup-Windows.exe"),
                os.path.join(OUT, "PreppersBuddy-Setup-Windows.exe"))


def build_linux():
    root = os.path.join(OUT, "deb-root")
    shutil.rmtree(root, ignore_errors=True)
    for path, rel in app_files():
        target = os.path.join(root, "opt/preppers-buddy/app", rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy(path, target)
    linux = os.path.join(HERE, "linux")
    places = {
        "preppers-buddy": "usr/bin/preppers-buddy",
        "preppers-buddy.desktop": "usr/share/applications/preppers-buddy.desktop",
        "preppers-buddy-phone.desktop": "usr/share/applications/preppers-buddy-phone.desktop",
    }
    for name, where in places.items():
        os.makedirs(os.path.join(root, os.path.dirname(where)), exist_ok=True)
        shutil.copy(os.path.join(linux, name), os.path.join(root, where))
    icon = os.path.join(root, "usr/share/icons/hicolor/scalable/apps/preppers-buddy.svg")
    os.makedirs(os.path.dirname(icon), exist_ok=True)
    shutil.copy(os.path.join(APP, "web", "icon.svg"), icon)
    for folder, dirs, files in os.walk(root):
        os.chmod(folder, 0o755)
        for name in files:
            os.chmod(os.path.join(folder, name), 0o644)
    os.chmod(os.path.join(root, "usr/bin/preppers-buddy"), 0o755)

    size_kb = sum(os.path.getsize(os.path.join(f, n)) for f, _, ns in os.walk(root) for n in ns) // 1024
    os.makedirs(os.path.join(root, "DEBIAN"), mode=0o755)
    control = open(os.path.join(linux, "control.in")).read().replace("@SIZE@", str(size_kb))
    with open(os.path.join(root, "DEBIAN", "control"), "w") as f:
        f.write(control)
    subprocess.run(["dpkg-deb", "--root-owner-group", "-Zxz", "--build", root,
                    os.path.join(OUT, "PreppersBuddy-Linux.deb")], check=True)
    shutil.rmtree(root)


def build_portable():
    with zipfile.ZipFile(os.path.join(OUT, "PreppersBuddy-Portable.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for path, rel in app_files():
            z.write(path, os.path.join("PreppersBuddy", "app", rel))
        for name in os.listdir(os.path.join(HERE, "portable")):
            info = zipfile.ZipInfo(os.path.join("PreppersBuddy", name), date_time=(2026, 12, 19, 0, 0, 0))
            info.external_attr = (0o755 if name.endswith(".sh") else 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, open(os.path.join(HERE, "portable", name), "rb").read())


def build_phone_app():
    """The phone app is the same screen as the PC app, plus engine.js, which runs the
    search and the AI inside the browser instead of in buddy.py."""
    phone = os.path.join(HERE, "..", "phone")
    target = os.path.join(HERE, "..", "docs", "app")
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(phone, target)
    shutil.copy(os.path.join(APP, "web", "icon.svg"), target)
    shutil.copy(os.path.join(APP, "data", "pack.json.gz"), target)

    page = open(os.path.join(APP, "web", "index.html"), encoding="utf8").read()
    page = page.replace("<script>", '<script src="engine.js"></script>\n<script>', 1)
    with open(os.path.join(target, "index.html"), "w", encoding="utf8") as f:
        f.write(page)

    # A new version number whenever any file changes, so phones pick up updates.
    digest = hashlib.sha1()
    for folder, dirs, files in sorted(os.walk(target)):
        for name in sorted(files):
            if name != "sw.js":
                digest.update(open(os.path.join(folder, name), "rb").read())
    worker = os.path.join(target, "sw.js")
    code = open(worker).read().replace("@VERSION@", digest.hexdigest()[:10])
    with open(worker, "w") as f:
        f.write(code)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    build_windows()
    build_linux()
    build_portable()
    build_phone_app()
    for name in sorted(os.listdir(OUT)):
        if name.startswith("deb-root"):
            continue
        print(f"{name}  {os.path.getsize(os.path.join(OUT, name)) / 1e6:.1f} MB")
