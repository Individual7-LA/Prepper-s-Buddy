import gc
import os
import sys

import numpy as np

from zfq.huffman import is_escape
from zfq.model import all_linear_names
from zfq.weights import load_hf
from zfq.write_zq2 import EMBEDDING, all_norms, matrix_blob, round_embedding, write_file

model_dir, table_path, out = sys.argv[1:4]
embed_bits = float(sys.argv[sys.argv.index("--embed-bits") + 1]) if "--embed-bits" in sys.argv else 4.0
tensors, config = load_hf(model_dir)
table = np.load(table_path)
blobs, escapes, total = [], 0, 0
for name in all_linear_names(config):
    codes = table[name + ":codes"].astype(np.int16)
    assert codes.shape == tensors[name].shape, name
    blobs.append((1, matrix_blob(codes, table[name + ":step"], (1 / table[name + ":gain"]).astype(np.float32))))
    escapes += int(is_escape(codes).sum())
    total += codes.size
    del tensors[name], codes
    gc.collect()
norms = all_norms(tensors, config)
blobs.append((1, matrix_blob(*round_embedding(tensors.pop(EMBEDDING), embed_bits))))
gc.collect()
write_file(out, config, norms, blobs, tied=True)
print("wrote", out, f"{os.path.getsize(out) / 1e9:.4f} GB, escapes {100 * escapes / total:.3f}%")
