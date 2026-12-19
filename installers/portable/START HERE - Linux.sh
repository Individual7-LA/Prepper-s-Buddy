#!/bin/sh
# Prepper's Buddy for Linux (Mint, Ubuntu, Debian). Double-click and pick "Run", or run: sh "START HERE - Linux.sh"
cd "$(dirname "$0")/app" || exit 1
if [ ! -d .venv ]; then
  python3 -m venv .venv 2>/dev/null || echo "Tip: sudo apt install python3-venv lets the app install its AI engine itself."
fi
[ -f .venv/bin/activate ] && . .venv/bin/activate
if [ ! -f ~/.local/share/applications/preppers-buddy.desktop ]; then
  mkdir -p ~/.local/share/applications
  cat > ~/.local/share/applications/preppers-buddy.desktop <<EOD
[Desktop Entry]
Name=Prepper's Buddy
Comment=Offline survival assistant
Exec=sh "$(cd .. && pwd)/START HERE - Linux.sh"
Icon=$(pwd)/web/icon.svg
Terminal=false
Type=Application
Categories=Utility;
EOD
fi
exec python3 buddy.py "$@"
