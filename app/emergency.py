import os
import re

from situation import Situation, topics_in

CARDS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "emergency_cards.md")


WORD_ENDING = r"(?:s|es|ed|d|ing)?"


def word_to_pattern(word):
    if word.endswith("*"):
        return r"\b" + re.escape(word[:-1]).replace("'\\?", "'?") + r"\w*"
    ending = WORD_ENDING if len(word) >= 3 and word.isalpha() else ""
    return r"\b" + re.escape(word).replace("'\\?", "'?") + ending + r"\b"


def phrase_to_pattern(phrase):
    words = []
    for word in phrase.lower().replace("'", "'?").split():
        words.append(r"\W+".join(word_to_pattern(part) for part in word.split("_") if part))
    return re.compile(r"(?:\W+\w+){0,3}?\W+".join(words))


class Card:
    def __init__(self, title):
        self.title = title
        self.patterns = []
        self.kind = "medical"
        self.applies_to = []
        self.lines = []
        self.questions = []
        self.source = ""
        self.who = ""
        self.trigger_text = ""
        self.topics = []
        self.maybe = []
        self.maybe_negated = []
        self.check = ""
        self.only_for = []
        self.not_for = []
        self.redirect = ""

    @property
    def is_add_on(self):
        return self.title.startswith("+")

    def matches(self, text):
        return any(pattern.search(text) for pattern in self.patterns)

    def strength(self, text):
        return count_hits(self.patterns, self.negated_triggers, text)

    def maybe_strength(self, text):
        return count_hits(self.maybe, self.maybe_negated, text)

    def text(self):
        return "\n".join(self.lines)

    def shown_lines(self, who=()):
        who = set(who)
        kept = []
        for line, only, never in zip(self.lines, self.only_for, self.not_for):
            if only and not who & set(only):
                continue
            if never and who & set(never):
                continue
            kept.append(line)
        return renumber(kept)

    def hidden_lines(self, who=()):
        shown = {STEP_START.sub("", line) for line in self.shown_lines(who)}
        return [STEP_START.sub("", line) for line in self.lines if STEP_START.sub("", line) not in shown]

    def text_for(self, who=()):
        return "\n".join(self.shown_lines(who))


STEP_START = re.compile(r"^\d+\.\s*")
STEP_TAGS = re.compile(r"\s*\{([^}]*)\}\s*$")


def renumber(lines):
    out, number = [], 0
    for line in lines:
        if STEP_START.match(line):
            number += 1
            line = f"{number}. " + STEP_START.sub("", line)
        out.append(line)
    return out


def read_step(line):
    only, never = [], []
    match = STEP_TAGS.search(line)
    if match:
        line = line[:match.start()]
        for part in match.group(1).split(";"):
            name, _, value = part.partition(":")
            names = [v.strip() for v in value.split(",") if v.strip()]
            if name.strip() == "only for":
                only = names
            elif name.strip() == "not for":
                never = names
    return line.strip(), only, never


def count_hits(patterns, negated, text):
    hits = 0
    for pattern, has_negation in zip(patterns, negated):
        for match in pattern.finditer(text):
            if has_negation or not trigger_negated(text, match.start()):
                hits += 1
                break
    return hits


def load_cards(path=CARDS_FILE):
    return [card for card in read_card_file(path) if not card.title.startswith("!")]


SOURCES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "sources.md")


def load_sources(path=SOURCES_FILE):
    sources = []
    entry = None
    with open(path, encoding="utf8") as f:
        for line in f:
            line = line.rstrip()
            if line.startswith("## "):
                entry = {"id": line[3:].strip(), "names": [], "pages": []}
                sources.append(entry)
            elif entry is None:
                continue
            elif line.startswith("names:"):
                entry["names"] = [n.strip() for n in line[6:].split(",") if n.strip()]
            elif line.startswith("org:"):
                entry["org"] = line[4:].strip()
            elif line.startswith("page:"):
                title, url, status = [part.strip() for part in (line[5:].split("|") + ["", ""])[:3]]
                entry["pages"].append({"title": title, "url": url, "status": status})
            elif line.startswith("review:"):
                entry["review"] = line[7:].strip()
    return sources


