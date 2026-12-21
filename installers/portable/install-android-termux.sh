#!/data/data/com.termux/files/usr/bin/sh
pkg update -y && pkg install -y python llama-cpp curl
cd "$(dirname "$0")/app"
MODEL=models/prepperbuddy-1.7b-q4_k_m.gguf
SHA=$(python -c "import buddy; print(buddy.MODEL_DOWNLOADS['buddy']['sha256'])")
URL=$(python -c "import buddy; print(buddy.MODEL_DOWNLOADS['buddy']['url'])")
if ! echo "$SHA  $MODEL" | sha256sum -c --status 2>/dev/null; then
  curl -L -C - -o "$MODEL.part" "$URL" && mv "$MODEL.part" "$MODEL"
  echo "$SHA  $MODEL" | sha256sum -c || { echo "The download didn't finish right. Run this again."; rm -f "$MODEL"; exit 1; }
fi
cat > ../start-phone.sh <<'EOD'
cd "$(dirname "$0")/app"
termux-wake-lock 2>/dev/null
python buddy.py --no-window --threads 4 &
sleep 3
termux-open-url http://127.0.0.1:8090/
wait
EOD
echo "Done. Start it any time with: sh start-phone.sh (in the PreppersBuddy folder)"
echo "In Chrome, tap the menu and 'Add to Home screen' (or 'Install app') to get the Prepper's Buddy icon."
