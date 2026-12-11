#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

if [[ "$(uname -s)" != Darwin || "$(uname -m)" != x86_64 ]]; then
    printf 'This setup script targets Intel macOS.\n' >&2
    exit 1
fi

cmake_bin="${CMAKE_BIN:-cmake}"
if ! command -v "$cmake_bin" >/dev/null 2>&1 && [[ -z "${CMAKE_BIN:-}" ]]; then
    cmake_bin=/usr/local/opt/cmake/bin/cmake
fi
if ! command -v "$cmake_bin" >/dev/null 2>&1; then
    printf 'Set CMAKE_BIN to the path of an installed CMake executable.\n' >&2
    exit 1
fi

version=1.9.6
source_dir=".local/src/whisper.cpp-$version"
archive=".local/src/whisper.cpp-v$version.tar.gz"
build_dir=".local/tools/whisper.cpp-$version"
model="models/ggml-base.bin"
model_revision=fb5ed9369c26eaf08392504d8446da431e0fffb9
model_sha256=60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe

mkdir -p .local/src .local/tools models

download() {
    curl -4 -fLsS --retry 2 --connect-timeout 15 --max-time 300 \
        --output "$2" "$1"
}

if [[ ! -f "$source_dir/CMakeLists.txt" ]]; then
    if [[ ! -f "$archive" ]]; then
        printf 'Downloading Whisper.cpp v%s.\n' "$version"
        download "https://codeload.github.com/ggml-org/whisper.cpp/tar.gz/refs/tags/v$version" "$archive.part"
        tar -tzf "$archive.part" >/dev/null
        mv "$archive.part" "$archive"
    fi
    tar -xzf "$archive" -C .local/src
fi

check_model() {
    printf '%s  %s\n' "$model_sha256" "$1" | shasum -a 256 -c -
}

if [[ -f "$model" ]]; then
    check_model "$model"
else
    printf 'Downloading the multilingual Whisper base model (142 MiB).\n'
    download "https://huggingface.co/ggerganov/whisper.cpp/resolve/$model_revision/ggml-base.bin?download=true" "$model.part"
    check_model "$model.part"
    mv "$model.part" "$model"
fi

"$cmake_bin" -S "$source_dir" -B "$build_dir" \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES=x86_64 \
    -DBUILD_SHARED_LIBS=OFF -DGGML_METAL=OFF -DGGML_OPENMP=OFF \
    -DWHISPER_BUILD_IS_DEV=OFF -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_SERVER=OFF
"$cmake_bin" --build "$build_dir" --target whisper-cli --parallel 4
"$build_dir/bin/whisper-cli" --version