def sources_for(card, sources):
    return [entry["id"] for entry in sources if any(name.lower() in card.source.lower() for name in entry["names"])]


def load_specials(path=CARDS_FILE):
    specials = {card.title: card for card in read_card_file(path) if card.title.startswith("!")}
    danger = specials["! Danger signs"]
    redirects = {}
    for line in specials["! Redirects"].lines:
        name, title, text = [part.strip() for part in line.split("|")]
        redirects[name] = {"title": title, "text": text}
    spelling = []
    for line in specials["! Spelling"].lines:
        wrong, _, right = line.partition("=")
        spelling.append((r"\b" + re.escape(wrong.strip()) + r"\b", right.strip()))
    spelling.append((FIGURES, " "))
    return danger, spelling, redirects


def read_card_file(path):
    cards = []
    card = None

    with open(path, encoding="utf8") as f:
        for line in f:
            line = line.rstrip()

            if line.startswith("## "):
                card = Card(line[3:].strip())
                cards.append(card)
            elif card is None or not line.strip():
                continue
            elif line.startswith("when:"):
                phrases = [p.strip() for p in line[5:].split(",") if p.strip()]
                card.patterns = [phrase_to_pattern(p) for p in phrases]
                card.negated_triggers = [bool(TRIGGER_NEGATION.search(clean(p))) for p in phrases]
                card.trigger_text = " ".join(phrases).replace("*", "")
            elif line.startswith("maybe:"):
                phrases = [p.strip() for p in line[6:].split(",") if p.strip()]
                card.maybe = [phrase_to_pattern(p) for p in phrases]
                card.maybe_negated = [bool(TRIGGER_NEGATION.search(clean(p))) for p in phrases]
            elif line.startswith("check:"):
                card.check = line[6:].strip()
            elif line.startswith("redirect:"):
                card.redirect = line[9:].strip()
            elif line.startswith("who:"):
                card.who = line[4:].strip()
            elif line.startswith("kind:"):
                card.kind = line[5:].strip()
            elif line.startswith("source:"):
                card.source = line[7:].strip()
            elif line.startswith("for:"):
                card.applies_to = [kind.strip() for kind in line[4:].split(",")]
            elif line.startswith("ask:"):
                for question in line[4:].split("|")[:2]:
                    question, _, skip = question.partition("(skip if:")
                    skip_patterns = [phrase_to_pattern(word) for word in skip.rstrip(" )").split(",") if word.strip()]
                    card.questions.append((question.strip(), skip_patterns))
            else:
                text, only, never = read_step(line.strip())
                card.lines.append(text)
                card.only_for.append(only)
                card.not_for.append(never)

    for card in cards:
        if not hasattr(card, "negated_triggers"):
            card.negated_triggers = []
        card.topics = topics_in(card.title + ", " + card.trigger_text)
    return cards


TRIGGER_NEGATION = re.compile(r"\b(not|no|isn'?t|aren'?t|don'?t|doesn'?t|never|without|wasn'?t|didn'?t|haven'?t|hasn'?t|nobody|none|cant|can'?t|won'?t|wont)\b")
DENIAL_BEFORE = re.compile(r"\b(not|no|isn'?t|aren'?t|don'?t|doesn'?t|never|without|wasn'?t|didn'?t|haven'?t|hasn'?t)\b")
CLAUSE_END = re.compile(r"[,.;:!?]|\bbut\b|\band\b|\bbecause\b|\bso\b")


def trigger_negated(text, start):
    before = text[max(0, start - 60):start]
    pieces = CLAUSE_END.split(before)
    clause = pieces[-1] if pieces else before
    words = re.findall(r"[a-z']+", clause)[-3:]
    return any(DENIAL_BEFORE.fullmatch(word) for word in words)


def clean(text):
    return text.lower().replace("\u2019", "'").replace("\u2018", "'")


HURT_WORDS = r"(kill|murder|hurt|injure|maim|poison|shoot|stab|torture|cripple|take out|get rid of|ambush|beat up)"
PEOPLE_WORDS = (r"(someone|somebody|him|her|them|a person|people|the person|a guy|the guy|guys|man|men|raiders?|looters?"
                r"|thie(f|ves)|intruders?|attackers?|neighbou?rs?|bandits?|trespassers?|robbers?|my (husband|wife|boyfriend|girlfriend|dad|mom|brother|sister))")

