import gzip, hashlib, json, math, os, re, subprocess, sys, threading, time, urllib.request
from collections import Counter, defaultdict

from amounts import work_out
from emergency import AnswerCheck, Triage, clean as clean_text
from situation import Situation, is_follow_up, topics_in, who_in, PREPARE

SYSTEM_PROMPT = (
    "You are Prepper's Buddy, an offline emergency and survival helper. "
    "Answer from the guide notes, which come from Ready.gov, FEMA, the CDC, the National Weather Service "
    "and the Red Cross. Put the most important step first and be specific. Say when to call 911. "
    "Never give advice that hurts anyone. "
    "When the notes have an emergency card's steps, only reword those steps and add no new ones. "
    "This app only covers disasters. Never give medical or first-aid advice: if someone is hurt or sick, say to call 911."
)


STOP_WORDS = set("""
    a an the and or of to in on at for is are be i my me we you it this that
    with how do does what can if all out from by as when where should get
    year years old
""".split())

RELATED_WORDS = {
    "baby": "child kids infant",
    "raiders": "looters bandits gangs threat security avoid",
    "raider": "looters bandits threat",
    "looters": "raiders looting security",
    "gas": "fuel gasoline",
    "power": "electricity outage blackout",
    "outta": "out",
    "town": "travel walk route",
    "car": "vehicle",
    "hurt": "injury wound bleeding",
    "cut": "wound bleeding",
    "drink": "water",
    "thirsty": "water dehydration",
    "cold": "hypothermia warm",
    "hot": "heat",
    "freezing": "cold warm hypothermia heat",
    "spoil": "preserve fridge keep",
    "spoiling": "preserve fridge keep",
    "lighter": "fire matches",
    "north": "compass direction",
    "lost": "navigation",
    "hide": "concealment avoid",
    "bitten": "bite",
    "safe": "safety security",
    "eat": "food",
    "hungry": "food",
    "radio": "communication",
    "phone": "communication battery",
    "tornado": "twister storm shelter basement",
    "mushrooms": "mushroom fungus forage",
    "mushroom": "fungus forage",
    "berries": "berry forage",
    "forage": "wild food edible",
    "wild": "forage edible",
    "food": "forage edible",
    "wet": "damp rain",
    "night": "shelter cold",
    "outside": "shelter outdoors",
    "woods": "outdoors shelter",
    "shelter": "lean debris",
    "flooded": "flood",
    "flooding": "flood",
    "earthquake": "quake shaking",
    "lightning": "thunder storm",
    "blizzard": "snow cold winter car",
    "stuck": "stranded",
    "plants": "edible forage wild",
    "plant": "edible forage",
    "forest": "wild outdoors woods",
    "snow": "melt winter cold",
    "break": "security lock burglar",
    "fish": "fishing food",
    "tent": "shelter cold night",
}


def split_words(text):
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [word for word in words if word not in STOP_WORDS and len(word) > 1]


def stem(word):
    for ending in ("ing", "ers", "ies", "es", "ed", "s"):
        if len(word) > len(ending) + 3 and word.endswith(ending):
            return word[: -len(ending)]
    return word


QUESTION_WEIGHT = 0.7
ANSWER_COVERAGE = 0.5
RELATED_COVERAGE = 0.3
NO_TOPIC_ANSWER = 0.8
NO_TOPIC_RELATED = 0.65

GENERIC_WORDS = set("""
    coming huge bad worse worst real sure okay fine quick quickly fast asap tips tip advice ideas idea
    need needs help best way much many long time people thing things really please know like going good tell use
    ok okay right now today tonight just there here some any still also would could should will can size kind type
    want wanna gonna got have has had am was were did doing done make made say said think lot lots bit very big small
    little more less much most someone something anyone anything everyone everything us our your his her their them
    they he she its im ive dont cant wont whats thats theres hey hi hello thanks thank yes no maybe sure which who why
    one two three four five six seven eight nine ten first next last other another same different new old
""".split())


