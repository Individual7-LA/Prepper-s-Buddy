# Prepper's Buddy

An offline survival helper for your phone or PC. Ask it what's going on, like "how do I get to town if the power is out and my car is out of gas?" or "how do I avoid raiders?", and it gives you clear steps. No internet needed once it's set up.

It works in two steps. First it searches a hand-written field guide (25 pages) and about 300 survival-related Wikipedia articles, which takes a few milliseconds, and shows you the best match right away. Then a small AI model running on your own device reads those pages and writes steps for your exact situation.

## Getting started

Get the download for your device from the website (or build them, see below):

- Windows 10 or 11: `PreppersBuddy-Setup-Windows.exe`. Open it, click Next, pick Smart or Fast AI, click Install. It downloads Python and the AI, then opens the app. If Windows says "Windows protected your PC", click More info, then Run anyway (the installer isn't code-signed yet).
- Linux Mint, Ubuntu, Debian: `PreppersBuddy-Linux.deb`. Double-click it and click Install Package. Open Prepper's Buddy from the app menu and tap Install and Download on the welcome screen once.
- Android: open the phone app (`/app/` on the website) in Chrome, tap Download next to Fast AI, then tap Add to home screen. The AI runs inside the phone's browser and works with no signal after that. No files to unzip.
- No install at all: `PreppersBuddy-Portable.zip` runs from a folder on Linux, or on Android through Termux.

Setup needs internet once (about 0.5 to 1.6 GB), then everything works offline.

## Fast and Smart

- Fast AI: Qwen2.5 0.5B Instruct, 4-bit (0.5 GB). Best for phones and slow PCs.
- Smart AI: Qwen2.5 1.5B Instruct, 4-bit (1.1 GB). Better answers, a bit slower.
- Guide only: no AI, instant.

On a 4-core computer with no GPU, the guide shows up in about 15 ms. Fast starts writing in about 0.9 seconds and Smart in about 1.2 seconds (middle values over 14 test questions).

## How it's built

- `app/buddy.py` is the whole app. It's a small web server (Python standard library only) that the app window talks to. It runs the model with llama-cpp-python or a llama.cpp `llama-server` program, whichever is installed.
- `app/web/` is the app's screen.
- `app/data/field_notes.md` is the field guide. Edit it, then rebuild the pack.
- `app/build_pack.py` turns the field guide and Wikipedia text into `app/data/pack.json.gz`.
- `build/fetch_wiki.py` downloads the articles listed in `build/titles.txt`.
- `installers/` builds the three downloads into `docs/downloads/`: the Windows setup wizard (NSIS), the Linux .deb and the portable zip.
- `phone/` is the phone web app: the same screen, plus `engine.js`, which does the search and runs the AI in the browser with [wllama](https://github.com/ngxson/wllama) (llama.cpp for the web, MIT license). `sw.js` keeps it on the phone for offline use.
- `docs/` is the website, with the phone app in `docs/app/`.
- `tests/` has the 14 test questions and the timing script.

Rebuild the knowledge pack after editing the field guide:

```
cd app
python build_pack.py --wiki data/wiki.json
```

Add articles from your own Wikipedia .zim file (`pip install libzim` first):

```
python build_pack.py --zim yourwiki.zim --titles titles.txt --wiki data/wiki.json
```

Run it without installing:

```
cd app
python buddy.py           # opens the app window
python buddy.py --lan     # lets a phone on the same Wi-Fi connect too
python buddy.py --fast    # use the smallest model
python buddy.py --setup smart   # install the AI engine and Smart AI from a terminal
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

For serious injuries get real medical help as soon as you can. Answers come from an encyclopedia and a small AI and can be wrong.

## Credits

Wikipedia text is CC BY-SA 4.0. Qwen2.5 models are Apache 2.0. wllama is MIT.
