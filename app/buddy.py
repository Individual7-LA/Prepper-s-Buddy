import argparse
import gzip
import hashlib
import json
import math
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from collections import Counter, defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from emergency import SafeStream, Triage


APP_FOLDER = os.path.dirname(os.path.abspath(__file__))
WEB_FOLDER = os.path.join(APP_FOLDER, "web")


def pick_data_folder():
    if os.environ.get("PREPPERS_BUDDY_DATA"):
        return os.environ["PREPPERS_BUDDY_DATA"]
    if os.access(APP_FOLDER, os.W_OK):
        return APP_FOLDER
    if sys.platform == "win32":
        home_data = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    else:
        home_data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(home_data, "preppers-buddy")


DATA_FOLDER = pick_data_folder()
MODELS_FOLDER = os.path.join(DATA_FOLDER, "models")
BIN_FOLDER = os.path.join(DATA_FOLDER, "bin")

NO_WINDOW = {"creationflags": 0x08000000} if sys.platform == "win32" else {}

DEFAULT_PORT = 8090

QUIT_TOKEN = secrets.token_hex(16)

ALLOWED_HOSTS = set()
LAN_MODE = False
MAX_BODY_BYTES = 16 * 1024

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


class Brain:

    def __init__(self, model_path, threads):
        self.kind = None
        self.model_path = model_path
        self.lock = threading.Lock()

        if not model_path:
            return

        if model_path.endswith(".zq2"):
            self.start_zfq(model_path, threads)
            return

        try:
            from llama_cpp import Llama
            self.llm = Llama(
                model_path=model_path,
                n_ctx=2048,
                n_threads=threads,
                n_batch=256,
                verbose=False,
            )
            self.kind = "llama-cpp-python"
            return
        except Exception:
            pass

        server_program = find_llama_server()
        if not server_program:
            return

        self.port = pick_free_port()
        self.proc = subprocess.Popen(
            [
                server_program,
                "-m", model_path,
                "--port", str(self.port),
                "-c", "2048",
                "-t", str(threads),
                "--host", "127.0.0.1",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **NO_WINDOW,
        )

        for attempt in range(120):
            for check_url in ("/health", "/v1/models"):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{self.port}{check_url}", timeout=1)
                    self.kind = "llama-server"
                    return
                except Exception:
                    pass
            time.sleep(0.5)

    def start_zfq(self, model_path, threads):
        engine = find_zfq_engine()
        tokenizer_path = os.path.join(APP_FOLDER, "data", "qwen3-tokenizer.json.gz")
        if not engine or not os.path.exists(tokenizer_path):
            return
        from qwen_tokenizer import Tokenizer
        self.tokenizer = Tokenizer(tokenizer_path)
        self.proc = subprocess.Popen(
            [engine, model_path, "--serve", "-t", str(threads), "--tier", "auto"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            **NO_WINDOW,
        )
        for line in self.proc.stderr:
            if line.strip() == "ready":
                self.kind = "zfq"
                break
        threading.Thread(target=lambda: [None for _ in self.proc.stderr], daemon=True).start()

    def prompt_text(self, messages):
        text = ""
        for message in messages:
            text += f"<|im_start|>{message['role']}\n{message['content']}<|im_end|>\n"
        text += "<|im_start|>assistant\n"
        name = os.path.basename(self.model_path or "").lower()
        if "qwen3" in name and "buddy" not in name:
            text += "<think>\n\n</think>\n\n"
        return text

    def stream(self, messages, max_tokens=300):
        prompt = self.prompt_text(messages)
        stop = ["<|im_end|>", "<|im_start|>", "<|endoftext|>"]

        if self.kind == "llama-cpp-python":
            with self.lock:
                pieces = self.llm.create_completion(
                    prompt,
                    max_tokens=max_tokens,
                    temperature=0.3,
                    top_p=0.9,
                    repeat_penalty=1.1,
                    stop=stop,
                    stream=True,
                )
                for piece in pieces:
                    text = piece["choices"][0].get("text")
                    if text:
                        yield text

        elif self.kind == "zfq":
            import codecs
            ids = self.tokenizer.encode(prompt)[-(2040 - max_tokens):]
            stop_ids = [self.tokenizer.special[token] for token in stop]
            decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
            with self.lock:
                self.proc.stdin.write(f"{len(ids)} {max_tokens} {','.join(map(str, stop_ids))} {' '.join(map(str, ids))}\n")
                self.proc.stdin.flush()
                for line in self.proc.stdout:
                    number = int(line)
                    if number < 0:
                        break
                    text = decoder.decode(self.tokenizer.token_bytes(number))
                    if text:
                        yield text
                tail = decoder.decode(b"", final=True)
                if tail:
                    yield tail

        elif self.kind == "llama-server":
            request_body = json.dumps({
                "prompt": prompt,
                "n_predict": max_tokens,
                "temperature": 0.3,
                "top_p": 0.9,
                "repeat_penalty": 1.1,
                "stop": stop,
                "stream": True,
                "cache_prompt": True,
            }).encode()

            request = urllib.request.Request(
                f"http://127.0.0.1:{self.port}/completion",
                request_body,
                {"Content-Type": "application/json"},
            )

            with self.lock, urllib.request.urlopen(request) as response:
                for raw_line in response:
                    line = raw_line.decode().strip()
                    if not line.startswith("data:"):
                        continue
                    data = json.loads(line[5:])
                    if data.get("content"):
                        yield data["content"]
                    if data.get("stop"):
                        break


def find_llama_server():
    for folder, _, files in os.walk(BIN_FOLDER):
        for name in ("llama-server.exe", "llama-server"):
            if name in files:
                return os.path.join(folder, name)
    return shutil.which("llama-server")


def find_zfq_engine():
    for folder in (os.path.join(APP_FOLDER, "engine"), BIN_FOLDER):
        for name in ("zfq2.exe", "zfq2"):
            path = os.path.join(folder, name)
            if os.path.exists(path):
                return path
    return None


def pick_free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def find_models():
    if not os.path.isdir(MODELS_FOLDER):
        return []
    return sorted(name for name in os.listdir(MODELS_FOLDER) if name.endswith((".gguf", ".zq2")))


HUGGING_FACE_USER = "individual7-la"
BUDDY_MODEL_REPO = f"https://huggingface.co/{HUGGING_FACE_USER}/preppers-buddy/resolve/main"

MODEL_DOWNLOADS = {
    "buddy": {
        "file": "prepperbuddy-1.7b-q4_k_m.gguf",
        "url": f"{BUDDY_MODEL_REPO}/prepperbuddy-1.7b-q4_k_m.gguf",
        "size": 1107410624,
        "sha256": "f1571daaa2b4bcb9c28785118ba41338078c735497c39083889a7f1b37614f67",
    },
}

LLAMA_CPP_RELEASE = "b13525"
LLAMA_CPP_DOWNLOADS = {
    "win32": {
        "url": f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_CPP_RELEASE}/llama-{LLAMA_CPP_RELEASE}-bin-win-cpu-x64.zip",
        "size": 27726400,
        "sha256": "efbf88ad0acd55fb7c34109fd4a0cf3b29c7b68aa9da56e6943f53456c8185a2",
    },
    "linux": {
        "url": f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_CPP_RELEASE}/llama-{LLAMA_CPP_RELEASE}-bin-ubuntu-x64.tar.gz",
        "size": 24794608,
        "sha256": "986a28507e102befd988dea0c351f04ae808a79dad4f491174453bef0e4b647c",
    },
}
LLAMA_CPP_PYTHON_VERSION = "0.3.38"

