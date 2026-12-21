import gzip
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

source = json.load(open(sys.argv[1], encoding="utf8"))
merges = [pair if isinstance(pair, str) else " ".join(pair) for pair in source["model"]["merges"]]
data = {
    "vocab": source["model"]["vocab"],
    "merges": merges,
    "special": {token["content"]: token["id"] for token in source["added_tokens"]},
}
out = os.path.join(HERE, "..", "app", "data", "qwen3-tokenizer.json.gz")
with gzip.open(out, "wt", encoding="utf8", compresslevel=9) as f:
    json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
print(out, os.path.getsize(out) // 1024, "KB")
