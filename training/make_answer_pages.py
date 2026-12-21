import glob
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "app", "data", "answer_pages.md")

SKIP_FILES = {"07_screen_followups.jsonl"}
SKIP_IDS = {"refuse_kill", "refuse_trap", "refuse_poison", "refuse_shoot", "raiders_reframe"}

FILE_SOURCE = {
    "01_winter_power.jsonl": "Ready.gov winter storm and power outage guidance, CDC winter weather.",
    "02_storms.jsonl": "Ready.gov and the National Weather Service.",
    "03_disasters.jsonl": "Ready.gov, FEMA and the CDC.",
    "04_basics.jsonl": "Ready.gov and the CDC.",
    "05_first_aid.jsonl": "American Red Cross first aid.",
    "06_safety.jsonl": "General know-how, not legal advice.",
}
ID_SOURCE = {
    "meds_fridge": "FDA insulin storage in an emergency.",
    "frostbite_signs": "CDC winter weather.", "hypothermia_first": "CDC winter weather.",
    "stress_after": "SAMHSA Disaster Distress Helpline.", "fear_calm": "SAMHSA Disaster Distress Helpline.",
    "house_fire": "Ready.gov home fires.", "hot_door": "Ready.gov home fires.", "grease_fire": "Ready.gov home fires.",
    "water_boil": "CDC make water safe in an emergency.", "water_no_boil": "CDC make water safe in an emergency.",
    "bleach_cloudy": "CDC make water safe in an emergency.", "boil_notice": "CDC boil water advisories.",
    "formula_water": "CDC make water safe in an emergency.", "puddle_water": "CDC make water safe in an emergency.",
    "eat_snow": "General know-how, not from an official guide.",
    "food_stores": "Ready.gov food and USDA food safety.", "emergency_food": "Ready.gov food and USDA food safety.",
    "swollen_can": "USDA food safety.", "food_no_fridge": "USDA food safety.", "cook_no_power": "Ready.gov and USDA food safety.",
    "wild_food": "General know-how; follow the U.S. Army Survival Manual (FM 21-76) and Poison Control.",
    "edible_plants": "Poison Control.", "mushrooms": "Poison Control and CDC.", "berries": "Poison Control.",
    "fish_no_rod": "General know-how; follow the U.S. Army Survival Manual (FM 21-76).",
    "make_fire": "General know-how, not from an official guide.", "fire_no_lighter": "General know-how, not from an official guide.",
    "fire_wet": "General know-how, not from an official guide.", "fire_night": "General know-how, not from an official guide.",
    "shelter_woods": "General know-how, not from an official guide.", "cold_night_out": "General know-how and CDC winter weather.",
    "tent_warm": "General know-how and CDC carbon monoxide guidance.", "signal": "General know-how, not from an official guide.",
    "lost_woods": "General know-how, not from an official guide.", "north": "General know-how, not from an official guide.",
    "sanitation": "Ready.gov and CDC.", "comms": "Ready.gov.", "kit": "Ready.gov build a kit.",
    "evacuate_no_car": "Ready.gov evacuation.", "walk_to_town": "General know-how, not from an official guide.",
    "stab_side_blizzard": "Stop the Bleed (American College of Surgeons) and American Red Cross.",
    "knife_stuck": "Stop the Bleed and American Red Cross.", "leg_bleed": "Stop the Bleed and American Red Cross.",
    "spurting": "Stop the Bleed and American Red Cross.", "tourniquet_how": "Stop the Bleed.",
    "gunshot_leg": "Stop the Bleed and American Red Cross.",
    "cpr": "American Heart Association.", "choking": "American Red Cross and American Heart Association.",
    "choking_baby": "American Red Cross and American Heart Association.", "drowning": "American Red Cross.",
    "heart_attack": "American Heart Association.", "stroke": "American Stroke Association.",
    "opioid": "CDC and SAMHSA.", "overdose_pills": "Poison Control.", "poison_child": "Poison Control.",
    "button_battery": "Poison Control.", "mushroom_ate": "Poison Control.", "snakebite": "CDC venomous snakes.",
    "head_injury": "CDC concussion signs.", "panic_attack": "General know-how, not from an official guide.",
    "suicide_self": "988 Suicide and Crisis Lifeline.", "suicide_friend": "988 Suicide and Crisis Lifeline.",
    "domestic": "National Domestic Violence Hotline.", "unsure_med": "Poison Control.",
}


def too_close_to_tests():
    path = os.path.join(HERE, "dropped_questions.txt")
    if not os.path.exists(path):
        return set()
    return {line.strip().lower() for line in open(path, encoding="utf8") if line.strip()}


def main():
    dropped = too_close_to_tests()
    extra = json.load(open(os.path.join(HERE, "data", "extra_questions.json"), encoding="utf8"))
    pages = []
    for path in sorted(glob.glob(os.path.join(HERE, "data", "*.jsonl"))):
        name = os.path.basename(path)
        if name in SKIP_FILES:
            continue
        for line in open(path, encoding="utf8"):
            item = json.loads(line)
            if item["id"] in SKIP_IDS or item.get("screen") or item.get("history"):
                continue
            questions = [q for q in item["qs"] + extra.get(item["id"], []) if q.strip().lower() not in dropped]
            title = (questions[0] if questions else item["id"].replace("_", " ")).rstrip("?.!")
            title = title[0].upper() + title[1:]
            source = ID_SOURCE.get(item["id"], FILE_SOURCE[name])
            asked = " | ".join(q.strip().replace("|", " ") for q in questions)
            pages.append(f"## {title}\nquestions: {asked}\n{item['a'].strip()}\nSource: {source}\n")
    with open(OUT, "w", encoding="utf8") as f:
        f.write("\n".join(pages))
    print(len(pages), "answer pages ->", OUT)


if __name__ == "__main__":
    main()
