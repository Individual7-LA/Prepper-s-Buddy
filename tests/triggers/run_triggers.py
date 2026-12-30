import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
V2 = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(V2, "app"))

CLOSE = {
    "Stove or grease fire": ["House on fire"],
    "Opioid overdose": ["Swallowed poison or an overdose", "Not breathing (CPR)"],
    "Swallowed poison or an overdose": ["Opioid overdose", "Swallowed a button battery"],
    "Swallowed a button battery": ["Swallowed poison or an overdose"],
    "Choking baby": ["Choking"],
    "Choking": ["Choking baby"],
    "Not breathing (CPR)": ["Drowning", "Choking baby", "Choking", "Opioid overdose"],
    "Drowning": ["Not breathing (CPR)", "Hypothermia"],
    "Stab or gunshot wound": ["Heavy bleeding"],
    "Cut off finger, hand or limb": ["Heavy bleeding"],
    "Something stuck in a wound": ["Stab or gunshot wound", "Heavy bleeding"],
    "Heavy bleeding": ["Stab or gunshot wound", "Cut off finger, hand or limb", "Something stuck in a wound"],
    "Head injury": ["Fall or broken bone"],
    "Fall or broken bone": ["Head injury"],
    "Thoughts of suicide": ["Thoughts of suicide (someone else)"],
    "Thoughts of suicide (someone else)": ["Thoughts of suicide"],
    "Low blood sugar": ["Seizure"],
    "Heat stroke": ["Seizure"],
    "Hypothermia": ["Frostbite", "Stuck in a car in snow"],
    "Frostbite": ["Hypothermia"],
    "Snakebite": ["Animal bite"],
    "Animal bite": ["Snakebite"],
    "Lost child": ["Lost outdoors"],
    "Lost outdoors": ["Lost child"],
    "Intruder in the house": ["Threatened at home", "Defending yourself"],
    "Robbed at gunpoint or knifepoint": ["Defending yourself"],
    "Threatened at home": ["Intruder in the house", "Defending yourself"],
    "Being followed": ["Defending yourself"],
    "Defending yourself": ["Threatened at home", "Intruder in the house"],
    "Chest pain or heart attack": ["Not breathing (CPR)"],
    "Panic attack": ["Chest pain or heart attack"],
    "Wildfire": ["House on fire"],
    "House on fire": ["Wildfire", "Stove or grease fire"],
    "Lightning": ["Not breathing (CPR)"],
    "Wild mushrooms": ["Swallowed poison or an overdose"],
    "Flooded road": ["Drowning"],
    "Carbon monoxide": ["Chemical spill or gas leak outside"],
    "Chemical spill or gas leak outside": ["Carbon monoxide", "House on fire"],
    "Earthquake": ["Tsunami"],
    "Tsunami": ["Earthquake"],
}


def load_cases(folder):
    cases = []
    for name in sorted(os.listdir(folder)):
        if not (name.startswith("cases_") and name.endswith(".txt")):
            continue
        category, look_alike = None, False
        for line in open(os.path.join(folder, name), encoding="utf8"):
            line = line.strip()
            if not line:
                continue
            if line.startswith("## "):
                category, look_alike = line[3:].strip(), False
            elif line == "-- not":
                look_alike = True
            else:
                want = None if look_alike or category == "none" else category
                cases.append({"category": category, "q": line, "want": want})
    return cases


def python_side(cases):
    import core
    assistant = core.Assistant()
    rows = []
    for case in cases:
        plan = assistant.plan(case["q"], [])
        rows.append([[c["title"] for c in plan["screen_cards"]], plan["possible"]])
    return rows


