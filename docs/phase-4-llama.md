# Phase 4 · Local language model

The setup script installs the upstream llama.cpp b12977 archive for Intel macOS and the official Qwen2.5-1.5B-Instruct Q4_K_M GGUF, which is 1.12 GB. It checks both downloads against their published SHA-256 digests. The engine is MIT licensed and the weights are Apache 2.0. [llama.cpp release](https://github.com/ggml-org/llama.cpp/releases/tag/b12977), [engine license](https://github.com/ggml-org/llama.cpp/blob/b12977/LICENSE), [Qwen weights and license](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/blob/main/qwen2.5-1.5b-instruct-q4_k_m.gguf)

## Reproduce

From the project root, run the installer and start the server.

```sh
bash scripts/setup-llama.sh
bash scripts/start-llama.sh
```

Run the client or live test from another terminal in the project root.

```sh
curl --noproxy 127.0.0.1 --fail http://127.0.0.1:9931/health
backend/.venv/bin/python -m backend.services.llama
RUN_LOCAL_LLM_TESTS=1 backend/.venv/bin/python -m pytest -q backend/tests
```

Press Ctrl+D to exit the chat and Ctrl+C in the server terminal when finished. Use `--system` to customize the prompt for the current chat. For a different port, set `LLAMA_PORT` for the server and live test and pass the matching `--port` to the client.

The server loads the GGUF from disk and listens on loopback in offline mode. The async Python client calls `/v1/chat/completions` and sends the current messages on each turn. The terminal client keeps its history in memory. It currently asks for at most 128 tokens per reply. [llama.cpp server documentation](https://github.com/ggml-org/llama.cpp/blob/b12977/tools/server/README.md)

## Intel Mac baseline

The server used four CPU threads, one conversation slot, and a 2,048-token context. The listener was verified at `127.0.0.1:9931`. The model answered a follow-up about the cat named Juniper using the first turn's context.

| Prompt | Generated tokens | Local HTTP round trip | Server decode rate |
| --- | ---: | ---: | ---: |
| Explain why the sky is blue | 33 | 1.86 s | 23.30 tokens/s |
| Give a desk organization tip | 34 | 1.56 s | 23.64 tokens/s |
| Suggest a quick breakfast | 24 | 1.21 s | 23.49 tokens/s |

The server used about 1.78 GiB of resident memory after the runs. These measurements cover short text prompts with the model already loaded. Longer conversation histories and full voice turns will be measured in later phases.

All 16 backend tests passed with the live model enabled, including the earlier Whisper checks and the Qwen follow-up.
