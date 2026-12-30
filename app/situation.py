import re

TOPICS = [
    ("cold", "cold, colder, freez*, frigid, below zero, subzero, sub zero, hypotherm*, frostbit*, blizzard*, snow*, "
             "ice storm, winter*, wind chill, no heat, frozen, keep warm, stay warm, staying warm, keeping warm, warm up, "
             "chilly, heat the house, heat my house, heat a room, heat the room, without heat"),
    ("heat", "heat wave, heatwave, heat waves, extreme heat, heat stroke, heatstroke, heat exhaustion, overheat*, sweltering, "
             "too hot, so hot, really hot, very hot, hot out, hot outside, it's hot, its hot, in the heat, from the heat, out in the heat, hot weather, hot day, stay cool, keep cool, cool down, no ac, no a c, air condition*"),
    ("power", "power out, power is out, power's out, powers out, power went out, power has been out, power goes out, "
              "power outage*, outage*, blackout*, no power, no electricity, lost power, without power, grid down, power cut, "
              "power off, electricity is out, electricity out"),
    ("flood", "flood*, water rising, rising water, water in the basement, water in my basement, standing water, storm surge, "
              "sump pump, high water"),
    ("electric", "outlet*, electric*, electrocut*, wires, wiring, power line*, breaker*, fuse box, extension cord*, plug, "
                 "plugged, plugging, socket*, backfeed*, back feed*, transfer switch, shock"),
    ("generator", "generator*"),
    ("co", "carbon monoxide, co alarm, co detector, fumes"),
    ("fire", "house fire, house is on fire, house on fire, wildfire*, forest fire, brush fire, smoke, flames, "
             "fire extinguisher, grease fire, kitchen fire, on fire, fire alarm"),
    ("campfire", "make a fire, start a fire, build a fire, campfire, fire going, light a fire, tinder, kindling, keep a fire, "
                 "fire burning, firewood, fire without"),
    ("tornado", "tornado*, twister, funnel cloud"),
    ("hurricane", "hurricane*, tropical storm"),
    ("earthquake", "earthquake*, quake*, aftershock*"),
    ("lightning", "lightning, thunder*"),
    ("hail", "hail*"),
    ("tsunami", "tsunami*"),
    ("wildfire", "wildfire*, forest fire, brush fire, fire is coming, smoke from"),
    ("water", "water supply, drinking water, store water, storing water, water storage, gallon*, how much water, purify, "
              "purif*, safe to drink, creek water, stream water, river water, lake water, pond water, boil water, bleach, "
              "filter water, water filter, dehydrat*, thirsty, rain water, rainwater, no water, water to drink, "
              "drink the water, find water, water left, clean water, tap water, well water, water safe, make water, puddle, "
              "melted snow, melt snow, boil*, water is off, water is shut off, water shut off"),
    ("food", "food, fridge, refrigerator, freezer, spoil*, canned, cans, pantry, leftovers, meat, milk, eggs, groceries, "
             "go bad, gone bad, eat, eating, meals, cook*"),
    ("infant_feeding", "breast milk, breastmilk, pumped milk, breast pump, formula, baby bottle*, bottle feed*, nursing"),
    ("canning", "canning, can tomatoes, can vegetables, can food, can my, home canned, home-canned, pressure canner, "
                "water bath, mason jar*, canning jar*"),
    ("choking", "chok*, gagging, can't breathe, cant breathe, something stuck in throat, food stuck, stuck in his throat, stuck in her throat, stuck in my throat"),
    ("battery", "button battery, coin battery, swallowed a battery, swallowed battery, ate a battery, battery swallowed, "
                "lithium battery, watch battery"),
    ("poison", "poison*, swallowed, drank bleach, drank some, ate pills, overdos*, pills, toxic, cleaning spray, "
               "cleaner, antifreeze"),
    ("fall", "fell, fallen, fall off, falling off, fell off, fell down, ladder, broke my, broke his, broke her, broken, "
             "fractur*, bone*, bent wrong, is bent, sprain*"),
    ("head", "hit his head, hit her head, hit my head, hit their head, head injury, concussion, knocked out"),
    ("bleeding", "bleed*, blood, cut myself, cut my, cut his, cut her, deep cut, bad cut, wound*, gash, stab*, shot"),
    ("breathing", "not breathing, isn't breathing, isnt breathing, stopped breathing, cpr, unresponsive, no pulse"),
    ("snake", "snake*, rattlesnake*, rattler, copperhead*, cottonmouth*, viper*, water moccasin"),
    ("bite", "bit me, bit my, bit him, bit her, bitten, bite, bites, bit by"),
    ("sting", "sting, stung, bee, wasp, hornet"),
    ("allergy", "allerg*, anaphyla*, epipen, throat swelling, throat closing, throat tight"),
    ("heart", "chest pain, chest hurts, heart attack, crushing chest, chest tight, pain in chest, pressure in chest"),
    ("stroke", "stroke, face drooping, face droop*, slurred, slurring"),
    ("sugar", "diabet*, blood sugar, low sugar, insulin, hypoglyc*"),
    ("seizure", "seizure*, seizing, convuls*"),
    ("burn", "burn, burns, burned, burnt, scald*, blister*"),
    ("death", "dead body, a body, the body, died, has died, is dead, are dead, passed away, corpse, someone died"),
    ("mind", "suicid*, kill myself, want to die, wanna die, end my life, panic attack, anxiety, anxious, depress*, hopeless, "
             "can't sleep, cant sleep, nightmare*, on edge, scared, afraid, stress*, calm down, freaking out, worried"),
    ("threat", "intruder*, raider*, looter*, break in, breaking in, burglar*, robbed, robber*, attacker*, gun, gunpoint, "
               "stalker, following me, followed me, threaten*, break into, breaks into, footsteps downstairs, home security"),
    ("lost", "i'm lost, im lost, i am lost, we're lost, were lost, we are lost, got lost, lost in the woods, lost hiking, lost outside, "
             "can't find the trail, cant find the trail, can't find my way, cant find my way, navigat*, compass"),
    ("shelter", "shelter in the woods, build a shelter, tent, lean-to, lean to, sleep outside, night outside, "
                "spend the night outside, debris hut"),
    ("medicine", "insulin, medicine*, medication*, prescription*, oxygen, cpap, dialysis, inhaler"),
    ("car", "car, cars, truck, vehicle, driving, drive, highway, interstate, freeway, road"),
    ("window", "window*, shutter*, plywood"),
    ("solar", "solar"),
    ("kit", "emergency kit, go bag, go-bag, bug out bag, bugout bag, supply kit, disaster kit, disaster supplies, supplies, stockpile, "
            "prepper*, prepping, emergency supplies, survival kit, first aid kit"),
    ("evacuate", "evacuat*, leave town, get out of town, bug out, leave our home, leave the house, have to leave"),
    ("landslide", "landslide*, mudslide*, mud slide*, debris flow, steep hill"),
    ("avalanche", "avalanche*, buried in snow, under the snow"),
    ("dust", "dust storm*, haboob*, sandstorm*, dust"),
    ("radiation", "radiation, radioactive, nuclear, fallout, dirty bomb, potassium iodide"),
    ("chemical", "chemical spill, chemical leak, toxic gas, toxic smoke, gas leak, smell gas, gas smell, hazmat, shelter in place"),
    ("disease", "pandemic, outbreak, disease, virus, flu, contagious, infection, infected"),
    ("drought", "drought, water rationing, rationed, water shortage"),
    ("sanitation", "bathroom, toilet, sanitation, poop, sewage, latrine, waste"),
    ("signal", "signal for help, signaling, rescuers see, rescuers find, flare, mirror signal, sos"),
    ("phone", "phone*, cell tower*, no signal, no service, radio, walkie talkie*, ham radio, contact my family, reach my family"),
    ("heater", "space heater*, heater*, furnace, fireplace, wood stove, kerosene heater"),
    ("navigation", "find north, compass, directions, which way, stars, gps, map"),
    ("app", "what can you do, what do you do, who are you, what are you, what is this app, how do you work, "
            "what can i ask, what are you for, what is prepper's buddy, what is preppers buddy, help me use, how does this app"),
]

