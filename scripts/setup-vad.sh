#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
destination="$root/models/silero"
revision=63d4a2a7bfce8cd9bb39ed8fa0afcb5236d73e01
source="https://raw.githubusercontent.com/snakers4/silero-vad/$revision"
mkdir -p "$destination"

download() {
    local url="$1" path="$2" sha="$3" temporary
    if [[ -f "$path" ]]; then
        printf '%s  %s\n' "$sha" "$path" | shasum -a 256 -c -
        return
    fi
    temporary="$(mktemp "$path.XXXXXX")"
    if curl -fLsS --connect-timeout 15 --max-time 90 --output "$temporary" "$url" &&
        printf '%s  %s\n' "$sha" "$temporary" | shasum -a 256 -c -; then
        mv "$temporary" "$path"
    else
        rm -f "$temporary"
        return 1
    fi
}

download "$source/LICENSE" "$destination/LICENSE" \
    2e63e9a38b6e8fc0c7bc37ce174caca1862870856c6daf5697cfb785e925520b
download "$source/src/silero_vad/data/silero_vad_16k_op15.onnx" "$destination/silero_vad_16k_op15.onnx" \
    59892301a48e373121ff29ef512598b4e5ff7ebba1a461e05d490fb3c21b354b