class SearchIndex:

    def __init__(self, passages):
        self.passages = passages
        self.word_to_passages = defaultdict(list)
        self.passage_lengths = []

        for number, passage in enumerate(passages):
            full_text = passage["t"] + " " + passage.get("k", "") * 2 + " " + passage["x"]
            word_counts = Counter(stem(word) for word in split_words(full_text))

            for word, count in word_counts.items():
                self.word_to_passages[word].append((number, count))

            self.passage_lengths.append(sum(word_counts.values()))

        self.page_topics = []
        self.page_who = []
        self.page_vocab = []
        self.page_prepare = []
        for number, passage in enumerate(passages):
            about = passage["t"] + ", " + passage.get("k", "") + ", " + ", ".join(passage.get("q") or [])
            about = about.replace("*", "")
            self.page_topics.append(set(topics_in(about)))
            self.page_who.append(set(who_in(passage["t"] + ", " + passage.get("k", ""))))
            self.page_prepare.append(bool(PREPARE.search(clean_text(passage["t"] + " " + " ".join(passage.get("q") or [])))))
            full = passage["t"] + " " + passage.get("k", "") + " " + " ".join(passage.get("q") or []) + " " + passage["x"]
            self.page_vocab.append({stem(word) for word in split_words(full)})

        self.count = len(passages)
        self.average_length = sum(self.passage_lengths) / max(1, self.count)

        self.word_to_questions = defaultdict(list)
        self.question_lengths = []
        self.question_owner = []
        for number, passage in enumerate(passages):
            keys = passage.get("q", []) + [phrase for phrase in passage.get("k", "").split(",") if phrase.strip()]
            for asked in keys:
                word_counts = Counter(stem(word) for word in split_words(asked))
                for word, count in word_counts.items():
                    self.word_to_questions[word].append((len(self.question_owner), count))
                self.question_lengths.append(sum(word_counts.values()))
                self.question_owner.append(number)
        self.question_count = len(self.question_owner)
        self.average_question_length = sum(self.question_lengths) / max(1, self.question_count)

    def rarity(self, word):
        matches = self.word_to_passages.get(word)
        found = len(matches) if matches else 0
        return math.log(1 + (self.count - found + 0.5) / (found + 0.5))

    def search(self, question, how_many=5, situation=None):
        question_words = split_words(question)

        search_terms = Counter(stem(word) for word in question_words)
        if situation is not None and situation.temperature_f is not None:
            if situation.temperature_f <= 40:
                for word in ("cold", "warm", "freezing"):
                    search_terms[stem(word)] += 1.0
            elif situation.temperature_f >= 90:
                for word in ("heat", "hot", "cool"):
                    search_terms[stem(word)] += 1.0
        for word in question_words:
            if word in RELATED_WORDS:
                for related in RELATED_WORDS[word].split():
                    search_terms[stem(related)] += 0.5

        scores = defaultdict(float)

        for word, weight in search_terms.items():
            matches = self.word_to_passages.get(word)
            if not matches:
                continue

            rarity = math.log(1 + (self.count - len(matches) + 0.5) / (len(matches) + 0.5))

            for number, times in matches:
                length_ratio = self.passage_lengths[number] / self.average_length
                scores[number] += weight * rarity * times * 2.2 / (times + 1.2 * (0.25 + 0.75 * length_ratio))

        question_scores = defaultdict(float)
        for word, weight in search_terms.items():
            matches = self.word_to_questions.get(word)
            if not matches:
                continue
            rarity = math.log(1 + (self.question_count - len(matches) + 0.5) / (len(matches) + 0.5))
            for number, times in matches:
                length_ratio = self.question_lengths[number] / self.average_question_length
                question_scores[number] += weight * rarity * times * 2.2 / (times + 1.2 * (0.25 + 0.75 * length_ratio))
        best_question = {}
        for number, score in question_scores.items():
            owner = self.question_owner[number]
            best_question[owner] = max(best_question.get(owner, 0.0), score)
        for owner, score in best_question.items():
            scores[owner] += QUESTION_WEIGHT * score

        for number in scores:
            if self.passages[number]["s"] == "note":
                scores[number] *= 1.6

        if situation is not None:
            wanted = set(situation.main_topics())
            for number in scores:
                page = self.page_topics[number]
                if wanted:
                    shared = len(wanted & page)
                    if shared:
                        scores[number] *= 1 + 0.8 * min(shared, 3)
                    elif page:
                        scores[number] *= 0.35
                if situation.pet_patient != ("pet" in self.page_who[number]):
                    scores[number] *= 0.4
                if situation.prepare and self.page_prepare[number]:
                    scores[number] *= 1.2

        best = sorted(scores, key=scores.get, reverse=True)[:how_many]
        return [(scores[number], self.passages[number], number) for number in best]

    def relevance(self, question, results, situation):
        order = {"none": 0, "related": 1, "answer": 2}
        top = results[0][0] if results else 0
        judged = []
        for score, passage, number in results[:3]:
            if score < 0.5 * top:
                break
            level, coverage = self.page_relevance(question, number, situation)
            judged.append((level, coverage, number))
        if not judged:
            return "none", 0.0, None
        best_level = max(order[level] for level, _, _ in judged)
        return next(item for item in judged if order[item[0]] == best_level)

    def page_relevance(self, question, number, situation):
        words = [word for word in split_words(question) if word not in GENERIC_WORDS]
        weights = {}
        for word in words:
            weights[stem(word)] = (self.rarity(stem(word)), word)
        wanted = set(situation.main_topics())
        wanted.discard("car")
        shared = wanted & self.page_topics[number]
        if not weights:
            return ("answer" if shared else "none"), 0.0
        vocab = self.page_vocab[number]
        explained = set()
        for topic in shared:
            for span in situation.spans.get(topic, []):
                explained |= {stem(word) for word in split_words(span)}
        total = covered = 0.0
        for term, (weight, word) in weights.items():
            total += weight
            if term in vocab or term in explained:
                covered += weight
            elif any(stem(related) in vocab for related in RELATED_WORDS.get(word, "").split()):
                covered += 0.5 * weight
        coverage = covered / total
        if wanted:
            if shared == wanted and coverage >= RELATED_COVERAGE:
                return "answer", coverage
            if shared and coverage >= ANSWER_COVERAGE:
                return "answer", coverage
            if shared or coverage >= ANSWER_COVERAGE:
                return "related", coverage
            return "none", coverage
        if coverage >= NO_TOPIC_ANSWER and len(weights) >= 2:
            return "answer", coverage
        if coverage >= NO_TOPIC_RELATED:
            return "related", coverage
        return "none", coverage