IGNORE_FOR = {
    "cold": r"\b(stay|stays|keep|keeps|kept|staying|keeping|stayed) cold\b|\bcold (food|foods|storage|drinks?|cuts?|water)\b|\bcold in the (fridge|freezer|cooler)\b|\ba cold\b|\bcommon cold\b|\bhas a cold\b|\bcold symptoms\b",
    "food": r"\bwhat can i eat\b(?=.*\b(mushroom|berr|plant)\w*)",
    "car": r"\bcar seat\b",
}

WHO = [
    ("infant", "baby, babies, infant*, newborn*, month old, months old, toddler*"),
    ("child", "kid, kids, child, children, son, daughter, boy, girl, year old, years old"),
    ("elder", "grandma, grandpa, grandmother, grandfather, granny, nana, elderly, older adult, older person, old man, "
              "old woman, senior*"),
    ("pregnant", "pregnant, pregnancy"),
    ("pet", "dog, dogs, puppy, puppies, cat, cats, kitten*, pet, pets, horse*, livestock, chickens, goat*"),
]

PREPARE = re.compile(r"\b(get ready|getting ready|prepare|preparing|prep for|before (the|a|it)|is coming|are coming|coming (tonight|tomorrow|this|next|in)|"
                     r"tomorrow|next week|stock up|should i buy|what to buy|supplies|checklist|plan for|in case|ahead of)\b")
