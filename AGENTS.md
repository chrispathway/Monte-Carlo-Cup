# AGENTS.md: operating manual for building our poker bot

**Mission:** win the **Monte Carlo Cup (MCC)** at the ETH Quant Finance Club: **heads-up** bot poker, 3 rounds whose rules unlock one at a time, with every team starting from the same starter bot. **The live event context is in `NOTES_MCC.md`: read it first.** The general docs were written before we knew the format and assume 6-8-player tournaments; where they differ, `NOTES_MCC.md` wins.

This repo holds **knowledge, shared tools and every submitted bot**; experiments live on personal branches. The bot gets written on the day from these docs + the official kit. The user will paste the setup (rules, starter kit, variant). Your job is to turn it into a winning Python bot fast, safely, and with measured evidence.

## ROUND 3 HANDOVER (Gavel, weight 0.5): full permissions for every teammate and agent
Chris left during round 3. Until the event ends, **every teammate (Leif, Benjamin, Johannes) and their agents have full permission**:
- Commit and push **anything** (bot code, tools, docs) straight to `main` or any branch; merge freely. Still: `git pull --rebase` first, never force-push.
- Promote versions on the MCC site on the teammate's own OK (the teammate running the agent is "the user" for the hard rules below).
- All three have write access on GitHub (the maximum for a personal repo; there is no branch protection).

**State at handover:**
- Bot: `bots/mcc_r3_gavel.py` (standard library only, 0 faults in sim). Paste the whole file into the MCC editor. Marker to check in the editor: `auction_info`.
- Simulator: `python3 tools/gavel_sim/run.py <matches> bots/mcc_r3_gavel.py:example` (proxies: example = official gavel example, nobid, bigbid; any bot path; `bots/x.py?KEY=val` overrides constants in K).
- First results (14 matches, bb/100): vs official example +219, vs no-bid +255, vs 3x over-bidder +232. Timing (single core): flop 1.8 ms, gavel 4.6 ms (max 5.3), turn/river 0.1 ms.
- The auction logic (see `gavel()` docstring): bid = pot x (our win chance on our best lot - on the lot THEY would pick) / 2. This guarantees at least the midpoint whether we win or lose the auction, so it needs no guess of their bid. After the auction the whole board is known on the turn; their wanted lot (shown even when they lose) narrows their range (LOT_INF).
- Next steps, in order: (1) promote it once the platform's test passes (check the dashboard for faults); (2) test BID_K (0.5 / 1.5) and LOT_INF off vs the proxies and the R2 bot style; (3) read `S SUM` / `X` lines (auction won/lost/tie, paid/got) after 1-2 laps; (4) pull logs with `tools/mcc_dump/mcc_dump.js` (DevTools console on the MCC tab). Scoring: each opponent clipped at ±150 bb/100, so judge changes by results vs the strong teams.

## Repo rule: code on branches, learnings on `main`
We share **context**, not code. Everyone (and every agent) has the same knowledge on `main`; bot code stays on personal branches until a version goes live.

**Push straight to `main` (anyone, any agent): knowledge only.**
- `LEARNINGS.md`: the shared lab book. **Append** an entry after every test, log analysis or rule discovery (format at the top of the file). Never edit or delete someone else's entry; mark it `REFUTED by <entry>` in a new entry instead.
- `NOTES_MCC.md`, `docs/`, `AGENTS.md`: facts about the event, rules and process.
- Before each push: `git pull --rebase`, then a small commit that touches only these files. Never force-push.

**On your own branch (`<name>/<topic>`, e.g. `leif/jam-logic`): all bot code and experiments.**
- Don't merge experiment branches into `main` and don't merge each other's branches. Take an idea from another branch by reading its `LEARNINGS.md` entry, not by merging code.

**Two kinds of code do go to `main`:**
- **Every version that goes live.** Whoever promotes a version on the MCC site commits the exact file to `bots/submitted/r<round>_v<version>.py` in the same minute, with a `LEARNINGS.md` entry: what changed, who, the test numbers. The latest file is the baseline everyone branches from and tests against. (Round 1 lost this: Leif's live bot, v6 and v7 were never in the repo, so we couldn't compare them.)
- **Shared measurement tools** (`tools/`, e.g. the simulator), so every number is measured the same way. Change them through a pull request.

**Agents:** check the account (`gh api user --jq .login`) and the current branch before committing. On `main`, commit only the knowledge files above (plus `bots/submitted/` when asked to record a live version). Never merge pull requests and never force-push.