def build_notes(results, situation=None, index=None):
    picked = []
    words_used = 0
    best_score = results[0][0] if results else 0
    wanted = set(situation.main_topics()) if situation is not None else set()
    covered = set()

    for score, passage, number in results[:6]:
        if len(picked) >= 3:
            break
        page_topics = index.page_topics[number] if index is not None else set()
        new_topics = (wanted & page_topics) - covered
        if picked and score < 0.75 * best_score and not (new_topics and score >= 0.4 * best_score):
            continue
        if not picked or score >= 0.75 * best_score or new_topics:
            text = " ".join(passage["x"].split()[:200])
            text_words = len(text.split())
            if picked and words_used + text_words > 320:
                continue
            picked.append((f"[{passage['t']}]\n{text}", f"[{passage['t']}]\n{passage['x']}"))
            words_used += text_words
            covered |= page_topics
    return picked


def same_subject_first(results, card_title):
    subject = {stem(word) for word in split_words(card_title)}
    best_score = results[0][0] if results else 0
    for number, item in enumerate(results):
        score, passage = item[0], item[1]
        if score < 0.75 * best_score:
            break
        about = passage["t"] + " " + " ".join(passage.get("q") or []) + " " + (passage.get("k") or "")
        if subject & {stem(word) for word in split_words(about)}:
            return [results[number]] + results[:number] + results[number + 1:]
    return results


CONTEXT_TOKENS = 2048
ANSWER_TOKENS = 320
PROMPT_ROOM = CONTEXT_TOKENS - ANSWER_TOKENS - 16


def estimate_tokens(text):
    return len(text.encode("utf8")) * 10 // 28 + 4


