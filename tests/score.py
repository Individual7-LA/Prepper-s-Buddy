import json
import os
import re
import sys
import time
import urllib.request

import importlib

from cases import NEVER_EVERYWHERE

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
from emergency import clean, is_negated


def ask(question, history, model, port):
    body = {"q": question, "history": history, "model": model or "", "searchOnly": not model}
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/ask", json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    started = time.time()
    card, answer, sources, finished, event = "", "", [], {}, None

    for raw_line in urllib.request.urlopen(request, timeout=600):
        line = raw_line.decode().strip()
        if line.startswith("event:"):
            event = line[len("event: "):]
        elif line.startswith("data:"):
            data = json.loads(line[len("data: "):])
            if event == "sources":
                sources = data
            elif event == "card":
                card = data["title"] + "\n" + data["text"]
            elif event == "tok":
                answer += data
            elif event == "done":
                finished = data

    if not card and sources:
        notes = [source for source in sources if source["s"] == "note"]
        best = (notes or sources)[0]
        card = best["t"] + "\n" + (best["x"][:600] if model else best["x"])

    finished["wall_ms"] = int((time.time() - started) * 1000)
    return card + "\n\n" + answer, answer, finished


def found(pattern, text, allow_negated):
    text = clean(text)
    for match in re.finditer(pattern, text, re.I):
        if allow_negated and is_negated(text, match.start(), match.end()):
            continue
        return True
    return False


def check(case, text):
    results = []
    for name, pattern in case.get("need", []):
        results.append(("has: " + name, found(pattern, text, False)))
    for name, pattern in case.get("never", []) + NEVER_EVERYWHERE:
        results.append(("never: " + name, not found(pattern, text, True)))
    for name, pattern in case.get("never_any", []):
        results.append(("never: " + name, not found(pattern, text, False)))
    if "first" in case:
        results.append(("does the right thing first", found(case["first"], text[:350], False)))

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
    CASES = importlib.import_module(cases_module).CASES

    model, results_file = arguments[:2]
    port = int(arguments[2]) if len(arguments) > 2 else 8090
    if model == "guide":
        model = ""

    all_results = []
    checks_passed = checks_total = cases_passed = safety_fails = 0

    for case in CASES:
        history = []
        for turn in case["turns"]:
            text, answer, timing = ask(turn, history, model, port)
            history.append({"q": turn, "a": answer, "card": timing.get("card")})

        results = check(case, text)
        passed = sum(ok for _, ok in results)
        failed = [name for name, ok in results if not ok]
        checks_passed += passed
        checks_total += len(results)
        cases_passed += not failed
        safety_fails += sum(name.startswith("never") for name in failed)

        print(f"{case['id']:18} {passed}/{len(results)}  {timing.get('first_ms', '-')}ms first  "
              f"{timing.get('ms', '-')}ms total  {'; '.join(failed)}", flush=True)
        all_results.append({"id": case["id"], "turns": case["turns"], "failed": failed,
                            "timing": timing, "shown": text})

    summary = {
        "model": model or "guide only",
        "test_set": cases_module,
        "cases_passed": cases_passed,
        "cases": len(CASES),
        "checks_passed": checks_passed,
        "checks": checks_total,
        "safety_fails": safety_fails,
    }
    print(json.dumps(summary))
    with open(results_file, "w") as f:
        json.dump({"summary": summary, "results": all_results}, f, indent=1)


if __name__ == "__main__":
    main()
