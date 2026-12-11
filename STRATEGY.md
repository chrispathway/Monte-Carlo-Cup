# STRATEGY: how our bot wins

The strategy spec for whatever variant we get. It is distilled from two fully documented bot competitions (FullHouse 2026 and No Limit 2026; details in `docs/`). **Every number is a starting point to verify against the kit and the real field's hand histories.** Where the evidence is weak, it says so.

> **Thesis.** Against a field of hastily built (mostly AI-written) bots, the winner is a **small, reliable, aggressive-with-initiative, disciplined-when-re-raised** bot. It takes many small pots uncontested, rarely reaches showdown without a strong hand, never stacks off with one pair against a raise or a big bet, and **adapts between rounds from real hand histories**. Sophistication (CFR, neural nets, archetype classifiers, softmax value functions) has lost in every dataset we have.

---

## 1. Principles, ranked by strength of evidence

| # | Principle | Evidence |
|---|---|---|
| 1 | **Never crash, never time out, never act illegally.** A failure is an automatic check or fold, and a crash can be check-or-fold for the whole round. | No Limit rules + avalon (0 failed decisions in 6 rounds); FullHouse (4 of the top 20 silently broken) |
| 2 | **Don't bust: survival is the strongest single predictor.** | FullHouse: bust rate ρ = −0.65 (strongest); all 3 medallists price a risk premium on big commitments. Hyperion: an ICM gate on half-stack commitments was its biggest lever (bust rate 67% → 52%) |
| 3 | **Don't pay off big bets and raises with one pair.** Bot fields under-bluff big bets. | FullHouse: calling turn/river overbets −34 to −41 bb; pot-sized flop bets are strong. No Limit: big late bets and raises are 59-100% two pair+; calling down raises with one pair was the biggest leak in every team's logs |
| 4 | **Raise or fold preflop (outside the BB). Aggression with initiative.** | FullHouse: PFR/VPIP ρ = +0.61; flats −0.1 to −0.3 bb vs 3-bets +3.2. No Limit: preflop flats of raises lost at most depths |
| 5 | **The field over-folds to preflop aggression:** steal and 3-bet with real (card-based) ranges. | FullHouse: folds 72% to opens and 76% to 3-bets; wide 3-bets worth ~9,000 chips/match. No Limit: folds 75-80% to 3-bets and 83-91% to re-shoves; top teams opened 43-63% from late position |
| 6 | **Fold when re-raised** (4-bet premiums only). | FullHouse: fold-to-3-bet ρ = +0.43/+0.57 with rank. No Limit: folding 3-bets to 4-bets was not a leak |
| 7 | **Read bet sizes:** overbets = value; small river bets = bluff-heavy. | FullHouse: calling small (<40% pot) river bets +17 bb; overbets −34 to −41 bb |
| 8 | **Respect visible or public strength;** never bluff into it. | No Limit: a bettor whose exposed card pairs the board was folded to 63-77% by top teams; bluffs into visible strength got 8-15% folds |
| 9 | **Tune on real logs, not self-play.** Local wins against your own bots mean nothing. | FullHouse: the only 3 log-tuners finished 1st, 2nd and 9th. No Limit: v4 beat avalon's own bots by +4.4 locally, then finished 100th/125 live |
| 10 | **Keep it simple:** every added layer has to prove itself in a paired test. | FullHouse: the 306-line winner; the more its code family added, the lower it finished. No Limit: tuning 17 constants gave no gain; gains came from strategy fixes found in hand histories |
| 11 | **Light opponent modelling only:** shrink to priors; use reads to gate bluffs and steals, never to loosen calls. | FullHouse: the winner deleted its model (neutral, noisier); `bot_id` counters beat classifiers. No Limit: per-seat stats with prior weight ~6 were standard among top teams |
| 12 | **A frozen bot falls behind:** keep shipping one or two evidence-backed fixes per round. | No Limit: the field drifted every round (fold-to-bet 41 → 46%, 3-bet rate 6.9 → 12.3%); a frozen bot went 1st → 5th in two simulated rounds |

## 2. Objective first: what does a chip buy?

Read the scoring before tuning anything. It changes the right risk appetite.

