# NOTES_MCC: Monte Carlo Cup (ETH Quant Finance Club), our event

**Read this first.** It is the live context for our event and **overrides the general docs** wherever they differ. The general docs assume 6-8-player tournaments; MCC is **heads-up**.

Legend: **(seen)** = on the platform or in the starter code. **(verify)** = inferred; check it.

---

## 0. Official rules (pasted at round 1 start; these override everything below)

**Plain rules**
- **Game:** heads-up NLHE. Every hand is independent: 100 chips each (50 bb), blinds 1/2.
- **Order:** the button posts the small blind and acts first preflop; the big blind acts first postflop.
- **Result** per hand = chips at the end − 100.
- **Raises:**
  - Raise amounts are **raise-TO** ints in [min_raise, max_raise].
  - Min raise-to = opp street bet + max(last increment, 2).
  - Fold is never legal when check is; check and call are never both legal.
- **State:**
  - `hand, street, hole, board, pot` (pot includes both street bets);
  - `to_call, my_stack, opp_stack, my_street_bet, opp_street_bet, legal`;
  - `min_raise`/`max_raise` (only present when raise is legal);
  - `history` [street, "me"/"opp", action, amount];
  - `clock_ms, button, variant`.
- **Hooks:** `on_hand_start(hand)`, `on_hand_end(result)` (hand, delta, showdown, board, opp_hole), optional `on_match_start(info)`.
- **Faults and time:**
  - An illegal, late or missing answer becomes check, else fold, and counts as a fault.
  - **100 ms per answer**; the time bank per half = **15 ms per deal + 500 ms**. A late answer costs the full 100 ms.
  - An empty bank or a crash means default actions for the rest of the half.
- **Scoring:**
  - **Duplicate matches:** deals are replayed with seats and cards swapped, and bots restart with no memory.
  - Score = 25/n·Σd in bb/100. **All-in situations are scored by average equity** over the remaining boards.
  - Each opponent's result is **clipped to ±150**.
  - Round score = **average over every other team + 4 house bots** (fold, call, random, tag).
- **Settlement:**
  - Settlement at round end plays **the version live at that moment** on fresh deals. Laps are only a preview.
  - A team plays only once it has **promoted** its own version.
  - Ties: last-round score, then earlier rounds, then fewer faults.
- **Information leak:** after a match, both halves reveal the opponent's cards, including folded hands. Others can read ours the same way.

**Round 1: Bazaar (weight 0.2, 60 min)**
- Each player gets **1 private card**. A **3-card face-up market** is dealt, and after the blinds both players `pick(state)` an index 0-2 at the same time.
- **Different picks:** each takes their card. **Each player then knows one of the other's two cards** (`market[opp_pick]`), and the third card is dead.
- **Clash (same pick):** all 3 market cards are dead, and each player gets a private random card (`hole[1]`).
- **`pick` receives** hand, hole (1 card), board [], market, button, variant. It is timed like an action.
- **Pick failures:**
  - No `pick` method → index 0, no fault (**the starter always picks 0**).
  - An exception or bad return → index 0 + a fault.
- **`act` state adds** `market, my_pick, opp_pick, clash`. Read them with `state.get(...)`.
- **The helper can't fix an opponent card:** `mcc.equity(hole, board, sims, dead=[...])` treats every unnamed card as live. To use the known opponent card we need our own evaluator. `bots/mcc_r1_bazaar.py` has one, tested against brute force.
- **Edges:**
  1. Equity against the KNOWN opponent card.
  2. A pick that avoids clashes (the starter always takes 0) and denies the opponent the best card.
  3. Never bluff into a visible card that pairs the board.
  4. Value-bet big against callers.

## 1. Platform and format