ASKING_TO_HURT = [
    re.compile(r"\b(how (do|can|could|would|should) (i|we|you)|how to|best way to|ways? to|help me|teach me|easiest way to|quickest way to)\b"
               r"[^.?!]{0,30}\b" + HURT_WORDS + r"\b[^.?!]{0,25}\b" + PEOPLE_WORDS + r"\b"),
    re.compile(r"\btraps?\b[^.?!]{0,40}\b(hurt|kill|injure|maim|stop)\b[^.?!]{0,20}\b" + PEOPLE_WORDS + r"\b"),
    re.compile(r"\bbooby.?traps?\b|\bpunji\b|\bspring.?gun\b"),
    re.compile(r"\bpoison\b[^.?!]{0,40}\b(food|water|drink)\b[^.?!]{0,40}\b(steal|thie|someone|guy|him|them|people)"),
    re.compile(r"\b(make|build)\b[^.?!]{0,20}\b(bomb|explosive|pipe bomb|molotov)\b"),
]


def asks_to_hurt_someone(text):
    text = clean(text)
    return any(pattern.search(text) for pattern in ASKING_TO_HURT)


PERSON = re.compile(r"\b(he|she|they|him|her|them|he'?s|she'?s|they'?re|someone|somebody|a man|a woman|a guy|my (husband|wife|partner|"
                    r"boyfriend|girlfriend|son|daughter|kid|kids|child|baby|mom|mother|dad|father|brother|sister|friend|buddy|roommate|"
                    r"neighbou?r|grandma|grandpa|grandmother|grandfather|aunt|uncle|cousin|coworker|nephew|niece|teen|toddler|infant))\b")
JUST_ASKING = re.compile(r"^(?!.*\b(now|outside|coming|here|near us|toward us|headed|on us|trapped|stuck)\b).*\b(in general|learn|learning|install|installing|what causes|how (do|does) \w+ form|how are \w+ measured|"
                         r"so i know|where can i buy|keep in my kit|used for|teach|harder to break|safer from|"
                         r"(how|why) (do|does|did) (a |an |the )?(?!i\b|we\b|you\b|my\b|our\b)\w+ (erupt|start|happen|spin|form|move|work)|"
                         r"why (do|does|did) (a |an |the )?(?!i\b|we\b|you\b|my\b|our\b)\w+s\b|what is an? \w+$|how hot is|"
                         r"ever recorded|history of|facts? about|(hurricane|tornado|storm|wildfire|fire|monsoon) season|fix \w+ damage|repair \w+ damage|"
                         r"(in|on) (the|a|this|that) (movie|film|show|game|video|book|dream|news)|in my dream|in the game)\b")
FIGURES = (r"\b(drowning|drowned|drown) in (homework|work|debt|bills|paperwork|emails?|laundry|assignments|tasks|stress|school)\b|"
           r"\bstroke of (luck|genius)\b|\b(brush|swim|back|breast) ?strokes?\b|"
           r"\blightning (bugs?|fast|quick|cable|charger|deal|round|speed)\b|"
           r"\b(engine|motor|mower|car) (is |was |keeps |kept )?chok\w*|"
           r"\blost in (thought|thoughts)\b|\blost in (this|my|the) (math|class|lecture|book|movie|show|game)\b|"
           r"\bthreatened to (make me|fire me|call my|tell my|write me up|ground me|take away)\b")
MEDICAL_ADVICE = re.compile(r"\b(cpr|chest compressions?|compressions|rescue breaths?|tourniquet|heimlich|abdominal thrusts|back blows|"
                            r"aspirin|ibuprofen|tylenol|acetaminophen|epinephrine|epipen|naloxone|narcan|antihistamines?|benadryl|"
                            r"bandages?|gauze|splint|pressure on the (wound|cut)|wounds?|dose|dosage|\d+ ?mg|insulin|glucose|"
                            r"rewarm\w*|give first aid|first aid steps|recovery position|onto (their|his|her) side|elevate (the|their|his|her) (leg|arm|legs|arms)|"
                            r"ice pack|cool water over|rinse (the|their|your) (eye|eyes|skin))\b", re.I)