def build_messages(question, pages, history=(), card_notes=None, math_note=None, on_screen=None):
    required = [note for note in (card_notes, math_note) if note]
    ending = ""
    if on_screen:
        ending += f"\n\nAlready on screen: {on_screen}"
    ending += f"\n\nQuestion: {question}"

    used = estimate_tokens(SYSTEM_PROMPT) + estimate_tokens("Guide notes:\n" + "\n\n".join(required) + ending) + 8
    budget = {"room": PROMPT_ROOM, "required": used, "pages_kept": 0, "pages_dropped": 0, "turns_kept": 0, "turns_dropped": 0, "kept": []}
    if used > PROMPT_ROOM:
        budget["too_long"] = True
        return None, budget

    notes = list(required)
    for number, page in enumerate(pages):
        cost = estimate_tokens(page) + 2
        if used + cost <= PROMPT_ROOM:
            notes.append(page)
            used += cost
            budget["pages_kept"] += 1
            budget["kept"].append(number)
        else:
            budget["pages_dropped"] += 1

    turns = []
    for turn in reversed(list(history)[-3:]):
        answer = " ".join((turn.get("a") or "").split()[:80]) or "OK."
        asked = turn.get("q", "")[:300]
        cost = estimate_tokens(asked) + estimate_tokens(answer) + 10
        if used + cost <= PROMPT_ROOM:
            turns.insert(0, (asked, answer))
            used += cost
            budget["turns_kept"] += 1
        else:
            budget["turns_dropped"] += 1

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for asked, answer in turns:
        messages.append({"role": "user", "content": asked})
        messages.append({"role": "assistant", "content": answer})
    messages.append({"role": "user", "content": "Guide notes:\n" + "\n\n".join(notes) + ending})
    budget["estimated_tokens"] = used
    return messages, budget


POSSIBLE_TITLE = "Possible emergency"
POSSIBLE_CALL_NOW = "Call 911 now. You don't have to answer me first."
POSSIBLE_CALL_IF = "If anyone is in danger or getting worse, call 911."
POSSIBLE_MIGHT_BE = "This might be: "
POSSIBLE_ANSWER = "Answer yes or no and I'll show the steps."


def possible_text(possible):
    names = [card.title for card in possible["cards"]]
    listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]
    lines = [POSSIBLE_CALL_NOW if possible["danger"] else POSSIBLE_CALL_IF,
             POSSIBLE_MIGHT_BE + listed + ".",
             possible["cards"][0].check + " " + POSSIBLE_ANSWER]
    return "\n".join(lines)


ORIGINAL_LABEL = "The card steps this answer is based on"


def card_for_screen(card, extra_lines, questions, who=()):
    text = card.text_for(who)
    if card.source:
        text += "\nSource: " + card.source
    if extra_lines:
        text += "\n" + "\n".join(extra_lines)
    if questions:
        text += "\n\nTell me so I can help more:\n" + "\n".join(questions)
    return text


NOT_COVERED = ("The field guide doesn't cover this, so I won't guess. It covers disasters: power outages, storms, floods, "
               "fires, earthquakes, eruptions, avalanches, cold, heat, and the water, food and shelter you need through them. "
               "It doesn't cover medical problems. If someone is hurt, sick or in danger, call 911.")
RELATED_LABEL = "The guide has nothing that fits your question exactly. This is the closest page, and it may not fit."
GUIDE_LABEL = "From the field guide"
TOO_LONG_LABEL = "Your question was too long for Buddy AI to read with the guide pages, so here is the guide page."
REJECTED_LABEL = "Buddy AI's answer said things the guide pages don't back up, so it was thrown out. Here is the guide page it was given."

APP_FOLDER = os.path.dirname(os.path.abspath(__file__))


def pick_data_folder():
    if os.environ.get("PREPPERS_BUDDY_DATA"):
        return os.environ["PREPPERS_BUDDY_DATA"]
    if sys.platform == "win32":
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "PreppersBuddy")
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "preppers-buddy")


DATA_FOLDER = pick_data_folder()
MODELS_FOLDER = os.path.join(DATA_FOLDER, "models")
NO_WINDOW = {"creationflags": 0x08000000} if sys.platform == "win32" else {}

HUGGING_FACE_USER = "individual7-la"
MODEL = {
    "file": "prepperbuddy-1.7b-q4_k_m.gguf",
    "url": f"https://huggingface.co/{HUGGING_FACE_USER}/preppers-buddy/resolve/main/prepperbuddy-1.7b-q4_k_m.gguf",
    "size": 1107410624,
    "sha256": "f1571daaa2b4bcb9c28785118ba41338078c735497c39083889a7f1b37614f67",
}


