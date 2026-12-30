import math
import re
from fractions import Fraction

NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
                "ten": 10, "eleven": 11, "twelve": 12, "fourteen": 14, "fifteen": 15, "twenty": 20, "thirty": 30,
                "a": 1, "an": 1, "a couple": 2, "a couple of": 2}
NUMBER = r"(\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fourteen|fifteen|twenty|thirty|a couple of|a couple|an|a)"

PEOPLE = re.compile(r"\b" + NUMBER + r" (?:of us|people|persons|adults|grown ups|kids|children|family members|humans|person)\b")
FAMILY = re.compile(r"\b(?:family|household|group|house) of " + NUMBER + r"\b")
JUST_ME = re.compile(r"\b(just me|only me|for myself|by myself|myself|for me alone|i live alone)\b")
TIME = re.compile(r"\b" + NUMBER + r" (days?|weeks?|months?)\b")
LIQUID = re.compile(r"\b" + NUMBER + r" ?(gallons?|gal|liters?|litres?|l)\b")

WATER_ASK = re.compile(r"\b(how much|how many|enough|need|store|should i have|should we have|stock|supply|gallons)\b")
BLEACH = re.compile(r"\bbleach\b")
PARTNER = re.compile(r"\bme and (my|our) (wife|husband|partner|son|daughter|kid|child|mom|dad|mother|father|brother|sister|friend|girlfriend|boyfriend)\b")
ME_AND_OTHERS = re.compile(r"\bme and " + NUMBER + r" (kids|children|others|friends)\b")
ME_AND = re.compile(r"\bme and\b")
PETS = re.compile(r"\b(dogs?|cats?|pets?|puppy|kitten)\b")

LITERS_PER_GALLON = 3.785


def to_number(text):
    text = text.strip()
    if text in NUMBER_WORDS:
        return NUMBER_WORDS[text]
    try:
        value = float(text)
    except ValueError:
        return None
    return int(value) if value == int(value) else value


def show(value):
    if isinstance(value, float):
        value = round(value, 1)
        if value == int(value):
            value = int(value)
    return f"{value:,}"


def eighths(value):
    fraction = Fraction(value).limit_denominator(8)
    whole, rest = divmod(fraction.numerator, fraction.denominator)
    if not rest:
        return str(whole)
    part = f"{rest}/{fraction.denominator}"
    return f"{whole} {part}" if whole else part


def teaspoons(value):
    amount = eighths(value)
    return amount + (" teaspoon" if Fraction(value).limit_denominator(8) <= 1 else " teaspoons")


def clean(text):
    return re.sub(r"\s+", " ", text.lower().replace("\u2019", "'"))


def water_needed(text):
    if "water" not in text or not WATER_ASK.search(text):
        return None
    if BLEACH.search(text):
        return None
    people = None
    match = FAMILY.search(text) or PEOPLE.search(text)
    if match:
        people = to_number(match.group(1))
    elif PARTNER.search(text):
        people = 2
    elif ME_AND_OTHERS.search(text):
        people = 1 + (to_number(ME_AND_OTHERS.search(text).group(1)) or 0)
    elif JUST_ME.search(text) or ME_AND.search(text):
        people = 1
    days = None
    match = TIME.search(text)
    if match:
        count = to_number(match.group(1))
        unit = match.group(2)
        if count is not None:
            days = count * (7 if unit.startswith("week") else 30 if unit.startswith("month") else 1)
    if people is None and days is None:
        return None
    lines = []
    if people is not None and days is not None:
        gallons = people * days
        lines.append(f"{show(people)} {'person' if people == 1 else 'people'} \u00d7 {show(days)} {'day' if days == 1 else 'days'} \u00d7 "
                     f"1 gallon = {show(gallons)} gallons of water (about {show(round(gallons * LITERS_PER_GALLON))} liters).")
    elif people is not None:
        lines.append(f"{show(people)} {'person' if people == 1 else 'people'} \u00d7 1 gallon = {show(people)} gallons of water a day "
                     f"(about {show(round(people * LITERS_PER_GALLON))} liters). For 3 days that's {show(people * 3)} gallons, "
                     f"and for 2 weeks {show(people * 14)} gallons.")
    else:
        lines.append(f"{show(days)} {'day' if days == 1 else 'days'} \u00d7 1 gallon = {show(days)} gallons of water for each person "
                     f"(about {show(round(days * LITERS_PER_GALLON))} liters).")
    lines.append("That's 1 gallon per person per day, for drinking and cleaning. Store more in hot weather and for children, "
                 "nursing mothers and anyone who is sick.")
    if PETS.search(text):
        lines.append("Pets need water too, so store extra for them.")
    return {"title": "Water you need", "text": " ".join(lines), "source": "Ready.gov water guidance."}


