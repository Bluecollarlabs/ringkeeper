# RingKeeper

**Your smart ring's sleep and recovery data — on your own PC and phone. No subscription. No cloud.**

RingKeeper works with **Oura Ring Gen 3/4/5 via the [open_oura](https://github.com/Th0rgal/open_oura)
protocol library**. It pulls the raw data straight off *your own* ring over Bluetooth, stores
it on *your own* computer, works out sleep, heart rate, HRV, temperature and recovery
trends with open formulas you can read, and (optionally) writes a plain-English morning note
with an AI model that runs **on your PC** — not in somebody's data center.

It's free, open-source research software from [Blue Collar Labs](https://github.com/Bluecollarlabs).

> ### ⚠️ Read this first
> - **Not affiliated with, endorsed by, or supported by Oura Health Oy.** "Oura" is their
>   trademark; we use the name only to say which hardware this works with.
> - **Not a medical device.** Nothing here diagnoses, treats or prevents anything. Talk to a
>   doctor about your health.
> - **Fatigue / readiness numbers are for awareness only — they are NOT a fitness-for-duty
>   determination.** Follow your employer's rules, your safety program and your own judgment.
>   A "good" score never means it's safe to climb, drive or work hot.
> - **Cycle tracking is awareness only — NOT contraception.** Do not use it to prevent pregnancy.
> - The Bluetooth protocol was **reverse-engineered** by the open_oura project for
>   interoperability with a device you own. A firmware update can break it at any time.
> - RingKeeper **never decrypts, uses or ships Oura's proprietary algorithms or models.** All
>   scores are our own open formulas, and they are *not* Oura's scores.
> - Using it means **factory-resetting your ring and leaving the Oura app**. You lose Oura's
>   app, cloud history and membership features for that ring. Export anything you want to
>   keep from the Oura app first.

---

## Who it's for

People who work long, early, late or rotating hours and want to *see* how they're actually
recovering:

- **Electricians, linemen, storm crews** — 16-hour restoration days, call-outs at 2 a.m.
- **HVAC and refrigeration techs** — heat days in attics and on rooftops.
- **Shift and night workers** — plants, hospitals, warehouses, public safety.
- **Contractors and the self-employed** — who don't want another monthly subscription.

## Why

- **Sleep, recovery and fatigue awareness** across long shifts, night work, back-to-back
  call-outs and heat. Spot the trend *before* the bad week.
- **No subscription.** Your ring, your data, your PC.
- **Your data stays with you.** It goes ring → your phone → your PC over a private
  [Tailscale](https://tailscale.com) link. Nothing is uploaded to Oura, us, or anyone else.
- **Local AI.** The optional morning note and "ask a question" chat use a small model
  running on your own PC through [Ollama](https://ollama.com) or
  [AMD Lemonade](https://github.com/lemonade-sdk/lemonade) (your pick). Only derived numbers are
  given to the model, and the code refuses to talk to anything that isn't on your own machine.
- **Open formulas.** Every score is a few lines of Python you can read and argue with.
- **Export or delete everything** from the dashboard at any time.

## What you need

| | |
| --- | --- |
| **Ring** | Oura Ring Gen 3, 4 or 5 that you own (most testing so far is on Gen 5; Gen 3/4 rely on open_oura's support — hardware reports welcome). It will be **factory-reset** and won't work with the Oura app afterwards (you can go back by resetting again and setting it up in the Oura app). |
| **PC** | Any Linux PC that's on most of the time (an old desktop or mini-PC is fine). Python 3 (tested on 3.14), stdlib only. macOS/Windows: the analysis and dashboard should work; the BLE CLI path is only tested on Linux. 6 GB GPU optional for fast local AI. |
| **Phone** | Android 10 or newer (for automatic syncing during the day). iPhone isn't supported yet. |
| **Free accounts** | [Tailscale](https://tailscale.com) (free personal plan) to connect phone ↔ PC privately. |
| **Time** | An evening for setup. Comfortable with a terminal, or have a friend who is. |

## Quick start

Full walkthrough: **[docs/GETTING-STARTED.md](docs/GETTING-STARTED.md)**. The short version:

```sh
git clone --recurse-submodules https://github.com/Bluecollarlabs/ringkeeper.git ~/ringkeeper
cd ~/ringkeeper
scripts/fetch-upstream.sh --build      # open_oura at the tested commit (+ the `oura` CLI)
cp config.example.env ringkeeper.env   # then edit: your Tailscale host name, ports, backups

# PC side: ingest service + dashboard (loopback only; Tailscale publishes them privately)
mkdir -m 700 -p server/data secrets data
python3 -I server/ingest.py serve &
python3 -I tools/dash_api.py &          # http://127.0.0.1:8091

# Phone side: build + install the Android app, pair the ring → docs/PHONE-SETUP.md
```

Every morning (cron or a systemd timer):

```sh
tools/morning_sync.sh --ai     # decode → analyze → dashboard → backup → morning note
```

## Run with AMD Lemonade

[Lemonade](https://github.com/lemonade-sdk/lemonade) is AMD's open-source local LLM server. It
speaks the OpenAI API and runs models with llama.cpp (Vulkan, ROCm, CUDA or CPU), and on Ryzen AI
PCs it can also use the NPU. RingKeeper can use it instead of Ollama. Nothing else changes: the
same derived numbers go in, the same safety checks run on what comes out, and the URL must still
be on your own machine.

**1. Install Lemonade.** Use the installer for your system from the
[releases page](https://github.com/lemonade-sdk/lemonade/releases) (`.deb` for Debian/Ubuntu,
`.rpm` for Fedora, `.msi` for Windows, `.pkg` for macOS). No-sudo option on any x86-64 Linux
(this is what we tested):

```sh
V=2026.50.5; mkdir -p ~/.cache/lemonade-dl && cd ~/.cache/lemonade-dl
curl -fLO https://github.com/lemonade-sdk/lemonade/releases/download/v$V/lemonade-embeddable-$V-ubuntu-x64.tar.gz
mkdir -p ~/.local/opt && tar xzf lemonade-embeddable-$V-ubuntu-x64.tar.gz -C ~/.local/opt
ln -sfn ~/.local/opt/lemonade-embeddable-$V-ubuntu-x64 ~/.local/opt/lemonade
ln -sf ~/.local/opt/lemonade/lemond ~/.local/bin/lemond; ln -sf ~/.local/opt/lemonade/lemonade ~/.local/bin/lemonade
```

**2. Start the server (loopback only) and get a model.** We use the same weights as the Ollama
default (Qwen3 4B Instruct 2507, Q4_K_M), so notes read the same:

```sh
lemond --host 127.0.0.1 --no-broadcast &       # listens on http://127.0.0.1:13305
lemonade backends install llamacpp:vulkan      # AMD/Intel GPUs; llamacpp:rocm for ROCm, llamacpp:cuda for NVIDIA
lemonade pull Qwen3-4B-Instruct-2507-GGUF
```

**3. Point RingKeeper at it** (in `ringkeeper.env`, or exported in your shell / systemd unit):

```sh
RINGKEEPER_AI_PROVIDER=lemonade
RINGKEEPER_AI_URL=http://127.0.0.1:13305/api/v1     # the default for this provider; set only if different
RINGKEEPER_AI_MODEL=Qwen3-4B-Instruct-2507-GGUF     # any model from `lemonade list`
```

**4. Check it:**

```sh
python3 -I tools/health_check.py --pretty                          # "lemonade": {"status": 200}
python3 -I tools/analysis/ai_note.py ask "How did I sleep?"        # or add --provider lemonade to try it once
python3 -I tools/bench_ai.py --markdown                            # Ollama vs Lemonade on your machine
```

Leaving `RINGKEEPER_AI_PROVIDER` unset keeps the old behaviour (Ollama on `127.0.0.1:11434`).
Speed on our test PC: about the same time to first token as Ollama and ~8 % faster generation;
see [docs/lemonade-benchmark.md](docs/lemonade-benchmark.md).

**Troubleshooting**

| Problem | Fix |
| --- | --- |
| `Connection refused` | Is `lemond` running? `lemonade status`. Recent Lemonade listens on port **13305**; older releases used **8000**, so set `RINGKEEPER_AI_URL=http://127.0.0.1:8000/api/v1` for those. |
| `refusing non-loopback AI endpoint` | On purpose: RingKeeper only talks to `127.0.0.1`, `::1` or `localhost`. Run Lemonade on the same PC. |
| `HTTP 404` / model not found | The model name must match `lemonade list` exactly (e.g. `Qwen3-4B-Instruct-2507-GGUF`). Pull it first. |
| First answer is slow | The first request loads the model (a few seconds). The morning job's timeout (`AI_TIMEOUT_S`, 120 s) covers it. |
| Slow answers (~15–30 tokens/s on a fast GPU) | The model is not on the GPU you expect. In **WSL2** there is usually no Vulkan driver, so `llamacpp:vulkan` quietly runs on the CPU: use `llamacpp:cuda` on NVIDIA, or install Mesa's Dozen Vulkan driver. On **Windows with an Intel iGPU plus a discrete GPU**, Vulkan uses device 0 (often the iGPU): list devices with `llama-server --list-devices` (in Lemonade's backend folder), then `lemonade load <model> --llamacpp vulkan --llamacpp-device Vulkan1`. On NVIDIA cards the CUDA backend was much faster than Vulkan in our tests. |
| Note falls back to the template | Normal when the model's reply breaks a rule (too long, medical words, numbers not in your data). `ai_note.py --json` shows the reason under `rejected`. |

## Screenshots

_Coming soon — dashboard (Today / Sleep / Readiness / Trends / AI) and the Android app._
<!-- Put PNGs in docs/img/ and link them here. Use the demo data only — never a real person's night. -->

## What's inside

| folder | what |
| --- | --- |
| `android/` | Kotlin app: BLE sync with the ring, local buffer, upload to your PC |
| `core/` | Rust library (UniFFI) the app uses — wraps open_oura's protocol, link and storage crates |
| `server/` | Tiny stdlib-only Python ingest service (`POST /v1/events`), loopback-only |
| `tools/analysis/` | Nightly metrics, sleep staging heuristic, baselines, readiness, day/evening, cycle awareness, AI note |
| `tools/` | Morning sync, dashboard server, export/delete, backup, health check |
| `ui-mockup/` | The dashboard (static HTML/JS, installable as a PWA) with built-in demo data |
| `patches/` | Optional workaround patch for a BlueZ 5.87 crash (Linux) — see `patches/README.md` |
| `upstream/open_oura` | git submodule: the open_oura protocol library at a pinned, tested commit |
| `docs/` | [Getting started](docs/GETTING-STARTED.md) · [Phone setup](docs/PHONE-SETUP.md) · [Local AI](docs/LOCAL-AI.md) · [Lemonade benchmark](docs/lemonade-benchmark.md) · [Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md) |

## Safety and privacy notes

- **Health data is sensitive** — reproductive/cycle data most of all. Keep the PC's disk
  encrypted, keep backups on an encrypted drive, and never expose the services with
  `tailscale funnel` or port-forwarding.
- If you set this up **for someone else**, it's their data: get their consent, show them
  how to export and delete it, and don't look at it without their OK.
- Fatigue scores are rough estimates from a ring on one finger. They miss a lot (caffeine,
  dehydration, stress, illness, medication). Use them to start a conversation with yourself,
  not to make a safety call.

## Contributing

Bug reports, hardware reports ("works on my Gen 4 with firmware X") and pull requests are
welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). **Never attach real health data, ring
serials, keys or tokens to an issue.** Security problems: see [SECURITY.md](SECURITY.md).

## Credits and license

MIT — see [LICENSE](LICENSE) and [NOTICE](NOTICE). Built on
[open_oura](https://github.com/Th0rgal/open_oura) and ideas from
[open_health](https://github.com/Th0rgal/open_health) by Th0rgal (both MIT). Thank you.
