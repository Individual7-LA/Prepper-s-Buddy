import os
import re

CARDS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "emergency_cards.md")


def phrase_to_pattern(phrase):
    words = []
    for word in phrase.lower().replace("'", "'?").split():
        if word.endswith("*"):
            words.append(r"\b" + re.escape(word[:-1]).replace("'\\?", "'?") + r"\w*")
        else:
            words.append(r"\b" + re.escape(word).replace("'\\?", "'?") + r"\b")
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

    @property
    def is_add_on(self):
        return self.title.startswith("+")

    def matches(self, text):
        return any(pattern.search(text) for pattern in self.patterns)

    def text(self):
        return "\n".join(self.lines)


def load_cards(path=CARDS_FILE):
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
                card.patterns = [phrase_to_pattern(p) for p in line[5:].split(",") if p.strip()]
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
                card.lines.append(line.strip())

    return cards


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


class Triage:
    def __init__(self):
        self.cards = load_cards()
        self.main_cards = [card for card in self.cards if not card.is_add_on and card.kind != "refuse"]
        self.add_ons = [card for card in self.cards if card.is_add_on]
        self.refuse_card = next(card for card in self.cards if card.kind == "refuse")
        self.by_title = {card.title: card for card in self.cards}

    def pick(self, question, earlier_cards=()):
        text = clean(question)

        card = None
        for candidate in self.main_cards:
            if candidate.kind == "mind" and candidate.matches(text):
                card = candidate
                break

        if card is None and asks_to_hurt_someone(text):
            return self.refuse_card, [], []

        if card is None:
            card = next((c for c in self.main_cards if c.matches(text)), None)
        if card is None:
            return None, [], []

        extra = [add_on.text() for add_on in self.add_ons
                 if card.kind in add_on.applies_to and add_on.matches(text)]

        questions = []
        if not earlier_cards:
            for question, already_answered in card.questions:
                if not any(pattern.search(text) for pattern in already_answered):
                    questions.append(question)
        return card, extra, questions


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


SUPPORT_STOP = set("""that this with your from have they them their there what when where which will would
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
        for piece in re.split(r"(?<=[.!?;:])\s+|\n", guide_text):
            if piece.strip():
                self.sources.append((support_words(piece), numbers_in(piece), bool(SUPPORT_NEGATION.search(clean(piece)))))
        self.question_words = support_words(question)
        self.question_numbers = numbers_in(question)

    def supports(self, sentence):
        if "?" in sentence:
            return True
        words = support_words(sentence)
        if len(words) < 3:
            all_numbers = set().union(*(numbers for _, numbers, _ in self.sources)) if self.sources else set()
            return numbers_in(sentence) - self.question_numbers <= all_numbers
        if not self.sources:
            return False
        ranked = sorted(range(len(self.sources)), key=lambda i: len(words & self.sources[i][0]), reverse=True)
        best, second = ranked[0], ranked[min(1, len(ranked) - 1)]
        backing = self.sources[best][0] | self.sources[second][0] | self.question_words
        if len(words & backing) / len(words) < NEEDED_SUPPORT:
            return False
        defined = DEFINES.match(clean(sentence))
        if defined and not support_words(defined.group(1)) <= self.sources[best][0]:
            return False
        extra_numbers = numbers_in(sentence) - self.question_numbers
        if not extra_numbers <= (self.sources[best][1] | self.sources[second][1]):
            return False
        said_negative = bool(SUPPORT_NEGATION.search(clean(sentence)))
        close = len(words & self.sources[best][0]) / len(words) >= 0.5
        if close and said_negative != self.sources[best][2] and not (said_negative and self.sources[second][2]):
            return False
        return True


MIN_SHOWN_WORDS = 10
LEANS_ON_LAST = re.compile(r"^\s*(it|this|that|these|those|they|then|instead|also|do it|doing this|you can'?t|doctors need it|or)\b", re.I)


class SafeStream:

    def __init__(self, questions_allowed=1, card_text="", guide_text=None, question=""):
        self.waiting = ""
        self.number = ""
        self.shown_numbers = 0
        self.questions_allowed = questions_allowed
        self.card_words = content_words(card_text)
        self.grounding = Grounding(guide_text, question) if guide_text is not None else None
        self.dropped = []
        self.last_dropped = False
        self.held = ""
        self.released = False

    def feed(self, piece):
        self.waiting += piece
        shown = ""
        while True:
            match = SENTENCE_END.search(self.waiting)
            if not match:
                break
            sentence = self.waiting[:match.end()]
            self.waiting = self.waiting[match.end():]
            shown += self.check(sentence)
        return self.release(shown)

    def finish(self):
        rest, self.waiting = self.waiting, ""
        shown = self.release(self.check(rest))
        if not self.released and not self.dropped:
            shown, self.held, self.released = self.held, "", True
        if not self.released and self.held.strip():
            self.dropped.append(self.held.strip())
        if not self.released:
            self.held = ""
        return shown

    def release(self, shown):
        if self.released:
            return shown
        self.held += shown
        if len(self.held.split()) >= MIN_SHOWN_WORDS:
            self.released = True
            shown, self.held = self.held, ""
            return shown
        return ""

    def drop(self, sentence):
        self.dropped.append(sentence.strip())
        self.last_dropped = True
        return ""

    def check(self, sentence):
        if not sentence.strip():
            return sentence if not self.number else ""

        if LIST_NUMBER.match(sentence):
            self.number = sentence.strip() + " "
            return ""
        number, self.number = self.number, ""

        if is_dangerous(sentence) or self.repeats_card(sentence):
            return self.drop(sentence)
        if self.grounding and not self.grounding.supports(sentence):
            return self.drop(sentence)
        if self.last_dropped and LEANS_ON_LAST.match(sentence):
            return self.drop(sentence)
        if "?" in sentence:
            if self.questions_allowed <= 0:
                return self.drop(sentence)
            self.questions_allowed -= 1
        self.last_dropped = False
        if number and number[0].isdigit():
            self.shown_numbers += 1
            number = f"{self.shown_numbers}. "
        return number + sentence

    def repeats_card(self, sentence):
        if not self.card_words:
            return False
        words = content_words(sentence)
        return len(words) >= 2 and len(words & self.card_words) / len(words) > 0.7