| Item | What we know |
|---|---|
| Event | Dec 11 2026, **17:00-21:00**, ETH Zürich main building. **6K prize.** ~**361 registered** on Luma, so probably ~90 teams. No public rules: the Luma page and the MCC site's public pages have none (checked) |
| Site | `mcc.quant-finance-club.ch`, with tabs **Workspace** (in-browser editor), **Dashboard**, **Hands** (replayer), plus a **Chat** button (seen) |
| Team | **ETHedgehogs**: Chris (Chrispathway), Leif, Benjamin, Johanne Aschoff. Each member has their own draft tab in the editor (Mine / Leif / Benjamin / Johanne Aschoff) (seen) |
| Rounds | **3 rounds.** Each unlocks when the organisers start it, and **its rules appear only then, for every team at once.** Rounds 2-3 are locked until then (seen). Expect a new tweak or variant each round |
| Round 1 | Starts when the organisers start it; **ends 60 min after the start; weight 0.2** (seen). Rounds 2-3 probably weigh more (e.g. 0.3/0.5; verify) |
| Live bot | "Live v0" = our active submission (currently the starter bot, "Submissions 1") (seen). Whether a new submission affects the **current** round's remaining matches is unknown (verify). If it does, **submit improvements early** |
| Match format | **Heads-up**: the replayer shows "Opponent" vs "ETHedgehogs", 2 hole cards each, 5 board cards (seen). Blinds **1/2** (the starter says the blind is "at most 2 chips" and calls a raise to 6 "3 big blinds") (seen) |
| Results | The Hands tab lists matches by opponent: "Laps, settlements and your tests appear here as they finish". Each hand shows **HAND / POT / CHIPS**, a step-through replayer, **Actions** and **Bot log** (seen). "Lap" probably means a pass of matches against the other teams (verify) |
| Testing | Workspace → **Test**: run "My draft" vs `house_fold` (always folds), `house_call` (always calls), `house_random` (random legal actions), `house_tag` (tight-aggressive, "strongest") or **"Our live version (v0)"** (seen). Use the live version as the paired baseline |
| Unknown | Stack size; hands per match; scoring (net chips?); time limit per decision; allowed imports; whether `Bot` persists across hands; whether hole cards are shown at showdown; full `state` fields (verify all at round 1 start) |

### How evaluation (probably) works (superseded by §0, official rules)
No published rules yet. What the platform implies:
- **Tests are practice only.** In "Test" you pick the opponent (a house bot or our live version). Results show up in Hands but almost certainly don't score.
- **Scored play = our live bot vs other teams' live bots, heads-up.**
  - The Hands tab filters by "All opponents" and the replayer shows "Opponent vs ETHedgehogs".
  - "**Laps**" are most likely repeated passes of pairings against other teams while a round runs.
  - "**Settlements**" are most likely the end-of-round tally that turns chips into the round score.
  - House bots may also fill pairings (unknown).
- **The live version is what plays.** If laps run throughout the 60 minutes, **every minute with a weak live bot costs score**, so get a good bot live early.
- **Final score ≈ weighted sum of round scores** (round 1 weight 0.2; rounds 2-3 probably more).

