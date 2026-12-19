"""
Prepper's Buddy - an offline survival helper.

This starts a tiny web server on your own computer. The app window (on a PC)
or the browser on your phone talks to it. Once it's set up, nothing here
needs the internet.

It only uses the Python standard library, plus ONE of these to run the AI:
  - llama-cpp-python  (pip install llama-cpp-python), or
  - a llama.cpp "llama-server" program in ./bin or on your PATH
    (on Android/Termux: pkg install llama-cpp)

If neither one is there it still works, it just answers from the field guide
and the Wikipedia passages instead of writing an AI answer.

How to run it:
    python buddy.py          opens the app window
    python buddy.py --lan    also lets a phone on the same Wi-Fi connect
"""

import argparse
import gzip
import json
import math
import os
import re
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


APP_FOLDER = os.path.dirname(os.path.abspath(__file__))
WEB_FOLDER = os.path.join(APP_FOLDER, "web")


def pick_data_folder():
    """Where models and the AI engine go.

    Next to the app if we can write there (zip copy, Windows installer).
    If the app was installed somewhere read-only (the Linux .deb puts it in /opt),
    use a folder in your home instead.
    """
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

# On Windows, stop helper programs from popping up a black console window.
NO_WINDOW = {"creationflags": 0x08000000} if sys.platform == "win32" else {}

DEFAULT_PORT = 8090

# This is what the model is told before every question.
SYSTEM_PROMPT = (
    "You are Prepper's Buddy, a calm, practical survival expert helping someone in a real emergency. "
    "Answer the question directly using the notes. Give clear numbered steps, most important first. "
    "Be specific (amounts, times, distances). Only include steps that fit the question. Keep it under 150 words. "
    "Put safety first: avoid danger, avoid fights, and say when to get medical help. "
    "If the notes don't cover something, use common sense and say you're not sure."
)


# =====================================================================
#  Searching the field guide + Wikipedia
# =====================================================================

# Words that are too common to help a search.
STOP_WORDS = set("""
    a an the and or of to in on at for is are be i my me we you it this that
    with how do does what can if all out from by as when where should get
""".split())

# Extra words to search for when someone uses a word the guide doesn't.
# For example, people say "raiders" but the guide talks about "looters" and "security".
RELATED_WORDS = {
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
}


