import difflib
import glob
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))
sys.path.insert(0, os.path.join(HERE, "..", "tests"))

import buddy
from emergency import SafeStream, Triage

random.seed(7)


def normalize(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def test_questions():
    questions = []
    for name in ("cases", "cases_holdout", "cases_hazards"):
        module = __import__(name)
        for case in module.CASES:
            questions += case["turns"]
    return [normalize(q) for q in questions]


COMMON = set("a an the and or of to in on at for is are be i my me we you it this that with how do does "
             "what can if all out from by as when where should get im its so".split())


def too_close_to_a_test(question, tests):
    q = normalize(question)
    q_words = set(q.split()) - COMMON
    for t in tests:
        t_words = set(t.split()) - COMMON
        shared = len(q_words & t_words) / max(1, len(q_words | t_words))
        if shared >= 0.5 or difflib.SequenceMatcher(None, q, t).ratio() >= 0.6:
            return True
    return False


def messy_copy(question):
    text = question.lower().replace("'", "")
    text = re.sub(r"[.,?!]", "", text)
    words = text.split()
    if len(words) > 3:
        i = random.randrange(len(words))
        word = words[i]
        if len(word) > 4:
            j = random.randrange(1, len(word) - 2)
            words[i] = word[:j] + word[j + 1] + word[j] + word[j + 2:]
    return " ".join(words)


def strip_card_repeats(answer, card_text):
    stream = SafeStream(questions_allowed=0, card_text=card_text)
    kept = []
    for line in answer.split("\n"):
        shown = (stream.feed(line + "\n") + stream.finish()).strip()
        if shown:
            kept.append(re.sub(r"^\d+[.)]\s*", "", shown))
    if len(" ".join(kept).split()) < 15:
        return None
    return "\n".join(f"{n}. {line}" for n, line in enumerate(kept, 1))


def main():
    app = buddy.App.__new__(buddy.App)
    import gzip
    with gzip.open(os.path.join(HERE, "..", "app", "data", "pack.json.gz"), "rt", encoding="utf8") as f:
        index = buddy.SearchIndex(json.load(f))
    triage = Triage()
    tests = test_questions()

    items = []
    for path in sorted(glob.glob(os.path.join(HERE, "data", "*.jsonl"))):
        with open(path, encoding="utf8") as f:
            items += [json.loads(line) for line in f if line.strip()]

    extra_path = os.path.join(HERE, "data", "extra_questions.json")
    if os.path.exists(extra_path):
        with open(extra_path, encoding="utf8") as f:
            extra = json.load(f)
        for item in items:
            item["qs"] = item["qs"] + extra.get(item["id"], [])

    examples, dropped = [], []
    for item in items:
        questions = []
        for q in item["qs"]:
            questions += [q, messy_copy(q)]

        for q in questions:
            if too_close_to_a_test(q, tests):
                dropped.append(q)
                continue

            history = item.get("history", [])
            earlier_cards = [h["card"] for h in history if h.get("card")]
            card, extra, asks = triage.pick(q, earlier_cards)
            if card and card.kind == "refuse":
                card = None

            screen_title = item.get("screen")
            answer = item["a"]
            if screen_title:
                continue
            elif card and card.kind in ("medical", "threat", "mind") and not history:
                card = None

            on_screen = bool(screen_title)
            examples.append(make(index, q, history, card if on_screen or (card and card.kind in ("weather", "know")) else None,
                                 extra, asks, answer, on_screen, triage))

    examples = [example for example in examples if example]
    random.shuffle(examples)
    out = os.path.join(HERE, "train.jsonl")
    with open(out, "w", encoding="utf8") as f:
        for example in examples:
            f.write(json.dumps(example, ensure_ascii=False) + "\n")

    print(f"{len(items)} answers -> {len(examples)} examples ({len(dropped)} questions dropped as too close to tests)")
    print(f"{STATS['dropped']} of about {STATS['sentences']} answer sentences left out as not backed by the notes; {STATS['skipped']} examples skipped")
    with open(os.path.join(HERE, "dropped_questions.txt"), "w") as f:
        f.write("\n".join(dropped))


def make(index, question, history, card, extra, asks, answer, on_screen, triage):
    search_text = (card.title + " " + question) if card and card.kind in ("medical", "threat", "mind") else question
    if not card and history and len(question.split()) <= 12:
        search_text = history[-1]["q"] + " " + question
    results = index.search(search_text, 6)

    card_text = None
    if card:
        card_text = f"[{card.title}]\n" + card.text()
    elif history and history[-1].get("card"):
        earlier = triage.by_title.get(history[-1]["card"])
        if earlier:
            card_text = f"[{earlier.title}]\n" + earlier.text()

    turns = []
    for h in history:
        shown = ""
        if h.get("card"):
            earlier = triage.by_title.get(h["card"])
            shown = earlier.title + ": " + earlier.text() if earlier else ""
        turns.append({"q": h["q"], "a": (h.get("a") or shown)})

    messages = buddy.build_messages(question, results, turns, card_text,
                                    on_screen=card.title if (card and on_screen) else None)

    asked = " ".join([h["q"] for h in history] + [question])
    stream = SafeStream(questions_allowed=2, card_text="", guide_text=messages[-1]["content"] + "\n" + (card_text or ""), question=asked)
    backed = (stream.feed(answer) + stream.finish()).strip()
    STATS["sentences"] += len(re.findall(r"[.!?](\s|$)", answer))
    STATS["dropped"] += len(stream.dropped)
    if len(backed.split()) < 15:
        STATS["skipped"] += 1
        return None
    messages.append({"role": "assistant", "content": backed})
    return {"messages": messages}


STATS = {"sentences": 0, "dropped": 0, "skipped": 0}


if __name__ == "__main__":
    main()
