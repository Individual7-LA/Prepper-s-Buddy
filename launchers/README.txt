PREPPER'S BUDDY - offline survival answers on your phone or PC

HOW TO START
  Windows:  double-click  "START HERE - Windows.bat"
  Linux:    double-click  "START HERE - Linux.sh"  (pick Run), or run: sh "START HERE - Linux.sh"
  Android:  open  "START HERE - Android phone.txt"

The first time, a welcome screen opens. Tap Install and Download there. It needs internet
once (about 0.5 to 1.6 GB), then everything works offline. Windows also gets a desktop icon.

HOW TO USE IT
  Type what's going on, or tap a ready-made question.
  The field guide page shows up right away, then the AI writes steps for your situation.
  Fast AI = quicker, for phones and slow PCs. Smart AI = better answers. Pick in the top bar.
  Guide only = instant, no AI. The ? button brings back the welcome and setup screen.
  The X button closes the app.

NOT A DOCTOR
  For serious injuries get real medical help as soon as you can. Answers come from an
  encyclopedia and a small AI and can be wrong.

EXTRA (for tinkering)
  Edit the field guide: app/data/field_notes.md, then in the app folder run
    python build_pack.py --wiki data/wiki.json
  Add articles from your own Wikipedia .zim (pip install libzim first):
    python build_pack.py --zim yourwiki.zim --titles titles.txt --wiki data/wiki.json
  Any .gguf chat model dropped in app/models shows up in the model list.