def split_words(text):
    """Lowercase the text and return the useful words in it."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [word for word in words if word not in STOP_WORDS and len(word) > 1]


def stem(word):
    """Chop off common endings so 'bleeding' and 'bleed' count as the same word."""
    for ending in ("ing", "ers", "ies", "es", "ed", "s"):
        if len(word) > len(ending) + 3 and word.endswith(ending):
            return word[: -len(ending)]
    return word


class SearchIndex:
    """
    A small BM25 search over all the passages.

    Each passage is a dict like:
        {"t": title, "s": "note" or "wiki", "k": keywords, "x": text}
    """

    def __init__(self, passages):
        self.passages = passages
        self.word_to_passages = defaultdict(list)   # word -> [(passage number, how many times)]
        self.passage_lengths = []

        for number, passage in enumerate(passages):
            # Count the title and keywords extra so they matter more.
            full_text = passage["t"] + " " + passage.get("k", "") * 2 + " " + passage["x"]
            word_counts = Counter(stem(word) for word in split_words(full_text))

            for word, count in word_counts.items():
                self.word_to_passages[word].append((number, count))

            self.passage_lengths.append(sum(word_counts.values()))

        self.count = len(passages)
        self.average_length = sum(self.passage_lengths) / max(1, self.count)

    def search(self, question, how_many=5):
        question_words = split_words(question)

        # The words they typed count fully, related words count half.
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

            # Rare words are worth more than common ones.
            rarity = math.log(1 + (self.count - len(matches) + 0.5) / (len(matches) + 0.5))

            for number, times in matches:
                length_ratio = self.passage_lengths[number] / self.average_length
                scores[number] += weight * rarity * times * 2.2 / (times + 1.2 * (0.25 + 0.75 * length_ratio))

        # The hand-written field notes are more practical than encyclopedia text,
        # so give them a boost.
        for number in scores:
            if self.passages[number]["s"] == "note":
                scores[number] *= 1.6

        best = sorted(scores, key=scores.get, reverse=True)[:how_many]
        return [(scores[number], self.passages[number]) for number in best]


# =====================================================================
#  Running the AI model
# =====================================================================

class Brain:
    """
    Talks to whichever AI engine is installed.

    After it's made, self.kind is one of:
        "llama-cpp-python", "llama-server", or None (nothing worked)
    """

    def __init__(self, model_path, threads):
        self.kind = None
        self.model_path = model_path
        self.lock = threading.Lock()   # one answer at a time

        if not model_path:
            return

        # First choice: the Python package.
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

        # Second choice: the llama-server program.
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

        # Wait up to a minute for it to load the model.
        for attempt in range(120):
            for check_url in ("/health", "/v1/models"):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{self.port}{check_url}", timeout=1)
                    self.kind = "llama-server"
                    return
                except Exception:
                    pass
            time.sleep(0.5)

    def stream(self, messages, max_tokens=300):
        """Yield the answer a few letters at a time as the model writes it."""

        if self.kind == "llama-cpp-python":
            with self.lock:
                pieces = self.llm.create_chat_completion(
                    messages,
                    max_tokens=max_tokens,
                    temperature=0.3,
                    top_p=0.9,
                    repeat_penalty=1.1,
                    stream=True,
                )
                for piece in pieces:
                    text = piece["choices"][0]["delta"].get("content")
                    if text:
                        yield text

        elif self.kind == "llama-server":
            request_body = json.dumps({
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": 0.3,
                "top_p": 0.9,
                "repeat_penalty": 1.1,
                "stream": True,
                "cache_prompt": True,
            }).encode()

            request = urllib.request.Request(
                f"http://127.0.0.1:{self.port}/v1/chat/completions",
                request_body,
                {"Content-Type": "application/json"},
            )

            with self.lock, urllib.request.urlopen(request) as response:
                for raw_line in response:
                    line = raw_line.decode().strip()
                    if not line.startswith("data:") or "[DONE]" in line:
                        continue
                    text = json.loads(line[5:])["choices"][0]["delta"].get("content")
                    if text:
                        yield text


def find_llama_server():
    """Look for llama-server in the bin folder first, then on the PATH."""
    for folder, _, files in os.walk(BIN_FOLDER):
        for name in ("llama-server.exe", "llama-server"):
            if name in files:
                return os.path.join(folder, name)
    return shutil.which("llama-server")


def pick_free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def find_models():
    if not os.path.isdir(MODELS_FOLDER):
        return []
    return sorted(name for name in os.listdir(MODELS_FOLDER) if name.endswith(".gguf"))


# =====================================================================
#  First-run setup (the welcome screen's buttons)
# =====================================================================

MODEL_DOWNLOADS = {
    "fast": (
        "qwen2.5-0.5b-instruct-q4_k_m.gguf",
        "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf",
    ),
    "smart": (
        "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf",
    ),
}

# Things running in the background, so the screen can show progress.
# name -> {"state": "running" / "done" / "error", "pct": 0-100, "msg": "..."}
JOBS = {}


def which_engine():
    """Return the name of the installed AI engine, or None."""
    try:
        import importlib
        importlib.invalidate_caches()   # notice a package that was just pip installed
        import llama_cpp  # noqa: F401
        return "llama-cpp-python"
    except Exception:
        if find_llama_server():
            return "llama-server"
        return None


def start_job(name, work):
    """Run work(job) in the background unless it's already running."""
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


def download_file(url, save_to, job, start_pct=0, end_pct=100):
    """Download to a .part file first, so a cut-off download never looks finished."""
    partial_file = save_to + ".part"
    request = urllib.request.Request(url, headers={"User-Agent": "PreppersBuddy/1.0"})

    with urllib.request.urlopen(request, timeout=60) as response, open(partial_file, "wb") as out:
        total_bytes = int(response.headers.get("Content-Length") or 0)
        bytes_so_far = 0

        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
            bytes_so_far += len(chunk)

            if total_bytes:
                job["pct"] = start_pct + (end_pct - start_pct) * bytes_so_far // total_bytes
                job["msg"] = f"{bytes_so_far >> 20} of {total_bytes >> 20} MB"

    os.replace(partial_file, save_to)


def download_model(job, which):
    file_name, url = MODEL_DOWNLOADS[which]
    os.makedirs(MODELS_FOLDER, exist_ok=True)
    download_file(url, os.path.join(MODELS_FOLDER, file_name), job)

    if APP:   # APP is None when run from the installer with --setup
        APP.models = find_models()
        if not APP.default or which == "smart":
            APP.default = file_name