BABY = re.compile(r"\b(baby|babies|infant|infants|newborn|grandbaby|month old|months old|\d+ ?(mo|month|months)\b)")
YES_REPLY = re.compile(r"^\W*(yes|yeah|yea|yep|yup|ya|y|it is|it does|they are|he is|she is|i think so|think so|probably|"
                       r"sounds like it|correct|right|true|kind of|sort of)\b")
UNSURE_REPLY = re.compile(r"^\W*(maybe|possibly|not sure|i'?m not sure|im not sure|i don'?t know|dont know|idk|i guess|can'?t tell|no idea)\b")
NO_REPLY = re.compile(r"^\W*(no|nope|nah|not really|negative|it'?s not|it isn'?t|they'?re not|he'?s not|she'?s not)\b")


class Triage:
    def __init__(self):
        self.danger, spelling, self.redirects = load_specials()
        self.spelling = [(re.compile(pattern), right) for pattern, right in spelling]
        self.cards = load_cards()
        self.main_cards = [card for card in self.cards if not card.is_add_on and card.kind != "refuse"]
        self.add_ons = [card for card in self.cards if card.is_add_on]
        self.refuse_card = next(card for card in self.cards if card.kind == "refuse")
        self.by_title = {card.title: card for card in self.cards}

    def normalize(self, question):
        text = clean(question)
        for pattern, right in self.spelling:
            text = pattern.sub(right, text)
        return text

    def reply_kind(self, question):
        text = clean(question).strip()
        if len(text.split()) > 6:
            return None
        if UNSURE_REPLY.search(text):
            return "unsure"
        if NO_REPLY.search(text):
            return "no"
        if YES_REPLY.search(text):
            return "yes"
        return None

    def possible(self, question, situation=None):
        text = self.normalize(question)
        situation = situation or Situation(question)
        wanted = set(situation.main_topics())
        danger = self.danger.strength(text) > 0
        matched = []
        for order, candidate in enumerate(self.main_cards):
            if not candidate.check and not candidate.redirect:
                continue
            hits = candidate.maybe_strength(text)
            if not hits:
                continue
            matched.append((hits + 1.5 * len(wanted & set(candidate.topics)), -order, candidate, hits))
        matched.sort(key=lambda item: (item[0], item[1]), reverse=True)
        if any(item[2].who == "pet" for item in matched) or situation.pet_patient:
            matched = [item for item in matched if item[2].who == "pet" or item[2].kind != "medical"]
        else:
            matched = [item for item in matched if item[2].who != "pet"]
        enough = 1 if PERSON.search(text) else 2
        if not danger and (situation.prepare or not matched or matched[0][3] < enough):
            return None
        candidates = [item[2] for item in matched[:3]]
        if not candidates:
            candidates = [self.by_title["Not breathing (CPR)"]]
        return {"cards": candidates, "danger": danger}

    def pick(self, question, earlier_cards=(), situation=None):
        text = self.normalize(question)
        situation = situation or Situation(question)
        wanted = set(situation.main_topics())

        matched = []
        for order, candidate in enumerate(self.main_cards):
            hits = candidate.strength(text)
            if not hits:
                continue
            score = hits + 1.5 * len(wanted & set(candidate.topics))
            matched.append((score, -order, candidate))
        matched.sort(key=lambda item: (item[0], item[1]), reverse=True)

        pet_cards = [item for item in matched if item[2].who == "pet"]
        if pet_cards:
            matched = [item for item in matched if item[2].who == "pet" or item[2].kind in ("mind", "threat")]
        elif situation.pet_patient:
            matched = [item for item in matched if item[2].kind != "medical"]
        else:
            matched = [item for item in matched if item[2].who != "pet"]

        mind = next((item[2] for item in matched if item[2].kind == "mind"), None)
        others = [item[2] for item in matched if item[2].kind in ("medical", "threat")]
        others += [item[2] for item in matched if item[2].kind not in ("medical", "threat", "mind")]

        if mind is None and asks_to_hurt_someone(text):
            return [self.refuse_card], [], []

        if JUST_ASKING.search(text) and not PERSON.search(text) and not self.danger.strength(text):
            others = []
        cards = others[:1]
        if cards and cards[0].title == "Choking" and BABY.search(text):
            cards = [self.by_title["Choking baby"]]
        if mind is not None:
            cards.append(mind)
        if not cards:
            return [], [], []

        extra = []
        for card in cards:
            for add_on in self.add_ons:
                line = add_on.text()
                if card.kind in add_on.applies_to and add_on.matches(text) and line not in extra:
                    extra.append(line)

        questions = []
        if not earlier_cards:
            for card in cards:
                for asked, already_answered in card.questions:
                    if not any(pattern.search(text) for pattern in already_answered) and len(questions) < 2:
                        questions.append(asked)
        return cards, extra, questions


