"""Run one local Bazaar decision trace without the official mcc package."""

import sys
import types


fake_mcc = types.ModuleType("mcc")
RANKS = "23456789TJQKA"


def preflop_strength(hole):
    high, low = sorted((RANKS.index(c[0]) for c in hole), reverse=True)
    return min(0.95, 0.30 + high * 0.025 + low * 0.010 +
               (0.25 if high == low else 0) +
               (0.04 if hole[0][1] == hole[1][1] else 0))


def equity(hole, board, sims, dead):
    assert len(board) in (3, 4, 5)
    assert sims > 0
    assert not set(dead).intersection(hole + board)
    assert set(dead) == set(card for card in market if card not in hole)
    return 0.76 if any(c[0] == hole[0][0] for c in board) else 0.39


fake_mcc.preflop_strength = preflop_strength
fake_mcc.equity = equity
fake_mcc.pot_odds = lambda to_call, pot: to_call / (pot + to_call)
sys.modules["mcc"] = fake_mcc

from bot import Bot  # noqa: E402


def decision(bot, label, state):
    result = bot.act(state)
    assert result["action"] in state["legal"], (label, result)
    if result["action"] == "raise":
        assert type(result["amount"]) is int
        assert state["min_raise"] <= result["amount"] <= state["max_raise"]
    print(f"{label}: {result}")


bot = Bot()
market = ["Ac", "7d", "4c"]
pick = bot.pick({"hole": ["As"], "market": market})
assert type(pick) is int and pick in range(3)
print(f"market pick: {pick} ({market[pick]})")

base = {
    "hole": ["As", market[pick]], "board": [], "market": market,
    "pot": 3, "to_call": 1, "opp_street_bet": 2,
    "my_street_bet": 1, "legal": ["fold", "call", "raise"],
    "min_raise": 4, "max_raise": 100,
}
decision(bot, "preflop", base)
decision(bot, "flop", {**base, "board": ["Ah", "9s", "2d"], "pot": 12,
                          "to_call": 0, "legal": ["check", "raise"],
                          "min_raise": 2})
decision(bot, "facing bet", {**base, "board": ["Kh", "9s", "2d"],
                                "pot": 30, "to_call": 20,
                                "legal": ["fold", "call", "raise"],
                                "min_raise": 60})
decision(bot, "clash", {**base, "hole": ["As", "Kd"], "clash": True,
                           "my_pick": pick, "opp_pick": pick})
decision(bot, "plain variant", {k: v for k, v in base.items() if k != "market"})
print("PASS: one local decision trace, 5 legal actions")
