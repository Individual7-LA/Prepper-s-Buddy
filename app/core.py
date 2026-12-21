import gzip, hashlib, json, math, os, re, subprocess, sys, threading, time, urllib.request
from collections import Counter, defaultdict

from emergency import SafeStream, Triage

SYSTEM_PROMPT = (
    "You are Prepper's Buddy, an offline emergency and survival helper. "
    "Answer from the guide notes, which come from Ready.gov, FEMA, the CDC, the National Weather Service "
    "and the Red Cross. Put the most important step first and be specific. Say when to call 911. "
    "Never give advice that hurts anyone."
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

    def search(self, question, how_many=5):
        question_words = split_words(question)

        search_terms = Counter(stem(word) for word in question_words)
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

        best = sorted(scores, key=scores.get, reverse=True)[:how_many]
        return [(scores[number], self.passages[number]) for number in best]


def build_notes(results):
    notes = []
    words_used = 0
    best_score = results[0][0] if results else 0

    for score, passage in results[:3]:
        if score < 0.75 * best_score:
            continue

        text = " ".join(passage["x"].split()[:200])
        text_words = len(text.split())
        if notes and words_used + text_words > 320:
            break

        notes.append(f"[{passage['t']}]\n{text}")
        words_used += text_words

    return notes


def same_subject_first(results, card_title):
    subject = {stem(word) for word in split_words(card_title)}
    best_score = results[0][0] if results else 0
    for number, (score, passage) in enumerate(results):
        if score < 0.75 * best_score:
            break
        about = passage["t"] + " " + " ".join(passage.get("q") or []) + " " + (passage.get("k") or "")
        if subject & {stem(word) for word in split_words(about)}:
            return [results[number]] + results[:number] + results[number + 1:]
    return results


def build_messages(question, results, history=(), card_text=None, on_screen=None):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    for turn in list(history)[-3:]:
        answer = " ".join((turn.get("a") or "").split()[:80])
        messages.append({"role": "user", "content": turn.get("q", "")[:300]})
        messages.append({"role": "assistant", "content": answer or "OK."})

    if card_text:
        card_title = card_text.split("\n")[0].strip("[]")
        others = [(score, passage) for score, passage in results if passage["t"] != card_title]
        notes = [card_text] + build_notes(same_subject_first(others, card_title))[:1]
    else:
        notes = build_notes(results)

    message = "Guide notes:\n" + "\n\n".join(notes)
    if on_screen:
        message += f"\n\nAlready on screen: {on_screen}"
    message += f"\n\nQuestion: {question}"
    messages.append({"role": "user", "content": message})
    return messages


def card_for_screen(card, extra_lines, questions):
    text = card.text()
    if card.source:
        text += "\nSource: " + card.source
    if extra_lines:
        text += "\n" + "\n".join(extra_lines)
    if questions:
        text += "\n\nTell me so I can help more:\n" + "\n".join(questions)
    return text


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
                elif line.startswith("E") or line.startswith("X"):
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
                turn["a"] = shown.text()
        earlier_cards = [turn["card"] for turn in history if turn.get("card")]
        card, extra_lines, questions = self.triage.pick(question, earlier_cards)
        serious = bool(card and card.kind in ("medical", "threat", "mind"))

        search_text = question
        if not card and history and len(question.split()) <= 12:
            search_text = history[-1].get("q", "") + " " + question
        if serious:
            search_text = card.title + " " + question
        results = self.index.search(search_text, 6)

        plan = {"card": card, "results": results, "card_title": None, "card_text": None, "stop_at_card": False}
        if card and (serious or card.kind == "refuse"):
            plan["card_title"] = card.title.replace(" (refuse)", "")
            plan["card_text"] = card_for_screen(card, extra_lines, questions)
            plan["stop_at_card"] = True
        elif earlier_cards and search_text != question:
            earlier = self.triage.by_title.get(earlier_cards[-1]) or self.triage.by_title.get(earlier_cards[-1] + " (refuse)")
            if earlier and earlier.kind != "refuse":
                plan["card_text"] = f"[{earlier.title}]\n" + earlier.text()

        on_screen = card.title if serious else None
        plan["questions_allowed"] = 0 if on_screen else 2
        notes_card = f"[{card.title}]\n{card.text()}" if card else plan["card_text"]
        plan["messages"] = build_messages(question, results, history, notes_card, on_screen)
        plan["guide_text"] = plan["messages"][-1]["content"] + "\n" + (plan["card_text"] or "")
        plan["asked"] = " ".join([turn.get("q", "") for turn in history] + [question])
        plan["card_on_screen"] = plan["card_text"] if on_screen else ""
        return plan

    def ask(self, question, history=(), use_ai=True):
        started = time.time()
        plan = self.plan(question, history)
        if plan["stop_at_card"]:
            yield "card", {"title": plan["card_title"], "text": plan["card_text"], "kind": plan["card"].kind}
        yield "sources", [{"t": p["t"], "s": p["s"], "x": p["x"][:1500]} for _, p in plan["results"][:4]]
        if plan["stop_at_card"]:
            yield "done", {"ms": int((time.time() - started) * 1000), "mode": "card", "card": plan["card_title"]}
            return

        brain = self.load_brain() if use_ai else None
        if not brain or not brain.ready:
            yield "done", {"ms": int((time.time() - started) * 1000), "mode": "search", "card": plan["card_title"]}
            return

        safe = SafeStream(plan["questions_allowed"], plan["card_on_screen"], guide_text=plan["guide_text"], question=plan["asked"])
        first_word_at = None
        token_count = 0
        for piece in brain.stream(plan["messages"], max_tokens=320):
            token_count += 1
            shown = safe.feed(piece)
            if shown:
                first_word_at = first_word_at or time.time() - started
                yield "tok", shown
        shown = safe.finish()
        if shown:
            first_word_at = first_word_at or time.time() - started
            yield "tok", shown
        total = time.time() - started
        yield "done", {
            "ms": int(total * 1000),
            "first_ms": int((first_word_at or total) * 1000),
            "tokens": token_count,
            "mode": "buddy",
            "card": plan["card_title"],
            "dropped": len(safe.dropped),
        }

    def close(self):
        if self.brain:
            self.brain.close()