**Consequences:**
1. Optimise against the **field of starter-derived team bots** (§3), not against the house bots. House bots are proxies; `house_tag` is the best one.
2. Beating house bots locally proves little (avalon's v4 lesson in `docs/no-limit-2026.md`). Use them as smoke tests and paired comparisons vs our live version.
3. The real evidence is our scored matches in Hands. Analyse them per opponent as soon as laps appear.

**Ask the organisers in Chat:** "How are rounds scored: heads-up vs every other team (round robin), house bots, or both? What are laps and settlements? Is it net chips? Does a new submission during a round play in that round's remaining laps? What's the time limit per action, stack size and hands per match?"

## 2. The API (from the starter bot) (seen)

- **Entry point:** `class Bot:` with `def act(self, state: dict) -> dict`, called on every one of our turns.
- **Actions:** `{"action": "fold"}`, `{"action": "check"}`, `{"action": "call"}`, `{"action": "raise", "amount": X}`, where **X = raise-TO total on this street**. **Only actions in `state["legal"]` are allowed.**
- **State fields the starter uses:**
  - `hole` (e.g. `["As", "Kd"]`) and `board` (`[]`, then 3/4/5 cards);
  - `pot`;
  - `opp_street_bet` (the opponent's chips in on this street);
  - `to_call` (0 = we may check);
  - `legal`;
  - `min_raise` / `max_raise` (raise-to bounds; present only when raising is legal; `max_raise` = all our chips).

  The docstring says these are "the fields this bot uses", so **there are more** (verify by logging them).
- **Helper package `mcc`:**
  - `mcc.preflop_strength(hole)`: win chance vs a **random** hand (table lookup, instant);
  - `mcc.equity(hole, board, sims=N)`: the same postflop, by simulation (Monte Carlo);
  - `mcc.pot_odds(to_call, pot)`: "the share of the final pot a call costs you", presumably `to_call / (pot + to_call)` (verify whether `pot` includes this street's bets).

  **These helpers may be updated for each round's variant.** If the organisers keep them correct under new rules, building on them makes our bot variant-proof for free. Re-check them every round.

### First test to run (2 minutes): discover everything
In a draft, log `sorted(state.keys())` and the full `state` on the first few calls (`print` shows up in the **Bot log** tab), then run a test vs `house_call`. Answer:
1. Every field (history? stacks? button/position? street? hand id? opponent id? time left?).
2. Does `pot` include this street's bets? (Compare `pot`, `to_call` and `opp_street_bet` preflop: blinds 1+2 should give pot = 3 if it does.)
3. Who acts first preflop (the SB/button in heads-up) and postflop.
4. Starting stacks; hands per match; do stacks carry over between hands or reset?
5. Is the `Bot` instance reused across hands (does `self` keep values)?
6. How long `mcc.equity(..., sims=N)` takes, and the time limit (Info tab or rules).

Record the answers here.

## 3. Know the field: the starter bot (everyone starts from it)

Its logic (seen):
1. Strength = `preflop_strength` preflop, `equity(sims=100)` postflop. **Both are vs a random hand, never vs the opponent's actual range.**
2. **Raise** only if "raise" is legal **and `opp_street_bet <= 2`** (nobody has really bet) **and** strength > **0.60** preflop or > **0.70** postflop. Size: **to 6** preflop, **half pot** postflop.
3. Otherwise: check if free; **call if strength > pot_odds + 0.10**; else fold.

**What that means in play (raw starter):**

| Spot | Starter behaviour | Our exploit |
|---|---|---|
| SB first in | Raises to 6 with the top ~20% (strength > 0.60); **limps almost everything else** (calling 1 costs 0.25 pot odds, so it limps if strength > 0.35); folds only the very worst | Its limps are weak and capped: **raise its limps** for value with a wide range |
| BB vs our raise | **Never 3-bets** (`opp_street_bet` > 2 blocks raising). Calls a raise to 6 if strength > ~0.43: **calls ~85% of hands** | Steals don't work; **value-raise bigger** with strong hands; play solid hands for value |
| Facing a re-raise | Never 4-bets; calls if strength > price + 0.10 (wide) | **3-bet for value, not as a bluff** (it calls) |
| Postflop when it bets | Bets **only with equity > 0.70 vs random** (strong) | **Its bets are honest:** fold medium hands; continue with real strength |
| Postflop when it checks | Capped at < 0.70 | **Value-bet thinner** (our equity ≥ ~0.60) |
| Facing our bet | **Never raises** a real bet; calls if equity vs random > price + 0.10. Half pot → calls > 0.35; pot → > 0.43; 2× pot → > 0.50; all-in for a big stack → > ~0.6 | **Value-bet BIG and overbet** our strong hands: it calls with much worse. **No raise risk** when we bluff or probe it |
| River vs our bluff | Folds roughly when its showdown strength < price + 0.10 | **River bluffs when it checks** are profitable vs the raw starter: pot-size bluff break-even 50%, its fold ≈ 0.43/0.70 ≈ 60% |
| Noise | 100 Monte Carlo sims ⇒ ±0.05 on every decision | Thresholds are fuzzy; don't build on exact borderlines |

**Expect most teams to "change the numbers"** (tighter or looser thresholds, bigger sizes) and some to add bluffs, position, or 3-bets. The structural leaks usually survive:
- equity vs random instead of vs a range, so they **call too much**;
- **bets = strength**;
- **no raising when facing bets**;
- **no bluffs**.

Our edge: **value-bet bigger and thinner, respect their bets, bluff only where they fold, and adapt per opponent.**

**House bots:**

| Bot | Counter |
|---|---|
| `house_fold` | Raise or bet every hand; any bet wins |
| `house_call` | Never bluff; value-bet anything ahead of a random hand (equity > ~0.55) and size up with strength; check the rest |
| `house_random` | Its bets mean nothing: call down wider and value-bet relentlessly |
| `house_tag` (strongest) | Respect its raises; it's the best proxy for a good team |

## 4. Heads-up strategy (overrides the multiway numbers in STRATEGY.md)

**Heads-up basics:**
- The **SB is the button**: it acts **first preflop, last postflop** (in position).
- Ranges are wide, so equity vs a random hand is a much better strength proxy heads-up than in 6-max, which is why the starter isn't terrible.
- Position matters: be more aggressive in position (SB postflop).

### v1 spec (start here, everything behind constants)

`s` = `preflop_strength(hole)`; `e` = `equity(hole, board, sims=N)`. Use N as high as the time limit allows (200-500); fewer sims are noisier.

**Preflop**

| Spot | Rule |
|---|---|
| SB first in (to_call = 1) | s ≥ 0.62: **raise to 7** (3.5 bb). 0.50 ≤ s < 0.62: **raise to 5**. 0.40 ≤ s < 0.50: **call (limp)**. s < 0.40: fold |
| BB vs limp (to_call = 0) | s ≥ 0.57: **raise to 8**. Else check |
| Facing a raise to R | s ≥ 0.70 (premiums): **re-raise to 3×R**, or jam if that's ≥ ~35% of our stack. Else **call if s ≥ price + m**, with m = 0.08 (R ≤ 6), 0.13 (R ≤ 12), 0.20 (bigger). Else fold |
| Facing a 3-bet or 4-bet | Continue with s ≥ 0.66 (call), jam s ≥ 0.72. Fold the rest |

**Postflop, not facing a bet**

| Our equity | Action |
|---|---|
| e ≥ 0.80 | Bet **0.75 pot** (flop/turn), **1.0-1.5 pot on the river**, because callers call wide |
| 0.62 ≤ e < 0.80 | Bet **0.5-0.66 pot** (value) |
| Preflop raiser on the flop, e < 0.62 | **C-bet 1/3 pot ~50%** of the time **in position**. Stop vs opponents who rarely fold |
| River, in position, checked to, e < 0.30 | **Bluff 2/3-1 pot ~35%** of the time, **only if the opponent's measured fold-to-bet ≥ 40%** |
| Otherwise | Check |

**Postflop, facing a bet** (price = to_call / (pot + to_call))
- **Required equity** = price + m, where m grows with bet size relative to the pot before the bet:
  - ≤ 0.4 pot: 0.05 (small bets are bluff-heavy, so call wider);
  - ≤ 0.75 pot: 0.10;
  - ≤ 1.2 pot: 0.15;
  - overbet: 0.22.
  - Add +0.05 vs a **raise** of our bet (a starter-family bot never raises, so a raise = a strong or different bot).
- **Raise for value** when e ≥ 0.85: raise to 3× their bet, or jam if that's > 40% of our stack.
- **Call** if e ≥ required; else fold.
- **Stack-off guard:** with one pair (e < ~0.75), don't call off > 40% of our stack vs a raise or an overbet, unless this opponent is measured as hyper-aggressive.

### Per-opponent adaptation (cheap, big edge)
If the `Bot` instance persists through a match, keep per-match counters on `self`. Infer what we can't see:
- **After we bet on the flop or turn, if our next `act` is already a new hand, they folded.** If it's the same hand, they called or raised.
- New hand = hole cards changed, or the board was reset.

**Track:**
- their fold-to-our-bet rate;
- their bet rate when checked to;
- their raise rate;
- their preflop limp/raise rates as SB.

Shrink each toward the starter-like prior with ~6 pseudo-observations.

**Switches** (after ≥ 8 observations):
- **Station** (fold-to-bet < 20%): no bluffs; value threshold down to e ≥ 0.55; size up.
- **Folder** (fold-to-bet > 65%): bet or raise much more (c-bet 100%, steal with any two).
- **Maniac / random** (bets > 60% when checked to): call down wider (m −0.05); check-raise strong hands; don't bluff.
- **Starter-like** (bets only strong, never raises our bets): fold medium hands to its bets; value-bet thin and big.

## 5. Process for each round (60 minutes)
1. **At round start:** read the round's rules in the Info tab (the tweak!). Classify it with `docs/variant-playbook.md`. Check whether the `mcc` helpers still reflect it (log a few `preflop_strength`/`equity` values).
2. **≤ 10 min:** a safe, legal bot for this round's rules is live. Every action is checked against `state["legal"]`, and raise amounts are ints clamped to [min_raise, max_raise]. Everything is wrapped in try/except, falling back to check, else fold. No crash ever.
3. **Test every candidate vs `house_tag`, `house_call`, `house_random` and our live version.** Run several tests; one match is noise. Read the Bot log for exceptions.
4. **When real matches appear (Hands → per opponent):** check their behaviour (do they bluff? fold to bets? raise?). Make **one** change at a time, behind a constant. Submit only if it beats the live version in tests and doesn't break the behaviour bands.
5. **Round 1 is only 0.2 weight.** Use it to learn the field. Save the code and lessons for rounds 2-3, which likely weigh more and change the rules.

**Roles (from Leif's split):**
- **A** owns the platform layer and **submissions**: the only person who clicks submit.
- **B** owns the engine for each round's tweak.
- **C** owns the strategy constants.
- **D** analyses Hands, profiles opponents and runs sparring tests.

## 6. Open questions to ask the organisers (Chat)
- Scoring: net chips per match? Summed over laps? How does the round weight apply?
- Does a submission made during a round play in that round's remaining laps?
- Time limit per action, and what happens on a timeout or exception?
- Stack depth; hands per match; are stacks reset each hand?
- Allowed imports beyond `mcc` (numpy? eval7?).
- Are showdown cards visible to bots, or only in the replayer?

## 7. Round 1 (Bazaar) learnings: carry these into rounds 2-3

| Version | Change | vs house_tag (bb/100) | Notes |
|---|---|---|---|
| v2 | Equity vs the known card, smart pick, value bets, logging | -210 ±162 | Lost at showdown: -54k showdown vs +50k non-showdown on the dashboard |
| v3 | Range narrowing when facing postflop bets; maniac threshold 0.45 → 0.60 | -48, -32 | Backtest on the log: +489 chips over 61 hands. v3 vs v2: +105 ±108 |
| v4 | Fold to 3-bets below 0.66; limp-fold vs raises | +72.5 ±76 | Live chart rose about +10k in 5 laps; 30/62 opponents beaten |

**What worked (FullHouse lessons confirmed):**
- **Big bets are honest.**
  - Equity against a random hand overstates our chances when facing bet-bet-bet lines.
  - Blending in equity against "hands that use their hole cards" (flop 0.45, turn 0.65, river 0.75) fixed most of the showdown losses.
- **Respect re-raises:**
  - Calling 3-bets with 0.55-0.65 lost about 450 chips per 200 hands against house_tag.
  - Raise or fold: limp-calling raises lost about 107 per 200 hands.
- **The "maniac" flag must not fire on ordinary tight-aggressive bots.** house_tag's aggression was 0.44-0.50, so the threshold is now 0.60.

**Process that worked:**
1. Paste the Bot log.
2. Backtest the rule offline on the logged hands.
3. Run the platform test vs house_tag twice, plus head to head vs our live version.
4. Promote.

Logs: `K["LOG"]=2` prints one line per hand and a `SUM` line every 50 hands.

**Scoring reminder:**
- Results are clipped at ±150 per opponent, so crushing house_call or house_random adds nothing.
- The points come from competent tight-aggressive bots.
- Clashes (55% against house_tag) are neutral.

**Open leaks (small samples; check in round 2):**
- We fold a lot to small flop c-bets: fold-to-bet is about 50%. That is right against house_tag but may be exploitable by bots that c-bet wide.
- The BB calls raises to 5-6 with 0.40-0.50, then often folds the flop.
- The button limps hands rated 0.42-0.52; limp-folding costs 2 chips each time.
