#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

uv sync --project backend --locked --no-build --python 3.12
mkdir -p models/kokoro models/piper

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

kokoro_revision=468588286ebb2dd77c25b9771e5d165896538cce
kokoro_url="https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/$kokoro_revision"
download_verified "$kokoro_url/onnx/model.onnx?download=true" models/kokoro/model.onnx \
    8fbea51ea711f2af382e88c833d9e288c6dc82ce5e98421ea61c058ce21a34cb
download_verified "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin" \
    models/kokoro/voices-v1.0.bin bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d

piper_revision=cf910fb59f1d79ab3b625a63993a108751c6c25d
piper_url="https://huggingface.co/rhasspy/piper-voices/resolve/$piper_revision/en/en_US/hifi_tts_92/medium"
piper_model=en_US-hifi_tts_92-medium.onnx
download_verified "$piper_url/$piper_model?download=true" "models/piper/$piper_model" \
    14d19c09e5b08c9416ef856fd669118f91813b0772714e3d989adbd70f05ff91
download_verified "$piper_url/$piper_model.json?download=true" "models/piper/$piper_model.json" \
    b21f81aea9870e24198645738bd5b95591982ceece2d240fb8eddc59ed50d73f
download_verified "$piper_url/MODEL_CARD?download=true" models/piper/MODEL_CARD \
    62cafa98605100626d876aadcfd3dfa961cac263fa338b1fe17fe0989545e700
