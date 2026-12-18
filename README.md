# Prepper's Buddy

An offline survival helper for your phone or PC. Ask it what's going on, like "how do I get to town if the power is out and my car is out of gas?" or "how do I avoid raiders?", and it gives you clear steps. No internet needed once it's set up.

It works in two steps. First it searches a hand-written field guide (25 pages) and about 300 survival-related Wikipedia articles, which takes a few milliseconds, and shows you the best match right away. Then a small AI model running on your own device reads those pages and writes steps for your exact situation.

## Getting started

Download PreppersBuddy.zip from the website (or build it, see below), unzip it, and open the START HERE file for your device:

- Windows: double-click `START HERE - Windows.bat`
- Linux: double-click `START HERE - Linux.sh` and pick Run, or run `sh "START HERE - Linux.sh"`
- Android: open `START HERE - Android phone.txt`

The first time, a welcome screen opens. Press Install and Download there. It needs internet once (about 0.5 to 1.6 GB), then everything works offline.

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
- `build/make_zip.py` makes the download zip, `docs/PreppersBuddy.zip`.
- `docs/` is the website.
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

Run it without the launchers:

```
cd app
python buddy.py           # opens the app window
python buddy.py --lan     # lets a phone on the same Wi-Fi connect too
python buddy.py --fast    # use the smallest model
```

## The website

The website is in `docs/`, with the download zip next to it. To put it online, go to the repo's Settings, then Pages, and pick "Deploy from a branch" with your main branch and the `/docs` folder. The Download button links to `docs/PreppersBuddy.zip`, so after you change the app, run `python build/make_zip.py` and commit the new zip.

## Not a doctor

For serious injuries get real medical help as soon as you can. Answers come from an encyclopedia and a small AI and can be wrong.

## Credits

Wikipedia text is CC BY-SA 4.0. Qwen2.5 models are Apache 2.0.
