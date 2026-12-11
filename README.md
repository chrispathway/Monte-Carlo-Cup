# Monte Carlo Cup: poker-bot prep kit

Context and strategy for an algorithmic poker-bot tournament whose exact setup (variant, API, limits) is revealed on the day. It is **knowledge only, with no bot code on purpose**, in case the event requires bots built from scratch.

**Start with [`AGENTS.md`](AGENTS.md):** the step-by-step plan for the day. Point your coding agent at it; Claude Code loads it through `CLAUDE.md`, and Codex and others read `AGENTS.md` directly.

| File | What it is |
|---|---|
| [`NOTES_MCC.md`](NOTES_MCC.md) | **Our event (read first):** MCC platform and API, how to exploit the starter bot, heads-up v1 spec, round process |
| [`AGENTS.md`](AGENTS.md) | Questions to answer from the rules, the minute-by-minute build plan, safety rules, paste-ready prompts |
| [`STRATEGY.md`](STRATEGY.md) | What the bot does: principles ranked by evidence, preflop/postflop/ICM spec, field priors, default constants |
| [`docs/variant-playbook.md`](docs/variant-playbook.md) | How to adapt to an unknown variant (four-axis triage, per-variant notes, past variants) |
| [`docs/build-and-test.md`](docs/build-and-test.md) | Architecture, platform-layer traps, 1 ms speed tricks, tests, evaluation, between-round analysis |
| [`docs/no-limit-2026.md`](docs/no-limit-2026.md) | The Sequoia × Citadel × OpenAI tournament: format, API shape, real-field data, lessons |
| [`docs/fullhouse-2026-analysis.md`](docs/fullhouse-2026-analysis.md) | Digest of the FullHouse 2026 top-20 post-mortem (the PDF in this repo) |
| [`docs/algorithmic-poker-primer.md`](docs/algorithmic-poker-primer.md) | Background: how bot poker competitions work, the state of the art, tools |

**Only the repo owner pushes to `main`.** Everyone else works on a branch and opens a pull request; the owner merges. See [`AGENTS.md`](AGENTS.md#repo-rule-only-the-owner-pushes-to-main).
