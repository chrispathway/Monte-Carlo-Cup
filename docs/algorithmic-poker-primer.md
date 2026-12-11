# Algorithmic poker: a primer

What "algorithmic poker" means, how competitions are normally run, what the state of the art is, and which ideas matter for a bot written in an hour.

---

## 1. What it is

In algorithmic (bot) poker, **you write a program, and the programs play each other.** No humans act during play. A tournament engine deals cards, asks each bot for a decision through a fixed API, enforces time and legality, and scores the results over thousands of hands or tables so luck averages out.

What makes it different from human poker:
- **Volume:** results come from 10k-1M+ hands, so small edges are measurable, and so are small bugs.
- **Hard constraints:** per-decision time limits (from **1 ms** to seconds), sandboxed execution (no network), package whitelists, memory and file-size caps.
- **Failure semantics:** a crash, timeout or illegal action usually becomes an automatic **check or fold**. A buggy bot doesn't just play badly; it bleeds blinds and gets run over.
- **The field is other bots, recently also AI-written ones.** Their habits are systematic (see section 6), so exploiting the field is worth more than approximating game theory.

## 2. How competitions are normally run

| Dimension | Common choices |
|---|---|
| **Interface** | One callback per decision: `get_action(game_state, round_state, active)` (MIT Pokerbots), `act(state, memory) -> (Action, memory)` (No Limit), `decide(state)` (FullHouse). Plus optional hooks per hand or match start and end. |
| **Actions** | fold, check, call, raise-to-total (or bet amounts). Usually you must return a **legal** action from an offered list with `[min, max]` raise bounds. Variants add kinds: discard, select or expose, bid, ... |
| **Table size** | Heads-up (ACPC, MIT, CMU), 6-max (FullHouse, Husky Hold'em), 8-max (No Limit). |
| **Format** | **Cash-style:** fixed blinds, stacks often reset each hand (MIT, CMU), scored in chips or bb/100. **Tournament-style:** sit-and-go with rising blinds, scored by finishing place or ICM (No Limit). |
| **Scoring** | Total bankroll, bb/100, average placement points per table, weighted sums across rounds. |
| **Time** | Per-decision (No Limit: 1 ms, plus a 100 ms bank per table), per-match game clock (MIT 2026: 60 s per 1,000 hands; MIT 2024: 30 s per 1,000 hands), per-match wall time (CMU 2025: 7 min, 1 vCPU, 2 GB). |
| **State** | Stateful bots (one process per match) or **stateless** ones with state passed in and out (No Limit: `memory` bytes, reset per table). |
| **Information** | Varies: some engines reveal showdown cards and opponent IDs; FullHouse revealed **no hole cards ever**; No Limit anonymised opponents per table. |
| **Variance control** | Duplicate matches (same cards, seats swapped), seat rotation, many iterations, AIVAT-style variance reduction. |
| **Iteration** | Live events let you resubmit between rounds and download hand histories. Exploiting them is the biggest edge (see `no-limit-2026.md`). |

### Known events
- **ACPC** (Annual Computer Poker Competition, 2006-2018, at AAAI/IJCAI): research bots in heads-up limit, heads-up no-limit and 3-player events. CMU's Tartanian line and Alberta's Hyperborean dominated. **Slumbot** (2018 HUNL winner) is still a public benchmark.
- **MIT Pokerbots** (annual, about a month of building, heads-up, **new variant every year**): 2021 *Blotto Hold'em* (three boards at once), 2024 *Auction Hold'em* (second-price bid for a third hole card after the flop), 2026 *three hole cards with discards to the board* (each player discards one face up after the flop, and it becomes a community card). Python engine with Java and C++ skeletons, 400-chip stacks, 1/2 blinds, 1,000 rounds, 60 s game clock.
- **CMU AI Poker Tournament 2025** (Jump Trading): heads-up, 1,000 hands, a variant "more complex than standard NLHE" revealed at start, Python 3.12 only, 1 vCPU, 2 GB RAM, 7 minutes per match.
- **FullHouse Hackathon 2026** (UK, quant-sponsored): 6-max NLHE, 100 bb, flat blinds, 300-hand matches. See `fullhouse-2026-analysis.md`.
- **No Limit 2026** (Sequoia × Citadel Securities × OpenAI): **60-minute build, secret variant, 1 ms per decision, 8-max sit-and-gos, placement and ICM scoring**, six rounds weighted 1-6, $100k grand prize. See `no-limit-2026.md`. This is the closest model for our event.
- **Husky Hold'em** (NeurIPS 2025 workshop benchmark): LLM agents write poker bots that play a 6-player round robin, 1,000 rounds per game. Claude 4 Sonnet topped the leaderboard. Top models' bots tended toward balanced or aggressive styles, and lower-ranked models' bots played more defensively.

## 3. State of the art (and why you won't rebuild it in an hour)

| Year | System | What it did | Key idea |
|---|---|---|---|
| 2007-08 | Polaris (Alberta) | Beat pros at heads-up limit | CFR on abstracted games |
| 2015 | Cepheus | **Essentially solved heads-up limit hold'em** | CFR+ |
| 2017 | DeepStack | Beat pros at HUNL | Continual re-solving plus value networks |
| 2017 | Libratus (CMU) | Beat top pros at HUNL (~147 mbb/hand) | MCCFR blueprint, nested safe subgame solving, self-improvement |
| 2019 | **Pluribus** (CMU/Facebook) | **Beat pros at 6-max NLHE** | MCCFR blueprint (trained for about $150 of cloud compute) plus depth-limited search |
| 2020-23 | ReBeL, Student of Games | General RL + search for imperfect-information games | Public belief states |
| 2026 | GTO Wizard AI | Beats Slumbot by 19.4 ± 4.1 bb/100 | Proprietary |

Noam Brown (Libratus, Pluribus) is now at OpenAI, which co-hosts No Limit and was on its charity-cup lineup.

**Core concepts:**
- **Nash equilibrium / GTO:** unexploitable in two-player zero-sum games. In multiplayer games it guarantees nothing, and **against a weak, systematic field an exploitative strategy earns far more.**
- **CFR (counterfactual regret minimisation)** and variants (CFR+, MCCFR, Discounted CFR) converge to equilibrium in self-play. They need **abstraction** (bucket similar hands and limit bet sizes) for big games.
- **Subgame solving / search:** re-solve the current situation in real time. Impossible in 1 ms.

**Practical verdict for hackathons:** solver machinery doesn't fit the time limits, the 60-minute build or the unknown variant, and the data says it doesn't win anyway (FullHouse: CFR, blueprint and neural bots finished 2nd with a blueprint that never loaded, then 11th, 14th, 16th, 18th and 20th). **Exception:** if the variant is a *tiny* game (Kuhn, Leduc, Royal hold'em with limit betting, a short push/fold subgame), you can solve it exactly with CFR in seconds to minutes and ship the table.

## 4. The toolbox that wins under hackathon constraints

### 4.1 Hand strength
- **Equity:** P(win) + ½ P(tie) against opponent hands drawn from a range, by Monte Carlo (sample opponent cards and runouts) or exact enumeration when small.
- **Preflop:** precompute **equity of every canonical starting hand** (169 classes in hold'em) against ranges of width w (top 4% ... 100%), and a **strength percentile** used to define ranges. For a new variant, compute these at build time under the variant's actual deck and rules.
- **Hand classes on the board:** top pair, overpair, two pair, set, draws (flush draw, OESD), "visible card pairs the board" and so on. These are cheap features and good for fast rules.
- **Effective hand strength** (EHS = HS·(1−NPOT) + (1−HS)·PPOT, from Alberta's Poki era) adds draw potential to raw strength.

### 4.2 Pot odds, MDF and bluff maths
- **Required equity to call** = `to_call / (pot + to_call)` (pot includes all bets so far).
- **Bluff break-even fold frequency** = `bet / (pot + bet)`. A half-pot bluff needs 33% folds and a pot-sized bluff 50%. **The bot fields we have data on fold more than that** (50-76%), so bluffing and stealing print.
- **Minimum defence frequency** (GTO idea) = `pot / (pot + bet)`. **Don't follow it against bot fields:** they under-bluff big bets.

### 4.3 Tournament maths (sit-and-go / placement scoring)
- **ICM (Independent Chip Model, Malmuth-Harville):** P(finish 1st) = stack share. P(finish k-th) is computed recursively by removing the winner and renormalising. A stack's $-equity = Σ P(place k) × payout(k). It's exact and fast for 3 paid places and ≤9 players.
- **Chips lost are worth more than chips won** near the money, so calls need more equity than chip pot odds (the "ICM premium" or bubble factor). Pushing gains fold equity on top of that.
- **Push/fold** (≲10-15 bb): open-shove or fold. Nash charts exist for heads-up and multiway play. Bot fields **shove much wider** than the charts (40-60% at ≤20 bb), so call shoves wider than the charts say.
- **ICM edge cases are where bugs hide:** busted stacks that still get a paid place, ties on bust order, the hand cap ending with ICM settlement.

### 4.4 Opponent modelling (light)
- Track per-seat **VPIP, PFR, 3-bet, fold-to-3-bet, fold-to-bet by street, aggression, shove rate**. Shrink toward field priors with a pseudo-count (~6 observations), e.g. `(k + prior·w)/(n + w)`.
- Count a hand's actions **after the hand ends**, or a raise widens its own range mid-hand.
- Use reads to **gate bluffs and steals**, never to loosen calls (FullHouse). Leave classifiers and archetypes out; they didn't pay.

### 4.5 Speed tricks (from No Limit competitors, 1 ms budget)
- **Precompute** preflop tables at build time. Embed them in the bot file as literals, so the upload can't miss a data file.
- Run Monte Carlo against a **deadline** (~0.3 ms), not a fixed iteration count. Fall back to table or heuristic equity.
- **Warm up at import:** load tables, run one throwaway decision, then `gc.collect(); gc.freeze(); gc.set_threshold(20000, 50, 100)`. GC pauses were the *only* >1 ms decisions one team saw.
- **Cap dict caches** (~40k entries): resizing larger dicts stalls 1-4 ms.
- Measure p99 and max latency on hardware like the grader's, not the mean on a laptop.

### 4.6 Evaluation
- Bot-vs-bot poker is **extremely noisy**. Examples: FullHouse had an SE of ~2,500 chips per match over 6 tables. No Limit had an SE of 0.7 points per table at 1,000 tables and 0.25 at 8,000.
- **Duplicate / seat-rotated** matches on identical decks, **paired comparisons** in the same run, and an **identical-copy control** to see the noise floor.
- **Behaviour diffs** (VPIP, PFR, 3-bet, fold-to-bet, WTSD, bust rate) are more trustworthy than win rates against your own old bots.
- **Real-field logs beat self-play:** it's the only way to see what the field actually folds to.

## 5. Libraries

| Library | Use | Notes |
|---|---|---|
| **eval7** | Fast C hold'em evaluation, ranges, Monte Carlo (`py_hand_vs_range_monte_carlo`) | ~30 µs per 300 Monte Carlo iterations. `evaluate` accepts any number of cards. The range helpers assume 2 hole cards. Was in the No Limit sandbox. |
| treys | Pure-Python Cactus-Kev evaluator | Slow; fine for offline tables. |
| phevaluator / PokerHandEvaluator | Fast perfect-hash evaluators (C, Python bindings) | 5-7 card hands, plus PLO4/5/6 helpers. |
| pokerkit | Full engine for many variants (hold'em, Omaha, stud, draw, short deck) | **No Limit rejected uploads importing `pokerkit` or `poker_engine`.** Fine for local simulation only. |
| OMPEval (C++) | Fast equity calculator | Used by GTO Wizard's MIT 2024 bot. |
| numpy / numba | Vectorised or JIT table building | Build-time only; sandbox rules decide whether it ships. |

Stdlib fallback for odd variants: bitmask evaluator (rank mask plus per-suit masks; straight lookup over a 13-bit (or smaller) mask; flush per suit), with a capped cache keyed by rank multiset.

## 6. What LLM-era research says

- **LLMs playing poker directly are weak:** in the GTO Wizard Benchmark (2026, HUNL vs GTO Wizard AI) the best LLM lost about 16 bb/100. Simple baselines: always-fold −64.6, check/call −241, random −285, all-in −381 bb/100. LLMs misread their own suits about 2% of the time and play unbalanced ranges (3-bet only premiums, call the rest). Calling an LLM at play time is also usually banned (sandboxed, no network).
- **LLMs writing bots is the new normal:** No Limit allowed coding assistants during the build. The 6th-place team found that **bots from the same model converge on nearly the same design** (ICM push/fold at 8-17 bb, eval7 Monte Carlo vs narrowed ranges, fold-rate c-betting, per-seat stats). In their simulations, OpenAI-written bots scored below Claude-written ones.
- **Habits of AI-built fields (No Limit, measured):** fold 50-70% to postflop bets. Big turn and river bets and raises are almost always real (59-100% two pair or better). Shoves are wide (40-60% at ≤20 bb). They fold 75-80% to 3-bets and 83-91% to re-shoves. **Calling down raises with one pair was the biggest leak in every team's histories.**
- **Rules + LLM** hybrids (PokerSkill, 2026) improve LLM play. A rules-only version was about as good as a default-prompted frontier LLM. Not relevant for 1 ms bots, except as a source of rule ideas.

## 7. Sources
- FullHouse 2026 top-20 analysis (PDF in this repo)
- No Limit official rules: https://pokerbot.sequoiacap.com/rules.html
- Team avalon (6th/148 at No Limit, Bay Area): https://github.com/dylann4500/NO-LIMIT
- hyperion (sub-ms No Limit practice bot): https://github.com/hyattc1/hyperion
- MIT Pokerbots 2026 engine: https://github.com/mitpokerbots/engine-2026 · GTO Wizard's MIT 2024 bot: https://github.com/gtowizard-ai/mitpoker-2024
- CMU AI Poker Tournament 2025: https://cmudsc.netlify.app/archive/pokerai-2025
- Husky Hold'em Benchmark (NeurIPS 2025): https://neurips.cc/virtual/2025/122372
- GTO Wizard Benchmark: https://arxiv.org/html/2603.23660 · PokerSkill: https://arxiv.org/html/2605.30094v1 · SpinGPT: https://arxiv.org/abs/2509.22387
- Harvard Crimson on the Boston regional: https://www.thecrimson.com/article/2026/11/12/poker-tournament-regional/
