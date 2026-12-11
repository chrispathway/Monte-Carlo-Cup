# Variant playbook: adapting to an unknown poker variant fast

Organizers pick variants specifically to **break memorised hold'em strategy**. The winning move is never "know the variant in advance". It is **a variant-agnostic method + an engine layer that isolates every rule** + recomputing strength tables from the actual rules.

---

## 1. Minute 0-5 triage: which axis moved?

Every twist we've seen moves one or more of four axes. Classify it first, because the axis decides what you rebuild.

| Axis | Examples | What breaks | Patch |
|---|---|---|---|
| **Strength ordering** (deck, ranking) | missing cards, short deck, flush > full house, permuted ranks, lowball, wild cards, small decks | the evaluator's rank map and **every precomputed table** | Rebuild evaluator + tables from the rules. Strategy logic stays the same, because it works in **percentiles**, not hold'em hand names |
| **Information** (what you hold and see) | 3+ hole cards with discards, exposed or known cards, swaps or redraws, two boards, auction or bonus cards, extra board cards | preflop class scheme, value of made hands before the last change, range model | New class key ("best two + tags" or a full canonical form), an **extra-decision handler** (discard, keep, select, bid), use any public info in ranges |
| **Payoff** (what a chip is worth) | bounties, knockouts, top-heavy payouts, hi-lo split, side prizes | EV of all-ins and calls | Add the expected side payoff to pot/EV maths; plug real payouts into ICM |
| **Betting structure** | pot limit, fixed limit, antes, straddles, fast blinds, hand caps | legal action set, sizes, push/fold depth | Legality funnel clamps; sizes as constants; antes → open wider and push/fold 2 bb deeper |

**Fit check:** is it poker underneath (ranked hands, betting rounds, showdown)? If not (hands ranked by card sum, no community cards, something weird), don't build machinery. Ship a **cheap rules bot** (play the top x% by a quick strength proxy, bet strong, fold weak) and iterate on real logs.

**Card budget (N-max):** players × hole cards + board ≤ deck. At 8-max: 2 hole + 5 board = 21 cards; 3 hole = 29; 4 hole = 37; two boards with 2 hole = 26. A 36-card short deck works with 2-3 hole cards, not 4. If the numbers don't fit, the organisers will have changed something (dead discards, fewer seats). Read for it.

## 2. The generic adaptation recipe (works for almost everything)

1. **Engine module = the only variant-aware code.** It holds:
   - the deck, card parsing, and the hole/board deal schedule;
   - `evaluate(cards)` under the variant's rules (best 5 of N, must-use-k-hole-cards, category order, wheel straights);
   - a canonical **hand-class key**;
   - preflop tables;
   - `equity(hero, villain_range, board, dead, deadline)`.
2. **Write the evaluator from the rules text, then test it:**
   - category frequencies over random deals vs the known textbook values (for a standard deck), or vs a brute-force reference;
   - every special rule (wheel, flush vs full house, ace-low straight) with a hand-picked example.
3. **Precompute at build time** (multiprocessing):
   - for each class, the **strength percentile** and **equity vs top-w ranges** for w ∈ {0.04, 0.07, 0.10, 0.14, 0.19, 0.25, 0.32, 0.40, 0.50, 0.62, 0.78, 1.0};
   - optionally, equity vs 1..k random opponents.

   Embed the tables in the bot file.
4. **Map every strategy threshold to percentiles of the NEW ranking:** "open top 20%", not "open 77+/ATs+". Bot strategies written in percentiles survive any deck change.
5. **When hands get stronger on average** (more hole cards, wild cards, smaller deck), **raise value thresholds**:
   - showdowns are stronger, so one pair is worth much less;
   - hyperion measured +0.2-0.4 points from shifting call/value tiers up 1-2 notches on discard variants, where everyone keeps their best two.
6. **Extra decisions** (discard, keep, select, expose, bid, swap): **enumerate the options and pick the one with max equity** against a plausible range, under a deadline. On MIT 2026 rules this beat "drop the lowest card" by ~2 equity points per hand.
7. **New public information is the edge most bots ignore:**
   - Exposed cards, revealed discards and visible bids narrow ranges dramatically.
   - Compute equity **exactly** against the few remaining combos.
   - Remove all dead/visible cards from your sampling deck.
8. **Leave the field-exploit layer alone** (`STRATEGY.md` §3 priors and the exploit rules in §4-5). The field's habits (over-folding to aggression, honest big bets) are about **how AI-written bots are built**, not about the variant, so they carry over.

## 3. Per-variant notes

### Strength-ordering twists