def model_path():
    return os.path.join(MODELS_FOLDER, MODEL["file"])


def have_model():
    path = model_path()
    return os.path.exists(path) and os.path.getsize(path) == MODEL["size"]


def cpu_has_avx2():
    if sys.platform == "win32":
        try:
            import ctypes
            return bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(40))
        except Exception:
            return False
    try:
        with open("/proc/cpuinfo") as f:
            flags = f.read()
        return all(flag in flags.split() for flag in ("avx2", "fma", "f16c"))
    except OSError:
        return False


def find_brain_program():
    ending = ".exe" if sys.platform == "win32" else ""
    kinds = ["avx2", "basic"] if cpu_has_avx2() else ["basic"]
    choices = []
    for kind in kinds:
        choices.append(os.path.join(APP_FOLDER, "engine", f"buddy-brain-{kind}{ending}"))
        if sys.platform.startswith("linux"):
            choices.append(os.path.join(APP_FOLDER, "..", "engine", "bin", f"buddy-brain-linux-{kind}"))
        else:
            choices.append(os.path.join(APP_FOLDER, "..", "engine", "bin", f"buddy-brain-{kind}{ending}"))
    for path in choices:
        if not os.path.exists(path):
            continue
        try:
            check = subprocess.run([path, "--check"], capture_output=True, timeout=20, **NO_WINDOW)
            if check.returncode == 0 and check.stdout.startswith(b"OK"):
                return path
        except Exception:
            pass
    return None


