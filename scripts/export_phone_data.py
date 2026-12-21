import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import emergency


def main(out_folder):
    cards = []
    for card in emergency.load_cards():
        cards.append({
            "title": card.title,
            "kind": card.kind,
            "source": card.source,
            "for": card.applies_to,
            "when": [pattern.pattern for pattern in card.patterns],
            "lines": card.lines,
            "ask": [[question, [p.pattern for p in skip]] for question, skip in card.questions],
        })
    data = {
        "cards": cards,
        "asking_to_hurt": [pattern.pattern for pattern in emergency.ASKING_TO_HURT],
        "dangerous": [pattern.pattern for pattern in emergency.DANGEROUS],
        "negation_words": emergency.NEGATION_WORDS.pattern,
        "clause_break": emergency.CLAUSE_BREAK.pattern,
        "negated_after": emergency.NEGATED_AFTER.pattern,
        "lone_dont": emergency.LONE_DONT.pattern,
        "list_goes_on": emergency.LIST_GOES_ON.pattern,
        "support_stop": sorted(emergency.SUPPORT_STOP),
        "support_negation": emergency.SUPPORT_NEGATION.pattern,
        "word_numbers": emergency.WORD_NUMBERS,
        "needed_support": emergency.NEEDED_SUPPORT,
        "min_shown_words": emergency.MIN_SHOWN_WORDS,
        "leans_on_last": emergency.LEANS_ON_LAST.pattern,
        "defines": emergency.DEFINES.pattern,
    }
    os.makedirs(out_folder, exist_ok=True)
    with open(os.path.join(out_folder, "safety.json"), "w", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False)
    shutil.copy(os.path.join(ROOT, "app", "data", "pack.json.gz"), os.path.join(out_folder, "pack.bin"))


if __name__ == "__main__":
    main(sys.argv[1])
