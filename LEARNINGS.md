# LEARNINGS.md: the team's shared lab book

Everyone and every agent reads this before proposing a change and **appends** to it after every test, log analysis or rule discovery. Push it straight to `main` (`git pull --rebase` first). Code stays on branches; see the repo rule in `AGENTS.md`.

**Entry format** (newest at the bottom of each round's section):

```
### R<round> <HH:MM> <who>: <one-line claim>
- Evidence: <test type: platform test / live dashboard / local sim / log analysis>, <numbers ± error>, <sample size>
- Status: CONFIRMED | TENTATIVE | REFUTED (by <entry>)
- Code: <branch or commit, constant name>
- Carries to next round? <yes / no / maybe, why>
```

Rules of thumb:
- **Platform tests are 200 hands (100 deals in both seats): about ±75-160 bb/100.** One test is a hint; three tests in agreement, or the local sim, are evidence.
- Results per opponent are **clipped at ±150 bb/100**. Crushing weak bots adds nothing; the score moves with the opponents we lose to.
- Only the version live at the round's end is settled.

---

## Round 1: Bazaar (settled: **18th**, final live version **v7**, 22/37 opponents beaten in the settlement lap)

### Results and versions
- Live history: v2 (logging) → v3 (range narrowing) → v4 (respect 3-bets) → Leif's bot → v6 → **v7 settled**. Only our v2-v5 (`bots/mcc_r1_bazaar.py` history) are in the repo; **Leif's live bot, v6 and v7 are not**. Whoever has them: commit them to `bots/submitted/` with an entry below.
- Settlement lap (v7): toughest GYMND -250, RiemannPlaysPoker -233, Team AllIn -204, Diloco -169, Dr. Benner -168 (all clipped at -150). **Diloco appeared among our toughest opponents under v4, v6 and v7.**
- v6 live (2 laps): 55/71 beaten; toughest Diloco, TYZ, "Sir raise a lot", EmptyHouse, KEBAB_QURAC. VPIP 74%, PFR 40%, aggression 1.22.
- v4 live (5 laps): 30/62 beaten. Field-wide: showdown chips -4,741 vs no-showdown +80,161 → **we win by making them fold, and lose at showdown.**

### Confirmed (platform evidence)
- **Zero faults in every version.** Try/except around `act`/`pick` and the legality funnel work; keep that skeleton.
- **Fold to 3-bets below 0.66 equity** (v4 `CALL_VS_3BET`): calling 3-bets with 0.55-0.65 lost ~450 chips per 200 hands vs house_tag. house_tag went -210 (v2) → -48/-32 (v3) → +72.5 (v4).
- **The maniac flag must not fire on solid bots:** house_tag's aggression is 0.44-0.50, so threshold 0.60 with ≥10 observed actions. (Leif's bot used 0.45 after 6 actions; that misfires.)
- **Range narrowing when they bet postflop** (v3): "their hand must use their hole cards" blended in per street (flop 0.45 / turn 0.65 / river 0.75). Backtest on 61 house_tag hands: +489 chips.
- **Platform tests reuse the same deals** across runs (identical H0..H99 cards in three tests). Differences between runs are bot randomness only.

### Local simulator (`tools/bazaar_sim`, same deals, seats swapped, 0 faults in ~100k hands)
- **v5 (narrowed equity for our own value bets) vs v4: -7.9 ±3.1 bb/100** (28k hands). Worse vs every proxy (starter-like -30, tight -22). → Making our own value bets tighter after they call costs value. **REFUTED idea.**
- **v6 (= v5 + 3-bet small opens from the BB at ≥0.63) vs v4: -2.2 ±3.9**; vs starter -30, vs tight -12. v6 was kept live anyway (good live laps; differences vs weak bots are clipped).
- 200-hand mirror tests v5 vs v4 on the platform: +7.2, -7.3, -7.5 → pure noise, as the sim predicted.
- Johannes's branch `codex/bazaar-simulation-candidate` (own simulator `bazaar_sim.py`): candidate 1 (keep requested raise sizes; treat small river bets as a wide range) beat 199bc32 by +16 bb/100 over three seeds. Not on the platform yet. Caveat: it used the crude preflop fallback, not real equities.
- Local runs need a stand-in for `mcc`: `tools/bazaar_sim/mcc.py` + `pf.json` (exact equity vs a random hand, 169 classes; AA 0.854, KK 0.822, 32o 0.324). Don't use the bot's crude fallback for measurements.