class Brain:
    def __init__(self, path, threads):
        self.ready = False
        self.error = None
        self.lock = threading.Lock()
        program = find_brain_program()
        if not program:
            self.error = "The AI engine can't run on this computer."
            return
        try:
            self.proc = subprocess.Popen(
                [program, "-m", path, "-t", str(threads), "-c", "2048"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                **NO_WINDOW,
            )
        except OSError as error:
            self.error = str(error)
            return
        first = self.proc.stdout.readline().decode(errors="replace").strip()
        if first == "R":
            self.ready = True
        else:
            self.error = first[2:] if first.startswith("X ") else "The AI didn't start."

    def stream(self, messages, max_tokens=320):
        import codecs
        text = ""
        for message in messages:
            text += f"<|im_start|>{message['role']}\n{message['content']}<|im_end|>\n"
        text += "<|im_start|>assistant\n"
        prompt = text.encode("utf8")
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self.last_count = None
        self.last_error = None
        with self.lock:
            self.proc.stdin.write(f"ASK {max_tokens} {len(prompt)}\n".encode() + prompt)
            self.proc.stdin.flush()
            while True:
                line = self.proc.stdout.readline()
                if not line:
                    self.ready = False
                    break
                line = line.decode(errors="replace").rstrip("\n")
                if line.startswith("T "):
                    piece = decoder.decode(bytes.fromhex(line[2:]))
                    if piece:
                        yield piece
                elif line.startswith("E"):
                    try:
                        self.last_count = int(line[2:])
                    except ValueError:
                        self.last_count = 0
                    break
                elif line.startswith("X"):
                    self.last_error = line[2:]
                    break
            tail = decoder.decode(b"", final=True)
            if tail:
                yield tail

    def close(self):
        if getattr(self, "proc", None):
            try:
                self.proc.stdin.write(b"Q\n")
                self.proc.stdin.flush()
                self.proc.wait(timeout=3)
            except Exception:
                self.proc.kill()


def download_model(progress):
    os.makedirs(MODELS_FOLDER, exist_ok=True)
    save_to = model_path()
    partial = save_to + ".part"
    fingerprint = hashlib.sha256()
    have = 0
    if os.path.exists(partial):
        have = os.path.getsize(partial)
        if have >= MODEL["size"]:
            os.remove(partial)
            have = 0
        else:
            with open(partial, "rb") as f:
                while True:
                    chunk = f.read(1 << 20)
                    if not chunk:
                        break
                    fingerprint.update(chunk)
    headers = {"User-Agent": "PreppersBuddy/2.0"}
    if have:
        headers["Range"] = f"bytes={have}-"
    request = urllib.request.Request(MODEL["url"], headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        if have and response.status != 206:
            have = 0
            fingerprint = hashlib.sha256()
        with open(partial, "ab" if have else "wb") as out:
            done = have
            while True:
                chunk = response.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
                fingerprint.update(chunk)
                done += len(chunk)
                progress(done, MODEL["size"])
    if done != MODEL["size"] or fingerprint.hexdigest() != MODEL["sha256"]:
        os.remove(partial)
        raise RuntimeError("The download didn't match the Buddy AI file. Try again.")
    os.replace(partial, save_to)


class Assistant:
    def __init__(self):
        with gzip.open(os.path.join(APP_FOLDER, "data", "pack.json.gz"), "rt", encoding="utf8") as pack_file:
            self.index = SearchIndex(json.load(pack_file))
        self.triage = Triage()
        self.threads = max(1, min(8, os.cpu_count() or 4))
        self.brain = None
        self.brain_lock = threading.Lock()

    def load_brain(self):
        with self.brain_lock:
            if self.brain and self.brain.ready:
                return self.brain
            if not have_model():
                return None
            self.brain = Brain(model_path(), self.threads)
            if self.brain.ready:
                warm_up = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": "hi"}]
                for _ in self.brain.stream(warm_up, max_tokens=1):
                    pass
            return self.brain

    def plan(self, question, history=()):
        question = question.strip()[:500]
        history = [dict(turn) for turn in history if isinstance(turn, dict)][-4:]
        for turn in history:
            shown = self.triage.by_title.get(turn.get("card") or "")
            if not (turn.get("a") or "").strip() and shown and shown.kind != "refuse":
                turn["a"] = shown.text_for()

        situation = Situation(question)
        follow_up = bool(history) and is_follow_up(question, situation)
        if follow_up:
            situation.merge(Situation(history[-1].get("q", "")))
        earlier_cards = [turn["card"] for turn in history if turn.get("card")]

        cards, extra_lines, questions = self.triage.pick(question, earlier_cards, situation)
        answered_possible = None
        unsure_possible = None
        if history and history[-1].get("card") == POSSIBLE_TITLE and not cards:
            answered_possible = self.triage.reply_kind(question)
            source = self.possible_source(history)
            earlier = self.triage.possible(source) if source and answered_possible in ("yes", "unsure") else None
            if earlier and (answered_possible == "yes" or len(earlier["cards"]) == 1):
                cards, extra_lines, questions = [earlier["cards"][0]], [], []
            elif earlier:
                unsure_possible = {"cards": earlier["cards"], "danger": True}
        refuse = bool(cards) and cards[0].kind == "refuse"
        serious = [card for card in cards if card.kind in ("medical", "threat", "mind")]
        quiet = [card for card in cards if card.kind in ("weather", "know")]
        possible = unsure_possible
        if not refuse and not serious and answered_possible is None:
            possible = self.triage.possible(question, situation)
            if possible and quiet and not possible["danger"]:
                possible = None

        search_text = question
        if answered_possible == "no":
            search_text = self.possible_source(history) or question
        elif follow_up and not cards:
            search_text = history[-1].get("q", "") + " " + question
        if serious:
            search_text = serious[0].title + " " + question
        results = self.index.search(search_text, 6, situation)
        if not results and situation.topics:
            results = self.index.search(" ".join(situation.topics), 6, situation)
        math = work_out(search_text if follow_up and not cards else question)

        plan = {"situation": situation, "follow_up": follow_up, "cards": cards, "results": results, "math": math,
                "screen_cards": [], "stop_at_card": False, "notes_card": None, "notes_from": None, "original": None,
                "possible": [card.title for card in possible["cards"]] if possible else []}
        if possible and not refuse and not serious and possible["cards"][0].redirect:
            plan["screen_cards"].append(self.redirect_screen(possible["cards"][0]))
            plan["stop_at_card"] = True
        elif possible and not refuse and not serious:
            plan["screen_cards"].append({"title": POSSIBLE_TITLE, "text": possible_text(possible), "kind": "possible"})
            plan["stop_at_card"] = possible["danger"]
        if refuse or serious:
            shown_cards = [self.triage.refuse_card] if refuse else serious
            for position, card in enumerate(shown_cards):
                if card.redirect:
                    screen = self.redirect_screen(card, extra_lines if position == 0 else [])
                    if screen not in plan["screen_cards"]:
                        plan["screen_cards"].append(screen)
                    continue
                plan["screen_cards"].append({
                    "title": card.title.replace(" (refuse)", ""),
                    "text": card_for_screen(card, extra_lines if position == 0 else [], questions if position == 0 else [], situation.who),
                    "kind": card.kind,
                })
            plan["stop_at_card"] = True
        elif quiet and not possible:
            plan["notes_card"] = f"[{quiet[0].title}]\n{quiet[0].text_for(situation.who)}"
            plan["notes_from"] = quiet[0]
            plan["screen_cards"].append({"title": quiet[0].title, "text": card_for_screen(quiet[0], [], [], situation.who), "kind": quiet[0].kind})
        elif follow_up and earlier_cards:
            earlier = self.triage.by_title.get(earlier_cards[-1]) or self.triage.by_title.get(earlier_cards[-1] + " (refuse)")
            if earlier and earlier.kind != "refuse":
                plan["notes_card"] = f"[{earlier.title}]\n" + earlier.text_for(situation.who)
                plan["notes_from"] = earlier
                plan["original"] = {"title": earlier.title, "text": earlier.text_for(situation.who)}

        if plan["screen_cards"] and plan["screen_cards"][0]["kind"] == "redirect":
            results = []
            plan["results"] = results
        level, coverage, best_page = self.index.relevance(search_text, results, situation)
        if plan["notes_card"] or math:
            level = "answer"
        plan["level"], plan["coverage"] = level, coverage

        if plan["notes_card"]:
            card_title = plan["notes_card"].split("\n")[0].strip("[]")
            others = [item for item in results if item[1]["t"] != card_title]
            pages = build_notes(same_subject_first(others, card_title), situation, self.index)[:1]
        else:
            pages = build_notes(results, situation, self.index)
        math_note = f"[{math['title']}]\n{math['text']}" if math else None
        on_screen = serious[0].title if serious else None
        plan["questions_allowed"] = 0 if on_screen else 2
        messages, budget = build_messages(question, [note for note, _ in pages], history if follow_up else [],
                                          plan["notes_card"], math_note, on_screen)
        plan["messages"], plan["budget"] = messages, budget
        given = [note for note in (plan["notes_card"], math_note) if note] + [pages[number][1] for number in budget["kept"]]
        plan["guide_text"] = "\n\n".join(given) + "\n" + "\n".join(card["text"] for card in plan["screen_cards"])
        plan["asked"] = " ".join(([turn.get("q", "") for turn in history] if follow_up else []) + [question])
        plan["card_on_screen"] = "\n".join(card["text"] for card in plan["screen_cards"])
        plan["approved"] = plan["notes_from"].text_for(situation.who) if plan["notes_from"] else ""
        hidden = [] if not plan["notes_from"] else plan["notes_from"].hidden_lines(situation.who)
        for card in serious:
            hidden += card.hidden_lines(situation.who)
        plan["hidden"] = hidden
        plan["fallback"] = []
        if plan["notes_card"] and not quiet:
            title, _, text = plan["notes_card"].partition("\n")
            plan["fallback"].append({"title": title.strip("[]"), "text": text})
        if results:
            page = self.index.passages[best_page] if best_page is not None else results[0][1]
            if not plan["fallback"] or page["t"] != plan["fallback"][0]["title"]:
                plan["fallback"].append({"title": page["t"], "text": page["x"]})
        return plan

    def redirect_screen(self, card, extra_lines=()):
        group = self.triage.redirects[card.redirect]
        text = group["text"]
        if extra_lines:
            text += "\n" + "\n".join(extra_lines)
        return {"title": group["title"], "text": text, "kind": "redirect"}

    def possible_source(self, history):
        for turn in reversed(history):
            if turn.get("card") != POSSIBLE_TITLE:
                return None
            if self.triage.reply_kind(turn.get("q", "")) is None:
                return turn.get("q", "")
        return None

    def log_for(self, plan):
        return {
            "situation": plan["situation"].as_dict(),
            "follow_up": plan["follow_up"],
            "cards": [card["title"] for card in plan["screen_cards"]] + ([plan["notes_card"].split("\n")[0]] if plan["notes_card"] else []),
            "pages": [{"title": passage["t"], "score": round(score, 2)} for score, passage, _ in plan["results"]],
            "outcome": plan["level"],
            "coverage": round(plan["coverage"], 2),
            "math": plan["math"]["text"] if plan["math"] else None,
            "budget": plan["budget"],
            "prompt": plan["messages"],
        }

    def ask(self, question, history=(), use_ai=True):
        started = time.time()
        plan = self.plan(question, history)
        log = self.log_for(plan)
        first_card = plan["screen_cards"][0]["title"] if plan["screen_cards"] else None

        def finish(mode, **more):
            log["shown"] = mode
            details = {"ms": int((time.time() - started) * 1000), "mode": mode, "outcome": plan["level"],
                       "card": first_card, "cards": [card["title"] for card in plan["screen_cards"]]}
            details.update(more)
            return details

        for card in plan["screen_cards"]:
            yield "card", card
        if plan["math"]:
            yield "math", {"label": "Worked out by the app", "title": plan["math"]["title"],
                           "text": plan["math"]["text"] + " Source: " + plan["math"]["source"]}
        if plan["level"] != "none" or plan["stop_at_card"]:
            yield "sources", [{"t": p["t"], "s": p["s"], "x": p["x"][:1500]} for _, p, _ in plan["results"][:4]]

        if plan["stop_at_card"]:
            yield "log", log
            yield "done", finish("card")
            return
        if plan["level"] == "none":
            yield "notice", {"label": "", "title": "Not in the guide", "text": NOT_COVERED}
            yield "log", log
            yield "done", finish("none")
            return
        if plan["level"] == "related":
            yield "guide", {"label": RELATED_LABEL, **plan["fallback"][-1]}
            yield "log", log
            yield "done", finish("related")
            return

        brain = self.load_brain() if use_ai else None
        if not brain or not brain.ready or plan["messages"] is None:
            label = GUIDE_LABEL if plan["messages"] is not None else TOO_LONG_LABEL
            for page in plan["fallback"]:
                yield "guide", {"label": label, **page}
            yield "log", log
            yield "done", finish("search")
            return

        yield "status", "Buddy AI is writing an answer and checking it against the guide pages..."
        raw = ""
        first_word_at = None
        for piece in brain.stream(plan["messages"], max_tokens=ANSWER_TOKENS):
            first_word_at = first_word_at or time.time() - started
            raw += piece
        count = brain.last_count
        cut_off = count is None or count >= ANSWER_TOKENS
        checker = AnswerCheck(plan["questions_allowed"], plan["card_on_screen"], guide_text=plan["guide_text"], question=plan["asked"],
                              approved_text=plan["approved"], hidden_steps=plan["hidden"])
        result = checker.check(raw, cut_off=cut_off)
        if brain.last_error:
            result = {"ok": False, "text": "", "problems": [("", "the AI stopped: " + brain.last_error)], "removed": []}
        log.update({"raw_answer": raw, "tokens": count, "check": {"ok": result["ok"], "problems": result["problems"], "removed": result["removed"]}})
        if not result["ok"] and [reason for _, reason in result["problems"]] == ["nothing to add"]:
            if not plan["screen_cards"]:
                for page in plan["fallback"]:
                    yield "guide", {"label": GUIDE_LABEL, **page}
            yield "log", log
            yield "done", finish("card" if plan["screen_cards"] else "search", tokens=count)
            return
        if result["ok"]:
            yield "answer", result["text"]
            if plan["original"]:
                yield "guide", {"label": ORIGINAL_LABEL, **plan["original"]}
            yield "log", log
            yield "done", finish("buddy", first_ms=int((first_word_at or 0) * 1000), tokens=count)
            return
        for page in plan["fallback"]:
            yield "guide", {"label": REJECTED_LABEL, **page}
        yield "log", log
        yield "done", finish("rejected", tokens=count, problems=[reason for _, reason in result["problems"]])

    def close(self):
        if self.brain:
            self.brain.close()
