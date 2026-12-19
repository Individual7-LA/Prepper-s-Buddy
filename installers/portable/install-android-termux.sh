#!/data/data/com.termux/files/usr/bin/sh
# Prepper's Buddy on Android, fully offline after setup.
# 1) Install Termux from F-Droid.  2) In Termux: termux-setup-storage
# 3) Copy this folder to the phone, cd into it in Termux, run: sh install-android-termux.sh
pkg update -y && pkg install -y python llama-cpp curl
cd "$(dirname "$0")/app"
[ -f models/qwen2.5-0.5b-instruct-q4_k_m.gguf ] || curl -L -o models/qwen2.5-0.5b-instruct-q4_k_m.gguf https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf
cat > ../start-phone.sh <<'EOD'
cd "$(dirname "$0")/app"
termux-wake-lock 2>/dev/null
python buddy.py --fast --no-window --threads 4 &
sleep 3
termux-open-url http://127.0.0.1:8090/
wait
EOD
echo "Done. Start it any time with: sh start-phone.sh (in the PreppersBuddy folder)"
echo "In Chrome, tap the menu and 'Add to Home screen' (or 'Install app') to get the Prepper's Buddy icon."
