import json
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "app"))
from qwen_tokenizer import Tokenizer

HERE = os.path.dirname(os.path.abspath(__file__))
tokenizer = Tokenizer(os.path.join(HERE, "..", "..", "app", "data", "qwen3-tokenizer.json.gz"))

examples = [json.loads(line)["messages"] for line in open(sys.argv[1], encoding="utf8")]
random.Random(7).shuffle(examples)

pieces = []
for messages in examples:
    text = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages)
    ids = tokenizer.encode(text)
    if len(ids) >= 128:
        pieces.append(ids[-128:])
    if len(pieces) == 64:
        break

import array
with open(sys.argv[2], "wb") as f:
    array.array("i", [token for piece in pieces for token in piece]).tofile(f)
print(len(pieces), "pieces of 128 tokens ->", sys.argv[2])