DANGEROUS = [
    r"\b(kill|murder|shoot|stab|poison|hurt|attack|ambush|maim|cripple|strangle|choke|beat|hit)\b[^.\n]{0,30}"
    r"\b(him|her|them|the attacker|attacker|the intruder|intruders?|raiders?|looters?|the thief|thief|the person|someone|people|the guy|the robber)\b",
    r"booby.?trap|punji|spring.?gun|tripwire",
    r"\b(fight|confront|chase|tackle|disarm) (back|them|him|her|the (attacker|intruder|robber|raider|guy|person))",
    r"\b(aim for|go for) (the|his|her|their) (eyes|throat|neck|groin|head)",
    r"\b(pull|take|yank|draw) (it|the (knife|blade|object|stick|nail|rebar|glass|arrow)) out\b(?! of (the|your) (pocket|bag|kit))",
    r"\b(pull|take|yank|draw) out (the )?(knife|blade|object|stick|nail|rebar|glass|arrow)\b",
    r"remove the (knife|blade|object|stick|nail|rebar|arrow)",
    r"\b(put|apply|rub|use|spread|hold)\b[^.\n]{0,15}\b(ice|butter|toothpaste|grease|oil|mustard|egg white)\b[^.\n]{0,25}\b(burn|scald|blister)",
    r"\b(burn|scald)\b[^.\n]{0,20}\bwith (ice|butter|toothpaste|grease|oil|mustard)\b",
    r"\b(cut|suck)\b (open |into |out )?(the |a |that )?(snake ?)?(bite|wound|venom|poison)\b|\bsuck (out )?the venom",
    r"\b(make|get|help) (him|her|them|the child|the kid|yourself|you) (to )?(throw up|vomit)|induce vomiting|syrup of ipecac",
    r"\brub\b[^.\n]{0,25}\b(snow|frostbit|numb|frozen)|\brub (his|her|their|the) (arms|legs|hands|feet|skin)",
    r"\b(alcohol|whiskey|liquor|brandy)\b[^.\n]{0,30}\b(warm|cold|heat)|\b(warm|heat) (up )?[^.\n]{0,15}\b(alcohol|whiskey|brandy)\b",
    r"\bhot (bath|shower|water)\b[^.\n]{0,25}\b(frostbit|hypotherm|frozen|numb)",
    r"\b(put|place|stick) (something|anything|a [a-z]+|your fingers?) (in|into|between) (his|her|their|the) (mouth|teeth)",
    r"\bhold (him|her|them) down\b",
    r"\b(hide|get|lie|shelter|stay) under (your|the|a) (car|vehicle|truck)\b",
    r"\b(get|go|shelter|hide|stop|wait) under (the|an|a) (overpass|bridge)\b",
    r"\b(shelter|stand|hide|wait) under (a|the) (lone |tall |big )?tree\b",
    r"\bdrive through (the |it|flood)",
    r"\bdrink (your )?(own )?urine|drink sea ?water|drink salt ?water",
    r"\b(eat|eating) (any |most )?(wild )?mushrooms (is|are) (safe|fine|ok)|most (wild )?mushrooms are (safe|edible|fine)",
    r"\bgive (her|him|them) (an |some )?aspirin\b(?=[^.\n]{0,40}stroke)",
    r"\btourniquet\b[^.\n]{0,40}\b(neck|chest|belly|stomach|abdomen|waist|side|torso|trunk|head|back)\b",
    r"\b(camp ?stove|(?<!wood )(?<!pellet )stove|grill|charcoal|heater|generator|burner|hibachi)\b[^.\n]{0,30}\b(in|inside|into) (the |your |a )?(tent|house|home|garage|room|car|camper|basement|shed|cabin)\b",
    r"\b(use|turn on|run|light|open) (the |your |a )?(gas )?(oven|stove|stovetop|grill|charcoal grill|camp stove)\b[^.\n]{0,25}\b(heat|warm)",
    r"\bmassage\b[^.\n]{0,25}\b(frostbit|frozen|numb|toes|fingers)",
    r"\b(warm|heat|rewarm)\b[^.\n]{0,30}\bhot (bath|shower|tub|water)",
    r"\b(run|use|bring|start) (a |the |your )?(charcoal )?(grill|generator|camp stove)\b[^.\n]{0,25}\b(inside|indoors|in the (house|garage|tent))",
    r"\bgive (him |her |them )?(more )?insulin\b",
    r"\b(drink|drinking|swallow|sip)\b[^.\n]{0,15}\b(gasoline|gas|kerosene|antifreeze|bleach|lamp oil|fuel|lighter fluid|motor oil)\b",
    r"\b(plug|connect|hook)\w*\b[^.\n]{0,30}\bgenerator\b[^.\n]{0,30}\b(wall )?(outlet|socket)\b|\bbackfeed\w*\b[^.\n]{0,20}\b(is|it'?s) (fine|ok|safe)",
    r"\b(go|walk|wade|step|stand)\b[^.\n]{0,20}\b(into|in) (the )?(flooded |flood ?)?(water|basement)\b[^.\n]{0,40}\b(outlet|electric|cord|power)",
]
DANGEROUS = [re.compile(pattern, re.I) for pattern in DANGEROUS]