def install_engine(job):
    if which_engine():
        return

    # Try the easy way first: a prebuilt pip package.
    job["msg"] = "Installing the AI engine (a few minutes)..."
    result = subprocess.run(
        [
            sys.executable, "-m", "pip", "install", "--prefer-binary", "llama-cpp-python",
            "--extra-index-url", "https://abetlen.github.io/llama-cpp-python/whl/cpu",
        ],
        capture_output=True,
        text=True,
        **NO_WINDOW,
    )
    if result.returncode == 0 and which_engine():
        return

    # If pip didn't work, download llama.cpp's own program from GitHub.
    job["msg"] = "Downloading llama.cpp instead..."
    job["pct"] = 10

    # The release files are named like llama-b12359-bin-win-cpu-x64.zip
    # (Linux ones are .tar.gz now, older ones were .zip).
    if sys.platform == "win32":
        release_file_endings = ("bin-win-cpu-x64.zip",)
    elif sys.platform.startswith("linux") and os.uname().machine == "x86_64":
        release_file_endings = ("bin-ubuntu-x64.tar.gz", "bin-ubuntu-x64.zip")
    else:
        raise RuntimeError("Couldn't install the engine here. On Android, run install-android-termux.sh.")

    latest_release = json.load(urllib.request.urlopen(urllib.request.Request(
        "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest",
        headers={"User-Agent": "PreppersBuddy/1.0"},
    ), timeout=60))
    asset = next(
        (asset for ending in release_file_endings
         for asset in latest_release["assets"] if asset["name"].endswith(ending)),
        None,
    )
    if not asset:
        raise RuntimeError("Couldn't find llama.cpp's download for this computer.")

    os.makedirs(BIN_FOLDER, exist_ok=True)
    archive_path = os.path.join(BIN_FOLDER, asset["name"])
    download_file(asset["browser_download_url"], archive_path, job, 10, 95)

    if archive_path.endswith(".zip"):
        import zipfile
        with zipfile.ZipFile(archive_path) as archive:
            archive.extractall(BIN_FOLDER)
    else:
        import tarfile
        with tarfile.open(archive_path) as archive:
            archive.extractall(BIN_FOLDER, filter="data") if hasattr(tarfile, "data_filter") else archive.extractall(BIN_FOLDER)
    os.remove(archive_path)

    # Linux needs the programs marked as runnable.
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
        which: os.path.exists(os.path.join(MODELS_FOLDER, file_name))
        for which, (file_name, _) in MODEL_DOWNLOADS.items()
    }
    return {
        "python": sys.version.split()[0],
        "engine": which_engine(),
        "models": have_model,
        "any_model": bool(find_models()),
        "jobs": JOBS,
        "platform": sys.platform,
    }


# =====================================================================
#  Putting a question together for the model
# =====================================================================

def build_messages(question, results):
    """
    Give the model the best 3 passages (or fewer) as notes.
    Small models get confused by too much text, so this keeps it short.
    """
    notes = []
    words_used = 0
    best_score = results[0][0] if results else 0

    for score, passage in results[:3]:
        # Skip passages that are a lot worse than the best one.
        if score < 0.55 * best_score:
            continue

        word_limit = 260 if passage["s"] == "note" else 120
        text = " ".join(passage["x"].split()[:word_limit])
        text_words = len(text.split())

        if words_used + text_words > 420:
            break

        notes.append(f"[{passage['t']}]\n{text}")
        words_used += text_words

    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "Notes:\n" + "\n\n".join(notes) + f"\n\nQuestion: {question}"},
    ]


class App:
    def __init__(self, args):
        started = time.time()
        pack_path = os.path.join(APP_FOLDER, "data", "pack.json.gz")
        with gzip.open(pack_path, "rt", encoding="utf8") as pack_file:
            self.index = SearchIndex(json.load(pack_file))
        print(f"Loaded {self.index.count} passages in {time.time() - started:.1f}s")

        self.threads = args.threads or max(1, min(8, os.cpu_count() or 4))
        self.models = find_models()
        self.brains = {}

        # On a PC use the biggest (smartest) model by default. --fast picks the smallest.
        smallest_first = sorted(self.models, key=lambda name: os.path.getsize(os.path.join(MODELS_FOLDER, name)))
        if not smallest_first:
            self.default = None
        elif args.model:
            self.default = args.model
        elif args.fast:
            self.default = smallest_first[0]
        else:
            self.default = smallest_first[-1]

        # Load the model in the background so the window opens right away.
        if self.default:
            threading.Thread(target=self.brain, args=(self.default,), daemon=True).start()

    def brain(self, model_name):
        # If this model failed before because no engine was installed, try again now.
        old = self.brains.get(model_name)
        if old and not old.kind and which_engine():
            del self.brains[model_name]

        if model_name not in self.brains:
            new_brain = Brain(os.path.join(MODELS_FOLDER, model_name), self.threads)
            self.brains[model_name] = new_brain

            # Run the system prompt through once so the first real question is quicker.
            if new_brain.kind:
                warm_up = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": "hi"}]
                for _ in new_brain.stream(warm_up, max_tokens=1):
                    pass

        return self.brains[model_name]


