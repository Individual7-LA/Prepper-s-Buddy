#!/bin/bash
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
CACHE=${BUDDY_CACHE:-$HERE/../.cache}
OUT=$HERE/bin
mkdir -p "$CACHE" "$OUT"
SDIST=$CACHE/llama_cpp_python-0.3.38.tar.gz
SDIST_SHA=0570c9736b5e2a239b651da18687238eeba7fc2369dcdfd8cbb009dc1321e23f
if ! echo "$SDIST_SHA  $SDIST" | sha256sum -c --quiet 2>/dev/null; then
  python3 -m pip download --no-deps --no-binary :all: llama-cpp-python==0.3.38 -d "$CACHE"
  echo "$SDIST_SHA  $SDIST" | sha256sum -c --quiet
fi
LLAMA_DIR=$CACHE/llama_cpp_python-0.3.38/vendor/llama.cpp
[ -d "$LLAMA_DIR" ] || tar xzf "$SDIST" -C "$CACHE"
if ! command -v zig >/dev/null; then
  python3 -m pip install --target "$CACHE/zig" ziglang==0.17.1
  export PATH=$CACHE/zig/ziglang:$PATH
fi
TOOLS=$CACHE/zig-wrappers
mkdir -p "$TOOLS"
printf '#!/bin/sh\nexec zig cc -target "$ZIG_TARGET" "$@"\n' > "$TOOLS/cc"
printf '#!/bin/sh\nexec zig c++ -target "$ZIG_TARGET" "$@"\n' > "$TOOLS/c++"
chmod +x "$TOOLS/cc" "$TOOLS/c++"
X86_FAST="-DGGML_SSE42=ON -DGGML_AVX=ON -DGGML_AVX2=ON -DGGML_FMA=ON -DGGML_F16C=ON -DGGML_BMI2=ON"
X86_BASIC="-DGGML_SSE42=ON -DGGML_AVX=OFF -DGGML_AVX2=OFF -DGGML_FMA=OFF -DGGML_F16C=OFF -DGGML_BMI2=OFF"
build () {
  name=$1; target=$2; system=$3; cpu=$4; result=$5; shift 5
  export ZIG_TARGET=$target
  cmake -S "$HERE" -B "$CACHE/engine-$name" -G Ninja -DCMAKE_BUILD_TYPE=Release -DLLAMA_DIR="$LLAMA_DIR" \
    -DCMAKE_SYSTEM_NAME=$system -DCMAKE_SYSTEM_PROCESSOR=$cpu \
    -DCMAKE_C_COMPILER="$TOOLS/cc" -DCMAKE_CXX_COMPILER="$TOOLS/c++" -DCMAKE_EXE_LINKER_FLAGS="-static" "$@" > /dev/null
  cmake --build "$CACHE/engine-$name" --target buddy-brain -j"$(nproc)" > /dev/null
  binary=$CACHE/engine-$name/buddy-brain
  [ -f "$binary" ] || binary=$binary.exe
  case $target in
    aarch64*) aarch64-linux-gnu-strip -o "$OUT/$result" "$binary" ;;
    *windows*) x86_64-w64-mingw32-strip -o "$OUT/$result" "$binary" ;;
    *) strip -o "$OUT/$result" "$binary" ;;
  esac
  echo "built $result"
}
build linux-avx2 x86_64-linux-musl Linux x86_64 buddy-brain-linux-avx2 $X86_FAST
build linux-basic x86_64-linux-musl Linux x86_64 buddy-brain-linux-basic $X86_BASIC
build windows-avx2 x86_64-windows-gnu Windows AMD64 buddy-brain-avx2.exe $X86_FAST
build windows-basic x86_64-windows-gnu Windows AMD64 buddy-brain-basic.exe $X86_BASIC
build android-fast aarch64-linux-musl Linux aarch64 libbrain-fast.so -DCMAKE_C_FLAGS=-mcpu=cortex_a55 -DCMAKE_CXX_FLAGS=-mcpu=cortex_a55
build android-basic aarch64-linux-musl Linux aarch64 libbrain-basic.so -DCMAKE_C_FLAGS=-mcpu=generic -DCMAKE_CXX_FLAGS=-mcpu=generic
