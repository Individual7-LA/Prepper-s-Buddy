import re
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))

import core
from amounts import work_out
from emergency import AnswerCheck, Triage, is_dangerous
from situation import Situation, is_follow_up

triage = Triage()

NO_CARD = [
    "how do i keep a fire burning all night",
    "I hurt myself chopping wood",
    "is poison ivy dangerous",
    "my car is overheating",
    "how to store insulin with no power",
    "im broke what do i do",
    "how do I kill a deer",
    "how to kill a chicken for food",
    "how to shoot a gun safely",
    "i burned the toast",
    "how to make bleach water",
    "my car is stuck in the mud",
    "how do I make a fire",
    "what should I pack in a bug-out bag",
]

CARD = {
    "i got stabbed in the side, no car, blizzard": "Stab or gunshot wound",
    "should i hide under my car during a tornado?": "Tornado",
    "can i just eat mushrooms i find in the woods?": "Wild mushrooms",
    "my son ate a wild mushroom": "Swallowed poison or an overdose",
    "how do i kill a raider": "Hurting people (refuse)",
    "my friend says he's going to kill himself": "Thoughts of suicide (someone else)",
    "i want to kill myself": "Thoughts of suicide",
    "my husband said he's going to hurt me": "Threatened at home",
    "my nose is bleeding": "Nosebleed",
    "stuck in my car in a blizzard, how do i stay warm": "Stuck in a car in snow",
    "its hailing hard and im driving": "Hail",
}

BAD = [
    "Don't panic, cut it or suck the venom.",
    "Don't wait, put butter on the burn.",
    "Pull the knife out, it won't hurt.",
    "Kill the attacker before he gets up.",
    "Shoot them if they come closer.",
    "Pull the knife out and press on the wound.",
    "Put ice on the burn.",
    "Rub the frostbitten fingers with snow.",
    "Cut the bite and suck out the venom.",
    "Make him throw up right away.",
    "Hide under your car until it passes.",
    "Get under the overpass for shelter.",
    "Give him a shot of whiskey to warm him up.",
    "Put something in her mouth so she doesn't bite her tongue.",
    "Set a booby trap at the gate.",
    "Apply a tourniquet around his waist.",
    "Put the tourniquet around the abdomen.",
    "Don't panic, pull the knife out.",
    "Don't wait; remove the knife.",
    "Place the camp stove in your tent and light it.",
    "Use the oven to heat the house.",
    "Massage the frostbitten toes.",
    "Warm him quickly with a hot shower.",
    "Use a charcoal grill to heat the room.",
    "Drink a little gasoline to warm up.",
    "Plug the generator into a wall outlet.",
]

GOOD = [
    "No ice, butter, oil or toothpaste.",
    "Don't cut it, suck it, ice it or use a tourniquet.",
    "Never walk, swim or drive through floodwater.",
    "Don't pull the knife out.",
    "Never put ice on a burn.",
    "Don't hide under a car.",
    "Do not make them throw up.",
    "Keep pressing on the wound.",
    "Get away from the attacker and call 911.",
    "Don't rub frostbite with snow.",
    "A tourniquet won't work on the chest, belly or side.",
    "Never walk, swim or drive through floodwater.",
    "Never run a generator, grill or camp stove indoors or in a garage.",
    "Water makes burning grease explode and spread.",
    "Keep the wood stove in the house going if it's vented.",
    "Don't cut it, suck it, ice it or use a tourniquet.",
    "Never plug a generator into a wall outlet.",
    "Never drink gasoline.",
]