| Variant | Rules to confirm | What changes | Strategy shift / pitfalls |
|---|---|---|---|
| **Missing / removed cards** ("no 2s-5s", "no spades", "no face cards", custom deck) | exact deck; does the ranking change? | Category frequencies shift: fewer suits → **more flushes** per suit; fewer ranks → more pairs, sets and straights. Equities run closer | **Use the rules' ranking, not rarity**, unless the rules say "rarer beats more common". Regenerate all tables. Blockers matter more in small decks. Straight definitions with gaps (e.g. 5-6-7-8-9 with removed ranks: is 4-... a straight?) must be read from the rules |
| **Short deck (6+)** | 36 cards (6-A); A-6-7-8-9 is the low straight; **flush > full house** (usually); trips vs straight order varies (Triton: trips > straight) | Preflop equities much closer (big pairs weaker, connectors stronger); sets and straights common | Wider ranges and fewer folds preflop; one pair is weak; draws are huge (an OESD has 8 outs in 36 cards) |
| **Flush beats full house** (alone) | | Tiny frequency change | Just the evaluator order |
| **Permuted / hidden ranks** (MIT 2020) | Is the permutation announced? Fixed per match? | If hidden: you must **infer rank order from showdowns** | If announced, it's just a ranking change. If hidden: Bayesian update over permutations from shown hands; play tight until inferred |
| **Lowball** (2-7 or A-5) | Do straights/flushes count? Is the ace high or low? | Ranking inverts | Rebuild the evaluator; percentile strategy still works; draws to a "smooth" low matter |
| **Wild cards** (deuces, jokers) | Five of a kind? Do wilds help flushes and straights? | Hands much stronger | Raise value thresholds a lot; evaluate by trying wild substitutions (precompute) |
| **Small decks** (CMU: 27 cards, 3 suits × 9 ranks; Royal: 20 cards T-A) | Ranking table given? | Quads may be impossible (3 suits); exotic category orders | With a tiny deck and limit betting, **consider solving it exactly with CFR** offline |

### Information twists (most common recently)

