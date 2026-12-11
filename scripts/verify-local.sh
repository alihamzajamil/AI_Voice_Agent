#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
python=backend/.venv/bin/python
export LLAMA_PORT="${VOICE_TEST_LLAMA_PORT:-11931}"
export BACKEND_PORT="${VOICE_TEST_PORT:-18080}"
export BACKEND_HOST=127.0.0.1
export VOICE_SYSTEM_PROMPT="You are a local voice assistant. Give brief, conversational answers. Use plain text suitable for speaking."
mkdir -p .local
run="$(mktemp -d "$root/.local/verify.XXXXXX")"
export DATABASE_URL="sqlite+aiosqlite:///$run/voice.db"
export VOICE_TEST_FIXTURES="$run/fixtures"

printf 'Local verification logs are in %s\n' "$run"
"$python" - <<'PY'
import os
import socket

ports = {int(os.environ[key]) for key in ("LLAMA_PORT", "BACKEND_PORT")}
if len(ports) != 2 or not all(1 <= port <= 65535 for port in ports):
    raise SystemExit("Choose two different valid test ports.")
for port in ports:
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(("127.0.0.1", port))
        except OSError as error:
            raise SystemExit(f"Test port {port} is unavailable: {error}") from error
PY

"$python" -m backend.tests.live_fixtures "$VOICE_TEST_FIXTURES"
llama_pid=
api_pid=
cleanup() {
    for pid in "$api_pid" "$llama_pid"; do
        [[ -z "$pid" ]] || kill "$pid" 2>/dev/null || true
    done
    for pid in "$api_pid" "$llama_pid"; do
        [[ -z "$pid" ]] || wait "$pid" 2>/dev/null || true
    done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

bash scripts/start-llama.sh > "$run/llama.log" 2>&1 &
llama_pid=$!
"$python" -m backend.main > "$run/api.log" 2>&1 &
api_pid=$!

"$python" - <<'PY'
import os
from time import sleep

import httpx

with httpx.Client(base_url=f"http://127.0.0.1:{os.environ['BACKEND_PORT']}", timeout=3, trust_env=False) as client:
    for _ in range(60):
        try:
            response = client.get("/api/health")
            if response.is_success:
                if response.json()["vad"] != "ready":
                    raise SystemExit("Install Silero with bash scripts/setup-vad.sh before running the local suite.")
                break
        except httpx.TransportError:
            pass
        sleep(0.5)
    else:
        raise SystemExit("FastAPI or the models did not become ready. See the verification logs.")
PY

RUN_LOCAL_LLM_TESTS=1 RUN_LIVE_STACK_TESTS=1 "$python" -m pytest -q backend/tests
