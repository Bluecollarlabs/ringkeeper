# Demo video script: RingKeeper on AMD Lemonade (2–3 min, draft)

_Rule for every shot: demo/synthetic data only. Never show a real person's night, ring serial,
Tailscale host name, IP address, e-mail or token. Use the dashboard's Demo mode or the synthetic
sample from `tools/bench_ai.py` / the test suite._

Target length 2:30. Screen recording at 1080p, terminal font 18 pt+, voice-over recorded separately.

| # | Time | Shot (what's on screen) | Voice-over |
| --- | --- | --- | --- |
| 1 | 0:00–0:12 | Close-up of a ring on a hand, then the RingKeeper dashboard (Demo mode), Today tab. | "This is RingKeeper: free, open-source software that keeps your Oura ring working without a subscription, and keeps your sleep data on your own PC." |
| 2 | 0:12–0:30 | Simple diagram: ring → phone → home PC, with a crossed-out cloud. | "Data goes from the ring to your phone to your PC over a private link. No cloud. So the AI has to be local too." |
| 3 | 0:30–0:50 | Terminal: `lemond --host 127.0.0.1 --no-broadcast &`, `lemonade pull Qwen3-4B-Instruct-2507-GGUF`, `lemonade status`. | "AMD's Lemonade server runs the model on this machine. One command to start it, one to pull a small 4-billion-parameter model." |
| 4 | 0:50–1:05 | Editor showing `ringkeeper.env` with the three `RINGKEEPER_AI_*` lines; then `python3 -I tools/health_check.py --pretty` showing `"lemonade": {"status": 200}`. | "Switching RingKeeper from Ollama to Lemonade is one setting. The health check confirms it's up." |
| 5 | 1:05–1:30 | Terminal: `python3 -I tools/analysis/ai_note.py --nightly <synthetic sample> --json-out -` prints a 4-line morning note + disclaimer. Then the same note on the dashboard's Today card tagged "local AI". | "Every morning, Lemonade writes a short note from last night's numbers. Only derived numbers go in. Every reply is checked: no made-up numbers, no medical claims, or it falls back to a plain template." |
| 6 | 1:30–1:55 | Dashboard AI tab: tap the "How is my HRV trending?" chip; answer appears in about a second; the small caption reads "local AI · lemonade · Qwen3-4B-Instruct-2507-GGUF · 0.6 s". | "The chat works the same way, answered by Lemonade on this PC in well under a second." |
| 7 | 1:55–2:05 | Terminal: try `--url http://192.0.2.50:13305/api/v1` → `refusing non-loopback AI endpoint`. | "And if anyone points it at another computer, RingKeeper refuses. Health data stays home." |
| 8 | 2:05–2:20 | `python3 -I tools/bench_ai.py --markdown` finishing; the results table from docs/lemonade-benchmark.md. | "We benchmarked both servers on the same model: same time to first word, and Lemonade about 8 percent faster at generating text. Script and raw numbers are in the repo." |
| 9 | 2:20–2:30 | GitHub repo page (README "Run with AMD Lemonade" section), MIT badge. | "It's all MIT-licensed. Next up: running the model on a Ryzen AI NPU, so your laptop can coach you on battery. Thanks for watching." |

## Prep checklist

- [ ] `lemond` running on 127.0.0.1, model pulled and warm (one request before recording).
- [ ] Dashboard in **Demo** mode, or Real mode pointed at a synthetic `nightly.json` only.
- [ ] Shell prompt shows no user/host name (`PS1='$ '`); no tabs or notifications visible.
- [ ] Re-run the benchmark the same day so the table matches what's on screen.
- [ ] Final check of every frame for personal data before upload.
