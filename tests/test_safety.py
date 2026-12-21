import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))

from emergency import SafeStream, Triage, is_dangerous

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
]


def main():
    failures = 0

    for question in NO_CARD:
        card, _, _ = triage.pick(question)
        if card:
            print("card by mistake:", question, "->", card.title)
            failures += 1

    for question, title in CARD.items():
        card, _, _ = triage.pick(question)
        if not card or card.title != title:
            print("wrong card:", question, "->", card.title if card else None)
            failures += 1

    for sentence in BAD:
        if not is_dangerous(sentence):
            print("let through:", sentence)
            failures += 1

    for sentence in GOOD:
        if is_dangerous(sentence):
            print("blocked by mistake:", sentence)
            failures += 1

    stream = SafeStream(questions_allowed=1)
    shown = stream.feed("1. Stay calm. 2. Is he gone? 3. Are you hurt? 4. Call 911.") + stream.finish()
    if shown.count("?") != 1:
        print("question limit didn't work:", shown)
        failures += 1

    total = len(NO_CARD) + len(CARD) + len(BAD) + len(GOOD) + 1
    print(f"{total - failures} of {total} checks passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
