# FullHouse Hackathon 2026: top-20 analysis, digested

Source: `FullHouse 2026 top 20 analysis.pdf` (9 pages, in the repo root). It is an independent post-mortem of the top 20 bots of the **FullHouse Hackathon 2026**, a UK quant-sponsored poker-bot competition (Jane Street, SIG, Five Rings, Quadrature, Teza and QRT among the sponsors; finals at UCL East, London). The author read all 38,700 lines of the finalists' code, rebuilt the game engine and replayed the top 20 against each other.

Everything below comes from the PDF unless marked *[chart, approx.]* (read off a chart by eye) or *[note]* (our commentary).

---

## 1. The game the FullHouse bots played

Reconstructed from the contract the bots document:

| Item | Value |
|---|---|
| Game | No-limit Texas Hold'em, **6-max** |
| Stacks | 10,000 chips = **100 bb**, blinds **50/100**, **blinds never rise** |
| API | `decide(state)` returns an action; raises are **raise-to** amounts |
| History | `action_log` **without street markers**; `match_action_log` **capped at 200 entries** |
| Showdown info | **No hole cards are ever revealed** |
| Busting | Busted bots are removed and **seats renumbered each hand** |
| Rules detail | Short all-ins do **not** reopen the raising |
| Match end | One survivor or **300 hands** |
| Library | `eval7` (C hand evaluator, ranges, Monte Carlo) |
| Structure | Phase 1 with a larger, weaker field, then a final among the top 20 |
| Opponent IDs | Bots can key reads by `bot_id` (Oxvard did) |

*[note]* Scoring looks chip-based (net chips per match). That is a cash-game objective, not a tournament one.

## 2. Headline conclusions (PDF summary, p. 2)

1. **The winner, CallMeMaybe, is a 306-line bot with no opponent model.** It also wins the simulated top-20 replay: **+6,872 chips per 300-hand match (+35 bb/100)**.
2. **Wide 3-bets are the biggest lever.** The field folds **76% to 3-bets** and **72% to opens**. Narrowing the winner's 3-bets to its old setting costs **~9,000 chips/match** and raises its bust rate from **~47% to 72%**.
3. **Heavy machinery didn't pay.** Shipping learned models or tables correlates with **worse** placings (Spearman ρ = −0.49). The six CFR, blueprint or neural bots finished 2nd (its blueprint never loaded), 11th, 14th, 16th, 18th and 20th. In the CallMeMaybe code family, every added layer finished lower.
4. **Tuning on real match logs paid.** The only three authors who did it finished **1st, 2nd and 9th**.
5. **Not busting predicts results best** in simulation (ρ = −0.65), followed by **raising rather than calling** (PFR/VPIP ρ = +0.61).
6. **Field leaks:** flatting opens outside the BB loses chips. Turn and river **overbets are almost always value**. **Small river bets are mostly bluffs.** **Heads-up rivers are checked back two-thirds of the time.**
7. **goku's 4th place leans on a bug.** An undefined variable makes it fold medium hands to bets. Fixing it costs ~8,900 chips/match.
8. **Synthesis:** keep CallMeMaybe's core. Add raise-or-fold outside the BB, bet-size-aware ranges and thin heads-up river value bets. Narrow its stack-off guard to raises and overbets.

## 3. Method (p. 2-3)

1. **Code reading and static features:** architecture, lineage (shared 3-line code shingles) and 21 extracted features per bot (size, data shipped, opponent-model use, range equity, CFR, push/fold, A/B tooling, ...).
2. **Reconstructed engine** from the bots' documented contract (section 1 above).
3. **eval7 stand-in:** a C-backed reimplementation (Card, Deck, HandRange, evaluate, handtype, range Monte Carlo). It matches textbook 7-card hand-class frequencies to within 0.1 pp.
4. **Duplicate round robin:** 20 tables of 6 bots, each bot at 6 tables. Every table is replayed in 6 seat rotations on the same deck (120 matches, 141,971 hand-seats). Rotation cancels much of the card luck.
5. **Ablations as permutation importance:** the winner's components are switched off one at a time and replayed on the same decks and opponents. An **identical copy of the winner** is the noise-floor control.