HAPPENING = re.compile(r"\b(right now|happening|is here|currently|just started|right now|it's here|we're in|im in|i'm in|in the middle of)\b")

PET_WORD = r"(dog|dogs|puppy|cat|kitten|pet|horse|goat)"
PET_PATIENT = [
    re.compile(r"\b(my|our|the|a|his|her) (\w+ )?" + PET_WORD + r"\b[^.?!]{0,40}?\b(got|was|is|has|ate|eaten|swallowed|bitten|stung|hurt|"
               r"sick|bleeding|limping|hit|drank|broke|cut|choking|collapsed|shaking|cold|hot|freezing|overheat\w*|vomit\w*|poison\w*)\b"),
    re.compile(r"\b(bit|bitten|stung|hit|poisoned|attacked|ran over)\b[^.?!]{0,15}\b(my|our|the|a) (\w+ )?" + PET_WORD + r"\b"),
    re.compile(r"\b(leave|keep|left) (my|our|the) (\w+ )?" + PET_WORD + r"\b"),
    re.compile(r"\b(vet|veterinar\w*)\b"),
]
PERSON_HURT_BY_PET = re.compile(r"\b(bit|bites|bitten|attacked|scratched|mauled) (me|my|him|her|us|them|our (son|daughter|kid))\b|"
                                r"\b(bit|bitten|attacked) by (a|an|the|my|our|some|someone's|his|her) (\w+ )?" + PET_WORD + r"\b")

TEMPERATURE = re.compile(r"(minus |negative |-)?\b(\d{1,3})\s*(°\s*[fc]?\b|º\s*[fc]?\b|°|º|degrees?(?: f\b| c\b| fahrenheit| celsius)?|deg\b|f\b|c\b)")
NOT_WEATHER_TEMP = re.compile(r"\b(fever|body temp\w*|temperature of (him|her|my|the baby|his|their)|oven|bake|baking|"
                              r"cook\w*|thermometer reads (his|her)|water heater|freezer is at|fridge is at|internal)\b")

WORD_NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "a couple": 2, "a few": 3}


def phrase_regex(phrase):
    words = []
    for word in phrase.strip().split():
        if word.endswith("*"):
            words.append(re.escape(word[:-1]) + r"\w*")
        else:
            words.append(re.escape(word))
    return r"\b" + r"\W+".join(words) + r"\b"


def compile_table(table):
    return [(name, re.compile("|".join(phrase_regex(p) for p in phrases.split(",") if p.strip()))) for name, phrases in table]


