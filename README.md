# Prepper's Buddy

An offline survival helper for your phone or PC. Ask it what's going on, like "how do I keep warm if the power is out in a blizzard?" or "should I hide under my car during a tornado?", and it gives you clear steps. No internet needed once it's set up.

It works in two steps. First it searches a hand-written field guide (263 pages written from Ready.gov, FEMA, the National Weather Service, the CDC, the Red Cross and other government sources, each with its source line), which takes a few milliseconds. Then Buddy AI, a small model running on your own device that was trained on that guide, reads the best pages and writes steps for your exact situation. Every sentence it writes is checked against those pages, and anything the guide doesn't back up is left out.

For emergencies like bleeding, an attacker, poisoning or thoughts of suicide it shows a hand-written card right away (call 911, what to do now, one or two questions like "is the attacker still there?"), and the AI only helps with the follow-up. It never helps with hurting anyone.

## Getting started

Get the download for your device from the website (or build them, see below):

- Windows 10 or 11: `PreppersBuddy-Setup-Windows.exe`. Open it, click Next, click Install. It downloads Python and the AI, then opens the app. If Windows says "Windows protected your PC", click More info, then Run anyway (the installer isn't code-signed yet).
- Linux Mint, Ubuntu, Debian: `PreppersBuddy-Linux.deb`. Double-click it and click Install Package. Open Prepper's Buddy from the app menu and tap Install and Download on the welcome screen once.
- Android: open the phone app (`/app/` on the website) in Chrome, tap Download next to Buddy AI, then tap Add to home screen. Phones need 4 GB of RAM or more. The AI runs inside the phone's browser and works with no signal after that. No files to unzip.
- No install at all: `PreppersBuddy-Portable.zip` runs from a folder on Linux, or on Android through Termux.

Setup needs internet once (about 1.1 GB), then everything works offline.

## Buddy AI

- Buddy AI: Qwen3 1.7B, trained on top of the original model with the field guide's checked answers, then shrunk to 4 bits (1.1 GB). It's on Hugging Face at huggingface.co/individual7-la/preppers-buddy.
- Guide only: no AI, instant.

On a 4-core computer with no GPU, the guide search takes under a millisecond and emergency cards show up right away. Buddy AI starts writing in about 2.4 seconds and finishes in about 7 seconds (middle values over 81 test questions).

## How it's built

- `app/buddy.py` is the whole app, with `app/emergency.py` for the emergency cards and the sentence checks. It's a small web server (Python standard library only) that the app window talks to. It runs the model with llama-cpp-python or a llama.cpp `llama-server` program, whichever is installed.
- `app/web/` is the app's screen. On a PC it opens in its own window with pywebview (bundled by the installers in `installers/vendor/`).
- `app/data/field_notes.md` is the field guide, `app/data/emergency_cards.md` has the emergency cards and `app/data/answer_pages.md` has the checked answers. Edit them, then rebuild the pack.
- `app/build_pack.py` turns those files into `app/data/pack.json.gz`.
- `training/` trains Buddy AI: `make_answer_pages.py`, `build_dataset.py`, `train.py`, `merge_lora.py` and `export_model.sh`, plus `zfq/` for shrinking it with zfq.
- `installers/` builds the three downloads into `docs/downloads/`: the Windows setup wizard (NSIS), the Linux .deb and the portable zip.
- `phone/` is the phone web app: the same screen, plus `engine.js`, which does the search and runs the AI in the browser with [wllama](https://github.com/ngxson/wllama) (llama.cpp for the web, MIT license). `sw.js` keeps it on the phone for offline use.
- `docs/` is the website, with the phone app in `docs/app/`.
- `tests/` has the test questions (65 main, 51 weather and hazards, 30 held back), `score.py`, which scores the app's answers, and `test_safety.py`.

Rebuild the knowledge pack after editing the field guide:

```
cd app
python build_pack.py
```

Run it without installing:

```
cd app
python buddy.py           # opens the app window
python buddy.py --lan     # lets a phone on the same Wi-Fi connect too
python buddy.py --setup buddy   # install the AI engine and Buddy AI from a terminal
```

## Building the downloads

On Linux (needs `sudo apt install nsis` for the Windows installer):

```
python3 installers/make_installers.py
```

That writes `PreppersBuddy-Setup-Windows.exe`, `PreppersBuddy-Linux.deb` and `PreppersBuddy-Portable.zip` into `docs/downloads/`, and the phone app into `docs/app/`. Commit them after you change the app.

The phone app needs the site to be on https (GitHub Pages is), because phones only keep web apps for offline use from https sites.

## The website

The website is in `docs/`, with the downloads in `docs/downloads/`. To put it online, go to the repo's Settings, then Pages, and pick "Deploy from a branch" with your main branch and the `/docs` folder. The Download button picks the right file for the visitor's computer.

## Not a doctor

For serious injuries get real medical help as soon as you can. In an emergency, call 911 if you can. Answers come from a field guide and a small AI and can be wrong.

## Credits

The guide is written from US government and Red Cross guidance. Qwen3 and Buddy AI are Apache 2.0. wllama, pythonnet, bottle and cffi are MIT. pywebview is BSD.