JOBS = {}


def which_engine():
    try:
        import importlib
        importlib.invalidate_caches()
        import llama_cpp
        return "llama-cpp-python"
    except Exception:
        if find_llama_server():
            return "llama-server"
        return None


def start_job(name, work):
    if JOBS.get(name, {}).get("state") == "running":
        return

    job = {"state": "running", "pct": 0, "msg": "Starting..."}
    JOBS[name] = job

    def run():
        try:
            work(job)
            job.update(state="done", pct=100, msg="Done")
        except Exception as error:
            job.update(state="error", msg=str(error)[:300])

    threading.Thread(target=run, daemon=True).start()


def download_file(url, save_to, job, start_pct=0, end_pct=100, size=None, sha256=None):
    partial_file = save_to + ".part"
    request = urllib.request.Request(url, headers={"User-Agent": "PreppersBuddy/1.0"})
    fingerprint = hashlib.sha256()

    with urllib.request.urlopen(request, timeout=60) as response, open(partial_file, "wb") as out:
        total_bytes = int(response.headers.get("Content-Length") or 0) or (size or 0)
        bytes_so_far = 0

        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
            fingerprint.update(chunk)
            bytes_so_far += len(chunk)

            if total_bytes:
                job["pct"] = start_pct + (end_pct - start_pct) * min(bytes_so_far, total_bytes) // total_bytes
                job["msg"] = f"{bytes_so_far >> 20} of {total_bytes >> 20} MB"

    wrong_size = size is not None and bytes_so_far != size
    wrong_file = sha256 is not None and fingerprint.hexdigest() != sha256
    if wrong_size or wrong_file:
        os.remove(partial_file)
        raise RuntimeError("The download didn't match the expected file (cut off or changed). Try again.")

    os.replace(partial_file, save_to)