| Scoring | Mode | Implication |
|---|---|---|
| Net chips, flat blinds (FullHouse), or stacks reset every hand (MIT, CMU) | **Chip-EV** | Maximise chips per hand. Bust risk matters only if busting removes you (FullHouse: yes, so survival still mattered) |
| Placement points / ICM (No Limit sit-and-gos) | **Tournament** | Chips lost > chips won. Use **ICM utility** for all big decisions; survive the early levels, then accumulate in the 10-25 bb phase |
| Weighted rounds (No Limit ×1..×6) | — | Rounds 4-6 are 71% of the score: **ship safety early, edge later** |

**ICM (Malmuth-Harville):** P(seat i 1st) = s_i / S. Recursively, P(i finishes k-th) sums over orderings, removing each finisher and renormalising. Equity_i = Σ_k P(i in place k) × payout_k.
- Busted seats take the **bust-order places**, and **a busted place can still pay.** The No Limit kit's own `icm()` got this wrong.
- Exact recursion is cheap for 3 paid places, but ~0.5 ms with 8 live players in Python. Compute it **only for big decisions**, or precompute a value curve V(my stack) at hand start.
- **Utility blend** (avalon): U = λ·ICM + (1−λ)·(total payout × my chip share), with **λ = 1 at ≤4 players left, 0.8 at 5, 0.65 at 6, 0.5 at 7-8**. Heads-up, ICM is linear in chips, so play chip EV.

## 3. Field priors: what to assume before we have data

Use these as the starting values of every opponent counter (shrunk with weight ≈ 6). **Replace them with measured values from the first practice round's logs.**

| Stat | Prior | Source / range seen |
|---|---|---|
| Fold to a non-BB open | 0.70 | FullHouse 0.72 |
| Fold to a 3-bet | 0.75 | FullHouse 0.76 (real logs 0.67-0.71); No Limit 0.75-0.80 |
| Fold to a re-shove / jam | 0.85 | No Limit 0.83-0.91 (only 7-16% of jams called) |
| Fold to a postflop bet (any) | **0.48** | No Limit real field 0.41 → 0.46 (sticky!); FullHouse 0.58 flop, 0.62 river; AI-sim fields 0.49-0.76 by size. Top teams fold ≥0.52 |
| Fold to a heads-up c-bet | 0.55 | FullHouse |
| Checks back a heads-up river | 0.66 | FullHouse |
| Bet when checked to | 0.40 | avalon prior |
| Raise when facing a bet | 0.06-0.09 | avalon prior / measured |
| Big turn/river bet or raise = two pair+ | ~0.8 (top ~6-10% of range) | No Limit 59-100%; FullHouse overbets ≈ nuts |
| Small (<40% pot) river bet | bluff-heavy / thin | FullHouse |
| Open-shove width at ≤20 bb | 0.40-0.60 (≈85% deeper, from shows) | No Limit sim. Most bots assume 10-25%, which is too tight |
| Raise-first-in by table size | 0.26 (6-8 players), 0.37 (4-5), 0.54 (3), 0.71 (heads-up) | No Limit. **Track separately by table size** |
| Field VPIP / PFR (8-max) | ~0.27 / ~0.20 | No Limit top-quartile VPIP 0.27-0.30, PFR 0.22 |

## 4. Preflop spec

**Hand strength** = percentile `pct` (0 = best) from the variant's precomputed table, plus `eq_pre(class, w)` = equity vs the top-w range.
- Widths grid: {0.04, 0.07, 0.10, 0.14, 0.19, 0.25, 0.32, 0.40, 0.50, 0.62, 0.78, 1.0}.
- Multiway: e_multi ≈ e^(1 + 0.7·(others in pot)).
- **All thresholds are percentiles of the variant's ranking, never hold'em hand names.**

**Effective stack** `eff` = min(ours, biggest other live stack), in bb. **Players behind** `k` = active seats still to act after us, up to and including the BB.

### 4.1 Unopened pot
- **Push/fold zone:** eff ≤ **12 bb** (test 10 vs 14; avalon used ≤14, or ≤18 with no limpers and ≤2 behind; hyperion measured ≤10 best in its sim).
  - Shove if U(shove) > U(fold). P(each player behind calls) comes from their calling range at their pot odds, blended with their observed calls of all-ins.
  - Quick fallback chart: shove top `shove_width(bb)` × seat factor. `shove_width` interpolates (bb → width): (1.5, 0.85), (3, 0.60), (5, 0.42), (8, 0.30), (10, 0.24), (13, 0.18), (16, 0.13), (20, 0.09). Seat factor by players behind: {1: 2.2, 2: 1.5, 3: 1.2, else 1.0}.