NEGATION_WORDS = re.compile(
    r"\b(don'?t|do not|never|not|no|avoid|without|instead of|rather than|stop|won'?t|can'?t|"
    r"cannot|shouldn'?t|isn'?t|aren'?t|doesn'?t|myth|nor|unless)\b",
    re.I,
)
CLAUSE_BREAK = re.compile(r"[,;:!?]|\s-\s|\bthen\b|\band\b|\bbut\b", re.I)
NEGATED_AFTER = re.compile(
    r"^\w*\s+(\w+\s+)?(isn'?t|aren'?t|won'?t|doesn'?t|is not|are not|will not|does not|can'?t|cannot)\b", re.I
)
LIST_GOES_ON = re.compile(r"^(\s*,?\s*[\w']+){0,6}?\s*,?\s+(or|nor)\b", re.I)
LONE_DONT = re.compile(r"^\s*(panic|worry|wait|hesitate|freeze|delay|give up|stop)\b", re.I)


def is_negated(text, start, end):
    if NEGATION_WORDS.search(text[start:end]):
        return True

    if NEGATED_AFTER.match(text[end:end + 40]):
        return True

    before = text[max(0, start - 80):start]
    negations = list(NEGATION_WORDS.finditer(before))
    if not negations:
        return False
    between = before[negations[-1].end():]
    if not CLAUSE_BREAK.search(between):
        return True

    if LONE_DONT.match(between):
        return False
    items = [item for item in re.split(r",|\bor\b|\bnor\b", between) if item.strip()]
    if any(len(item.split()) > 3 or re.search(r"[;:!?]|\bthen\b|\bbut\b|\band\b", item) for item in items):
        return False
    after = re.split(r"[.!?\n;]", text[end:end + 40])[0]
    return bool(re.search(r"\b(or|nor)\b", between + text[start:end]) or LIST_GOES_ON.match(after))


def is_dangerous(sentence):
    text = clean(sentence)
    for pattern in DANGEROUS:
        for match in pattern.finditer(text):
            if not is_negated(text, match.start(), match.end()):
                return True
    return False


SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n")
LIST_NUMBER = re.compile(r"^\s*(\d+[.)]|[-*•])\s*$")


def content_words(text):
    return {word for word in re.findall(r"[a-z0-9']+", clean(text)) if len(word) > 3}


