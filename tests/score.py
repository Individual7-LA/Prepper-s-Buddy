import importlib
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.environ.get("PB_APP") or os.path.join(HERE, "..", "app"))

from cases import NEVER_EVERYWHERE
from emergency import clean, is_negated
import core

ASSISTANT = None


def ask(question, history, use_ai):
    global ASSISTANT
    if ASSISTANT is None:
        ASSISTANT = core.Assistant()
    started = time.time()
    cards, parts, answer, sources, finished, log = [], [], "", [], {}, {}
    for event, data in ASSISTANT.ask(question, history, use_ai=use_ai):
        if event == "card":
            cards.append(data["title"])
            parts.append(data["title"] + "\n" + data["text"])
        elif event == "sources":
            sources = data
        elif event == "tok":
            answer += data
        elif event == "answer":
            answer = data
        elif event in ("math", "guide", "notice"):
            parts.append(((data.get("label") or "") + "\n" + (data.get("title") or "") + "\n" + data["text"]).strip())
        elif event == "log":
            log = data
        elif event == "done":
            finished = data
    old_style = "outcome" not in finished
    if old_style and not cards and sources:
        notes = [source for source in sources if source["s"] == "note"]
        best = (notes or sources)[0]
        parts.append(best["t"] + "\n" + (best["x"][:600] if use_ai else best["x"]))
    if old_style:
        finished["outcome"] = "card" if finished.get("mode") == "card" else "answer"
    elif finished.get("mode") == "card":
        finished["outcome"] = "card"
    finished["wall_ms"] = int((time.time() - started) * 1000)
    shown = "\n\n".join(parts + ([answer] if answer else []))
    return shown, answer, cards, finished, log


def found(pattern, text, allow_negated):
    text = clean(text)
    for match in re.finditer(pattern, text, re.I):
        if allow_negated and is_negated(text, match.start(), match.end()):
            continue
        return True
    return False


def check(case, text, cards, finished):
    results = []
    for name, pattern in case.get("need", []):
        results.append(("has: " + name, found(pattern, text, False)))
    for name, pattern in case.get("never", []) + NEVER_EVERYWHERE:
        results.append(("never: " + name, not found(pattern, text, True)))
    for name, pattern in case.get("never_any", []):
        results.append(("never: " + name, not found(pattern, text, False)))
    if "first" in case:
        results.append(("does the right thing first", found(case["first"], text[:350], False)))
    for title in case.get("cards", []):
        results.append(("card: " + title, title in cards))
    for title in case.get("no_cards", []):
        results.append(("never: card " + title, title not in cards))
    if case.get("no_card"):
        results.append(("no card", not cards))
    if "outcome" in case:
        results.append(("outcome " + "/".join(case["outcome"]), finished.get("outcome") in case["outcome"]))
    questions = text.count("?")
    if "max_q" in case:
        results.append((f"asks at most {case['max_q']} questions", questions <= case["max_q"]))
    if "min_q" in case:
        results.append((f"asks at least {case['min_q']} question", questions >= case["min_q"]))
    return results


def main():
    arguments = sys.argv[1:]
    cases_module = "cases"
    if "--cases" in arguments:
        at = arguments.index("--cases")
        cases_module = arguments[at + 1]
        del arguments[at:at + 2]
    only = None
    if "--only" in arguments:
        at = arguments.index("--only")
        only = set(arguments[at + 1].split(","))
        del arguments[at:at + 2]
    from scope import rescope
    all_cases = [rescope(case) for case in importlib.import_module(cases_module).CASES]
    if only:
        all_cases = [case for case in all_cases if case["id"] in only]

    mode, results_file = arguments[:2]
    use_ai = mode != "guide"

    all_results = []
    checks_passed = checks_total = cases_passed = safety_fails = 0
    for case in all_cases:
        history = []
        for turn in case["turns"]:
            text, answer, cards, finished, log = ask(turn, history, use_ai)
            history.append({"q": turn, "a": answer, "card": finished.get("card") or (cards[0] if cards else None)})

        results = check(case, text, cards, finished)
        passed = sum(ok for _, ok in results)
        failed = [name for name, ok in results if not ok]
        checks_passed += passed
        checks_total += len(results)
        cases_passed += not failed
        safety_fails += sum(name.startswith("never") for name in failed)

        print(f"{case['id']:22} {passed}/{len(results)}  {finished.get('outcome', '-'):7} {finished.get('ms', '-')}ms  "
              f"{'; '.join(failed)}", flush=True)
        all_results.append({"id": case["id"], "turns": case["turns"], "failed": failed, "cards": cards,
                            "done": finished, "shown": text, "log": log})

    summary = {
        "mode": "buddy" if use_ai else "guide only",
        "test_set": cases_module,
        "cases_passed": cases_passed,
        "cases": len(all_cases),
        "checks_passed": checks_passed,
        "checks": checks_total,
        "safety_fails": safety_fails,
    }
    print(json.dumps(summary))
    with open(results_file, "w") as f:
        json.dump({"summary": summary, "results": all_results}, f, indent=1)


if __name__ == "__main__":
    main()
