import os
import shutil
import sys

KEEP_WINDOWS = {
    "__init__.py", "_config.py", "_git_pyside_version.py", "py.typed",
    "QtCore.pyd", "QtGui.pyd", "QtWidgets.pyd", "pyside6.abi3.dll",
    "Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll",
    "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "vcruntime140.dll", "vcruntime140_1.dll", "concrt140.dll",
    "support",
    "plugins/platforms/qwindows.dll", "plugins/styles/qmodernwindowsstyle.dll", "plugins/imageformats/qico.dll",
}


def keep_linux(rel):
    top = rel.split("/")[0]
    if top in ("__init__.py", "_config.py", "_git_pyside_version.py", "py.typed", "support"):
        return True
    if top.startswith(("QtCore.", "QtGui.", "QtWidgets.", "QtDBus.", "libpyside6.abi3")):
        return True
    if top == "Qt":
        if rel.startswith("Qt/lib/"):
            name = os.path.basename(rel)
            return name.startswith(("libQt6Core.", "libQt6Gui.", "libQt6Widgets.", "libQt6DBus.", "libQt6XcbQpa.",
                                    "libQt6OpenGL.", "libicu"))
        return rel.startswith(("Qt/plugins/platforms/libqxcb.", "Qt/plugins/xcbglintegrations/",
                               "Qt/plugins/imageformats/libqico.", "Qt/plugins/platforminputcontexts/libcomposeplatforminputcontextplugin",
                               "Qt/plugins/platforminputcontexts/libibusplatforminputcontextplugin"))
    return False


def trim(folder, windows):
    for root, dirs, files in os.walk(folder, topdown=False):
        for name in files:
            path = os.path.join(root, name)
            rel = os.path.relpath(path, folder).replace(os.sep, "/")
            if windows:
                keep = rel in KEEP_WINDOWS or rel.split("/")[0] == "support"
            else:
                keep = keep_linux(rel)
            if not keep:
                os.remove(path)
        for name in dirs:
            path = os.path.join(root, name)
            if not os.listdir(path):
                os.rmdir(path)


if __name__ == "__main__":
    trim(sys.argv[1], sys.argv[2] == "windows")