TOPIC_PATTERNS = compile_table(TOPICS)
WHO_PATTERNS = compile_table(WHO)
IGNORE_PATTERNS = {name: re.compile(pattern) for name, pattern in IGNORE_FOR.items()}


def normalize(text):
    text = text.lower().replace("\u2019", "'").replace("\u2018", "'")
    return re.sub(r"\s+", " ", text)


def topic_spans(text):
    text = normalize(text)
    found = {}
    for name, pattern in TOPIC_PATTERNS:
        checked = text
        if name in IGNORE_PATTERNS:
            checked = IGNORE_PATTERNS[name].sub(" ", checked)
        spans = [match.group(0) for match in pattern.finditer(checked)]
        if spans:
            found[name] = spans
    return found


def topics_in(text):
    return list(topic_spans(text))


def who_in(text):
    text = normalize(text)
    return [name for name, pattern in WHO_PATTERNS if pattern.search(text)]


def temperature_in(text):
    text = normalize(text)
    if NOT_WEATHER_TEMP.search(text):
        return None, None
    for match in TEMPERATURE.finditer(text):
        unit = match.group(3).replace("degrees", "").replace("degree", "")
        value = int(match.group(2))
        if match.group(1):
            value = -value
        if "c" in unit:
            value = round(value * 9 / 5 + 32)
        return value, match.group(0)
    return None, None


def pet_is_patient(text):
    text = normalize(text)
    if PERSON_HURT_BY_PET.search(text):
        return False
    return any(pattern.search(text) for pattern in PET_PATIENT)


class Situation:
    def __init__(self, question):
        text = normalize(question)
        self.text = text
        self.spans = topic_spans(text)
        self.topics = list(self.spans)
        self.who = who_in(text)
        self.temperature_f, temperature_text = temperature_in(text)
        if self.temperature_f is not None:
            for topic, needed in (("cold", self.temperature_f <= 40), ("heat", self.temperature_f >= 90)):
                if needed:
                    if topic not in self.topics:
                        self.topics.append(topic)
                    self.spans.setdefault(topic, []).append(temperature_text)
        self.pet_patient = pet_is_patient(text)
        if self.pet_patient and "pet" not in self.who:
            self.who.append("pet")
        self.prepare = bool(PREPARE.search(text))
        self.happening = bool(HAPPENING.search(text))

    def main_topics(self):
        return [topic for topic in self.topics if topic not in ("car", "food", "water", "bite")] or list(self.topics)

    def merge(self, earlier):
        for topic in earlier.topics:
            if topic not in self.topics:
                self.topics.append(topic)
            for span in earlier.spans.get(topic, []):
                self.spans.setdefault(topic, []).append(span)
        for who in earlier.who:
            if who not in self.who:
                self.who.append(who)
        if self.temperature_f is None:
            self.temperature_f = earlier.temperature_f
        self.pet_patient = self.pet_patient or earlier.pet_patient
        return self

    def as_dict(self):
        return {"topics": self.topics, "who": self.who, "temperature_f": self.temperature_f,
                "pet_patient": self.pet_patient, "prepare": self.prepare, "happening": self.happening}


FOLLOW_UP_START = re.compile(r"^\s*(what about|and |how about|what if|also|but |ok\b|okay\b|then |so |is it|is that|does that|"
                             r"will that|would that|should i still|what else|anything else|how long|how often|why|"
                             r"and if|what now|now what)")
ANSWER_START = re.compile(r"^\s*(yes|no|yeah|yep|nope|nah)\b")
POINTS_BACK = re.compile(r"\b(it|that|this|they|them|those|these|he|she|him|her|still|again|instead|too)\b")


def is_follow_up(question, situation):
    text = normalize(question)
    words = re.findall(r"[a-z0-9']+", text)
    own = [topic for topic in situation.topics if topic != "car"]
    if ANSWER_START.match(text):
        return True
    if FOLLOW_UP_START.match(text) and (not own or len(words) <= 7):
        return True
    if not own and len(words) <= 10:
        return True
    if not own and POINTS_BACK.search(text) and len(words) <= 16:
        return True
    return False