def download_model(job, which):
    model = MODEL_DOWNLOADS[which]
    os.makedirs(MODELS_FOLDER, exist_ok=True)
    download_file(model["url"], os.path.join(MODELS_FOLDER, model["file"]), job,
                  size=model["size"], sha256=model["sha256"])

    if APP:
        APP.models = find_models()
        APP.default = max(APP.models, key=lambda name: os.path.getsize(os.path.join(MODELS_FOLDER, name)))


def install_engine(job):
    if which_engine():
        return

    if sys.platform != "win32":
        job["msg"] = "Installing the AI engine (a few minutes)..."
        result = subprocess.run(
            [
                sys.executable, "-m", "pip", "install", "--only-binary", ":all:",
                f"llama-cpp-python=={LLAMA_CPP_PYTHON_VERSION}",
                "--extra-index-url", "https://abetlen.github.io/llama-cpp-python/whl/cpu",
            ],
            capture_output=True,
            text=True,
            **NO_WINDOW,
        )
        if result.returncode == 0 and which_engine():
            return

    job["msg"] = "Downloading the AI engine..."
    job["pct"] = 10

    if sys.platform == "win32":
        engine = LLAMA_CPP_DOWNLOADS["win32"]
    elif sys.platform.startswith("linux") and os.uname().machine == "x86_64":
        engine = LLAMA_CPP_DOWNLOADS["linux"]
    else:
        raise RuntimeError("Couldn't install the engine here. On Android, use the phone app.")

    os.makedirs(BIN_FOLDER, exist_ok=True)
    archive_path = os.path.join(BIN_FOLDER, engine["url"].rsplit("/", 1)[-1])
    download_file(engine["url"], archive_path, job, 10, 95, size=engine["size"], sha256=engine["sha256"])

    if archive_path.endswith(".zip"):
        import zipfile
        with zipfile.ZipFile(archive_path) as archive:
            archive.extractall(BIN_FOLDER)
    else:
        import tarfile
        with tarfile.open(archive_path) as archive:
            archive.extractall(BIN_FOLDER, filter="data") if hasattr(tarfile, "data_filter") else archive.extractall(BIN_FOLDER)
    os.remove(archive_path)

    for folder, _, files in os.walk(BIN_FOLDER):
        for name in files:
            if name.endswith((".dll", ".zip", ".gz", ".txt")):
                continue
            try:
                os.chmod(os.path.join(folder, name), 0o755)
            except OSError:
                pass

    if not which_engine():
        raise RuntimeError("The engine download finished but llama-server wasn't found.")


def setup_status():
    have_model = {
        which: os.path.exists(os.path.join(MODELS_FOLDER, model["file"]))
        for which, model in MODEL_DOWNLOADS.items()
    }
    return {
        "python": sys.version.split()[0],
        "engine": which_engine(),
        "models": have_model,
        "any_model": bool(find_models()),
        "jobs": JOBS,
        "platform": sys.platform,
    }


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