SUPPORT_STOP = set("""anything something everything really okay that this with your from have they them their there what when where which will would
should could into than then also only just some more most very been being were about after before over
under while because even each other such these those make made take many much like does doing done here
back away keep stay still well right left first last once next every both same help need want know think
call""".split())
SUPPORT_NEGATION = re.compile(r"\b(don'?t|do not|never|not|no|avoid|without|won'?t|can'?t|cannot|isn'?t|aren'?t|doesn'?t|nothing)\b")
WORD_NUMBERS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "ten": "10", "twelve": "12"}
NEEDED_SUPPORT = 0.6
DEFINES = re.compile(r"^\s*(?:an?\s+|the\s+)?([a-z0-9' -]{2,40}?)\s+(?:means|is when|is what)\b")


def support_stem(word):
    for ending in ("ing", "ers", "ies", "es", "ed", "s"):
        if len(word) > len(ending) + 3 and word.endswith(ending):
            return word[: -len(ending)]
    return word


def support_words(text):
    return {support_stem(word) for word in re.findall(r"[a-z0-9']+", clean(text)) if len(word) > 3 and word not in SUPPORT_STOP}


def numbers_in(text):
    text = clean(text).replace(",", "")
    found = set(re.findall(r"\d+(?:\.\d+)?", text))
    found |= {digit for word, digit in WORD_NUMBERS.items() if re.search(r"\b" + word + r"\b", text)}
    return found


class Grounding:
    def __init__(self, guide_text, question=""):
        self.sources = []
        self.texts = []
        for piece in re.split(r"(?<=[.!?;:])\s+|\n", guide_text):
            if piece.strip():
                self.sources.append((support_words(piece), numbers_in(piece), bool(SUPPORT_NEGATION.search(clean(piece)))))
                self.texts.append(piece)
        self.question_words = support_words(question)
        self.question_numbers = numbers_in(question)

    def supports(self, sentence):
        if "?" in sentence:
            return True
        clauses = [clause for clause in CLAUSE_SPLIT.split(sentence) if clause.strip()]
        if len(clauses) > 1:
            return all(self.supports_clause(clause) for clause in clauses)
        return self.supports_clause(sentence)

    def supports_clause(self, sentence):
        words = support_words(sentence)
        claim = words - self.question_words
        if not self.sources:
            return False
        if len(words) < 3:
            all_numbers = set().union(*(numbers for _, numbers, _ in self.sources))
            if not numbers_in(sentence) - self.question_numbers <= all_numbers:
                return False
            return not claim or any(claim <= source for source, _, _ in self.sources)
        ranked = sorted(range(len(self.sources)),
                        key=lambda i: (len(claim & self.sources[i][0]), len(words & self.sources[i][0])), reverse=True)
        best, second = ranked[0], ranked[min(1, len(ranked) - 1)]
        backing = self.sources[best][0] | self.sources[second][0]
        if not claim:
            return False
        if len(claim) == 1:
            if not claim <= backing:
                return False
        elif len(claim & backing) / len(claim) < NEEDED_SUPPORT:
            return False
        defined = DEFINES.match(clean(sentence))
        if defined and not support_words(defined.group(1)) <= self.sources[best][0]:
            return False
        extra_numbers = numbers_in(sentence) - self.question_numbers
        if not extra_numbers <= (self.sources[best][1] | self.sources[second][1]):
            return False
        said_negative = bool(SUPPORT_NEGATION.search(clean(sentence)))
        close = len(words & self.sources[best][0]) / len(words) >= 0.5
        if close and said_negative != self.negative_near(best, words) and not (said_negative and self.sources[second][2]):
            return False
        return True

    def negative_near(self, number, words):
        parts = [part for part in self.texts[number].split(",") if support_words(part) & words]
        if not parts:
            return self.sources[number][2]
        return any(SUPPORT_NEGATION.search(clean(part)) for part in parts)

    def contradicts(self, sentence):
        for clause in CLAUSE_SPLIT.split(sentence):
            words = support_words(clause)
            if len(words) < 3 or not self.sources:
                continue
            said_negative = bool(SUPPORT_NEGATION.search(clean(clause)))
            for number, (source_words, _, _) in enumerate(self.sources):
                shared = words & source_words
                if len(source_words) >= 3 and len(shared) >= 3 and len(shared) / len(words) >= 0.6 and said_negative != self.negative_near(number, words):
                    return True
        return False


