# AMD Lemonade Developer Challenge: project description (draft)

_Draft for the submission form. ~150 words. Not submitted._

---

**RingKeeper + Lemonade: private sleep coaching that never leaves your house**

RingKeeper is an open-source (MIT) app that lets people keep using their Oura ring without a
subscription or cloud account: ring → phone → their own PC. It's built for shift workers,
tradespeople and anyone who wants fatigue awareness without handing health data to a company.

The morning note and the "ask about my sleep" chat now run on AMD Lemonade. A small provider layer
lets users switch from Ollama with one setting, and the privacy rules don't move: the code refuses
any non-local endpoint, only derived numbers reach the model, and every reply is checked for
invented numbers and medical claims before it's shown.

We added tests, a reproducible Ollama-vs-Lemonade benchmark (Lemonade generated ~8 % faster on
identical Qwen3-4B weights), and a plain-language setup and troubleshooting guide. Next: Ryzen AI
NPU models so the AI runs on a laptop's NPU, all night, on battery.