class App:
    def __init__(self, args):
        started = time.time()
        pack_path = os.path.join(APP_FOLDER, "data", "pack.json.gz")
        with gzip.open(pack_path, "rt", encoding="utf8") as pack_file:
            self.index = SearchIndex(json.load(pack_file))
        self.triage = Triage()
        print(f"Loaded {self.index.count} passages in {time.time() - started:.1f}s")

        self.threads = args.threads or max(1, min(8, os.cpu_count() or 4))
        self.models = find_models()
        self.brains = {}

        smallest_first = sorted(self.models, key=lambda name: os.path.getsize(os.path.join(MODELS_FOLDER, name)))
        if not smallest_first:
            self.default = None
        elif args.model:
            self.default = args.model
        elif args.fast:
            self.default = smallest_first[0]
        else:
            self.default = smallest_first[-1]

        if self.default:
            threading.Thread(target=self.brain, args=(self.default,), daemon=True).start()

    def brain(self, model_name):
        old = self.brains.get(model_name)
        if old and not old.kind and which_engine():
            del self.brains[model_name]

        if model_name not in self.brains:
            new_brain = Brain(os.path.join(MODELS_FOLDER, model_name), self.threads)
            self.brains[model_name] = new_brain

            if new_brain.kind:
                warm_up = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": "hi"}]
                for _ in new_brain.stream(warm_up, max_tokens=1):
                    pass

        return self.brains[model_name]


APP = None

FILE_TYPES = {
    "html": "text/html",
    "js": "text/javascript",
    "json": "application/json",
    "png": "image/png",
    "svg": "image/svg+xml",
    "css": "text/css",
    "webmanifest": "application/manifest+json",
}


class RequestHandler(BaseHTTPRequestHandler):

    def log_message(self, *args):
        pass

    def send(self, status, body, content_type="application/json"):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def is_from_this_device(self):
        return self.client_address[0] in ("127.0.0.1", "::1")

    def request_is_allowed(self):
        if self.headers.get("Host", "") not in ALLOWED_HOSTS:
            self.send(403, "{}")
            return False
        origin = self.headers.get("Origin")
        if self.command == "POST" and origin and origin.split("//", 1)[-1] not in ALLOWED_HOSTS:
            self.send(403, "{}")
            return False
        return True

    def do_GET(self):
        if not self.request_is_allowed():
            return
        path = self.path.split("?")[0]

        if path == "/api/info":
            info = {
                "models": APP.models,
                "default": APP.default,
                "passages": APP.index.count,
                "loaded": {name: brain.kind for name, brain in APP.brains.items()},
                "token": QUIT_TOKEN if self.is_from_this_device() else None,
                "lan": LAN_MODE,
            }
            return self.send(200, json.dumps(info))

        if path == "/api/setup":
            return self.send(200, json.dumps(setup_status()))

        file_name = "index.html" if path == "/" else path.lstrip("/")
        full_path = os.path.normpath(os.path.join(WEB_FOLDER, file_name))
        inside_web_folder = os.path.commonpath([full_path, WEB_FOLDER]) == WEB_FOLDER
        if not inside_web_folder or not os.path.isfile(full_path):
            return self.send(404, "not found", "text/plain")

        extension = file_name.rsplit(".", 1)[-1]
        content_type = FILE_TYPES.get(extension, "application/octet-stream")
        if content_type.startswith("text"):
            content_type += "; charset=utf-8"

        with open(full_path, "rb") as f:
            self.send(200, f.read(), content_type)

    def do_POST(self):
        if not self.request_is_allowed():
            return

        length = int(self.headers.get("Content-Length", 0) or 0)
        if length > MAX_BODY_BYTES:
            return self.send(413, "{}")

        if self.path == "/api/quit":
            if not self.is_from_this_device() or self.headers.get("X-Buddy-Token") != QUIT_TOKEN:
                return self.send(403, "{}")
            self.send(200, "{}")
            threading.Thread(target=shut_down).start()
            return

        if self.path.startswith("/api/setup/") and not self.is_from_this_device():
            return self.send(403, "{}")

        if self.path.startswith("/api/setup/"):
            what = self.path.rsplit("/", 1)[-1]
            if what == "engine":
                start_job("engine", install_engine)
            elif what in MODEL_DOWNLOADS:
                start_job(what, lambda job, which=what: download_model(job, which))
            else:
                return self.send(404, "{}")
            return self.send(200, json.dumps(setup_status()))

        if self.path != "/api/ask":
            return self.send(404, "{}")

        try:
            request = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return self.send(400, "{}")
        question = (request.get("q") or "").strip()[:500]
        model_name = request.get("model") or APP.default

        history = [turn for turn in (request.get("history") or []) if isinstance(turn, dict)][-4:]
        earlier_cards = [turn["card"] for turn in history if turn.get("card")]

        started = time.time()

        card, extra_lines, questions = APP.triage.pick(question, earlier_cards)

        search_text = question
        if not card and history and len(question.split()) <= 12:
            search_text = history[-1].get("q", "") + " " + question
        if card and card.kind in ("medical", "threat", "mind"):
            search_text = card.title + " " + question
        results = APP.index.search(search_text, 6)

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

        def send_event(kind, data):
            self.wfile.write(f"event: {kind}\ndata: {json.dumps(data)}\n\n".encode())
            self.wfile.flush()

        def ms_since_start():
            return int((time.time() - started) * 1000)

        card_title = None
        card_text = None
        if card and card.kind in ("medical", "threat", "mind", "refuse"):
            card_title = card.title.replace(" (refuse)", "")
            card_text = card_for_screen(card, extra_lines, questions)
            send_event("card", {"title": card_title, "text": card_text, "kind": card.kind})
        elif earlier_cards and search_text != question:
            earlier = APP.triage.by_title.get(earlier_cards[-1]) or APP.triage.by_title.get(earlier_cards[-1] + " (refuse)")
            if earlier and earlier.kind != "refuse":
                card_text = f"[{earlier.title}]\n" + earlier.text()

        sources = [{"t": p["t"], "s": p["s"], "x": p["x"][:1500]} for _, p in results[:4]]
        send_event("sources", sources)

        if card and card.kind in ("refuse", "medical", "threat", "mind"):
            return send_event("done", {"ms": ms_since_start(), "mode": "card", "card": card_title})

        if request.get("searchOnly") or model_name not in APP.models:
            return send_event("done", {"ms": ms_since_start(), "mode": "search", "card": card_title})

        brain = APP.brain(model_name)
        if not brain.kind:
            return send_event("done", {"ms": ms_since_start(), "mode": "search", "card": card_title,
                                       "note": "no model runtime found"})

        on_screen = card.title if card and card.kind in ("medical", "threat", "mind") else None
        questions_allowed = 0 if on_screen else 2
        notes_card = f"[{card.title}]\n{card.text()}" if card else card_text
        messages = build_messages(question, results, history, notes_card, on_screen)

        guide_text = messages[-1]["content"] + "\n" + (card_text or "")
        asked = " ".join([turn.get("q", "") for turn in history] + [question])
        safe = SafeStream(questions_allowed, card_text if on_screen else "", guide_text=guide_text, question=asked)
        first_word_at = None
        token_count = 0
        try:
            for piece in brain.stream(messages, max_tokens=320):
                token_count += 1
                shown = safe.feed(piece)
                if shown:
                    if first_word_at is None:
                        first_word_at = time.time() - started
                    send_event("tok", shown)
            shown = safe.finish()
            if shown:
                if first_word_at is None:
                    first_word_at = time.time() - started
                send_event("tok", shown)
        except (BrokenPipeError, ConnectionResetError):
            return

        total_time = time.time() - started
        send_event("done", {
            "ms": int(total_time * 1000),
            "first_ms": int((first_word_at or total_time) * 1000),
            "tokens": token_count,
            "mode": model_name,
            "card": card_title,
            "dropped": len(safe.dropped),
        })


