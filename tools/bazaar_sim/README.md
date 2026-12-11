# Bazaar simulator (round 1)

Duplicate heads-up matches with platform-like state: market pick and clashes, raise-to bounds, street order, showdown. Each match is 100 deals played twice with seats swapped (200 hands); fresh bot instances per half, like the platform.

    python3 tools/bazaar_sim/run.py <matches> X:Y [X:Y ...]

X and Y are a bot path relative to the repo root (e.g. `bots/submitted/r1_v7.py`) or a proxy: `starter` (official starter logic), `tight`, `maniac`, `random` (random legal actions). Prints bb/100 for X with its standard error, plus exceptions, illegal actions, the bot's own error count and the slowest decision. Matches with the same index use the same deals, so `A:starter` and `B:starter` are paired comparisons.

- `mcc.py` + `pf.json`: local stand-in for the platform's `mcc.preflop_strength` (exact equity vs a random hand; regenerate with `gen_pf.py`).
- Runs on all cores; 140 matches (28k hands) take ~30 s per pairing on a laptop.
- Proxies are starter-like. Real-field logs and platform tests remain the final gate.
- For a new round, rewrite `play_hand` in `engine.py` for the new rules; `run.py` and the proxies carry over.