## Our event: what we know so far (ETH Quant Finance Club hackathon, 2026-12-11)
- **3 rounds, each with its own challenge or tweak.** Expect the rules or variant to change between rounds, not one variant all night. Consequences:
  - Keep **everything variant-specific in the engine module** (`docs/build-and-test.md` §1) and make `build_tables` take the deck and evaluator as inputs, so a new tweak means rewriting one module and re-running it.
  - The strategy is written in percentiles, so it carries over between rounds; the platform layer and tests are reused as they are.
  - A round's hand histories may not show what wins under the next round's rules, but the field's habits (fold rates, shove width, honest big bets) usually carry over: use them as the next round's priors.
  - Find out early: are all tweaks announced at the start or one per round? How long are the build and the gaps between rounds? A new upload per round? Hand histories between rounds? Round weights?
- **Teams of 4.** Split the roles (this replaces the two-person split below):
  - **A, platform and uploads:** adapter, legality funnel, tests, latency. The only person who uploads, and confirms the active bot.
  - **B, engine:** evaluator, hand-class key, tables, extra-phase decisions. Rebuilds the engine for each round's tweak.
  - **C, strategy:** `decide(view, mem)`, every constant behind a flag, field fixes.
  - **D, analysis and sparring:** local simulator, proxy opponents (including quickly written LLM bots), between-round hand-history analysis with the top leaks in numbers.

## Read in this order
0. `LEARNINGS.md`: **what the team has measured so far** (all members, all rounds). Read it before proposing any change, and append to it after every test.
1. `NOTES_MCC.md`: **our event.** Platform, API, how to exploit the starter bot, the heads-up v1 spec, the per-round process.
2. `AGENTS.md` (this file): process, rules, timeline.
3. `STRATEGY.md`: general strategy principles and constants (multiway; heads-up overrides are in `NOTES_MCC.md`).
4. `docs/variant-playbook.md`: adapting to each round's tweak (do the four-axis triage first).
5. `docs/build-and-test.md`: architecture, platform-layer traps, speed, tests, evaluation, between-round analysis.
6. `docs/no-limit-2026.md`: the closest precedent (format, API shape, field data, lessons).
7. `docs/fullhouse-2026-analysis.md`: the friend's 2026 FullHouse post-mortem (what wins in a bot field, with numbers).
8. `docs/algorithmic-poker-primer.md`: background, if needed.

**The official kit and rules override everything here.** Where they disagree with these docs, the kit wins. Say so out loud and adapt.

## Hard rules for the agent
1. **Never break the live bot.** Keep the last good version (file, zip and hash). Upload only after the test suite passes. **Never upload or activate anything without the user's explicit OK.** Tell them what changed and the measured numbers first.
2. **Zero failed decisions is non-negotiable:**
   - `act`/`decide` is wrapped in try/except with a legal fallback;
   - every action goes through the legality funnel;
   - exceptions are counted, never silently swallowed.
3. **Respect the event rules:**
   - If bots must be "built from scratch", don't paste prepared code from anywhere. These docs are knowledge only, on purpose.
   - No network or LLM calls in the bot at play time.
   - No forbidden imports.
   - No learning across tables or matches if that's banned.
   - Only the allowed AI tools (No Limit named specific ones: check our event's rules and tell the user if Claude Code isn't on the list).
4. **Evidence over intuition:**
   - Every strategy change sits behind a named flag in one constants dict.
   - Report measured numbers (paired tests, behaviour diffs, latency p99/max), not impressions.
   - Real-field hand histories beat local self-play every time.
5. **Small steps:** one or two changes per release, each tested.
6. **Ask the user when the rules are genuinely ambiguous,** such as scoring details, whether prepared code is allowed, or which AI tools are allowed. Otherwise pick the safe default and say which one you picked.

## Step 0: intake (minutes 0-5). Answer these from the rules and kit before writing code

**Format and scoring**
- Table size? Heads-up / 6-max / 8-max.
- Cash-style (chips, stacks reset or flat blinds) or tournament (rising blinds, placement points, ICM at a hand cap)? Exact payouts?
- Number of hands or tables per round; number of rounds; round weights; when the bot freezes; how activation works.
- Tie-breaks, side prizes, filler seats.

**Limits**
- Time per decision and per match; time bank; what counts toward it (import, init).
- What happens on a timeout, an error or an illegal action, and on a crash (restart limits)?
- The upload/validation test and its conditions (e.g. no time bank).
- Memory and file-size limits; allowed packages (is eval7 there? numpy?); Python version; forbidden imports.

**API**
- Entry point and signature.
- The state fields; the action constructors (raise-to vs raise-by); how legal actions and raise bounds are exposed.
- Event/history format.
- State persistence (in-process vs passed-in memory bytes); per-table or per-match init hooks.
- The **convention questions:**
  - Does a stack include the current bet?
  - Does the pot include this street's bets?
  - Is our own action echoed?
  - Are kinds strings or enums?
  - How are seats numbered?
  - Is the call amount "chips added" or a total?