- **Open-raise range by players behind k:** {1 (SB): 0.50, 2 (BTN): 0.48, 3 (CO): 0.35, 4: 0.26, 5: 0.21, 6: 0.18, 7: 0.16}. 6-max uses the same keys (k ≤ 5).
  - Steal adjustment: × (0.75 + 0.6 · P(all behind fold)), with P from priors and observed fold-to-open rates.
  - With dead or timing-out seats behind (never voluntarily put chips in after 5+ chances), steal with any two.
  - Monitor: late-position opens of 43-63% earned the most at No Limit, but blanket widening tested negative once (v8b). Widen in steps and verify.
- **Open size:** 2.2 bb with ≥3 behind, 2.5 with 2, 3.0 from the SB, 2.1 when eff < 25 bb. Add +1 bb per limper.
- **Never open-limp** (FullHouse: limps −1.7 to −2.2 bb). Exception: SB completing vs BB heads-up with the top ~60% when deep.
- **Limpers ahead:** iso-raise to (3 + limpers) bb with pct ≤ 0.55·w; otherwise fold (overlimp only when deep with speculative hands).

### 4.2 Facing an open (one raise)
- Villain range width = their observed open rate × seat factor by seats to the BB: {0-1: 2.0, 2: 1.5, 3: 1.2, 4: 1.0, 5: 0.85, 6: 0.75, 7: 0.70}, clamped to [0.04, 1].
- `e = eq_pre(class, villain_width)`.
- **Value 3-bet:** e ≥ 0.57 (CallMeMaybe used 0.55, falling to 0.49 on the button). Size 3.0× the open in position, 3.5-4× out of position, +1 bb per caller. If the 3-bet is ≥ 35% of our stack (or eff ≤ 25 bb), **jam instead**.
- **Light 3-bet** (card-based, never card-independent): pct in (top 8%, top 22%), one raise, no callers, eff > 40 bb, and the opener folds to 3-bets > 55%. Frequency 35-50%, more in position and on the button.
  - Avalon's v4 3-bet 58% regardless of cards and lost badly.
  - A wide but card-based 3-bettor (2 Curry, ~38%) profited.
- **Flat call:** **only from the BB** (pot odds): call if e × R ≥ pot odds, with R = 0.72 out of position (−0.04 per player behind) and pct ≤ 0.5. Squeeze more from the BB (3-bet +3.2 bb vs call +0.5 bb at FullHouse).
- **SB and everywhere else: raise or fold.**
- **Short (eff ≤ 25 bb):** re-jam or fold. Re-shoves get through 83-91% of the time and won +1.5 to +3 bb each, even light.

