"""Live v9 (team), copied from the MCC editor for local comparison."""

from typing import Any

import mcc

FLAGS = {
    "NEVER_FOLD": True,
    "SHOVE_WHEN_SIDES_DIFFER": True,
    "INVERT_WHEN_BOTH_LOW": True,
}

SIMS = 100
SEESAW_SIMS = 200
HIGH_LOW_THRESHOLD = 0.5
LOW_BANK_MS = 300
LOW_BANK_SIMS = 30


class Bot:
    def __init__(self) -> None:
        self.faults = 0
        self.last_error = ""
        self._clock_ms = None
        self._cache_key = None
        self._cache_val = 0.5

    def _sims(self, wanted: int) -> int:
        if self._clock_ms is not None and self._clock_ms < LOW_BANK_MS:
            return min(wanted, LOW_BANK_SIMS)
        return wanted

    def _strength(self, hole, board, sims):
        key = (tuple(hole), tuple(board))
        if key == self._cache_key:
            return self._cache_val
        if not board:
            s = mcc.preflop_strength(hole)
        else:
            s = mcc.equity(hole, board, sims=self._sims(sims))
        s = float(s)
        self._cache_key, self._cache_val = key, s
        return s

    @staticmethod
    def _passive(legal):
        if "check" in legal:
            return {"action": "check"}
        if "call" in legal:
            return {"action": "call"}
        if "fold" in legal:
            return {"action": "fold"}
        return {"action": legal[0]}

    def _funnel(self, action, state):
        legal = state["legal"]
        kind = action.get("action")
        if kind == "raise":
            if "raise" in legal:
                lo, hi = int(state["min_raise"]), int(state["max_raise"])
                amount = max(lo, min(int(action.get("amount", lo)), hi))
                return {"action": "raise", "amount": amount}
            return self._passive(legal)
        if kind == "fold" and FLAGS["NEVER_FOLD"]:
            return self._passive(legal)
        if kind in legal:
            return {"action": kind}
        return self._passive(legal)

    def seesaw(self, state):
        try:
            s = self._strength(state["hole"], state["board"], SEESAW_SIMS)
            return "high" if s >= HIGH_LOW_THRESHOLD else "low"
        except Exception as e:
            self.faults += 1
            return "high"

    def act(self, state):
        try:
            if "clock_ms" in state:
                self._clock_ms = state["clock_ms"]
            return self._funnel(self._decide(state), state)
        except Exception as e:
            self.faults += 1
            return self._passive(state.get("legal", ["check", "call"]))

    def _decide(self, state):
        legal = state["legal"]
        board = state["board"]
        strength = self._strength(state["hole"], board, SIMS)
        my_side, opp_side = state.get("my_side"), state.get("opp_side")
        if my_side is not None and opp_side is not None:
            if my_side != opp_side:
                if FLAGS["SHOVE_WHEN_SIDES_DIFFER"] and "raise" in legal:
                    return {"action": "raise", "amount": state["max_raise"]}
                return self._passive(legal)
            if my_side == "low" and FLAGS["INVERT_WHEN_BOTH_LOW"]:
                strength = 1.0 - strength
        wanted = 0.60 if not board else 0.70
        if "raise" in legal and state["opp_street_bet"] <= 2 and strength > wanted:
            size = 6 if not board else state["pot"] // 2
            return {"action": "raise", "amount": size}
        if state["to_call"] == 0:
            return {"action": "check"}
        if FLAGS["NEVER_FOLD"]:
            return {"action": "call"}
        price = mcc.pot_odds(state["to_call"], state["pot"])
        if strength > price + 0.10:
            return {"action": "call"}
        return {"action": "fold"}
