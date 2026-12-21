#!/bin/bash
set -e
MERGED=$1; OUT=$2; LLAMA=$3; ZFQ=$4; TARGET=${5:-6.4}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$OUT"

PYTHONPATH="$LLAMA/gguf-py" python3 "$LLAMA/convert_hf_to_gguf.py" "$MERGED" --outtype bf16 --outfile "$OUT/prepperbuddy-1.7b-bf16.gguf"
"$LLAMA/build/bin/llama-quantize" "$OUT/prepperbuddy-1.7b-bf16.gguf" "$OUT/prepperbuddy-1.7b-q4_k_m.gguf" Q4_K_M
rm "$OUT/prepperbuddy-1.7b-bf16.gguf"

python3 "$HERE/zfq/make_calib.py" "$HERE/train.jsonl" "$OUT/calib_buddy.bin"
export PYTHONPATH="$ZFQ"
python3 "$HERE/zfq/stats_lowmem.py" "$MERGED" "$OUT/calib_buddy.bin" "$OUT/stats.npz"
cd "$ZFQ"
python3 -m zfq.quantize quantize "$MERGED" --stats "$OUT/stats.npz" --target "$TARGET" --out "$OUT/zfq_t$TARGET.npz"
python3 "$HERE/zfq/write_zq2_lowmem.py" "$MERGED" "$OUT/zfq_t$TARGET.npz" "$OUT/prepperbuddy-1.7b-zfq.zq2" --embed-bits 4.0
ls -la "$OUT"