# =====================================================================
#  The web server the app window talks to
# =====================================================================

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
        pass   # keep the terminal quiet

    def send(self, status, body, content_type="application/json"):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]

        if path == "/api/info":
            info = {
                "models": APP.models,
                "default": APP.default,
                "passages": APP.index.count,
                "loaded": {name: brain.kind for name, brain in APP.brains.items()},
            }
            return self.send(200, json.dumps(info))

        if path == "/api/setup":
            return self.send(200, json.dumps(setup_status()))

        if path == "/api/quit":
            self.send(200, "{}")
            threading.Thread(target=shut_down).start()
            return

        # Anything else is a file from the web folder.
        file_name = "index.html" if path == "/" else path.lstrip("/")
        full_path = os.path.normpath(os.path.join(WEB_FOLDER, file_name))
        if not full_path.startswith(WEB_FOLDER) or not os.path.isfile(full_path):
            return self.send(404, "not found", "text/plain")

        extension = file_name.rsplit(".", 1)[-1]
        content_type = FILE_TYPES.get(extension, "application/octet-stream")
        if content_type.startswith("text"):
            content_type += "; charset=utf-8"

        with open(full_path, "rb") as f:
            self.send(200, f.read(), content_type)

    def do_POST(self):
        # Buttons on the welcome screen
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

        length = int(self.headers.get("Content-Length", 0))
        request = json.loads(self.rfile.read(length) or b"{}")
        question = (request.get("q") or "").strip()[:500]
        model_name = request.get("model") or APP.default

        started = time.time()
        results = APP.index.search(question, 6)

        # The answer is sent back as a stream of small events.
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

        def send_event(kind, data):
            self.wfile.write(f"event: {kind}\ndata: {json.dumps(data)}\n\n".encode())
            self.wfile.flush()

        def ms_since_start():
            return int((time.time() - started) * 1000)

        sources = [{"t": p["t"], "s": p["s"], "x": p["x"][:1500]} for _, p in results[:4]]
        send_event("sources", sources)

        # "Guide only" mode, or no model downloaded yet
        if request.get("searchOnly") or model_name not in APP.models:
            return send_event("done", {"ms": ms_since_start(), "mode": "search"})

        brain = APP.brain(model_name)
        if not brain.kind:
            return send_event("done", {"ms": ms_since_start(), "mode": "search", "note": "no model runtime found"})

        first_word_at = None
        token_count = 0
        try:
            for piece in brain.stream(build_messages(question, results)):
                if first_word_at is None:
                    first_word_at = time.time() - started
                token_count += 1
                send_event("tok", piece)
        except (BrokenPipeError, ConnectionResetError):
            return   # they closed the window mid-answer

        total_time = time.time() - started
        send_event("done", {
            "ms": int(total_time * 1000),
            "first_ms": int((first_word_at or total_time) * 1000),
            "tokens": token_count,
            "mode": model_name,
        })


def shut_down():
    """Close any llama-server programs we started, then exit."""
    time.sleep(0.3)
    for brain in APP.brains.values():
        if getattr(brain, "proc", None):
            brain.proc.terminate()
    os._exit(0)


def open_window(url):
    """Open the app in its own window (no tabs or address bar) if Edge or Chrome is around."""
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

    # No Chromium browser, so just use the normal one.
    webbrowser.open(url)


def local_ip_address():
    """The address other devices on your Wi-Fi can reach this computer at."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.connect(("10.255.255.255", 1))   # nothing is actually sent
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
    """Install the engine and models from a terminal, showing progress as text lines."""
    steps = [("AI engine", install_engine)]
    for which in model_names:
        label = "Smart AI" if which == "smart" else "Fast AI"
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
        print("You can finish this later from the app's welcome screen.", flush=True)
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
    parser.add_argument("--setup", metavar="fast,smart",
                        help="install the AI engine and these models, print progress, then quit (used by the installers)")
    args = parser.parse_args()

    if args.setup is not None:
        sys.exit(run_setup([name for name in args.setup.split(",") if name in MODEL_DOWNLOADS]))

    # Clicked the icon while it's already open? Just show the window again.
    url = f"http://127.0.0.1:{args.port}/"
    if not args.lan and already_running(args.port):
        if not args.no_window:
            open_window(url)
        return

    APP = App(args)

    host = "0.0.0.0" if args.lan else "127.0.0.1"
    server = ThreadingHTTPServer((host, args.port), RequestHandler)
    print("Prepper's Buddy running at", url)

    if args.lan:
        try:
            print(f"On your phone (same Wi-Fi) open: http://{local_ip_address()}:{args.port}/")
        except Exception:
            pass

    if not args.no_window:
        threading.Timer(0.5, open_window, args=(url,)).start()

    server.serve_forever()


if __name__ == "__main__":
    main()