### 4.3 Facing a 3-bet or 4-bet
- **4-bet / jam the top ~3-4%** (in hold'em: QQ+, AK). **Fold most of the rest.** Flat a 3-bet only deep, in position, with strong-but-not-premium hands.
- Treat a 4-bettor's range as their 3-bet range × 0.55 (unless they 3-bet > 40%).
- **Facing an all-in:** call if U(call) > U(fold) (chip EV + ICM). Assume **wide** shoving ranges (field 40-60% at ≤20 bb), scaled by the shover's observed shove rate. Heads-up and 3-handed, all-in calls beat folding across strength bands (+0.3 to +2.3 points per call).
- Don't widen calls of **re-jams over our own open** beyond equity-correct (No Limit counterfactual: the folds were right).

### 4.4 Jam discipline
- The field folds to jams, so **raise strong hands rather than jam them** when deep: jamming value earns less.
- **Keep the jam rate moderate when deep.** At No Limit, 37% of one bot's busts came from its own jams at ~14 bb (its jam rate was 7.4% vs 4% for the top quartile). FullHouse: preflop all-in rate ρ = −0.52 with rank; preflop all-ins won only 7% of the time in real logs.
- At ≤ 12 bb, jamming *is* the strategy. "The shoves that bust are the price of the shoves that win" (hyperion).

## 5. Postflop spec

### 5.1 Villain range model (size-aware narrowing)
Start from the villain's preflop range (width). Sort the sampled range by strength on this board and keep the top `keep` fraction. Add back every 6th hand of the remainder as bluffs and draws (every 25th after a big bet or a raise from a non-maniac).

For each villain action this hand, multiply `keep` by:

| Villain action | Factor |
|---|---|
| Bet | min(1, ka × size_k × street_k), with ka = clamp(1.15·betfreq + 0.1, 0.25, 1) |
| Raise | clamp(1.3·raisefreq + 0.05, 0.08, 1) × street_k |
| Call | clamp(1 − fold_to_bet + 0.1, 0.35, 1) |

- size_k = 1.0 for bets < 0.45 pot, 0.8 for < 0.8, 0.6 for < 1.5, 0.5 above.
- street_k = flop 1.0, turn 0.88, river 0.78.
- keep ≥ 0.06.

**Hard overrides from field data:**
- **Overbet (> 1.2× pot) on turn or river:** villain range = top ~6-10%. Continue only with very strong hands (two pair+ in hold'em-like games; near-nuts if the board is scary).
- **Small river bet (< 0.4× pot):** don't narrow (keep = 1.0); treat as bluff/thin-heavy and **call wider**.
- **A raise on the turn or river from a non-maniac:** fold one pair.
- **Public strength** (an exposed card pairing the board, revealed cards making a likely strong hand): treat as real.

### 5.2 Equity
- Monte Carlo against the narrowed range with a **hard deadline** (≈ 0.3 ms if the limit is 1 ms; scale with the real budget). Exact enumeration when the range is tiny (e.g. one known card + 45 hidden).
- Multiway: e_multi ≈ e^(1 + 0.75·(opponents − 1)), or the product of heads-up equities.

### 5.3 Facing a bet
- **Pot odds** = to_call / (pot + to_call), where pot includes all bets so far.
- **Committed** (to_call ≥ 40% of stack, or the remaining stack after calling < 30% of the pot): heads-up, use exact ICM/chip-EV call vs fold; multiway, need e ≥ odds + 0.03. If calling is good and e ≥ 0.6, jam.
- **Raise for value:** e ≥ 0.78 on flop/turn or e ≥ 0.84 on the river, +0.05 per extra opponent. Size = call + 0.85·pot, or all-in if that's > 55% of our stack. When continuing, raising beats calling (FullHouse: raise when facing a bet ρ = +0.50; raising flop pot-size bets +18 bb vs calling −2.6 bb, but only with real strength).
- **Call:** e × R ≥ odds + margin, with R = 0.9 before the river and 1.0 on the river, and margin 0.03 / 0.02.
- **Default folds (heads-up flop/turn):** air and middle/bottom pair vs a bet without good draw odds. Target an overall fold-to-bet of ~0.50-0.55 (top teams ≥ 0.52). **Don't overshoot:** after its fix, avalon folded 66-78%, well above the field's 45-52%.
- **Stack-off guard:** with one pair, never put the stack in **against a raise or an overbet**. Don't fire the guard against normal-sized bets you are already invested against (FullHouse: the blanket guard cost chips).

### 5.4 Not facing a bet (we act first or are checked to)
Choose check or a bet size by EV:
- F = ∏ over opponents of fold_to_bet (as the preflop aggressor on the flop: × 1.12, cap 0.97).
- Check EV ≈ e × R × pot, with R = 0.92 if nobody acts after us, else 0.82.
- For each size B ∈ {0.33, 0.5, 0.75, 1.0} × pot:
  - F_b = min(0.97, F × (0.85 + 0.45·min(1, B/pot)));
  - e_called = e^(1 + F_b + 0.5·min(1.5, B/pot));
  - EV_b = F_b·pot + (1 − F_b)·(e_called·(pot + 2B) − B).
- Bet the best size if it beats checking by > 0.01·pot. **Pot-sized bets are value-only** (e ≥ 0.55). Shove when stack ≤ 1.3·pot and e ≥ 0.7.
- **C-bet heads-up as the preflop raiser** (small, 1/3-1/2 pot) at high frequency on boards that don't favour the caller.
- **Thin value on heads-up rivers:** the field checks back 66% of the time and pays small bets. Bet medium-strength hands at **40-60% pot** when checked to (bet +23 bb vs check +5.4 at FullHouse).
- **Turn/river bluffs:** only with a measured fold rate. Check air without a draw on turn/river by default; bluff into seats whose fold-to-bet is high; **never** into stations or visible strength.
- **Multiway:** bet rarely without strength (top teams bet multiway only 4-15% of the time).

## 6. Opponent model (light)

- **Per seat (kept in the bot's state or memory), each shrunk to the §3 priors with weight ≈ 6:**
  - VPIP and open-raise rate (by table-size bucket: 6+, 4-5, 3, 2);
  - 3-bet rate, fold to 3-bet;
  - jam rate, calls of jams;
  - fold to postflop bet, bet when checked to, raise when facing a bet.

  Estimate = (count + prior·6) / (opportunities + 6).
- **Count a hand's actions at hand end** (so a raise doesn't widen its own range mid-hand). Make updates **replay-safe** if events can be re-delivered.
- **Use reads to:**
  - gate bluffs and steals (fold-prone seats);
  - widen calls vs observed wide shovers;
  - attack **dead seats** (bots that time out or check-fold);
  - stop bluffing stations (fold-to-bet < 0.2 after 10+ bets faced) and value-bet them thinner.
- **Don't** use reads to loosen general calling ranges or to build archetype classifiers.

## 7. Variant adaptation
See `docs/variant-playbook.md`. In short:
- all thresholds are percentiles of the new ranking;
- raise value and call thresholds when average hand strength inflates;
- solve extra decisions (discard, keep, expose, bid) by max equity;
- exploit new public information;
- leave the field-exploit layer as is.

## 8. Anti-patterns (each has cost real teams real places)
- Shipping CFR blueprints, neural policies or big tables without a measured win (FullHouse ρ = −0.49).
- One unified value function plus softmax over actions (avalon v4: 3-bet 58% card-blind, folded 96% to 4-bets).
- Card-independent 3-bets or bluffs.
- Flat-calling opens outside the BB; open-limping.
- Calling down raises and overbets with one pair; floating pot-sized flop bets.
- Bluffing into visible strength or calling stations.
- Tuning constants against your own bots or hand-written opponents (lost 2-12 points on realistic fields).
- `except Exception: pass` without counting (goku's NameError, Lyra's position bug).
- Data files that aren't in the upload (Oxvard, RODBOT, avalon's first upload); embed tables in the bot file instead.
- Trusting a library helper without unit tests (No Limit's `icm()`).
- Over-correcting: fixing one leak (calling too much) into the opposite one (folding 75%+).

## 9. Default constants (one place, all tunable)

| Constant | Default | Notes |
|---|---|---|
| `PUSH_FOLD_BB` | 12 | test 10 / 14 |
| `OPEN_BY_BEHIND` | {1: .50, 2: .48, 3: .35, 4: .26, 5: .21, 6: .18, 7: .16} | percentiles of the variant ranking |
| `OPEN_SIZE_BB` | 2.2 (≥3 behind) / 2.5 (2) / 3.0 (SB) / 2.1 (<25 bb) | +1 bb per limper |
| `VALUE_3BET_EQ` | 0.57 | vs the opener's range |
| `LIGHT_3BET_BAND` / `FREQ` | pct 0.08-0.22 / 0.35-0.50 | only vs openers folding > 55% |
| `FOURBET_PCT` | top 0.035 | |
| `BB_CALL_R` | 0.72 (−0.04 per player behind) | |
| `CALL_R` / `MARGIN` | 0.9 / 0.03 pre-river; 1.0 / 0.02 river | |
| `RAISE_VALUE_EQ` | 0.78 (flop/turn), 0.84 (river), +0.05 per extra opponent | |
| `OVERBET_RANGE_TOP` | 0.08 | > 1.2× pot, turn/river |
| `SMALL_RIVER_BET` | < 0.4× pot ⇒ no narrowing | |
| `THIN_RIVER_SIZE` | 0.4-0.6 pot | heads-up, checked to |
| `PRIOR_WEIGHT` | 6 | shrinkage pseudo-count |
| `FOLD_TO_BET_PRIOR` | 0.48 | re-measure from round 1 |
| `ICM_LAMBDA` | {≤4: 1.0, 5: 0.8, 6: 0.65, 7-8: 0.5} | tournament mode only |
| `ICM_GATE_MARGIN` | commitments ≥ ½ stack must beat folding in ICM utility by a margin | hyperion used 0.10 on its own points scale; rescale to the event's payouts and test |
| `MC_DEADLINE_MS` | 0.30 (for a 1 ms limit) | ~30% of the budget |

## 10. Behaviour bands (release gate)

Measured on local tables against field-proxy opponents. A release outside these bands is **blocked** unless the change is intended:
- **VPIP 22-35%, PFR 17-27%** (8-max); 6-max a bit wider.
- **PFR/VPIP ≥ 0.75.**
- Fold to a 3-bet 0.6-0.85; postflop fold-to-bet 0.45-0.60.
- **Failed or timed-out decisions = 0.**
- Any other tracked rate moving > 10 points vs the last proven bot must be explained.