### Open leaks (not fixed in round 1)
- **Big blind call-then-fold:** in the BB we call raises with 0.46-0.55 equity, then fold to most flop bets. BB results in mirror halves: -80, -93, -96 chips per 50 hands. Fix candidates: tighter BB flat calls, more 3-bets, or floating flop c-bets.
- **We lose to aggressive bots** (raise-a-lot, all-in styles). Leif's bot had ideas for this: call all-ins at price + 0.02 and widen the jammer's range by its observed jam rate; narrow on clashes too. Not measured against our line.
- Leif's per-spot diagnosis log (`fold_pf`, `sd_called`, `sd_bet`, `win_fold_post`, each with hands and chips) shows **where** chips go. Adopt it in the next round's logging.

### Process lessons
- Four people built four bots on four branches with two simulators, and the live code wasn't in the repo. Fixed by the repo rule in `AGENTS.md`: learnings and submitted versions on `main`, experiments on branches.
- An editor tab with a stale buffer once silently reverted the bot file. Close old tabs after a pull; check a version marker (e.g. search for a constant's name) before pasting into the MCC editor.
- In the last 30 minutes, test only for robustness; don't tune on 200-hand noise.

---

## Round 2: Seesaw

### R2 20:15 Chris+Claude: seesaw equity, not equity, is a hand's worth
- Evidence: local sim (`tools/seesaw_sim`, 28 matches = 5.6k hands per line). Preflop table (`tools/gen_se_table.py`): 32s 0.590, 42s 0.593, AA 0.602, but 44-88 are the WORST hands (0.475-0.49): small cards end as the lowest hand and win "both low"; middling hands lose in both directions.
- Seesaw-call rule: say high iff EV(high) >= EV(low) against the opponent's range and learned habit; with no information this is "high iff we beat more than half their hands".
- Calls differ = split = every chip back. So at the river after a mismatch, shove: folders hand us the pot, callers lose nothing. +60 bb/100 vs bots that never adapted (always high, fold by strength), neutral vs the official example.
- Pre-river: stab when checked to (+10..30 vs passive proxies, -49 vs maniac); raise the button with the top half (+52 vs never raising).
- Results (bb/100): vs official example +230, vs never-adapted +365, vs tight +197, vs maniac +237, vs random +599; mirror -0.9 ±8.6. 0 faults, ~10 ms per hand that reaches the river.
- Status: TENTATIVE (proxies only). Code: branch `chris/r2-seesaw`, `bots/mcc_r2_seesaw.py`.
- Carries to next round? The skeleton (se-based engine, legality funnel, learned opponent habit) yes.

### R2 20:15 Claude: the MCC site has a JSON API (for log gathering)
- The web app (React) loads data from `/matches?limit=50&opponent=<id>`, `/matches/<id>/hands?offset=0&limit=200` and `/stats?...`, plus bot logs per half. Authenticated by the browser session.
- So hand histories for every opponent can be pulled as JSON from a logged-in browser (Network tab, or an agent driving the browser) instead of copying screenshots. Ask the organisers first whether automated access is OK.

### R2 20:45 Chris+Claude: "never fold" (live v9) loses to the field; it pays off matched-high showdowns
- Evidence: live dashboard v9: -120 to -205 bb/100 vs the top 10, showdown chips -33,898 over 22,544 showdowns, big blind -32,993, aggression 0.71, fold to bet 29%. Local sim, 28 matches each: v9 vs official example +13, vs tight -28 (its "both high" showdowns: -7,474 chips), vs never-adapted +115. **Our seesaw-equity bot vs v9: +307.5 ±13.3 bb/100.**
- Why: v9 calls every bet. When both say high and the opponent bets, it holds a strong hand (house bots and most teams bet honestly), so calling everything bleeds at showdown. The mismatch shove and the low inversion (both in v9) are right but don't make up for it.
- Status: CONFIRMED (dashboard + sim). Code: `bots/submitted/r2_v9_team.py` (stand-in for `mcc.equity` in `tools/seesaw_sim/mcc.py`).
- Carries to next round? Yes: respect bets in a matched showdown; never-fold only where a showdown can't lose (mismatched calls).

### R2 20:50 Chris+Claude: v10 (= v9 strategy + Leif's intel log) bleeds live; keep intel-log ideas, drop never-fold
- Evidence: live v10, 2 laps: 27/71 beaten, -1,766 and -2,488 per lap, top 10 opponents -380 to -580 bb/100 (all clipped at -150); fold to bet 0%, showdown -10,819, button -19,691. Platform test Leif's draft vs house_tag +115.8 ±112.9; our seesaw-equity bot +231 vs house_tag. Strategy is identical to v9, so the sim result (ours +307 ±13 vs v9) applies.
- Worth keeping from Leif's log for later rounds: an X line per river/showdown hand with opponent cards, class and percentile, sides and actions; fold-to-our-bet by street and bet size; opponent bet sizes, jams and leads.
- Status: CONFIRMED.

### R2 21:10 Chris+Claude: against smart bots, read a river bettor as polarized (strong OR junk)
- Idea (from FullHouse + "assume every team runs a strong Claude"): in seesaw, junk wins "both low", so a seesaw-aware bettor bets both ends. Weighting the bettor's range by strength only (`pct**aggr`) misreads them. New: weight `(1-j)*pct**aggr + j*(1-pct)**aggr`, where j = share of their flop/turn bets that showed down a bottom-half hand (prior 0.25, weight 4).
- Evidence (sim, duplicate matches, bb/100): new vs previous version (beb2b12) +144 ±11 and +153 ±15; with the junk weighting off it is -71 ±8, so the weighting is the gain. Against the proxies it is unchanged within noise: example -12, never-adapted -1, tight -16, maniac +1, random +52, v9 0. 0 faults.
- Tested and rejected: stab only while they fold to our bets >= 35% (FullHouse "no bluffs into callers"). It cost 20-45 vs every proxy and 42 vs the previous version: the bots seen so far fold enough. It stays a flag (`STAB_MIN_FOLD`, now 0) in case live logs show a field that never folds (SUM line `folds/bets`).
- Status: TENTATIVE (sim only; the previous version stands in for a smart opponent). Code: `chris/r2-seesaw` 92a61c0. New SUM field `junk_bets=x/n` shows the live junk share.
- Carries to next round? Yes, if the next variant also rewards weak hands: model bettors as polarized and learn the mix from showdowns.

### R2 21:15 Chris: promoted our seesaw-equity bot live (replaces v10)
- File: `bots/submitted/r2_v11_chris.py` (= `chris/r2-seesaw` 92a61c0; marker `junk_bets`). Version number assumed v11: rename if the site shows another.
- What changed vs v10: whole strategy replaced (seesaw-equity engine, EV-based high/low call, mismatch shove, polarized reading of bettors); keeps Leif's intel log (X line per river/showdown hand, SUM every 50 hands with fold_by_street and junk_bets).
- Test numbers: sim vs v9/v10 strategy +301 bb/100; vs previous version of itself +144..+153; vs proxies +198..+643; platform house_tag test (earlier version) +231. 0 faults.
- Next: after 1-2 laps compare the dashboard with v10's (-1,766 / -2,488 per lap) and read SUM lines vs the toughest 2-3 opponents.

### R2 21:40 Chris+Claude: Larp Street (our toughest, -90 ±151) says "high" only with its top ~35%; we lose the both-high showdowns
- Evidence: 4 bot logs, 80 hands vs Larp Street, net -460. Both low: 28 hands +253. Mismatch: 41 hands, 0 (they never fold, so our mismatch shove is neutral). **Both high: 11 hands -713** (1 win, 8 stacks lost; their hand was at 0.84-0.99 every time).
- Their "high" rate by their river percentile: 0-0.25: 0/17, 0.25-0.5: 0/14, **0.5-0.75: 10/21**, 0.75-1: 19/20. Our model has only two buckets (P(high | bottom half), P(high | top half)), so it learns b ~0.7 and assumes their high callers are spread over the whole top half. In reality their high threshold is ~0.65, so our 0.65-0.9 hands are worth much less than we think, and we stack off with them pre-river. They bet or raise nearly every street with any hand (junk_bets 7/14) and never fold (0 folds in 80 hands).
- The seesaw call itself is right (saying low with a 0.8 hand would be worse); the leak is the money put in before the river.
- Fix idea for the next round (NOT shipped: too little time to test): learn P(high | their pct) in 4 buckets (priors 0.15/0.15/0.85/0.85) and use it in river_ev and the pre-river seesaw_equity. That is a better model of everyone, not a Larp Street special. Test it against a proxy with a 0.65 high threshold and against the current proxies first.
- Status: TENTATIVE (one opponent, 80 hands; the per-bucket habit counts are solid).

### R2 21:55 Chris+Claude: two "both low" fixes proposed from v12 data (2037 river hands); both rejected in sim
- Proposal 1: always say high when our hand is in the top half (v12: we said low with a top-half hand and they also said low in 61 hands, -2510). The 61 hands would have split, but the 73 hands where they said high (+313 now) would turn into both-high showdowns against their strong high range (Larp Street: their hand 0.84-0.99 in every both-high). In the Larp Street sample those 5 hands go from -100 to about -140. Sim, 28 matches: vs current +13 ±7, vs previous version +21 (noise), **vs example -36, vs tight -60, vs v9 -29**.
- Proposal 2: in a both-low river, call a bet only with a bottom-25% hand (v12: -2401 over 181 hands with 25-50% hands, pre-river chips included). Tested the principled version (R_BET_NARROW 2 -> 4: read a low bettor as even weaker): vs current +19 ±8, example +1, tight -14, **maniac -104**, v9 -14. It costs heavily against wide bettors.
- Lesson: a "would have been a split" count must also price the hands that flip from a split into a showdown. Bucket losses that include pre-river chips overstate what a river-only fix can save.
- Status: CONFIRMED (sim) for this bot and these proxies. Code: flags HIGH_ABOVE_HALF (scratch only), R_BET_NARROW.

### R2 22:15 Chris+Claude: real logs settle "always high with a top-half hand": net about zero, not shipped
- Data: `tools/mcc_dump/mcc_dump.js` (newest 300 matches: 217 bot logs, 8840 hands, 7050 X lines). Priced with `tools/mcc_dump/flip_test.py`.
- We said low with pct > 0.5: they said low in 180 hands (-7053, a flip makes them 0: **+7053**); they said high in 184 hands (+91 now; a flip makes them both-high showdowns for the pre-river pot: **-6071**, optimistic because river betting is ignored). Net +982 over 7050 river hands = +7 bb/100: noise, and likely ~0 or negative with river bets. Threshold 0.6: -404; 0.7: +65.
- Lesson: the proposal's -4465 was real, but the hands it flips into showdowns cost almost as much. Always price both sides of a flip.
- Also tested: 4-band high/low habit (HL_BANDS) +8 ±9 vs a "high only above 0.65" proxy, -18 vs maniac (84 matches): not shipped.
- Status: CONFIRMED (real logs + sim).

### R2 22:30 Chris+Claude: field profile from the dump (300 newest matches, 71 opponents, 7050 river hands, live v12/v13)
- Chips by call type: both high +3.1/hand (1746), both low +2.6/hand (2365), calls differ +0.3/hand (2939). 0 errors in 432 halves.
- **Field P(high) by their river pct band** (0-.25/.25-.5/.5-.75/.75-1): 0.04 / 0.09 / 0.76 / 0.97. Per opponent, P(high | .5-.75) ranges 0.21-1.0 (quartiles 0.64/0.81/0.93). So most bots use roughly "high iff top half"; a few (Larp Street) only call high near the top. Our 2-bucket model is close for most; this is why HL_BANDS gains little.
- **Our losses are middle hands, and they come from chips in BEFORE the river, not river betting.** Both high with our 0.5-0.75 hand: -20.7/hand (759 hands, -9700 of it all-in before the river); both low with 0.25-0.5: -14.7/hand (1097; -8900 all-in before the river). River betting itself is positive: calling their bets with our top band +16.3/hand river part, betting top band +7.6/hand; folds to river bets lose only the pot already in. Middle hands are the worst hands in seesaw; the lever is how much goes in pre-river with them (pre-river call/jam thresholds), not the river.
- They never fold in these logs (0 opponent folds in 7050 river hands); we folded 791.
- Status: CONFIRMED (real logs). Next-round idea: test tighter pre-river calling of jams with middling se, in sim + replay on these logs.

### R2 22:40 Chris+Claude (+ teammate's SUM-line analysis): junk share and fold rates; correction
- CORRECTION to the 22:30 entry: "they never fold (0 in 7050 river hands)" only covers river folds in hands that reached the side call. X lines are not printed for hands that end earlier, so pre-river folds are invisible there. Use the SUM `fold_by_street` field instead.
- **Their folds to our last bet on a street** (all opponents, last SUM per half): flop 7% (126/1811), turn 8%, river 23%, preflop 11%. A 0.4-pot stab needs ~29% folds as a pure bluff. The stabs also put more chips in with exactly the middle hands that lose pre-river. Round-3 candidate: lower STAB_FREQ or gate the stab on the flop/turn fold rate. Needs a sim test (the stab was +10..30 vs passive proxies, -49 vs maniac).
- **Junk share of their flop/turn bets at showdown:** 41% overall (3053 showdowns), per opponent median 0.42 (quartiles 0.35/0.42/0.48); 750 hands with hidden cards are excluded, so the true share is somewhat lower. The teammate's SUM-line count agrees (MyPersonalFavorite 59%, lan 52%, ALL IN CUH 48%, house_tag 7%). JUNK_PRIOR 0.25 is too low; with ~20 hands per half the prior dominates. Sim with JUNK_PRIOR 0.45: neutral everywhere (+6 ±6 vs current, example -16, tight +10, maniac -5, v9 0). Round-3 default: JUNK_PRIOR ~0.4.
- Status: CONFIRMED (real logs); effect size of both changes unmeasured live.

### R2 23:00 Claude: what the site's public board code says about scoring (DevTools > Sources)
- The browser only has display code; the engine, scoring and other bots run on the server. Nothing to "reverse engineer" for an edge, and tampering with the API would break the rules.
- Live laps score = bb/100 with **each opponent clipped at ±150**, shown with a 95% range, "a preview: only the settlement counts". The board shows an **Event score** (across rounds), a **Playoff score** (shown for some teams; top 3 get a podium), and "Won round N" badges for round winners. Standings are frozen until a round ends.
- Consequence for strategy: chips won beyond +150 bb/100 against weak bots are worthless; losses against strong teams count fully down to -150. Our R2 bot was +200..+800 vs house bots (wasted) and about -60..-90 vs the strongest teams (counted). For round 3, judge changes by the average of **clipped** per-opponent results, weighted toward the strong teams, not by total chips.

---

## Round 3: Gavel (river auction, weight 0.5)

### R3 21:10 Chris+Claude: auction = bid half the value gap; first bot + simulator
- Rules: after the turn card, 3 lots; sealed bids; the higher bid names the river and pays its bid TO THE OPPONENT (outside the pot); ties pick a random lot; bid capped at the pot; both wanted lots and bids are public.
- Reasoning: winning at bid b is worth V_win - b, losing to their bid c is worth V_lose + c. Bidding (V_win - V_lose)/2 makes both outcomes worth at least the midpoint, so it is safe against any bidder. V_lose uses the lot each of their hands would pick (not our worst lot). Their wanted lot is shown even when they lose: a strong read on their hand.
- Evidence (`tools/gavel_sim`, 14 matches): the official example bids 0 in most hands (int() rounds small bids down: 1961 of 2194 auctions tied vs a no-bidder); a 3x over-bidder beats it by 11. Our bot: vs example +219, no-bid +255, 3x bidder +232; 0 faults; gavel 4.6 ms.
- Status: TENTATIVE (proxies only). Code: `bots/mcc_r3_gavel.py` on main.