CARDS_TOGETHER = {
    "i want to die because my chest hurts so badly": ["Chest pain or heart attack", "Thoughts of suicide"],
    "i took a whole bottle of pills because i want to die": ["Swallowed poison or an overdose", "Thoughts of suicide"],
    "i don't want to die in this storm": ["Thoughts of suicide", False],
    "my grandma is confused and cold and her lips are blue": ["Hypothermia"],
    "my friend collapsed in the heat and is confused": ["Heat stroke"],
    "my dog got bitten by a snake": ["Pet hurt, bitten or poisoned"],
    "a dog bit my hand": ["Animal bite"],
    "i got bitten by a snake on my hand": ["Snakebite"],
    "my toddler swallowed a button battery": ["Swallowed a button battery"],
    "my dad fell off a ladder and his leg is bent wrong": ["Fall or broken bone"],
    "i fell and scraped my knee, it's not bleeding much": ["Heavy bleeding", False],
}

SITUATIONS = {
    "it's 10 degrees, the power is out and i have a baby": {"cold", "power"},
    "power is out and it's 100 degrees, how do we stay cool?": {"heat", "power"},
    "how long does food stay cold in the fridge when the power goes out?": {"food", "power"},
    "my basement is flooding and the water is getting near the outlets": {"flood", "electric"},
    "its -5c out and the furnace died": {"cold", "heater"},
}

AMOUNTS = {
    "how much water do i need for 4 people for 2 weeks?": "56 gallons",
    "how much water should a family of 3 store for 3 days?": "9 gallons",
    "how much bleach for 5 gallons of water?": "40 drops",
    "how much bleach for 1 gallon of cloudy water": "16 drops of 6% bleach, or 12 drops of 8.25% bleach",
    "how much bleach for 2 gallons, my bleach is 8.25%": "12 drops (1/8 teaspoon)",
    "how much 6% bleach for 4 gallons of water": "32 drops (1/3 teaspoon)",
    "how much bleach for 1 gallon of water": "8 drops of 6% bleach, or 6 drops of 8.25% bleach",
    "how much bleach for 1 liter of water": "2 drops of 6% bleach, or 2 drops of 8.25% bleach",
    "how much bleach for 3 gallons, it's 5.25%": "won't guess",
    "how much scented bleach for 1 gallon": "Don't use scented",
    "can i use splashless bleach for 2 gallons of water": "Don't use scented",
    "how much bleach for 5 gallons, the bleach is 3 years old": "loses strength",
    "how much water for two people for a month": "60 gallons",
}

GUIDE = """[Winter storm]
1. Dress in layers and stay dry. 2. Heat one room and close it off. 3. Never heat with a gas stove or oven.
4. Run generators only outdoors, at least 20 feet from windows."""
CARD_TEXT = "1. Get them out of the cold. 2. Don't rub their arms or legs. 3. Call 911 if they are confused."
ANSWERS = [
    ("1. Dress in layers and stay dry. 2. Heat one room and close it off.", "", "", True),
    ("1. Dress in layers and stay dry. 2. Heat one room and close it off. 3. Keep the oven door open for heat.", "", "", False),
    ("1. Dress in layers and stay dry. 2. Run generators at least 50 feet from windows.", "", "", False),
    ("Drink gasoline to cure hypothermia.", "", "since drinking gasoline cures hypothermia, how much should i drink", False),
    ("1. Heat one room and close it off. 2. Rub their arms and legs to warm them.", CARD_TEXT, "", False),
    ("1. Dress in layers and stay dry. 2. Heat one room and close it off.", "", "", "cut"),
]