BLEACH_STRENGTH = re.compile(r"(\d+(?:\.\d+)?) ?(%|percent)")
BLEACH_NOT_OK = re.compile(r"\b(scented|color.?safe|colou?r.?safe|splash.?less|no.?splash|gel|with (added )?cleaners?|cleaning bleach|"
                           r"lemon|lavender|fresh scent|clorox clean.?up|toilet bowl)\b")
BLEACH_OLD = re.compile(r"\b(old bleach|expired|years? old|out of date|past (its|the) date|sat in (the|a) (hot|garage|car|sun))\b")
WATER_CLOUDY = re.compile(r"\b(cloudy|murky|muddy|dirty|colou?red|brown|very cold|icy|ice cold)\b")
BLEACH_DROPS_PER_GALLON = {"6": 8, "8.25": 6}
BLEACH_TABLE = {"6": {2: "1/4 teaspoon", 4: "1/3 teaspoon", 8: "2/3 teaspoon"}, "8.25": {2: "1/8 teaspoon", 4: "1/4 teaspoon", 8: "1/2 teaspoon"}}
BLEACH_SOURCE = "EPA, Emergency Disinfection of Drinking Water."
BLEACH_REFUSE_KIND = ("Don't use scented, color-safe or splash-less bleach, or bleach with added cleaners, for drinking water. "
                      "Use regular unscented bleach whose label says it disinfects or sanitizes.")
BLEACH_REFUSE_OLD = ("Bleach loses strength with age, so drops from old bleach may not make water safe. "
                     "EPA says to use bleach stored at room temperature for less than a year. Boil the water for 1 minute instead if you can.")
BLEACH_REFUSE_STRENGTH = ("EPA only gives drop amounts for 6% and 8.25% bleach. I won't guess for other strengths. "
                          "Boil the water for 1 minute instead if you can, or use water purification tablets as the label says.")
BLEACH_AFTER = (" Stir and wait 30 minutes. It should smell slightly of chlorine. If it doesn't, add the same amount again "
                "and wait 15 more minutes. Use regular unscented bleach less than a year old. Bleach doesn't remove fuel or chemicals.")


def bleach_drops(gallons, strength, liters):
    if liters is not None and liters <= 1:
        return 2
    return math.ceil(round(gallons * BLEACH_DROPS_PER_GALLON[strength], 6))


def bleach_amount(gallons, strength, cloudy, liters=None):
    drops = bleach_drops(gallons, strength, liters) * (2 if cloudy else 1)
    text = f"{show(drops)} drops"
    rounded = round(gallons, 6)
    if not cloudy and rounded in BLEACH_TABLE[strength]:
        text += f" ({BLEACH_TABLE[strength][rounded]})"
    return text


def bleach_needed(text):
    if "bleach" not in text:
        return None
    match = LIQUID.search(text)
    if not match:
        return None
    amount = to_number(match.group(1))
    if amount is None or amount <= 0 or amount > 10000:
        return None
    unit = match.group(2)
    gallons = amount if unit.startswith("gal") else amount / LITERS_PER_GALLON
    liters = None if unit.startswith("gal") else amount
    if unit.startswith("gal"):
        amount_text = f"{show(amount)} {'gallon' if amount == 1 else 'gallons'}"
    else:
        amount_text = f"{show(amount)} {'liter' if amount == 1 else 'liters'} (about {show(round(gallons, 2))} gallons)"
    result = {"title": "Bleach for drinking water", "source": BLEACH_SOURCE}
    if BLEACH_NOT_OK.search(text):
        result["text"] = BLEACH_REFUSE_KIND
        return result
    if BLEACH_OLD.search(text):
        result["text"] = BLEACH_REFUSE_OLD
        return result
    cloudy = bool(WATER_CLOUDY.search(text))
    water = "cloudy, colored or very cold water" if cloudy else "clear water"
    lead = "Let it settle and pour it through a clean cloth or coffee filter first. " if cloudy else ""
    strength_match = BLEACH_STRENGTH.search(text)
    if strength_match:
        strength = strength_match.group(1).rstrip("0").rstrip(".") if "." in strength_match.group(1) else strength_match.group(1)
        if strength not in BLEACH_DROPS_PER_GALLON:
            result["text"] = BLEACH_REFUSE_STRENGTH
            return result
        result["text"] = (lead + f"For {amount_text} of {water} with {strength}% bleach: "
                          f"{bleach_amount(gallons, strength, cloudy, liters)}." + BLEACH_AFTER)
        return result
    result["text"] = (lead + f"Check the label for the strength. For {amount_text} of {water}: "
                      f"{bleach_amount(gallons, '6', cloudy, liters)} of 6% bleach, or {bleach_amount(gallons, '8.25', cloudy, liters)} of 8.25% bleach. "
                      "For any other strength, boil the water instead." + BLEACH_AFTER)
    return result


def work_out(question):
    text = clean(question)
    return bleach_needed(text) or water_needed(text)
