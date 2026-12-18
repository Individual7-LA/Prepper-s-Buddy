"""
Asks Prepper's Buddy every question in a file and times the answers.

Start the app first (python buddy.py --no-window), then:
    python evalq.py questions.txt qwen2.5-0.5b-instruct-q4_k_m.gguf results.json [port]
"""

import json
import sys
import time
import urllib.request


def ask(question, model, port):
    """Returns how long things took, the top source and the full answer."""
    started = time.time()
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/ask",
        json.dumps({"q": question, "model": model}).encode(),
        {"Content-Type": "application/json"},
    )

    sources, answer, finished = [], "", {}
    guide_ms = None
    event = None

    for raw_line in urllib.request.urlopen(request):
        line = raw_line.decode().strip()
        if line.startswith("event:"):
            event = line[len("event: "):]
        elif line.startswith("data:"):
            data = json.loads(line[len("data: "):])
            if event == "sources":
                sources = [source["t"] for source in data]
                guide_ms = int((time.time() - started) * 1000)
            elif event == "tok":
                answer += data
            else:
                finished = data

    return {
        "q": question,
        "guide_ms": guide_ms,
        "top_source": sources[0] if sources else None,
        "first_ms": finished.get("first_ms"),
        "total_ms": finished.get("ms"),
        "tokens": finished.get("tokens"),
        "answer": answer,
    }


def main():
    questions_file, model, results_file = sys.argv[1:4]
    port = int(sys.argv[4]) if len(sys.argv) > 4 else 8090

    with open(questions_file) as f:
        questions = [line.strip() for line in f if line.strip()]

    results = []
    for question in questions:
        result = ask(question, model, port)
        results.append(result)
        print(f"{question[:50]:50} guide {result['guide_ms']}ms  first {result['first_ms']}ms  "
              f"total {result['total_ms']}ms | {result['top_source']}", flush=True)

    with open(results_file, "w") as f:
        json.dump(results, f, indent=1)


if __name__ == "__main__":
    main()
