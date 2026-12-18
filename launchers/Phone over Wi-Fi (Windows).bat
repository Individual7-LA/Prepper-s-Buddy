@echo off
cd /d "%~dp0app"
echo Keep this window open. Open the address below on your phone (same Wi-Fi).
py -3 buddy.py --lan --no-window
