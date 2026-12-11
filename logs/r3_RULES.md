# Runde 3 – Gavel (gavel)

Start 2026-12-11 20:53 (Zürich), Ende 21:53

# Plain (Basisregeln)

# Plain

Heads-up no-limit Texas hold'em between your bot and one opponent. Every hand is
independent: both players start it with 100 chips, the small blind is 1 and the big blind
(bb) is 2. Nothing carries over from one hand to the next except what your bot remembers.

## A hand

- Cards are written rank then suit: ranks `23456789TJQKA`, suits `cdhs`, for example `As`
  or `Td`. The ace is high and also plays low in the straight `A-2-3-4-5`.
- The two seats are the button and the big blind. The button posts the small blind (1) and
  acts first before the flop; the big blind posts 2 and acts first on the flop, turn and
  river.
- Each player gets 2 hole cards. Then come the flop (3 board cards), the turn (1) and the
  river (1), with a betting round before the flop and after each of them.
- A fold wins the pot for the other player at once; hole cards stay hidden.
- At showdown each player makes the best five-card hand from their 2 hole cards and the 5
  board cards. The better hand wins the pot; equal hands split it. Both players then see
  each other's hole cards.
- Your result of a hand is `chips at the end - 100`. The two results add up to zero.

## Actions

| Action | Meaning | Legal |
| --- | --- | --- |
| `fold` | Give up the hand | Only when you face a bet |
| `check` | Pass, putting in nothing | Only when you face no bet |
| `call` | Match the opponent's street bet | Only when you face a bet |
| `raise` | Bet, or raise a bet | When you have chips beyond the call and the opponent is not all-in |

You face a bet when the opponent has put more chips in on this street than you have.
`fold` is never legal when you could `check`, and `check` and `call` are never both legal.
A first bet on a street is also a `raise`.

