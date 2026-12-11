#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

if [[ "$(uname -s)" != Darwin || "$(uname -m)" != x86_64 ]]; then
    printf 'This setup script targets Intel macOS.\n' >&2
    exit 1
fi

build=b12977
archive_name="llama-$build-bin-macos-x64.tar.gz"
archive=".local/tools/$archive_name"
archive_sha256=3c8fd1a9910907f13bb47481499222bad2ad47d23772347cb1c16663ace83a0f
tool_dir=".local/tools/llama-$build"
model="models/qwen2.5-1.5b-instruct-q4_k_m.gguf"
model_revision=dd26da440ef0330c47919d1ecae0966d24022222
model_sha256=6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e

mkdir -p .local/tools models

check_sha256() {
    printf '%s  %s\n' "$1" "$2" | shasum -a 256 -c -
}

download_verified() {
    local url="$1" path="$2" digest="$3"
    if [[ -f "$path" ]]; then
        check_sha256 "$digest" "$path"
        return
    fi

    if [[ ! -f "$path.part" ]] || ! check_sha256 "$digest" "$path.part" >/dev/null 2>&1; then
        printf 'Downloading %s\n' "${path##*/}"
        curl -4 -fLsS --connect-timeout 15 --max-time 600 --continue-at - --output "$path.part" "$url"
    fi
    check_sha256 "$digest" "$path.part"
    mv "$path.part" "$path"
}

download_verified "https://github.com/ggml-org/llama.cpp/releases/download/$build/$archive_name" \
    "$archive" "$archive_sha256"
if [[ ! -d "$tool_dir" ]]; then
    staging="$(mktemp -d .local/tools/.llama.XXXXXX)"
    trap 'rm -rf -- "$staging"' EXIT
    tar -xzf "$archive" -C "$staging"
    test -x "$staging/llama-$build/llama-server"
    mv "$staging/llama-$build" "$tool_dir"
fi
"$tool_dir/llama-server" --version

download_verified "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/$model_revision/${model##*/}?download=true" \
    "$model" "$model_sha256"