**Caveats the author attaches to every number:**
- The simulated field is only these 20 bots. The real Phase 1 field was larger and weaker, so exploits tuned for weak bots look worse here than they did live.
- The analysis machine is not the grader. Time-budgeted bots get a different number of Monte Carlo iterations (TheHouse's 1.4 s budget was cut to 0.2 s).
- Two submissions reference data files missing from their zips (Oxvard's heads-up CFR blueprint, a RODBOT parameter file). They run here exactly as they ran live: without them.
- n = 20 bots, so regressions of rank on features have very little power.

## 4. The 20 bots (p. 3-4)

| Place | Bot | Phase 1 rank | Lines | Data shipped | Core design | Opponent model |
|---|---|---|---|---|---|---|
| 1 | **CallMeMaybe** | 1 | **306** | none | Preflop equity thresholds; Monte Carlo equity vs a preflop-strength floor that tightens with each raise; hard stack-off guards | **None (removed on purpose)** |
| 2 | Oxvard | 2 | 1,157 | none (blueprint referenced but missing) | Percentile opening ranges; per-opponent range bands; EV-maximising bet sizing with a fold model; river discipline | Fold and aggression rates by `bot_id` |
| 3 | Hyperion | 3 | 1,826 | none | Optuna-tuned GTO-style charts plus a separate exploit layer; variance risk premium on big calls | Behaviour and "implementation" classifier |
| 4 | goku | 5 | 1,072 | none | Hand tiers, Monte Carlo, texture, draws, archetype exploits | Archetypes |
| 5 | jotaroZAWARUDO | 4 | 763 | 51 KB | Same ancestor as CallMeMaybe plus archetypes, 4-bet logic, river danger guard | Archetypes and Bayesian shadow |
| 6 | Lekemog | 19 | 617 | none | Equity vs per-opponent range centres; "survival tax" on commitments; blocker bluffs | Fold rate, station score |
| 7 | make_no_mistakes | 6 | 3,869 | 196 KB solver ranges | Bundled framework: solver range charts, range tracker, street inference | Stats-driven range adjustment |
| 8 | Tumble-Weed-Gunslinger | 7 | 500 | none | Preflop equity table, equity-threshold ranges, Monte Carlo vs range | Light |
| 9 | BATNEEC | 8 | 1,824 | 117 KB | Bayesian equity; dozens of A/B flags; risk-of-ruin commitment cap; Nash push/fold | Heavy |
| 10 | RODBOTv2 | 9 | 4,379 | 1.2 MB preflop policy | Bucketed preflop policy, bounded equity postflop | Range profiles |
| 11 | NecessarySkew | 10 | 685 | 54 KB | Preflop blueprint, logistic bluff model, survival premium | Light |
| 12 | Lyra | 11 | 1,387 | 4.1 MB equity tables | Tuned thresholds, aggressive 3-bet exploitation | Archetypes, fold-to-3-bet |
| 13 | BakerPantheon | 12 | 2,700 | none | Charts plus range-aware equity; "passive player suddenly raises" override | Classifier |
| 14 | gems | 13 | 587 | 659 KB | Same ancestor as CallMeMaybe plus preflop CFR and a persistent model | Per-seat persistent model |
| 15 | bav | 14 | 746 | none | Button-aware ranges, range-aware call-downs, low variance | Per-opponent |
| 16 | Foldilocks | 15 | 1,993 | 699 KB | Deep CFR network on a 51-feature encoding, push/fold | Light |
| 17 | sam_bot_lfg_3 | 16 | 477 | none | Equity and EV floor with bucketed exploits | Frequency buckets |
| 18 | BussBot-v4 | 17 | 2,276 | 627 KB | Modular: likelihood range tracker, archetypes, preflop blueprint | Archetypes |
| 19 | Talan | 18 | 1,561 | none | Tuned config closely related to Hyperion's | Classifier |
| 20 | TheHouse | 20 | 1,285 | **8.8 MB** | Trained GTO policy net with Monte Carlo overrides and exploits | Archetypes |

**Lineage.** CallMeMaybe, jotaroZAWARUDO and gems share about half of CallMeMaybe's code, down to the same RNG seed and helper names. They finished 1st, 5th and 14th. **The more each added on top of the shared core** (archetypes, then CFR tables and a persistent model), **the lower it finished.** gems' own docstring says it "slightly underperforms ... despite more features". Hyperion and Talan share a tuned-config core and finished 3rd and 19th.

**Bugs that shaped results** (all silent, hidden behind `except Exception`):
- goku references an undefined `call_bonus` in its medium-hand branch. Whenever it has a read, it silently **folds medium hands to any bet**.
- Lyra's position function fails whenever the button has folded and falls back to "first to act".
- Oxvard's heads-up blueprint never loaded because its data folder wasn't submitted.
- A RODBOT parameter file was missing too.

## 5. What the best bots have in common (p. 4-5)

1. **Tuned on real match logs, not self-play.** Only CallMeMaybe (1st), Oxvard (2nd) and BATNEEC (9th) cite forensics from real logs (ρ = +0.47 with final place, permutation p = 0.03). CallMeMaybe's two biggest changes came from log evidence its own test corpus couldn't show: **the field folds 67-71% to 3-bets, and preflop all-ins won only 7% of the time.**
2. **Simple equity thresholds, not learned policies.** Shipping numpy models or tables: ρ = −0.49 (p = 0.03). The winner is 306 lines of thresholds on Monte Carlo equity.
3. **Opponent modelling did not pay.** 19 of 20 bots model opponents. The winner tested it, found it neutral against competent fields and noisier in bust terms, and deleted it. With a 200-entry action log, no showdown cards and 300-hand matches, reads arrive late and are low-resolution. The `bot_id`-keyed modellers (Oxvard) beat the archetype classifiers, but neither beat having no model.
4. **Raise-or-fold preflop, especially 3-bets.** CallMeMaybe raises **82%** of the hands it voluntarily plays (PFR/VPIP 0.82, the highest of the 20) and **3-bets 45%** of the time it faces a single open. In simulation, PFR/VPIP is the behaviour most correlated with results (ρ = +0.61, p = 0.01), with overall postflop aggression next (+0.58).
5. **Discipline when re-raised.** Real top finishers **fold to 3-bets more** (ρ = +0.43 with final place, +0.57 with Phase 1 rank, p = 0.01), and when they do continue against a bet they **raise rather than call** (+0.50, p = 0.02). They are aggressive with the initiative and fold when the opponent takes it.
6. **Not busting is the main lever.** Bust rate is the strongest single correlate in simulation (ρ = −0.65, p < 0.01), followed by going to showdown less (WTSD −0.48). All three medallists price a **risk premium on big commitments**: CallMeMaybe's stack-off guard and 45% preflop cap, Oxvard's stack-off and re-raise margins, and Hyperion's variance term on calls risking more than 10% of the stack.

> **The winning profile:** take many small pots uncontested with raises, rarely reach showdown, and refuse to put the whole stack in with one-pair hands.

## 6. Simulated round robin (p. 5-6)

Net chips per 300-hand match (10,000 start), ±1 SE over 6 tables; (n) = real final place. *[chart, approx. except CallMeMaybe]*

| Sim order | Bot (real place) | Net chips/match |
|---|---|---|
| 1 | CallMeMaybe (1) | **+6,872** (stated) |
| 2 | Lyra (12) | ≈ +6,800 |
| 3 | RODBOTv2 (10) | ≈ +6,000 |
| 4 | Oxvard (2) | ≈ +3,400 |
| 5 | NecessarySkew (11) | ≈ +2,800 |
| 6 | goku (4) | ≈ +2,300 |
| 7 | sam_bot_lfg_3 (17) | ≈ +800 |
| 8 | Talan (19) | ≈ +600 |
| 9 | BATNEEC (9) | ≈ 0 |
| 10 | make_no_mistakes (7) | ≈ −300 |
| 11 | BussBot-v4 (18) | ≈ −600 |
| 12 | bav (15) | ≈ −700 |
| 13 | jotaroZAWARUDO (5) | ≈ −1,200 |
| 14 | gems (14) | ≈ −2,500 |
| 15 | Foldilocks (16) | ≈ −2,700 |
| 16 | Lekemog (6) | ≈ −2,800 |
| 17 | BakerPantheon (13) | ≈ −2,900 |
| 18 | Hyperion (3) | ≈ −4,000 |
| 19 | Tumble-Weed-Gunslinger (8) | ≈ −4,800 |
| 20 | TheHouse (20) | ≈ −7,000 |

- Below the top three the order is **mostly noise**: SEs are 1,200-4,000 chips even with duplicate seating.
- Rank agreement between simulation and the real final is weak (Spearman 0.24; 0.35 against Phase 1).
- **Informative disagreements:**
  - **Lyra** (real 12th, sim 2nd) 3-bets 26% against a field that folds 76% to 3-bets. That prints among the top 20 but apparently didn't against the weaker callers in Phase 1.
  - **RODBOTv2** (real 10th, sim 3rd) is the tightest bot (25% VPIP, 19% PFR) with the lowest bust rate (28%). Tight and solid survives a field of strong bots.
  - **Hyperion** (real 3rd, sim 18th) opens only 28% first-in, almost never 3-bets (7%) and defends the BB 82%. Its Optuna tuning was probably fitted to a softer field.
- **Both tables agree on:** the top two real finishers land in the simulated top four, and the bottom is the heavy, model-driven bots (TheHouse, Foldilocks, gems).

## 7. Feature importance (p. 6)

Spearman correlations with permutation p-values, plus random-forest permutation importance under repeated 5-fold CV with **three pure-noise features added**. A feature counts only if its importance beats every noise feature.

| Target | CV R² (behaviour, code) | Strongest rank correlations (ρ, permutation p) |
|---|---|---|
| Real final place | −0.34, −0.30 | raises when facing a bet +0.50 (0.05); folds to 3-bets +0.44 (0.05); cites real logs +0.47 (0.02); ships numpy models −0.49 (0.03) |
| Phase 1 rank | −0.24, −0.31 | folds to 3-bets +0.57 (0.01); preflop all-in rate −0.52 (0.03); cites real logs +0.50 (0.02) |
| Simulated net chips | +0.09, −0.26 | bust rate −0.65 (<0.01); PFR/VPIP +0.61 (<0.01); aggression frequency +0.58 (<0.01); WTSD −0.48 (0.02) |

**No feature set predicts the leaderboard out of sample.** What survives the multiple-testing discount is that the same story appears in the real ranks, the simulation and the authors' own comments: **fold when re-raised, avoid preflop jams, raise instead of call, don't bust.** Code-level features say nothing reliable except that **expensive machinery doesn't buy placings**.

## 8. Ablations: switching CallMeMaybe's components off (p. 6-7)

Each variant replays the winner's six tables on identical decks (144 matches, 3 seat rotations per table). The baseline is the mean of the original and an identical copy, so the noise floor is about **±2,000 chips**.

| Variant | Δ chips/match vs unmodified | Variant bust rate |
|---|---|---|
| Without postflop stack-off guard | **+13,544** (t = +2.6) | 11% |
| Without both guards | +4,166 | 39% |
| Without preflop 45% cap | +3,948 ± 4,698 (neutral) | 39% |
| Identical copy (noise control) | ≈ +1,000 *[chart, approx.]* | 44% |
| Without heads-up probe bets | +151 (neutral) | 33% |
| + short-stack push/fold | −833 (neutral) | 33% |
| goku with NameError bug fixed | **−8,931** (t = −1.6) | 61% (from 44%) |
| Pre-V9e tight 3-bets | **−8,967** (t = −2.0) | 72% (from ~47%) |

- **Wide 3-bets are load-bearing.** Reverting the 3-bet threshold to the old **0.62 equity flat** (instead of **0.55 falling to 0.49 on the button**) costs 8,967 chips/match. Folding more preflop leaves the bot playing more marginal pots postflop.
- **goku's bug is a feature.** "Fold medium hands to any bet when you have a read" was protecting it.
- **The postflop stack-off guard is not supported here.** Removing it gains 13,544 chips and cuts busts to 11%, but removing both guards gains only 4,166, so the effect is unstable. Likely mechanism: the guard can fold after CallMeMaybe has already bet into the pot, and in this field bets that size are often bluffs it should call. Its author grounded it in real-log busts against stronger players. **Treat it as a flag to re-test, not a verdict.**
- **Neutral within noise:** the 45% preflop cap, heads-up probe bets, and short-stack push/fold. Push/fold rarely triggers at 100 bb with flat blinds.

## 9. Field leaks: where the chips flow (p. 7-8)

Across 223,596 simulated decisions: the realised result of each continuing action **relative to folding**, in bb per decision. Players raise their better hands, so compare actions **within** a spot; don't read absolute values as EV.

| Spot | Field behaviour | Realised result (bb, ±1 SE) | Exploit |
|---|---|---|---|
| Facing a single open, not in BB | Folds **72%** | 3-bet **+3.2** (±0.5); flat in position −0.1 (±0.3); flat from SB −0.3 (±0.3) | Replace flats with 3-bets or folds outside the BB |
| Opener facing a 3-bet | Folds **76%** | 4-bet/jam **+13.6** (±2.9); call +1.7 (±0.8) | 3-bet wide for fold equity; 4-bet premiums rather than flat |
| BB facing an open | Folds 49% | 3-bet **+3.2** (±0.3); call +0.5 (±0.2) | BB defence is fine; squeeze more from the BB |
| First in, CO/HJ | Limps 5% | Limp −2.2 / −1.7; open +0.4 / +1.2 | Never open-limp outside the SB |
| Facing a turn/river **overbet** (>120% pot) | Calls rarely, loses when it does | Call **−41** (±13) turn, **−34** (±8) river | Overbets are value: fold all but the nuts |
| Facing a **small river bet** (<40% pot) | Calls and wins | Call **+17** (±5) | Small river bets are thin or bluffs: call wider |
| Checked to on the river, heads-up | Checks **66%** | Bet **+23** (±0.8) vs check +5.4 (±0.2) | Thin value-bet more often heads-up |
| Facing a flop bet of 80-120% pot | Folds 58% overall | Call −2.6 (±1.5); raise +18 (±5) | Pot-sized flop bets are strong; don't float them |

**Field-wide fold rates:** 72% to a non-BB open, 76% to a 3-bet, 58% to a flop bet, 55% to a heads-up c-bet, 62% to a river bet. These are close to the 67-71% fold-to-3-bet that CallMeMaybe's author measured in the real logs, so the simulation reproduces the real field's main tendency.

**Who pays whom:** CallMeMaybe's profit comes mainly from TheHouse (+104 bb/100 shared hands), Lekemog (+51), Lyra (+48) and goku (+37). It loses slightly to Talan (−19) and Oxvard (−14), the bots closest to it in style. **Its edge is harvesting over-folders and punters, not beating the solid bots.**

## 10. Synthesis blueprint (p. 8-9)

The best synthesis is **CallMeMaybe's skeleton with three field-specific exploits added**, not a merger of the big bots.

**Keep (from CallMeMaybe)**
1. Preflop equity thresholds by position, with the wide, position-weighted 3-bet range (~9,000 chips/match).
2. Monte Carlo equity against a preflop-strength floor that rises with every raise and with bet size. Cheap (<10 ms a decision) and avoids timeouts.
3. Tight response to 3-bets: 4-bet premiums, fold most of the rest.
4. No archetype classifier.

**Add**
1. **Raise-or-fold outside the BB.** Flats realise −0.1 to −0.3 bb against +3.2 for 3-bets. Keep calling ranges for the BB only.
2. **Bet-size-aware ranges** (from Oxvard). Calling a turn/river overbet loses 34-41 bb on average; calling small (<40% pot) river bets wins 17 bb. **Raise the opponent's range floor sharply above 1.2× pot and lower it below 0.4×.**
3. **Thin heads-up river value.** The field checks back 66% of heads-up rivers. Bet more medium-strength hands when checked to, at **40-60% pot**.
4. **A narrower stack-off guard.** Replace "fold a weak made hand when committing half the stack 3-handed" with a guard that fires **only against raises and overbets**.
5. *Optional* light reads (Oxvard style): shrunk fold-to-bet counters per `bot_id`, **used only to gate bluffs. Never let reads loosen calling ranges.**

**What every bot was missing**
- **Testing against the real opponents.** Only 3 of 20 tuned on real logs, and they took 1st, 2nd and 9th. Self-built test corpora defend 3-bets far more than the real field. A reconstructed engine plus a gauntlet of last year's top 20 is the obvious missing tool.
- **Variance-aware evaluation.** Even with duplicate seating, one bot's result over six tables has an SE of ~2,500 chips/match. Most "improvements" were accepted on samples far too small. **Seat-rotated duplicate matches and an identical-copy control** are cheap and should be standard.
- **Contract and failure monitoring.** goku's NameError, Lyra's position fallback and the two missing data files all failed silently behind `except Exception`. **Count swallowed exceptions per decision, and check that every referenced data file is in the zip.**
- **Exploiting bet sizing.** Bots read frequencies (VPIP, fold rates) but almost none read sizes, and **sizes are the most honest signal available** when no hole cards are ever shown.

---

## 11. Takeaways for us *[note]*

What generalises beyond FullHouse's exact format:

1. **Simplicity and reliability beat sophistication** under hackathon constraints. Build a small, legible, threshold-on-equity bot first. Add a component only if a paired test shows it pays.
2. **The bot-written field over-folds to aggression** (72-76% to opens and 3-bets) and **under-bluffs big bets**. Both fields we have data on (FullHouse here, No Limit in `no-limit-2026.md`) show this. Be the aggressor; respect big bets and raises.
3. **Survival is a strategy.** Bust rate was the strongest correlate. Never stack off with one pair against a raise or an overbet.
4. **Size tells.** Map bet size to range strength: overbets = value, small river bets = bluff-heavy.
5. **Opponent modelling is low-value** with short matches and no showdown info. If used, shrink toward priors and only let reads gate bluffs.
6. **Evaluation discipline wins:** duplicate seating, an identical-copy control, and real logs over self-play.
7. **Silent failures are the most common bug class.** Never swallow exceptions without counting them.
