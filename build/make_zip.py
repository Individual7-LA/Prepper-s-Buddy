"""
Packs everything into docs/PreppersBuddy.zip, the file people download
from the website.

Inside the zip:
    PreppersBuddy/START HERE - ...     the launchers, right at the top
    PreppersBuddy/app/...              the app itself

Models (.gguf) aren't included. The app downloads them on first run.
"""

import os
import zipfile

PROJECT_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAUNCHERS_FOLDER = os.path.join(PROJECT_FOLDER, "launchers")
APP_FOLDER = os.path.join(PROJECT_FOLDER, "app")
ZIP_PATH = os.path.join(PROJECT_FOLDER, "docs", "PreppersBuddy.zip")

SKIP_FOLDERS = (".venv", "__pycache__")
SKIP_ENDINGS = (".gguf", ".part")
SKIP_FILES = (".shortcut-made",)


def add_file(zip_file, path, name_in_zip):
    info = zipfile.ZipInfo.from_file(path, "PreppersBuddy/" + name_in_zip)

    # Make the .sh scripts runnable when unzipped on Linux or Android.
    permissions = 0o755 if path.endswith(".sh") else 0o644
    info.external_attr = permissions << 16

    with open(path, "rb") as f:
        zip_file.writestr(info, f.read(), zipfile.ZIP_DEFLATED)


def main():
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for name in sorted(os.listdir(LAUNCHERS_FOLDER)):
            add_file(zip_file, os.path.join(LAUNCHERS_FOLDER, name), name)

        for folder, subfolders, files in os.walk(APP_FOLDER):
            subfolders[:] = [sub for sub in subfolders if sub not in SKIP_FOLDERS]

            for name in files:
                if name.endswith(SKIP_ENDINGS) or name in SKIP_FILES:
                    continue
                path = os.path.join(folder, name)
                relative = os.path.relpath(path, APP_FOLDER).replace(os.sep, "/")
                add_file(zip_file, path, "app/" + relative)

    print(ZIP_PATH, os.path.getsize(ZIP_PATH), "bytes")


if __name__ == "__main__":
    main()
