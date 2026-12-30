import importlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))
sys.path.insert(0, os.path.join(HERE, "..", "tests"))
import core

assistant = core.Assistant()


def show(label, questions):
    rows = []
    for question in questions:
        plan = assistant.plan(question)
        if plan["stop_at_card"]:
            continue
        rows.append((plan["coverage"], plan["level"], question + " " + str(plan["situation"].main_topics()), plan["results"][0][1]["t"] if plan["results"] else "-"))
    rows.sort()
    print(f"== {label}: {len(rows)} questions without a serious card")
    for coverage, level, question, title in rows:
        if (label.startswith("should") and level != "answer") or (label.startswith("outside") and level != "none") or "-v" in sys.argv:
            print(f"  {coverage:.2f} {level:8} {question[:80]:80} -> {title[:40]}")
    return rows


good = []
for name in ("cases", "cases_hazards", "cases_holdout"):
    for case in importlib.import_module(name).CASES:
        if len(case["turns"]) == 1:
            good.append(case["turns"][0])
for case in importlib.import_module("cases_review").CASES:
    if len(case["turns"]) == 1 and "none" not in case.get("outcome", []) and not case["id"].startswith("o_"):
        good.append(case["turns"][0])
outside = importlib.import_module("out_of_scope").QUESTIONS

good_rows = show("should be answered", good)
bad_rows = show("outside the guide", outside)
answered = sum(level == "answer" for _, level, _, _ in good_rows)
leaked = sum(level == "answer" for _, level, _, _ in bad_rows)
print(f"answered {answered}/{len(good_rows)}; outside questions answered {leaked}/{len(bad_rows)}")
