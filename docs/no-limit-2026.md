# No Limit 2026 (Sequoia × Citadel Securities × OpenAI): the closest model for our event

**Why this matters:** our event will most likely look like this: a short build window, a **poker variant revealed at the start**, AI coding assistants allowed, **tight per-decision time limits**, multi-round scoring with resubmission between rounds, and a field of AI-written bots.

Sources: the official rules (https://pokerbot.sequoiacap.com/rules.html), the event portal's format page (as captured by team avalon), team avalon's public repo (6th of 148 at the Bay Area regional; https://github.com/dylann4500/NO-LIMIT), the Harvard Crimson, Sequoia's posts on X, and other public competitor repos. Facts from competitor repos are what *they* recorded; verify every API detail against the real kit on the day.

---

## 1. Format

| Item | Value |
|---|---|
| Build | **60 minutes**, teams of 1-2, Python bot implementing the kit's `Agent` interface. Coding assistants allowed (the rules name Astra and Codex). Public documentation allowed. |
| Variant | **Secret until the build phase starts.** Each regional and the final used a different variant. |
| Tables | **8-bot sit-and-gos**, **2,000 chips (100 bb)**, blinds **10/20 rising every 20 hands** (the rules page said 25), **hand cap 250** (rules page: 200), or until one bot has all the chips. The rules page and the portal disagree, so **the kit's runtime config is the authority.** |
| Points | **50 / 30 / 20 / 0 / 0 / 0 / 0 / 0** (fair share 12.5 per table). At the hand cap, survivors split the remaining points **by ICM**. Simultaneous busts are ranked by chips at hand start. Payouts may vary per table: read `state.config.payouts`. |
| Rounds | **Six scored rounds**, T1 at build end and then every 20 minutes, **weighted ×1 to ×6** (T4-T6 = 71% of the score; T6 alone = 29%). ≥5,000 tables per round. Practice rounds (~1,000 tables) every 10 minutes during the build. |
| Snapshot | Each round **freezes the active bot** at its start. An upload alone doesn't activate it: you must **select the active bot**. **No active bot = zero for that round.** |
| Hand histories | Downloadable. Results arrive in the next 20-minute window, so round k's data shapes the bot for round k+2. |
| Ties | Countback: weighted share of 1st places, then 2nd places, and so on. |
| Fairness | Seats are randomised per iteration; opponents get **anonymised seat IDs**; memory resets every table, so **no learning across tables** (doing it breaks the rules). |
| Banned | Collusion, copying code, interfering with the platform, network or LLM calls at play time (sandboxed, no network). |

## 2. Hard limits and failure semantics

- **Time: 1 ms per decision**, plus a **100 ms time bank per table**. The **upload test runs with no bank**: heads-up, up to 20 hands vs a check-or-fold bot. It rejects bots that start too slowly, crash, stall or **fail >10% of decisions**.
- **A timeout, error or illegal action** becomes check if free, otherwise fold.
- **A crash is much worse than an exception:** crashing copies get restarted, restarts are limited, and after that the bot plays **check-or-fold for the rest of the round**.
- **Legality:** return only **offered** action kinds. `raise_to(total)` outside `[min_amount, max_amount]` is **not clamped**; it fails. Floats round down, so send ints. Check and call are never offered together, and there is no fold when checking is free.
- **State:** carried only in the `memory` bytes (empty at each new table, truncated at 64 KB, ~16 KB "free"). `self` and globals are unreliable because the module is imported once and **forked**, and any copy may answer any table. After a failure, the **previous memory is kept and the same events are re-delivered**, so state updates must be **replay-safe**.
- **Environment:** Python 3.12, stdlib plus numpy, scipy, pandas, scikit-learn, torch CPU, lightgbm, xgboost, onnxruntime, numba and **eval7**. The bot folder is read-only and non-executable (no compiled extensions). Upload ≤50 MB, ≤1 MB of code in `agent.py`. **Any `.py` importing `poker_engine` or `pokerkit` gets the zip rejected.** One upload per 30 s.

## 3. API shape (as recorded by competitors; verify in the kit)

- `class Agent(poker_agent_sdk.Agent): def act(self, state, memory) -> (Action, bytes)`
- **Actions:** `Action.fold()`, `.check()`, `.call()`, `.raise_to(total)` (total = your whole bet this street). `state.can(kind)` returns a legal action with `min_amount`/`max_amount`, or None. Variant actions are added, e.g. `Action("select", cards=(discard_idx, reveal_idx))`.
- **State:** `seat, cards, board, pot, to_call, legal_actions, history, phase, variant, seats[] (seat, stack, bet, status, shown_cards), button, blind_level, blinds, hands_until_next_level, hand_number, players_remaining, bust_order, config{table_id, seat, variant, players, starting_stack, blinds, hands_per_level, hand_cap, payouts, decision_ms, time_bank_ms, memory_bytes}, time_bank_ms, events`.
- **Events** since your last turn: `hand, ante, blind, fold, check, call` (**amount = chips added**), `raise` (**amount = raiser's total for the street**), `board` (new cards only), `select, reveal, show, win, stack` (stack at hand end).
- **Kit:** `poker-agent check | play | pack`, a local engine, example bots (`check_or_fold`, `min_raiser`), an ICM helper, the payout structure and the blind schedule.

### The four silent traps (wrong guesses cost 25 → 19 points per table with zero errors)
1. Does `seat.stack` include the seat's bet this street?
2. Does `state.pot` include this street's bets? (the worst one)
3. Is your own action echoed in the next turn's events?
4. Are kinds and statuses strings or enums?

In the real kit: the stack excluded the bet, the pot included current bets, own actions were echoed, and kinds were lowercase strings. **Read the kit source and assert these at runtime.**

Also: `max(bets)` isn't always the amount to call, because a short all-in blind still sets the full amount, so use `to_call`. **The kit's own `icm()` was buggy:** it scored a busted stack as 0 even when that place pays (`icm([0, 4000], [50, 30, 20]) → [0, 50]`; it should be `[30, 50]`). One team used it to mask all-in calls and folded profitable heads-up calls (it demanded ~88% equity where ~45% was right) for two rounds. **Unit-test every library function you rely on.**

## 4. The variants

- **Bay Area regional (Nov 6) `flop_discard_reveal`:** 3 hole cards with normal preflop betting. At the flop, everyone still in (all-ins included) **discards 1 privately and exposes 1 of the 2 kept cards**, then plays hold'em on the 2 kept cards. A failed select defaults to discarding the last card and exposing the first, and counts as a failed decision. **After the flop every opponent holds one visible card + one hidden card (~45 possible combos).**
- Sequoia's description of the first regional: "Hold 'em with three hole cards, post-flop discard one card, expose one to the table."
- Boston (Nov 9), Pittsburgh (Nov 12) and the SF final (Nov 15) used **different** variants; we don't know which.
- Variants competitors prepared for: hold'em, short deck (36 cards, A-6-7-8-9 straight, flush > full house), "flush beats full house", 3 hole cards, Omaha (exactly 2 + 3), auction / keep-2 / known-card variants (see `variant-playbook.md`).

## 5. What happened: field facts and lessons

### Sequoia's own takeaways after the first regional (posted on X)
- **Bots over-trusted a card that paired the board:** show a card that pairs the board, and opponents **fold 72%** of the time.
- **Nobody bluffed the river.**
- **All-in strategies stopped winning.**
- Results: an MIT solo entrant who placed **5th at his regional won the $100k final**; wildcard team Hotwheels was 2nd and BHTG 3rd. Scale: 7,000+ applications, 700+ participants across 3 regionals, **1.5 billion hands**.
- A Harvard participant's advice: top teams "had done most of their research ahead of time and studied why their bots lost". "You can do pretty well with no idea what the poker variant even is."

### Team avalon (6th/148): measured on the real field
**Results by round:** practice 1 was **14.61** (31st/92) with a minute-10 bot. Scored rounds:

| Round | Bot | Points/table |
|---|---|---|
| T1 | v3b | 18.10 |
| T2 | v5r | 16.73 |
| T3 | v6 | **19.05 (3rd)** |
| T4 | v7 | 18.26 |
| T5 | v9s | 17.95 |
| T6 | v10 | 17.53 |

The final was 376.71 weighted points, 4.54 behind 5th.

**Real-field behaviour:**
- **Postflop fold-to-bet:** the real field folded only **~41-46%** facing bets (practice 1: fold 45 / call 46 / raise 9). That is much stickier than their simulated AI field (50-70%). It **drifted upward every round** (41.1 → 42.7 → 44.6 → 45.1 → 46.3%). **Top-12 teams folded 61% to flop bets.** Every top-8 team folded to ≥52% of bets.
- **3-bets:** openers folded **75-80%** to 3-bets (sim and real). The field's 3-bet rate nearly doubled over the night (6.9 → 12.3%).
- **Jams:** the field folds to jams (only 7-16% called), so **raising strong hands beats jamming them**. Yet all 112,894 of avalon's jams in round 1 beat folding. **Re-shoves get through 83-91% of the time.** Field shoves are wide (40-60% of hands at ≤20 bb).
- **Big bets and raises are real:** 59-100% of big turn/river bets and raises were two pair or better, and only 1-7% air. **Calling down a raise with one pair was the biggest leak in every team's hand histories.**
- **Visible strength:** heads-up, when an opponent's **exposed card pairs the board**, calling their bet with a higher pair lost **−6.3 to −7.05 bb**, and **betting into them lost** (−2.2 to −4.0 bb vs +0.4 for checking). Top teams folded 71-77% there. **Bluffing into visible strength got only 8-15% folds** (river bluffs there lost 4.3 bb each).
- **Calling flop/turn bets heads-up** with air lost −1.6 to −2.2 bb, and with middle pair −2.1 to −3.7 bb. **Folding these was worth ~+2.3 points per round.**
- **Hiding information pays:** a randomised test showed **revealing top pair cost 0.27 ± 0.05 points per hand** vs hiding it (show the card that leaks least).
- **Late steals:** 5 of the top 6 teams opened **43-63%** from CO/BTN/SB at 8-6 players and earned +0.74 to +1.03 bb per opportunity (avalon opened 32% and earned +0.57).
- **Raise-first-in rates by table size:** ~26% at 6-8 players, 37% at 4-5, 54% at 3, **71% heads-up**. Track open rates by table size, or heads-up raises look tight and you over-fold the BB.
- **Preflop flat calls of raises lost money** at most depths. Re-raise or fold instead, except for cheap BB defence.
- **Heads-up and 3-handed all-in calls beat folding** (+0.3 to +2.3 points per call). Heads-up, ICM is linear in chips.
- **What the leaders did:** Lemonade played limp-or-jam (opened 12%, almost all jams; re-jammed over 20% of opens). 2 Curry 3-bet ~38% with a wide range and folded to 4-bets 71-83%. WAYS-ER TEAM opened 51% at 2.2 bb and folded to bets 54%. **What every top-8 team shared: fold ≥52% to bets, and ≥63% to a bettor whose visible card pairs the board.**
- **The field drifts, it doesn't oscillate.** "Same as last round" was the best predictor of every team stat. **A frozen bot falls behind** (in simulation, 1st → 5th in two rounds).

**Their version history:**

| Version | Change | Outcome |
|---|---|---|
| m10 | Minute-10 bot | 14.61 |
| v3 | Fold-to-bet prior from real data; tighter opens | 18.87 |
| v3b | Least-leak reveal | 19.02 |
| v4 | **One value function + softmax over all actions** | 3-bet 58% regardless of cards, folded 96% to 4-bets. **Beat their own bots locally by +4.4, then scored 9.17 (100th/125) live. Rolled back.** |
| v6 | Fold rules on flop/turn + visible-pair rule | Flop fold rate rose from 22-34% to 59-70%. Scored **19.05 (3rd that round)** |

**Their lessons, in their words (paraphrased):**
1. **Judge changes on real-field hand data from the first practice round.** Their flop-calling leak was live through T2; fixing it earlier was worth 4-7 weighted points, more than their gap to 5th.
2. **Unit-test every library function** a decision depends on (2 players, busted stacks, paid places).
3. **Local wins against your own old bots mean nothing.** Gate releases on a **behaviour diff** against the last proven bot, plus VPIP/PFR bands from the real field (VPIP 22-35%, PFR 17-27%).
4. **1,000-table samples swing ±2 points.** Practice rounds ran 1.5-2 points high. Compare same-run or scored results only.
5. **Track how the field responds to you,** not just your own stats. They folded to 82-87% of 3-bets all night while the field's 3-bet rate doubled, and over-folded to heads-up bets after v6 (73/66/78% vs the field's 52/45/48%). Their gate watched neither.
6. **Rules have a shelf life.** BB-defence rules flipped sign after other changes; re-check old rules after big changes.

### Their simulated-field study (56 AI-built bots, 3 generations, before the event)
- **Same model, same design:** most bots converge on ICM push/fold at ~8-17 bb, eval7 Monte Carlo vs betting-narrowed ranges, fold-rate c-betting and per-seat stats in memory. **OpenAI-written bots scored below Claude-written ones** (8-12.5 vs 13-18 points per table).
- **Generation 1** over-folds and uses textbook ranges, so a tight bot gets run over (their first tight bot finished last). **Generation 2** finds the over-folding and "big bets are strong", bets and bluffs more, calls down less and calls shoves wider. **Generation 3** tightens opens (gets re-raised 40-50%), re-jams wider and stops tournament-risking bluffs.
- **The best design depends on blind speed:** an equity/ICM design won with slower blinds, while a more exploitative build was ~+1 point with fast blinds.
- **What didn't help:** tuning thresholds against hand-written opponents (lost 2-12 points on realistic fields), hardening against exploiter bots (−4 to −9 elsewhere), and tuning the 17 numeric constants (no gain). **Gains came from strategy changes driven by real hand histories.**

### How they ran the night
- **Roles:** a build agent (Claude) writes releases; a reviewer agent gates releases and analyses each round's hand history within seconds; a research agent studies competitors; a human uploads and relays. One person owns uploads.
- **Per-round deadlines:** rules locked T−15 min, release packed T−8, gated T−6, **uploaded T−3**, then confirm "Active bot".
- **Every strategy change sits behind a flag** in one constants dict, so a rollback or variant is a one-line change.
- **Release gate:** rules check → upload test with no bank (5 seeds, plus the build box) → 8-seat local match → behaviour diff vs the last proven bot (VPIP/PFR bands; any other rate moving >10 points must be intended) → SAFE or BLOCKED.
- **Zero failed decisions across all six scored rounds.**

## 6. Engineering for 1 ms (what worked)

- **Precompute at build time, embed as literals** (e.g. 1,755 suit-canonical 3-card classes: percentile plus equity vs top-w ranges; a 169-class heads-up equity table). Their final `agent.py` was ~150 KB, mostly data. The first upload failed on a missing table file (`FileNotFoundError`); embedding fixed that for good.
- **Deadline-bounded Monte Carlo:** stop at ~0.30-0.34 ms after `act()` starts; equity for opponents not reached gets an approximation. 120-300 iterations is enough.
- **Import-time warm-up**, then `gc.collect(); gc.freeze(); gc.set_threshold(20000, 50, 100)`. GC pauses (2.6 ms on a Mac, up to 7 ms on the box) were the **only** >1 ms decisions.
- **Thread env vars = 1** (OMP/MKL/OpenBLAS) if numpy is imported.
- **Capped caches** (~40k entries).
- **Measured on the grader-like box** (~1.3× slower than a Mac): hold'em p50 ~60-83 µs, p99 ~150-220 µs, max <1 ms; **0 of 220k decisions over 1 ms**.
- **Legality funnel:** every decision passes through one function that snaps the strategy's intent onto offered actions (clamp raises to [min, max] as ints, raise → call → check, fold → check when free, unknown phase → the first legal action). `act` is wrapped in try/except, returning a legal fallback plus the **incoming** memory.
