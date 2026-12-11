# Build and test: architecture, speed, safety, evaluation

How to turn `STRATEGY.md` into a bot that never fails, fits the time limit, and gets better each round. These are **knowledge and specs, not code**: if the event requires building from scratch, we write the code on the day from this.

---

## 1. Architecture: three layers

```
agent.py           platform layer: the kit's entry point, state → canonical view, memory/state envelope,
                   legality funnel, try/except fallback, warm-up + GC settings
  strategy.py      decide(view, mem) -> (kind, amount, mem): pure poker logic on a canonical view
  engine.py        EVERYTHING variant-specific: deck, card parsing, evaluator, hand-class key,
                   preflop tables, equity(hero, range, board, dead, deadline)
  tables_*.py      precomputed at build time by build_tables.py, embedded as Python literals
```

- **Why:** the strategy never touches platform quirks or variant rules. A new variant means changing only `engine.py` and rebuilding tables. A platform surprise means changing only `agent.py`.
- If the kit wants a single file, **inline everything into one `agent.py`** before upload. Avalon's final bot was one ~150 KB file, with tables embedded as literals so no data file could go missing.
- **Two people:**
  - Person A owns the platform layer, tests and uploads.
  - Person B owns `engine.py`, `build_tables.py` and `strategy.py`, plugged in through the single `decide(view, mem)` function.
  - Merge at ~min 30 and ~min 45.

## 2. Platform layer: write it first

### 2.1 Canonical view
Present the strategy with one convention, whatever the kit does:
- **stacks exclude** this street's bet;
- the **pot includes** this street's bets;
- **own actions appear** in the action history;
- action kinds are **lowercase strings**;
- **amounts are raise-to totals**;
- **seats** are numbered consistently, with a known button and blinds.

**Adapter gotchas, in the order they bit other teams:**
1. `T` vs `10`; suit case (`As` vs `AS`).
2. Street as an index vs board length.
3. Whether the pot includes this street's bets (the worst one).
4. Raise-to vs raise-by.
5. How "check" is spelled, or whether check = call 0.
6. Seat numbering (0-based, 1-based, shuffled, renumbered after busts — FullHouse renumbered every hand).
7. Where the button is.
8. Whether a per-table or per-match init exists.
9. Whether "won" means chips collected or net change.
10. Whether call amounts are chips added or the total.
11. Whether a short all-in reopens raising.
12. Whether showdown cards are ever revealed.
13. Whether the action log has street markers (FullHouse: no) or is capped (FullHouse: 200 entries).

**Detect conventions at runtime** and assert them; don't just trust the docs. Avalon's tricks:
- **Stack convention, first:** preflop, a seat's stack + posted blind/ante (+ its bet, if excluded) = its stack at hand start.
- **Pot convention, second (once the stack convention is known):** chip conservation, Σ(stacks excl. bets) + pot = total chips in play.
- **Own-action echo:** remember your last action; if it's missing from the next turn's history, inject it.
- **Rebuild a missing action log** from state diffs if the kit doesn't give one (worth 0.5-0.9 points per table in hyperion's tests).

