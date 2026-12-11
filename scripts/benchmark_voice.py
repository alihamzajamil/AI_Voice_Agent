"""Measure repeated WAV turns against a running local FastAPI server."""

import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import httpx


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav", type=Path)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--runs", type=int, default=8)
    args = parser.parse_args()
    if args.runs < 2 or not 1 <= args.port <= 65535:
        parser.error("Use at least two runs and a valid API port.")

    try:
        wav = args.wav.read_bytes()
        samples = []
        with httpx.Client(base_url=f"http://127.0.0.1:{args.port}", timeout=180, trust_env=False) as client:
            for index in range(args.runs):
                started = perf_counter()
                response = client.post("/api/voice", content=wav, headers={"Content-Type": "audio/wav"})
                wall = (perf_counter() - started) * 1000
                response.raise_for_status()
                turn = response.json()
                samples.append({
                    "run": index + 1,
                    "transcript": turn["transcript"],
                    "reply": turn["reply"],
                    "language": turn["language"],
                    "engine": turn["audio"]["engine"],
                    "latency_ms": {**turn["latency_ms"], "http_round_trip": round(wall, 1)},
                })
    except (OSError, httpx.HTTPError, ValueError, KeyError) as error:
        parser.exit(1, f"Voice benchmark: {error}\n")

    warm = samples[1:]
    print(json.dumps({
        "input": str(args.wav),
        "first_run_ms": samples[0]["latency_ms"],
        "repeat_median_ms": {key: round(median(sample["latency_ms"][key] for sample in warm), 1)
                             for key in warm[0]["latency_ms"]},
        "samples": samples,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