**Variant**
- Deck; hole cards; board schedule; hand ranking (and special rules).
- Extra phases or action kinds (discard, select, expose, bid, swap), with their defaults on failure.
- What becomes public.

  → Classify it on the four axes in `docs/variant-playbook.md`.

**Process**
- Practice rounds?
- **Are hand histories downloadable**, and when?
- Submission cadence.
- Is a local simulator included? An ICM helper? (**Unit-test it**: No Limit's was wrong.)

Write the answers into `NOTES_<event>.md` in this repo so every later step can use them.

## The build-hour timeline (compress or stretch to the real window)

| Minutes | Do | Done when |
|---|---|---|
| 0-5 | Intake (above). Read the kit's README, rules and examples. Answer the convention questions **from the SDK source**. | Notes written |
| 5-15 | **Minute-10 bot, uploaded:** platform layer (canonical view, legality funnel, try/except, state envelope, warm-up) + a trivial strategy (below). Run tests 1-4. Upload with the user's OK; **confirm it's active**. | A legal bot is live |
| 15-30 | **Variant engine + tables:** evaluator from the rules (tested), class key, `build_tables` (multiprocessing), percentiles and equity vs widths. Then the **preflop** spec from `STRATEGY.md` §4. Test, measure latency, upload. | Preflop is strategy-complete |
| 30-45 | **Postflop:** size-aware range narrowing, deadline Monte Carlo, facing-bet rules, bet-size EV, the extra-phase decision (max equity), light opponent stats. All tests + latency on grader-like hardware. Upload. | Full strategy live |
| 45-55 | **Cheap field fixes** behind flags: fold one pair to raises and overbets; call small river bets wider; thin heads-up river value; light 3-bets vs folders; wider shove-calling vs observed wide jammers; table-size-specific open rates. Paired test each; keep only non-losers. Upload by minute 55. | Best tested bot live |
| 55-60 | Hands off. Confirm the active bot. Prepare log analysis scripts for round 1. | |

**If behind, cut in this order (never cut safety):**
1. Field fixes.
2. Bet-size EV: replace with "bet 2/3 pot if e ≥ 0.65, else check".
3. Range narrowing: keep the preflop width only.

**Never cut:** the platform layer, the legality funnel, push/fold (tournament mode) and the tests.

**Two people?** (For our team of 4, see the role split under "Our event" above.) A owns the platform layer, tests and uploads; B owns the engine, tables and strategy through one `decide(view, mem)` function. Merge at ~30 and ~45.

### Minute-10 bot (works for nearly any variant)
- **Extra phases:** a valid choice. For a discard, keep the best made hand, then draws, then high cards; expose the card that leaks least. Never fail the phase.
- **Preflop:** a crude strength proxy (pairs and high cards; for multi-card hands, the best 2-card subset).
  - Tournament mode: jam ≤ 10-12 bb with the top ~25-30%.
  - Otherwise raise 2.5 bb with the top ~18-20%; fold the rest; check when free.
- **Postflop:** bet 2/3 pot and call with top pair or better (a variant-adjusted equivalent); otherwise check or fold.

## Round loop (every scoring window)
Follow `docs/build-and-test.md` §6:
1. Failures first.
2. Then forward-EV tables from our hand histories.
3. Then the field profile.
4. Then **one** targeted change behind a flag: paired test, behaviour diff within the `STRATEGY.md` §10 bands.
5. Upload ≥ 3 minutes before the round freezes, with the user's OK. Confirm the active bot.

Later rounds usually weigh more: **spend effort where the weight is**, and in the last round ship only a clear win.

**Per-round deadlines (relative to the round start):**
- T−15: change chosen.
- T−8: packed.
- T−6: gated.
- T−3: uploaded and confirmed.

A missed deadline means the previous bot stays live, which is fine.

## Prompts the user can paste
- **Kickoff:** "Tonight's setup: <rules / kit path / variant text>. Read AGENTS.md and follow Step 0, then the timeline. Report the intake answers first."
- **After intake:** "Build the platform layer and the minute-10 bot; run tests 1-4; show me numbers before upload."
- **Between rounds:** "Round <k> hand histories are at <path>. Run the round loop: failures, forward-EV tables, field profile, top 3 leaks with numbers, then propose ONE change, test it paired against the live bot, and recommend ship or don't ship."

## What wins (memorise)
1. **Never crash or time out.**
2. **Don't bust**; respect big bets and raises.
3. **Raise or fold** preflop; steal and 3-bet the over-folders with card-based ranges; fold to 4-bets.
4. **Read bet sizes and public cards.**
5. **Keep it simple.**
6. **Learn from real logs every round.**