def shut_down():
    time.sleep(0.3)
    for brain in APP.brains.values():
        if getattr(brain, "proc", None):
            brain.proc.terminate()
    os._exit(0)


def run_app_window(url):
    sys.path.insert(0, os.path.join(APP_FOLDER, "lib"))
    try:
        import webview
    except Exception:
        return False

    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PreppersBuddy.App")
        except Exception:
            pass

    window = webview.create_window("Prepper's Buddy", url, width=480, height=820, min_size=(360, 500))

    def use_our_icon():
        if sys.platform != "win32":
            return
        try:
            from System import Action
            from System.Drawing import Icon
            form = window.native
            form.Invoke(Action(lambda: setattr(form, "Icon", Icon(os.path.join(WEB_FOLDER, "icon.ico")))))
        except Exception:
            pass

    window.events.shown += use_our_icon
    try:
        webview.start(
            icon=os.path.join(WEB_FOLDER, "icon.png"),
            private_mode=False,
            storage_path=os.path.join(DATA_FOLDER, "window"),
        )
    except Exception:
        return False
    return True


def open_window(url):
    browsers = []

    if sys.platform == "win32":
        for base in (
            os.environ.get("ProgramFiles(x86)", ""),
            os.environ.get("ProgramFiles", ""),
            os.environ.get("LOCALAPPDATA", ""),
        ):
            browsers.append(os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"))
            browsers.append(os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"))
    else:
        for name in ("chromium", "chromium-browser", "google-chrome", "brave-browser", "microsoft-edge"):
            browsers.append(shutil.which(name) or "")

    for browser in browsers:
        if browser and os.path.exists(browser):
            subprocess.Popen([browser, f"--app={url}", "--window-size=480,820"])
            return

    webbrowser.open(url)


def local_ip_address():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.connect(("10.255.255.255", 1))
    address = sock.getsockname()[0]
    sock.close()
    return address


def already_running(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/setup", timeout=2) as response:
            return "engine" in json.load(response)
    except Exception:
        return False


def run_setup(model_names):
    steps = [("AI engine", install_engine)]
    for which in model_names:
        label = which.capitalize() + " AI"
        steps.append((label, lambda job, which=which: download_model(job, which)))

    failed = False
    for label, work in steps:
        job = {"pct": 0, "msg": ""}
        finished = threading.Event()
        problem = []

        def run(work=work, job=job):
            try:
                work(job)
            except Exception as error:
                problem.append(error)
            finished.set()

        threading.Thread(target=run, daemon=True).start()
        last_line = None
        while not finished.wait(2):
            line = f"{label}: {job['pct']}%  {job['msg']}"
            if line != last_line:
                print(line, flush=True)
                last_line = line
        if problem:
            print(f"{label}: FAILED - {problem[0]}", flush=True)
            failed = True
        else:
            print(f"{label}: done", flush=True)
    if failed:
        print("You can finish this later in the app.", flush=True)
        return 1
    return 0


def main():
    global APP

    parser = argparse.ArgumentParser(description="Prepper's Buddy - offline survival helper")
    parser.add_argument("--lan", action="store_true", help="let phones on your Wi-Fi connect")
    parser.add_argument("--no-window", action="store_true", help="don't open the app window")
    parser.add_argument("--model", help="file name of the model in the models folder")
    parser.add_argument("--fast", action="store_true", help="use the smallest model (good for phones)")
    parser.add_argument("--threads", type=int, help="CPU threads for the AI")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--setup", metavar="buddy",
                        help="install the AI engine and these models, print progress, then quit (used by the installers)")
    args = parser.parse_args()

    if args.setup is not None:
        sys.exit(run_setup([name for name in args.setup.split(",") if name in MODEL_DOWNLOADS]))

    url = f"http://127.0.0.1:{args.port}/"
    if not args.lan and already_running(args.port):
        if not args.no_window and not run_app_window(url):
            open_window(url)
        return

    global LAN_MODE
    LAN_MODE = args.lan
    ALLOWED_HOSTS.update({f"127.0.0.1:{args.port}", f"localhost:{args.port}"})
    lan_address = None
    if args.lan:
        try:
            lan_address = local_ip_address()
            ALLOWED_HOSTS.add(f"{lan_address}:{args.port}")
        except Exception:
            pass

    host = "0.0.0.0" if args.lan else "127.0.0.1"
    try:
        server = ThreadingHTTPServer((host, args.port), RequestHandler)
    except OSError:
        print(f"Port {args.port} is already in use. Prepper's Buddy is probably already open.")
        if args.lan:
            print("Close it first (the X button in the app), then start the phone (Wi-Fi) version again.")
        input("Press Enter to close this window.") if sys.stdin and sys.stdin.isatty() else None
        sys.exit(1)

    APP = App(args)

    try:
        with open(os.path.join(DATA_FOLDER, "quit.token"), "w") as token_file:
            token_file.write(QUIT_TOKEN)
    except OSError:
        pass

    print("Prepper's Buddy running at", url)
    if args.lan:
        print(f"On your phone (same Wi-Fi) open: http://{lan_address or 'this-computers-address'}:{args.port}/")
        print("Anyone on this Wi-Fi can use the AI while this window is open. Close it when you're done.")
        print("If Windows asks about the firewall, allow Private networks only.")

    if args.no_window:
        server.serve_forever()
        return

    threading.Thread(target=server.serve_forever, daemon=True).start()
    if run_app_window(url):
        shut_down()
    else:
        open_window(url)
        threading.Event().wait()


if __name__ == "__main__":
    main()
