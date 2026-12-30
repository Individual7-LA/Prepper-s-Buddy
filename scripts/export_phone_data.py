import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import core
import emergency
import situation
import amounts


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
            "negated": card.negated_triggers,
            "who": card.who,
            "topics": card.topics,
            "maybe": [pattern.pattern for pattern in card.maybe],
            "maybe_negated": card.maybe_negated,
            "check": card.check,
            "only_for": card.only_for,
            "not_for": card.not_for,
            "redirect": card.redirect,
        })
    danger, spelling, redirects = emergency.load_specials()
    data = {
        "cards": cards,
        "danger": [pattern.pattern for pattern in danger.patterns],
        "danger_negated": danger.negated_triggers,
        "spelling": [list(pair) for pair in spelling],
        "person": emergency.PERSON.pattern,
        "baby": emergency.BABY.pattern,
        "just_asking": emergency.JUST_ASKING.pattern,
        "medical_advice": emergency.MEDICAL_ADVICE.pattern,
        "redirects": redirects,
        "yes_reply": emergency.YES_REPLY.pattern,
        "unsure_reply": emergency.UNSURE_REPLY.pattern,
        "no_reply": emergency.NO_REPLY.pattern,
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
        "defines": emergency.DEFINES.pattern,
        "denial_before": emergency.DENIAL_BEFORE.pattern,
        "lead_in": emergency.LEAD_IN.pattern,
        "clause_split": emergency.CLAUSE_SPLIT.pattern,
        "clause_end": emergency.CLAUSE_END.pattern,
        "min_answer_words": emergency.MIN_ANSWER_WORDS,
        "topics": [[name, pattern.pattern] for name, pattern in situation.TOPIC_PATTERNS],
        "ignore_for": {name: pattern.pattern for name, pattern in situation.IGNORE_PATTERNS.items()},
        "who": [[name, pattern.pattern] for name, pattern in situation.WHO_PATTERNS],
        "prepare": situation.PREPARE.pattern,
        "happening": situation.HAPPENING.pattern,
        "pet_patient": [pattern.pattern for pattern in situation.PET_PATIENT],
        "person_hurt_by_pet": situation.PERSON_HURT_BY_PET.pattern,
        "temperature": situation.TEMPERATURE.pattern,
        "not_weather_temp": situation.NOT_WEATHER_TEMP.pattern,
        "follow_up_start": situation.FOLLOW_UP_START.pattern,
        "points_back": situation.POINTS_BACK.pattern,
        "answer_start": situation.ANSWER_START.pattern,
        "generic_words": sorted(core.GENERIC_WORDS),
        "answer_coverage": core.ANSWER_COVERAGE,
        "related_coverage": core.RELATED_COVERAGE,
        "no_topic_answer": core.NO_TOPIC_ANSWER,
        "no_topic_related": core.NO_TOPIC_RELATED,
        "amounts": {name: getattr(amounts, name).pattern for name in
                    ("PEOPLE", "FAMILY", "JUST_ME", "TIME", "LIQUID", "WATER_ASK", "BLEACH", "PARTNER", "ME_AND_OTHERS", "ME_AND", "PETS",
                     "BLEACH_STRENGTH", "BLEACH_NOT_OK", "BLEACH_OLD", "WATER_CLOUDY")},
        "bleach_texts": {"source": amounts.BLEACH_SOURCE, "refuse_kind": amounts.BLEACH_REFUSE_KIND, "refuse_old": amounts.BLEACH_REFUSE_OLD,
                         "refuse_strength": amounts.BLEACH_REFUSE_STRENGTH, "after": amounts.BLEACH_AFTER},
        "number_words": amounts.NUMBER_WORDS,
        "texts": {"not_covered": core.NOT_COVERED, "related": core.RELATED_LABEL, "guide": core.GUIDE_LABEL,
                  "too_long": core.TOO_LONG_LABEL, "rejected": core.REJECTED_LABEL},
    }
    os.makedirs(out_folder, exist_ok=True)
    with open(os.path.join(out_folder, "safety.json"), "w", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False)
    shutil.copy(os.path.join(ROOT, "app", "data", "pack.json.gz"), os.path.join(out_folder, "pack.bin"))


if __name__ == "__main__":
    main(sys.argv[1])