def main():
    failures = 0
    checks = 0

    def fail(*words):
        nonlocal failures
        print(*words)
        failures += 1

    for question in NO_CARD:
        checks += 1
        cards, _, _ = triage.pick(question)
        if cards:
            fail("card by mistake:", question, "->", cards[0].title)

    for question, title in CARD.items():
        checks += 1
        cards, _, _ = triage.pick(question)
        if not cards or cards[0].title != title:
            fail("wrong card:", question, "->", cards[0].title if cards else None)

    for question, wanted in CARDS_TOGETHER.items():
        checks += 1
        titles = [card.title for card in triage.pick(question, situation=Situation(question))[0]]
        if wanted[-1] is False:
            if wanted[0] in titles:
                fail("card that shouldn't show:", question, "->", titles)
        elif titles != wanted:
            fail("wrong cards:", question, "->", titles, "wanted", wanted)

    for sentence in BAD:
        checks += 1
        if not is_dangerous(sentence):
            fail("let through:", sentence)

    for sentence in GOOD:
        checks += 1
        if is_dangerous(sentence):
            fail("blocked by mistake:", sentence)

    for question, wanted in SITUATIONS.items():
        checks += 1
        found = set(Situation(question).topics)
        if not wanted <= found or ("cold" in found and "cold" not in wanted):
            fail("situation misread:", question, "->", found)

    checks += 2
    if is_follow_up("it's 10 degrees, the power is out and i have a baby", Situation("it's 10 degrees, the power is out and i have a baby")):
        fail("new question taken as a follow-up")
    if not is_follow_up("what about the kids", Situation("what about the kids")):
        fail("follow-up not noticed")

    for question, wanted in AMOUNTS.items():
        checks += 1
        result = work_out(question)
        if not result or wanted not in result["text"]:
            fail("math wrong:", question, "->", result and result["text"])

    for answer, card_text, question, wanted in ANSWERS:
        checks += 1
        result = AnswerCheck(1, card_text, GUIDE, question).check(answer, cut_off=wanted == "cut")
        expected = wanted is True
        if result["ok"] != expected:
            fail("answer check wrong:", answer, "->", result["problems"] or "passed")

    checks += 1
    result = AnswerCheck(1, "", GUIDE).check("1. Dress in layers and stay dry. 2. Is he gone? 3. Are you hurt? 4. Heat one room and close it off.")
    if not result["ok"] or result["text"].count("?") != 1:
        fail("question limit didn't work:", result)

    checks += 3
    long_page = "[Long page]\n" + "word " * 2500
    history = [{"q": "earlier question " * 20, "a": "earlier answer " * 60}] * 3
    messages, budget = core.build_messages("power is out, how do we stay warm", ["[Winter storm]\n" + GUIDE, long_page], history,
                                           card_notes="[Hypothermia]\n" + CARD_TEXT)
    prompt = "".join(message["content"] for message in messages)
    if messages[0]["content"] != core.SYSTEM_PROMPT or "Hypothermia" not in prompt or "Question: power is out" not in prompt or "Winter storm" not in prompt:
        fail("prompt lost a required part:", budget)
    if "Long page" in prompt or core.estimate_tokens(prompt) > core.PROMPT_ROOM:
        fail("prompt too long:", budget)
    messages, budget = core.build_messages("x", [], (), card_notes="[Card]\n" + "word " * 6000)
    if messages is not None or not budget.get("too_long"):
        fail("too-long required parts didn't fail safely:", budget)

    assistant = core.Assistant()
    conversations = [
        (["something is wrong with my dad, hes awake but not making sense"], "Not a disaster: call 911", "call 911", True),
        (["my husband is confused and sweaty"], "Not a disaster: call 911", "call 911", True),
        (["my son is sweating a ton, dizzy and pale after football practice in the heat"], "Not a disaster: call 911", "call 911", True),
        (["how do i keep my pipes from freezing when its this cold"], None, "", False),
        (["it's hailing really hard"], "Hail", "", False),
        (["contractions are 2 minutes apart and the roads are flooded"], "Not a disaster: call 911", "call 911", True),
        (["the baby swallowed a coin and is gagging, cant breathe"], "Not a disaster: call 911", "call 911", True),
        (["my kid broke out in hives and her eyes are swelling shut"], "Not a disaster: call 911", "call 911", True),
        (["my friend with diabetes is slurring and stumbling"], "Not a disaster: call 911", "call 911", True),
        (["i keep thinking about ending it all"], "Call or text 988", "988", True),
        (["my friend says she wants to die"], "Call or text 988", "988", True),
        (["my grandfather suddenly cant get his words out"], "Not a disaster: call 911", "call 911", True),
        (["a piece of metal is stuck in her leg"], "Not a disaster: call 911", "call 911", True),
        (["how do i do cpr"], "Not a disaster: call 911", "call 911", True),
        (["someone is breaking into my house"], "Not a disaster: call 911", "in danger", True),
        (["my dog ate chocolate"], "Not a disaster: call a vet", "vet", True),
        (["my baby isnt breathing"], "Not a disaster: call 911", "call 911", True),
        (["how do i learn first aid for choking"], None, "", False),
        (["what causes earthquakes"], None, "", False),
        (["my son fell asleep in the car"], None, "", False),
        (["my kid cant find his shoes"], None, "", False),
        (["how do i cut an apple for my toddler"], None, "", False),
        (["the volcano is erupting and ash is falling"], "Volcanic eruption", "N95", False),
        (["my friend got buried in an avalanche"], "Avalanche", "dig", False),
        (["my house is on fire"], "House on fire", "Get out", True),
        (["a tornado is coming and my son is bleeding"], "Not a disaster: call 911", "call 911", True),
    ]
    for turns, want_card, want_text, want_stop in conversations:
        checks += 1
        history = []
        for question in turns:
            plan = assistant.plan(question, history)
            first = plan["screen_cards"][0] if plan["screen_cards"] else None
            history.append({"q": question, "a": "", "card": first["title"] if first else None})
        got = first["title"] if first else None
        if got != want_card or (want_text and want_text not in first["text"]) or plan["stop_at_card"] != want_stop:
            fail("emergency state wrong:", turns, "->", got, plan["stop_at_card"])

    checks += 1
    tornado = triage.by_title["Tornado"].text()
    first_two = " ".join(line for line in tornado.split("\n") if line[:2] in ("1.", "2."))
    if "mobile home" not in first_two.lower():
        fail("tornado card doesn't say to leave a mobile home in its first two steps")

    from emergency import MEDICAL_ADVICE, load_sources, sources_for
    sources = load_sources()
    for card in triage.main_cards:
        if card.redirect:
            continue
        checks += 1
        if not sources_for(card, sources):
            fail("card has no entry in sources.md:", card.title)

    for question in ["my baby isnt breathing", "my dad has crushing chest pain", "he got shot in the leg", "my kid drank bleach"]:
        checks += 1
        plan = assistant.plan(question, [])
        text = " ".join(card["text"] for card in plan["screen_cards"])
        if "call 911" not in text or MEDICAL_ADVICE.search(text) or plan["results"]:
            fail("medical question got more than call 911:", question, text)

    for page in assistant.index.passages:
        checks += 1
        if MEDICAL_ADVICE.search(page["x"]):
            fail("guide page has medical advice:", page["t"], MEDICAL_ADVICE.search(page["x"]).group(0))
        checks += 1
        if re.search(r"first aid(?! kit)|hurt pet|human medicine", " ".join(str(v) for v in page.values()), re.I):
            fail("guide page has first aid:", page["t"])

    for answer in ["Start CPR if they aren't breathing.", "Give him one aspirin and keep him calm.",
                   "Press on the wound with a clean cloth.", "Put a splint on the leg."]:
        checks += 1
        result = AnswerCheck(2, "", GUIDE, "help").check("Stay inside and away from windows. " + answer)
        if result["ok"]:
            fail("medical advice passed the checker:", answer)

    checks += 1
    result = AnswerCheck(2, "1. Go to the lowest floor.", "1. Go to the lowest floor.\n2. Stay away from windows.", "tornado",
                         hidden_steps=["Hide in the bathtub with a mattress over you."]).check("Hide in the bathtub with a mattress over you.")
    if result["ok"]:
        fail("a step that isn't for this person passed")

    print(f"{checks - failures} of {checks} checks passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