A raise carries `amount`, the **total** your street bet will be after the raise ("raise
to"), not the chips you add.

- Minimum raise-to = `opponent's street bet + max(last raise increment, 2)`. The last
  raise increment is how much the latest bet or raise on this street went up by. It starts
  at 2 before the flop and at 0 on every later street, so the smallest first bet after
  the flop is 2.
- Maximum raise-to = all your chips = `your street bet + your stack`.
- If your stack is smaller than the minimum raise, the only legal raise is all-in.
- There is no limit on the number of raises.

Example: before the flop the button may raise to between 4 and 100. After a raise to 6
the big blind has 4 to call and may raise to between 10 and 100.

When a player is all-in and the other calls, the remaining board cards are dealt and the
hand goes to showdown.

## What your bot sees

`act(state)` is called every time it is your turn. `state` has these fields:

| Field | Meaning |
| --- | --- |
| `hand` | Number of the deal within this half, from 0 |
| `street` | `"preflop"`, `"flop"`, `"turn"` or `"river"` |
| `hole` | Your hole cards |
| `board` | The board cards so far: 0, 3, 4 or 5 |
| `pot` | All chips in the pot, both street bets included |
| `to_call` | Chips you add by calling; 0 if you may check |
| `my_stack`, `opp_stack` | Chips not yet in the pot |
| `my_street_bet`, `opp_street_bet` | Chips put in on this street |
| `legal` | The actions you may choose now |
| `min_raise`, `max_raise` | Smallest and largest legal raise `amount`; present only when `raise` is legal |
| `history` | Every action of this hand so far: `[street, who, action, amount]`, `who` is `"me"` or `"opp"` |
| `clock_ms` | Your remaining time bank in this half |
| `button` | `True` if you are the button |
| `variant` | Name of the rule set being played |

`act` returns `{"action": "fold"}`, `{"action": "check"}`, `{"action": "call"}` or
`{"action": "raise", "amount": 12}`. The amount must be an `int` between `min_raise` and
`max_raise`.

`on_hand_start(hand)` receives `hand`, `button` and `hole`. `on_hand_end(result)` receives
`hand`, `delta` (chips won or lost), `showdown`, `board` and `opp_hole` (`None` unless the
hand reached a showdown). Both are optional, and so is `on_match_start(info)`.

## Faults and time

An illegal, late or missing answer is replaced by the default action: `check` if that is
legal, otherwise `fold`. So an illegal `check` while you face a bet becomes a **fold**.
Every replacement is counted as a fault and shown on your dashboard.

- You have 100 ms per answer, and a time bank per half of 15 ms per deal plus 500 ms.
  A late answer costs the full 100 ms. A stall much longer than that can cost more than
  one decision: the clock of the next request starts while your bot is still busy.
- When the bank is empty, or your bot crashes or fails to start, default actions are
  played for the rest of the half.

## Scoring

Matches are duplicates: your bot plays a set of deals against the opponent, then both
bots start again with no memory and play the same deals with the seats and cards swapped.
For each deal, `d` is the chips you won in the first half plus the chips you won in the
second. Luck of the cards cancels: a bot that plays exactly like its opponent scores 0.

- Your result against one opponent over `n` deals is `25 / n * sum of d`, in big blinds
  won per 100 hands (bb/100).
- When both players are all-in with board cards still to come, the score uses the average
  result over the possible remaining boards instead of the board that came. Your bot is
  always told the result of the real board.
- Each result is limited to the range -150 to +150 bb/100. Your round score is the average
  over all opponents: every other team and the four house bots.
- The live board is a preview from the latest laps. The round score comes from the
  settlement at the end of the round, which plays your live version against every
  opponent again on fresh deals. Promotions are open until the round ends: the version
  live at that moment is the one that counts.
- Your team plays once it has promoted a version of its own. The starter bot alone does
  not play and is not ranked.
- Places are never shared. Equal event scores go to the better last-round score, then the
  round before, then fewer faults, and last to a draw from the last round's seed, which
  is published with the results.
- Every deal is played twice with the seats swapped, so after a match your own two halves
  show you which cards your opponent held, also in hands it folded. This is part of the
  game: your opponent can read your cards the same way.

## Example

```python
import mcc


class Bot:
    def act(self, state):
        strength = mcc.equity(state["hole"], state["board"], sims=200)
        if "raise" in state["legal"] and strength > 0.7:
            return {"action": "raise", "amount": state["min_raise"]}
        if state["to_call"] == 0:
            return {"action": "check"}
        if strength > mcc.pot_odds(state["to_call"], state["pot"]):
            return {"action": "call"}
        return {"action": "fold"}
```


---

# Gavel

Everything in the plain rules still applies, except how the river card is chosen: the
players bid for it. There is no market and nobody says high or low in this round.

## The rule

- The hand is plain hold'em up to the turn card.
- Once the turn card is dealt, and before the betting on the turn, three cards are shown
  face up: the lots. One of them will be the river.
- Both players answer at the same time with a bid in chips and the lot they want as the
  river.
- **The higher bid wins.** The winner pays its bid to the opponent: those chips go from
  the winner of the auction to the other player, not into the pot. The lot the winner
  named becomes the river.
- **Equal bids** (also 0 and 0): nobody pays, and the river is one of the three lots,
  drawn at random with equal chance.
- A bid is at least 0. A bid higher than the pot at that moment counts as the pot.
- The payment is made at once and is kept whatever happens later in the hand, also if
  the winner of the auction folds.
- The payment is outside the pot and the stacks: it changes neither the bets nor the
  chips a player can still bet. It only changes the result of the hand. A result can
  therefore go beyond plus or minus 100.
- Both bids, both wanted lots and the river are shown to both players at once. The turn
  is then bet with the river known. The river card is dealt as usual after the turn
  betting, followed by the betting on the river and the showdown.
- The two lots that were not chosen are out of play.
- A hand that ends by a fold before the turn has no auction.
- If both players are all-in before the turn, the board is dealt up to the turn card,
  the auction is still held (with the four board cards and the pot as it stands), and
  then the hand is run out with the river the auction chose.
- A missing or invalid answer is a bid of 0 for lot `0`.

## Scoring in this round

The all-in rule of the plain rules does not apply: the river is fixed by the auction, so
an all-in hand scores its actual result. Everything else about scoring is unchanged, and
the payment of the auction is part of the result.

## What your bot sees

The new method of this round, in short:

| Method | Called | `state` adds | Return |
| --- | --- | --- | --- |
| `gavel(self, state)` | Once per hand in which the turn is dealt, before the turn betting | `hand`, `hole`, `board` (4 cards), `lots` (3 cards), `pot`, `button`, `variant` | A list of two `int`: `[bid, lot]`, `bid >= 0`, `lot` in `0..2` |

- `match_start` has `"variant": "gavel"`.
- What the earlier rounds added is gone: `pick` and `seesaw` are no longer called, and
  `market`, `my_pick`, `opp_pick`, `clash`, `my_side` and `opp_side` are no longer in any
  `state` or `result`. A bot that still reads one with `state["my_side"]` raises a
  `KeyError`, which is a fault on every decision it happens in. Remove those lines, or
  read with `state.get(...)`.
- `gavel(self, state)` is called once per hand in which the turn card is dealt, right
  after that card. `state` has exactly `hand`, `hole`, `board` (the 4 cards dealt so far,
  also when a player is already all-in), `lots` (the three cards, for example
  `["Ad", "Qs", "3h"]`), `pot` (the chips in the pot at that moment), `button` and
  `variant`. It carries no `history`, no stacks, no `legal` and no `clock_ms`. Return a
  list of two integers `[bid, lot]`: your bid in chips and the index `0`, `1` or `2` of
  the lot you want, for example `[6, 1]`.
  - A bot **without** a `gavel` method answers `[0, 0]`, and that is **not** a fault.
  - A method that raises an exception, returns anything else (`None`, a single number,
    a negative bid, a lot outside `0..2`, a number that is not an `int`, a list of
    another length) or answers too late also answers `[0, 0]`, and that **is** a fault,
    counted like an illegal action or a timeout.
  - The answer is timed like an action: 100 ms, taken from your time bank.
- Every `act(state)` from the turn on, and `on_hand_end(result)`, carry:

| Field | Meaning |
| --- | --- |
| `lots` | The three lots |
| `river` | The card that is (or will be) the river |
| `my_bid`, `opp_bid` | The bids, after the limit of the pot |
| `my_lot`, `opp_lot` | The index of the lot each player wanted |

  In a hand that ended before the turn these fields are absent from `on_hand_end`.
- `delta` in `on_hand_end` includes the payment: the winner of the auction has its bid
  taken off, the other player has it added.
- On the turn, `board` still has 4 cards; `river` tells you the fifth.
- `mcc.equity(hole, board, dead=...)` assumes that every card you do not name is still in
  the deck. On the turn you know the whole board: pass `board + [river]`, and the two
  lots that were not chosen as `dead`.

## Example

```python
import mcc


class Bot:
    def gavel(self, state):
        hole, board, lots = state["hole"], state["board"], state["lots"]
        values = []
        for lot in lots:
            others = [card for card in lots if card != lot]
            with_lot = board + [lot]
            values.append(
                mcc.equity(hole, with_lot, sims=100, dead=others)
            )
        best = max(range(3), key=lambda i: values[i])
        gain = values[best] - sum(values) / 3
        return [int(gain * state["pot"] / 2), best]

    def act(self, state):
        board = state["board"]
        if len(board) == 4 and "river" in state:
            board = board + [state["river"]]
        lots = state.get("lots", [])
        dead = [card for card in lots if card not in board]
        strength = mcc.equity(state["hole"], board, sims=200, dead=dead)
        if "raise" in state["legal"] and strength > 0.7:
            return {"action": "raise", "amount": state["min_raise"]}
        if state["to_call"] == 0:
            return {"action": "check"}
        if strength > mcc.pot_odds(state["to_call"], state["pot"]):
            return {"action": "call"}
        return {"action": "fold"}
```