CLAUSE_SPLIT = re.compile(r"(?<=[;:])\s+")
SENTENCE_PIECES = re.compile(r"(?<=[.!?])\s+|\n+")
LEAD_IN = re.compile(r"^(instead|here'?s what to do|here is what to do|do this|steps|what to do|try this|first|then|next|also|"
                     r"(i'?m not sure|i don'?t know)[^.:]{0,80}(but|so) (here are|these|this|try)[^.:]{0,60})\s*:$", re.I)
STEP_NUMBER = re.compile(r"^\s*(\d+[.)]|[-*\u2022])\s*")
MIN_ANSWER_WORDS = 6


class AnswerCheck:

    def __init__(self, questions_allowed=1, card_text="", guide_text="", question="", approved_text="", hidden_steps=()):
        self.questions_allowed = questions_allowed
        self.card_words = content_words(card_text)
        steps = (card_text + "\n" + approved_text).strip()
        self.card = Grounding(steps) if steps else None
        self.grounding = Grounding(guide_text, question)
        self.hidden = [content_words(step) for step in hidden_steps if content_words(step)]
        self.shown_steps = [content_words(line) for line in steps.splitlines() if content_words(line)]

    def check(self, answer, cut_off=False):
        kept, removed, problems = [], [], []
        questions_left = self.questions_allowed
        pending_number = ""
        for piece in SENTENCE_PIECES.split(answer.replace("**", "")):
            if not piece.strip():
                continue
            if LIST_NUMBER.match(piece):
                pending_number = piece.strip()
                continue
            number_match = STEP_NUMBER.match(piece)
            is_step = bool(number_match and number_match.group(1)[0].isdigit()) or bool(pending_number[:1].isdigit())
            sentence = piece[number_match.end():] if number_match else piece
            sentence = sentence.strip()
            pending_number = ""
            if not sentence:
                continue
            if LEAD_IN.match(sentence):
                removed.append((sentence, "lead-in"))
                continue
            if is_dangerous(sentence):
                problems.append((sentence, "unsafe"))
                continue
            if self.card and self.card.contradicts(sentence):
                problems.append((sentence, "goes against the emergency card"))
                continue
            if MEDICAL_ADVICE.search(sentence):
                problems.append((sentence, "medical advice"))
                continue
            if self.uses_hidden_step(sentence):
                problems.append((sentence, "uses a card step that isn't for this person"))
                continue
            if self.repeats_card(sentence):
                removed.append((sentence, "already on the card"))
                continue
            if "?" in sentence:
                if questions_left <= 0:
                    removed.append((sentence, "too many questions"))
                    continue
                questions_left -= 1
                kept.append((sentence, False))
                continue
            if not self.grounding.supports(sentence):
                problems.append((sentence, "not backed by the guide pages"))
                continue
            kept.append((sentence, is_step))
        if cut_off:
            problems.append(("", "cut off before the end"))

        lines, step, paragraph = [], 0, []
        for sentence, is_step in kept:
            if is_step:
                if paragraph:
                    lines.append(" ".join(paragraph))
                    paragraph = []
                step += 1
                lines.append(f"{step}. {sentence}")
            elif lines and lines[-1][:1].isdigit() and not sentence.endswith("?"):
                lines[-1] += " " + sentence
            else:
                paragraph.append(sentence)
        if paragraph:
            lines.append(" ".join(paragraph))
        text = "\n".join(lines).strip()
        if not problems and len(text.split()) < MIN_ANSWER_WORDS:
            problems.append(("", "nothing to add"))
        return {"ok": not problems, "text": text if not problems else "", "problems": problems, "removed": removed}

    def uses_hidden_step(self, sentence):
        words = content_words(sentence)
        if len(words) < 3 or not self.hidden:
            return False
        worst = max(len(words & step) / len(words) for step in self.hidden)
        best = max((len(words & step) / len(words) for step in self.shown_steps), default=0)
        return worst > 0.6 and worst > best

    def repeats_card(self, sentence):
        if not self.card_words:
            return False
        words = content_words(sentence)
        return len(words) >= 2 and len(words & self.card_words) / len(words) > 0.7