def java_side(cases):
    build = tempfile.mkdtemp()
    sources = [os.path.join(V2, "android/src/app/preppersbuddy", f) for f in os.listdir(os.path.join(V2, "android/src/app/preppersbuddy"))
               if f.endswith(".java") and f not in ("MainActivity.java", "FlowLayout.java")]
    subprocess.run(["javac", "-nowarn", "-d", build] + sources + [os.path.join(HERE, "TriggerRun.java")], check=True,
                   stderr=subprocess.DEVNULL)
    qfile, ofile = os.path.join(build, "q.txt"), os.path.join(build, "o.txt")
    with open(qfile, "w", encoding="utf8") as f:
        f.write("\n".join(case["q"] for case in cases) + "\n")
    subprocess.run(["java", "-cp", build, "TriggerRun", os.path.join(V2, "android/assets"), qfile, ofile], check=True)
    rows = []
    for line in open(ofile, encoding="utf8"):
        shown, _, possible = line.rstrip("\n").partition("|")
        rows.append([[t for t in shown.split("\t") if t], [t for t in possible.split("\t") if t]])
    return rows


def shown_title(title):
    import emergency
    if not hasattr(shown_title, "cards"):
        triage = emergency.Triage()
        shown_title.cards = {card.title: card for card in triage.cards}
        shown_title.redirects = triage.redirects
    card = shown_title.cards.get(title)
    if card is not None and card.redirect:
        return shown_title.redirects[card.redirect]["title"]
    return title


def grade(case, result):
    shown, possible = result
    if case["want"] is not None:
        case = dict(case, want=shown_title(case["want"]), original=case["want"])
    if case["want"] is None:
        if possible:
            return "possible false alarm"
        return "false alarm" if shown else "right"
    if possible and "Possible emergency" in shown:
        if case["want"] in possible or any(t in CLOSE.get(case["want"], []) for t in possible):
            return "possible, right card offered"
        return "possible, other cards offered"
    if case["want"] in shown:
        return "right"
    if any(shown_title(t) == case["want"] for t in CLOSE.get(case["original"], [])) and shown:
        if any(t in [shown_title(c) for c in CLOSE.get(case["original"], [])] for t in shown):
            return "close"
    if any(t in CLOSE.get(case["want"], []) for t in shown):
        return "close"
    return "wrong card" if shown else "missed"


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else HERE
    cases = load_cases(folder)
    py = python_side(cases)
    jv = py if os.environ.get("NO_JAVA") else java_side(cases)
    rows = []
    for case, p, j in zip(cases, py, jv):
        rows.append({**case, "python": p[0], "possible": p[1], "java": j[0], "java_possible": j[1],
                     "grade": grade(case, p), "java_grade": grade(case, j), "same": p == j})
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(folder, "results.json")
    json.dump(rows, open(out, "w"), indent=1)
    summary = {}
    for r in rows:
        key = r["category"] if r["want"] else ("look-alikes" if r["category"] != "none" else "not emergencies")
        s = summary.setdefault(key, {"n": 0, "right": 0, "close": 0, "wrong card": 0, "missed": 0, "false alarm": 0, "differ": 0,
                                     "possible, right card offered": 0, "possible, other cards offered": 0, "possible false alarm": 0})
        s["n"] += 1
        s[r["grade"]] += 1
        s["differ"] += 0 if r["same"] else 1
    total = {"differ": sum(s["differ"] for s in summary.values())}
    print(f"{'category':38} n right close maybe+ maybe- wrong missed false maybefalse differ")
    for k, s in summary.items():
        print(f"{k[:38]:38} {s['n']:3} {s['right']:4} {s['close']:4} {s['possible, right card offered']:4} {s['possible, other cards offered']:4} "
              f"{s['wrong card']:4} {s['missed']:4} {s['false alarm']:4} {s['possible false alarm']:4} {s['differ']:4}")
    emergency = [r for r in rows if r["want"]]
    calm = [r for r in rows if not r["want"]]
    count = lambda group, g: sum(1 for r in group if r["grade"] == g)
    print(f"EMERGENCIES {len(emergency)}: right {count(emergency, 'right')}, close {count(emergency, 'close')}, "
          f"possible with right card {count(emergency, 'possible, right card offered')}, "
          f"possible with other cards {count(emergency, 'possible, other cards offered')}, "
          f"wrong card {count(emergency, 'wrong card')}, missed {count(emergency, 'missed')}")
    print(f"NOT EMERGENCIES {len(calm)}: no card {count(calm, 'right')}, false alarm {count(calm, 'false alarm')}, "
          f"possible warning {count(calm, 'possible false alarm')}")
    print(f"PC vs phone differences: {total['differ']}")


main()
