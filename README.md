# Prepper's Buddy

An offline survival helper app for Windows, Linux and Android. Ask what's going on, like "how do I keep warm if the power is out in a blizzard?" or "should I hide under my car during a tornado?", and it gives you clear steps. No internet needed once it's set up.

Website and downloads: https://individual7-la.github.io/Prepper-s-Buddy/

## How it works

It works out who needs help, the temperature and the danger, then searches a hand-written field guide (about 175 pages written from Ready.gov, FEMA, the National Weather Service, the CDC, the Red Cross and other government sources, each with its source line). For disasters like a tornado, a house fire, an eruption or carbon monoxide, it shows a hand-written emergency card right away. It doesn't cover medical problems: for those it only tells you to call 911. If the guide has nothing that fits the question, it says so. Otherwise Buddy AI, a small model running on your own device that was trained on the guide, writes steps for your situation from the guide pages it found. If the answer says things those pages don't back up, the app shows the guide page instead.

Everything runs on the device. The only download is Buddy AI itself (1.1 GB, once), from https://huggingface.co/individual7-la/preppers-buddy.

## Getting started

- Windows 10 or 11: `PreppersBuddy-Setup-Windows.exe`. Open it and click Install. If Windows says "Windows protected your PC", click More info, then Run anyway.
- Android 7 or newer: `PreppersBuddy-Android.apk`. Tap it to install. If the phone asks, allow Chrome to install apps.
- Linux Mint, Ubuntu: `PreppersBuddy-Linux.deb`. Double-click it and click Install Package.

Open the app and tap Download Buddy AI once. Until it's downloaded, answers come straight from the guide.

## How it's built

- `app/` is the PC app. `desktop.py` is the window (Qt, through PySide6), `core.py` does the search, builds what the AI reads and runs the AI, `emergency.py` has the emergency cards and the answer check, `situation.py` reads who, what and the temperature from a question, and `amounts.py` does the water and bleach math.
- `app/data/` has the field guide (`field_notes.md`), the emergency cards (`emergency_cards.md`) and the checked answers (`answer_pages.md`). `scripts/build_pack.py` turns them into `pack.json.gz`.
- `engine/` is the small program that runs Buddy AI. It's built on llama.cpp and talks to the app through its input and output, with no network port. `engine/build.sh` builds it for Windows, Linux and Android phones.
- `android/` is the Android app (Java, no web view). It uses the same search, cards and checks as the PC app.
- `installers/make_installers.py` builds the three downloads into `docs/downloads/`.
- `docs/` is the website.
- `tests/` has the test questions and `score.py`.
- `training/` trains Buddy AI (Qwen3 1.7B with LoRA on the checked answers).

## Building

On Ubuntu 24.04:

```
sudo apt install cmake ninja-build nsis fakeroot binutils-aarch64-linux-gnu mingw-w64 aapt dalvik-exchange zipalign apksigner android-sdk-platform-23
engine/build.sh
KEYSTORE=your.keystore KEYPASS=yourpassword python3 installers/make_installers.py
```

Rebuild the pack after editing the guide:

```
python3 scripts/build_pack.py
```

Run the PC app without installing (needs `pip install PySide6-Essentials`):

```
python3 app/desktop.py
```

Score the app on the test questions:

```
python3 tests/score.py buddy results.json
python3 tests/score.py buddy results.json --cases cases_hazards
python3 tests/score.py buddy results.json --cases cases_review
python3 tests/score.py guide results.json
python3 tests/test_safety.py
```

## Not a doctor

It doesn't cover medical problems. If someone is hurt or sick, call 911. Answers come from a field guide and a small AI and can be wrong.

## Credits

The guide is written from US government and Red Cross guidance. Qwen3, Buddy AI and PySide6's Qt parts are under their own licenses (Apache 2.0 for Qwen3 and Buddy AI, LGPL for Qt and PySide6). llama.cpp is MIT.
