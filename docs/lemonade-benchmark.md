# Ollama vs AMD Lemonade: RingKeeper local-AI benchmark

**Short version:** on the same PC, same model weights and same prompts, Lemonade answered about as
fast as Ollama to the first word and generated text ~8 % faster. Either is far faster than a
morning note needs (a full note takes about half a second once the model is loaded). The point of
the Lemonade backend is choice: AMD GPUs and Ryzen AI PCs get a first-class, AMD-supported server,
and RingKeeper's privacy rules stay exactly the same.

## Setup (2026-12-05)

| | |
| --- | --- |
| CPU | Intel Core Ultra 7 265K (20 threads) |
| GPU | NVIDIA GeForce RTX 5070 Ti, 16 GB, driver 617.42 |
| OS | Windows 11 + WSL2 (Arch Linux, kernel 6.6.87.2-microsoft-standard), 32 GB given to WSL |
| Ollama | 0.40.18 (Linux build, user-space, CUDA runner), `qwen3:4b-instruct-2507-q4_K_M`, ctx 4096 |
| Lemonade | 2026.50.5 (Linux embeddable build), llama.cpp b12973 **CUDA** backend (sm_120), `Qwen3-4B-Instruct-2507-GGUF` (unsloth Q4_K_M) |
| Client | `tools/bench_ai.py`, Python 3.14, stdlib only, both servers on 127.0.0.1 |

Both servers run the same model: Qwen3 4B Instruct 2507 at Q4_K_M quantization (Ollama's library
build and unsloth's GGUF). Both ran fully on the GPU. This machine has no AMD GPU, so Lemonade
used its llama.cpp CUDA backend; see "Vulkan" below for why.

## Method

- **Prompts.** RingKeeper's real prompts, built from **synthetic** sleep data (the test suite's
  `fake_nights`, 21 nights). No personal data.
  - `note`: the morning-note prompt (system rules + JSON context, ~970 prompt tokens), replies of ~55–66 tokens, `max_tokens` 200.
  - `long`: a chat question asking for a ~400-word walk-through (~870 prompt tokens), replies of ~620–660 tokens, `max_tokens` 700.
- **Settings.** Streaming on, temperature 0, seed 7. Ollama via `/api/chat`; Lemonade via the
  OpenAI-compatible `/api/v1/chat/completions`.
- **No prompt caching.** Each request starts with a unique run id, so neither server can reuse a
  cached prompt; every run pays the full prompt cost.
- **Runs.** One warm-up (also loads the model, not counted), then 5 measured runs per provider.
  Both models stayed loaded on the GPU side by side (3–4 GB each, well within 16 GB).
- **Metrics** (measured in the client the same way for both):
  - *TTFT*: request sent → first non-empty content chunk.
  - *Decode tok/s*: (generated tokens − 1) / (total − TTFT); token counts are server-reported.
  - *Total*: request sent → stream finished.

Reproduce: `python3 -I tools/bench_ai.py --runs 5 --markdown` and
`python3 -I tools/bench_ai.py --runs 5 --scenario long --max-tokens 700 --markdown`.
Raw results: [`docs/bench/2026-12-05-note.json`](bench/2026-12-05-note.json),
[`docs/bench/2026-12-05-long.json`](bench/2026-12-05-long.json).

## Results (median of 5; min–max in brackets)

**`note`: the real morning note**

| Provider | TTFT (s) | Decode tok/s | Total (s) | Tokens |
| --- | --- | --- | --- | --- |
| Ollama 0.40.18 | 0.194 (0.190–0.224) | 180.7 (159.0–188.6) | 0.535 (0.512–0.578) | 59 |
| Lemonade 2026.50.5 (CUDA) | 0.190 (0.189–0.197) | 196.1 (194.4–198.9) | 0.521 (0.462–0.529) | 66 |

**`long`: a ~400-word chat answer**

| Provider | TTFT (s) | Decode tok/s | Total (s) | Tokens |
| --- | --- | --- | --- | --- |
| Ollama 0.40.18 | 0.227 (0.220–0.235) | 185.1 (183.8–187.0) | 3.69 (3.68–3.80) | 648 |
| Lemonade 2026.50.5 (CUDA) | 0.262 (0.225–0.292) | 199.3 (196.6–200.2) | 3.52 (3.39–3.56) | 638 |

Reading it:

- **Generation speed:** Lemonade was ~8 % faster in both tests (196 vs 181 and 199 vs 185 tok/s)
  and more consistent from run to run.
- **Time to first token:** a tie on the short prompt; Ollama was ~35 ms faster on the long one.
  Neither difference is noticeable in the app.
- **Model load (cold start):** in our end-to-end test the very first Ollama note took 71 s
  (model load from disk after a long idle), the first Lemonade request ~2 s right after `pull`.
  Cold-start depends heavily on disk cache, so we don't rank on it.

## Vulkan (what AMD GPUs use) on this machine

Lemonade's `llamacpp:vulkan` backend is the usual choice on Radeon GPUs. We could not get a fair
Vulkan number on this NVIDIA test PC:

- **WSL2:** there is no Vulkan driver in the WSL distro (no Mesa Dozen; installing one needs root),
  so llama.cpp fell back to the CPU: **~16 tok/s**.
- **Windows build, started headless from WSL:** Vulkan picked the Intel iGPU first (`Vulkan0`),
  **~26 tok/s**. Pinning the RTX (`--llamacpp-device Vulkan1`) gave **~27 tok/s**, so something in this
  setup (likely the non-interactive session) still held it back. Not representative.

We'd welcome Vulkan/ROCm/NPU numbers from AMD hardware: run the two commands above and open a
hardware report issue (never include personal health data).

## Caveats

- One machine, one model, 5 runs each. Small, honest, reproducible; not a lab study.
- Ollama ran at ctx 4096 (RingKeeper's setting); Lemonade sized its own context (~68k tokens, from
  free VRAM). Prompts are under 1k tokens, so this barely matters for speed, but Lemonade reserves
  more VRAM for the KV cache. Set Lemonade's `ctx_size` option to 4096 (see `lemonade config`) to match.
- Both are llama.cpp underneath; differences come from build flags, versions and scheduling.