### 2.2 State / memory
- If the bot is **stateless** (state passed in and out as bytes, e.g. No Limit's `memory`):
  - Use a compact envelope: magic bytes + version + flags + pending own action + strategy state.
  - **Unreadable memory = start fresh; never raise.** Keep it small (~0.5-2 KB).
- **Replay safety:** after a timeout or exception, the platform may re-deliver the same events with the old memory. Derive state as a pure function (memory in, events) → memory out, and count stats at hand end, so nothing is double-counted.
- **Never carry information across tables or matches** if the rules forbid it.
- `self` and globals may be unreliable (forked processes; any copy may answer any table). Use them only for read-only tables.

### 2.3 Legality funnel
**Every** decision ends in one function that maps the strategy's (kind, amount) onto offered actions:
- A raise becomes an **int** clamped to `[min, max]`. If raising isn't offered → call; if calling isn't offered → check.
- Fold becomes check when check is free.
- An unknown phase or kind → the first legal action at its minimum (or the kit's documented default).
- Extra-phase actions (discard, select, bid) are validated: distinct indices, in range, the correct type.

**`act` wraps everything in try/except** and returns a legal fallback (check if free, else fold; for extra phases, a valid default choice) plus the **incoming** memory. Count every exception in the bot's own log or debug channel: **silent swallowing hid four top-20 bugs at FullHouse.**

## 3. Speed: if the limit is ~1 ms
- **Nothing is solved at the table.** Precompute preflop tables (class → percentile, equity vs top-w ranges, optionally push/fold sets and a heads-up matrix) at build time with multiprocessing. Embed them as literals.
- **Monte Carlo against a deadline**: check `time.perf_counter()` inside the loop and stop at ~30% of the budget (0.30 ms of 1 ms). Fall back to table or class-based equity.
- **Import-time warm-up**: load tables, run one throwaway decision of every kind (preflop, postflop, extra phase), then `gc.collect(); gc.freeze(); gc.set_threshold(20000, 50, 100)`. GC pauses were the only >1 ms decisions for avalon (2.6 ms on a Mac, 7 ms on the grader-like box).
- **No dict growth past ~40k entries** on the hot path (resizes stall 1-4 ms). Cap caches.
- Set `OMP_NUM_THREADS=1` (and the MKL/OpenBLAS equivalents) before importing numpy, if numpy is used at all. Avoid numpy on the hot path for tiny arrays; plain Python is faster at that size.
- **Evaluator:** use eval7 if it's available and the variant is hold'em-like with 2 hole cards. Its range helpers assume 2 hole cards; `evaluate` takes any number of cards. Otherwise write a stdlib bitmask evaluator:
  - rank-count multiset → category;
  - per-suit masks for flushes;
  - a straight lookup over the rank mask;
  - **built from the variant's rules** (category order, wheel, deck).
- **Measure p50/p99/max on hardware like the grader's**, with the memory envelope included and the kit's adapter in the loop. Target: p99 < 30% of the limit, max < limit.
  - Avalon on the build box: hold'em p50 ~60-83 µs, p99 ~150-220 µs, 0 of 220k decisions over 1 ms.
  - To simulate a slower box locally, scale the clock: treat 1 ms as 0.6 ms.
- **Runtime governor (optional):** if observed overruns exceed ~2%, drop to a cheaper path (fewer Monte Carlo iterations, then table-only).

If the time limit is generous (seconds per match, or 100 ms+ per decision), spend it on more Monte Carlo iterations and exact enumeration. Still precompute preflop, and still keep a deadline.

## 4. Tests (must pass before every upload)

| # | Test | Pass criterion |
|---|---|---|
| 1 | Kit's own check, pack and upload-test commands | Pass. **Pack a folder holding only the bot.** Every file the code opens is inside the zip, or better, there are no data files at all |
| 2 | **Legality fuzz**: 100k+ random and hostile states (2-N players, random stacks, bets and pots, empty or garbage memory, missing fields, every phase) | 0 exceptions escaping `act`; every action offered; raise amounts ints within [min, max]; memory under its cap |
| 3 | **Upload-test conditions** (e.g. heads-up vs check-or-fold, no time bank), several seeds | 0 failed decisions |
| 4 | **Full tables** (N seats: ours ×k vs the kit examples and proxy bots), 200+ tables | 0 failures; scores well above the examples |
| 5 | **Convention invariance**: feed the same game under each convention (stack ± bet, pot ± street bets, echo on/off, string/enum kinds, 0-/1-based or shuffled seats) through a rewriting wrapper | **Identical decisions.** A difference means the platform layer is wrong |
| 6 | **Replay safety**: randomly drop the returned memory and re-send the same events | Stats not double-counted |
| 7 | **Latency** on grader-like hardware | p99 well under the limit; max under it; import time within the startup allowance |
| 8 | **Variant constant**: run with every local override unset | The bot reads the correct variant (wrong variant = silent misplay) |
| 9 | **Library unit tests**: ICM (2 players, busted stacks, paid bust places, ties), evaluator (category frequencies, special rules), pot odds, side pots | Match hand-computed values |
| 10 | **Preflop reference spots**: a table of standard spots → expected action | Matches, except intentionally random cells |

## 5. Measuring strength without fooling yourself

- **Noise is huge.**
  - FullHouse: ±2,000-2,500 chips per match even with duplicate seating.
  - No Limit: SE ≈ 0.7 points per table at 1,000 tables and ≈ 0.25 at 8,000. Practice rounds read 1.5-2 points high.
- **Paired comparisons only**: candidate and baseline in the **same** run, same seeds and decks, seat-rotated (duplicate). Never compare against an old number.
- **Identical-copy control**: include an exact copy of the baseline. Its delta is your noise floor.
- **Opponents:** the strongest and most field-like you have:
  - proxy archetypes (station, nit, maniac, TAG, over-folder, push/fold jammer);
  - LLM-written "60-minute" bots (the real field converges on a common design: ICM push/fold at ~8-17 bb, Monte Carlo vs narrowed ranges, fold-rate c-bets, per-seat stats);
  - our own previous versions.

  **Weak opponents reward exploiting them and reorder rankings.**
- **Behaviour diff, not win rate, gates a release**: VPIP, PFR, PFR/VPIP, 3-bet, fold to 3-bet, c-bet, fold-to-bet by street, WTSD, jam rate, bust rate, failed decisions. Use the bands in `STRATEGY.md` §10; any other rate moving > 10 points must be intended.
- **The decisive evidence is the real field's hand histories.** Local results are a smoke test.

## 6. Between-round loop (hand-history analysis)

**Order of work when a round's data lands:**
1. **Failures first**: failed decisions, timeouts, restarts, tracebacks. Any nonzero count gets fixed before anything else.
2. **Forward-EV tables**: for each of our decisions, the chips or points won from that point on, by **spot × our action × strength band**, with SEs.
   - Compare actions **within** a spot (selection bias: we raise our better hands).
   - Fold = 0, so a negative forward EV is beaten by folding.
   - Typical spots: open by position and table size; vs open (fold/call/3-bet/jam); vs 3-bet; vs jam by stack depth and players alive; flop/turn/river facing a bet by size; checked to (bet vs check) by strength.
3. **Field profile**:
   - each opponent's and the field's VPIP/PFR, fold to open/3-bet/jam/bet by street, and jam width from shown hands;
   - what big bets and raises held at showdown;
   - how the field responds **to us** (their 3-bet rate vs our opens, their fold rate vs our bets).
4. **Biggest leak → ONE change** behind a flag. Paired test vs the current bot. Behaviour diff within bands. Ship only if it doesn't lose; in the final, highest-weight round, ship only a clear win.
5. **Re-check old rules after big changes** (rules have a shelf life).
6. **The field drifts:** "same as last round" is the best forecast of every opponent stat. Re-tune bluff and call thresholds to the newest round's numbers.

## 7. Packaging checklist
- [ ] Only allowed imports, and no forbidden ones (No Limit rejected any `.py` importing `pokerkit` or `poker_engine`).
- [ ] No network or LLM calls at play time.
- [ ] No compiled extensions unless allowed; the bot folder may be read-only and non-executable.
- [ ] Tables embedded, or every referenced file verified inside the archive.
- [ ] Size limits (No Limit: 50 MB zip; 1 MB of code in `agent.py`).
- [ ] Entry point name, class name and signature exactly as in the kit.
- [ ] Debug output within limits (MIT capped logs at 512 KB).
- [ ] After upload, **confirm the active bot** on the portal (No Limit: an upload alone doesn't activate it; no active bot = 0 points).
- [ ] Keep the last good zip, plus its hash and measured behaviour, for instant rollback.