| Variant | Rules to confirm | What changes | Strategy |
|---|---|---|---|
| **3 hole cards, discard 1 preflop** (Pineapple) | When is the discard? | Pure preflop selection | Keep the best two by the table; rest is hold'em |
| **3 hole cards, discard after flop** (Crazy Pineapple; face-down or face-up) | Is the discard dead or public? Does it go to the board (MIT 2026)? | Preflop hand value = value **after choosing the best two on the flop**; hands stronger on the flop | Preflop class = canonical 3-card form (1,755 suit-isomorphic classes, 22,100 combos) with tables built by simulating the keep rule. Quick proxy: best 2-card subset's percentile, bumped 15-25% for three suited, connected, or pair + high card. Raise value thresholds. Keep = max equity on this flop |
| **Discard + expose one** (No Limit Bay Area `flop_discard_reveal`) | Simultaneous? What does a failed select default to? | Every opponent has 1 visible + 1 hidden card (~45 combos) | **Show the card that leaks least:** one not pairing the board, not in a flush draw, else the lower one (hiding top pair was worth 0.27 points/hand). Range = exposed card + hidden card narrowed by betting, with exact equity. **Respect visible strength:** a card that pairs the board is usually real (fold one pair, never bluff into it). Re-shoves work less when the field can see you |
| **Discards to the board** (MIT 2026) | Board grows | Shared cards add to everyone | Discard the card that helps you most relative to opponents (not just your lowest) |
| **Deal 5, keep 2, reveal 3** (CMU 2026) | 5 hole cards, discard 3 face up | Lots of dead/public info | Keep the max-equity pair; remove revealed cards; shift call tiers up ~2 |
| **Keep all 3 / 4** (best 5 from hole + board) | | Hand values inflate | Recompute tables; value thresholds up |
| **Omaha** (4 or 5 hole, **exactly 2** + 3 board) | NL or **PL**? Hi-lo? | Equities run **very close** preflop; nut-oriented; draws dominate | Must-use-2 evaluator (60 combos per 4-card hand, so precompute or cap); pot-limit sizing caps (`max_raise` from the kit); fold non-nut flushes/straights to big action; PLO heads-up had **no edge** in one prep team's tests, so spend tuning time elsewhere |
| **Exposed card** (one hole card face up) | Which card? Chosen or random? | Massive information | Exact equity vs 1-card-known ranges; exploit bots that ignore it |
| **Swap / redraw** (MIT 2022 random swaps; CMU 2025 optional redraw before the turn, revealed) | Random or chosen? Revealed? | Made hands less permanent before the last swap | Value thresholds up before the last swap; redraw decision = max equity (compare keep vs EV of redrawing); track revealed cards as dead |
| **Two boards / Blotto** (MIT 2021: 3 boards, assign hole cards) | Split pot per board? Assignment action? | Allocation decision; scoops vs splits | Allocate to maximise expected scoops; size bets for split pots |
| **Auction / bonus card** (MIT 2024: second-price bid for a 3rd hole card after the flop) | Second-price? Ties? Where does the bid go? | Bidding decision | Bid ≈ value of the card: with d = equity(with card) − equity(without), bid ≈ d × pot / (1 − d) (hyperion's form) or scale an equity gap (GTO Wizard bid ~1.8× its equity estimate). Second-price ⇒ bid close to your true value. It is only approximately truthful, because the payment goes into the pot you may win back. Check how ties and payments work |
| **River of Blood** (MIT 2023: keep dealing board cards while the last is red) | Max board size? | Long boards | The evaluator must accept any board length; no street is guaranteed to be the last |

### Payoff twists

| Variant | What to do |
|---|---|
| **Bounty** (MIT 2025: per-player bounty rank; winning with it multiplies the payout, e.g. 1.5× + 10) | Add expected bounty to the pot in shove/call EV; play hands containing your bounty rank a bit wider |
| **Knockout bounty** | Calling all-ins of shorter stacks gains the bounty; widen calls vs covered all-ins |
| **Top-heavy / custom payouts** | Re-run ICM with the real payouts; steeper top ⇒ more chip-EV (gamble more); flat payouts ⇒ more survival |
| **Hi-lo split** | Scoops matter; avoid hands that can only win half. Playing high-only is a usable fallback |
| **Side prizes** (e.g. No Limit's "Kingmaker") | Read the scoring; sometimes a separate bot for a side prize is worth more than a top-20 finish. Check whether multiple submissions are allowed |

### Betting-structure twists

| Variant | What to do |
|---|---|
| **Pot limit** | The kit's `max_raise` enforces it; "jam" = pot-size raise; push/fold logic needs re-thinking (you can't shove deep) |
| **Fixed limit** | Bet/raise amounts fixed; aggression cheap; fold less on the river (pot odds huge); **CFR-solvable** if the game is small |
| **Antes / straddles** | More dead money ⇒ **open wider** (≈ one step), push/fold zone ~2 bb deeper |
| **Fast blinds / hand cap** | Early chip accumulation matters more; ICM at the cap; the exploit-heavy design beat the equity design by ~1 point with fast blinds (No Limit prep) |
| **Stacks reset each hand** (MIT, CMU) | No ICM; pure chip EV per hand; bust risk irrelevant; aggression is cheaper |

## 4. Precedents: what organisers actually picked

| Event | Variant |
|---|---|
| MIT 2017 | heads-up NLHE with discard-and-redraw after flop and turn |
| MIT 2020 | **permuted ranks** (hidden permutation per match) |
| MIT 2021 | **three boards**, assign 6 hole cards two per board |
| MIT 2022 | **random swaps** (10% flop, 5% turn) |
| MIT 2023 | **River of Blood** |
| MIT 2024 | **auction** for a third card |
| MIT 2025 | **bounty** |
| MIT 2026 | **3 hole cards, face-up discard after the flop, added to the board** |
| CMU 2024 | 27-card deck, 2 hole cards, short board |
| CMU 2025 | 27-card deck + revealed one-card redraw before the turn |
| CMU 2026 | 27-card deck, deal 5, discard 3 revealed, keep 2 |
| No Limit 2026 (Bay Area) | 3 hole cards, discard 1 + expose 1 at the flop |
| FullHouse 2026 | plain 6-max NLHE |

**Pattern:** "deal extra cards, then discard (often face up)" dominates 2025-26. Next come bounty, short deck, auction, Omaha and two boards. Organisers favour twists that are (a) one extra decision on top of hold'em, (b) visible on spectator screens, and (c) breaking for memorised tables.

Hyperion's pre-event guess at No Limit's twist: toss-or-hold'em 11%, bounty 8%, short deck 7%, auction 5%, Omaha 5%, two boards 5%, plain NLHE 2.5%. Add-ons: steep payouts, antes in the blind schedule, blinds roughly doubling.

## 5. Variant-specific edges, in order of value
1. **Don't crash on the new phase.** A failed discard or select often counts as a failed decision, and the upload test may reject you.
2. **Get the evaluator and tables right.** Wrong percentiles silently misplay everything.
3. **Value-threshold shift** for inflated hand strength.
4. **Use the new public information** (exposed and discarded cards, bids) in ranges.
5. **Optimal extra decision** (max-equity keep/discard, leak-minimising expose, value-based bid).
