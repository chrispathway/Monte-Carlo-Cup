"""Round 1 Bazaar bot. Upload only after testing with the official kit."""

import mcc


CONFIG = {
    "postflop_sims": 120,
    "open_threshold": 0.55,
    "three_bet_threshold": 0.68,
    "call_margin": 0.08,
    "postflop_value_threshold": 0.68,
}


class Bot:
    def pick(self, state):
        try:
            private = state["hole"][0]
            market = state["market"]
            if len(market) != 3:
                return 0
            return max(range(3), key=lambda i: mcc.preflop_strength([private, market[i]]))
        except Exception:
            return 0

    def act(self, state):
        legal = state.get("legal", [])
        fallback = {"action": "check"} if "check" in legal else {"action": "fold"}
        try:
            hole = state["hole"]
            board = state["board"]
            to_call = state["to_call"]
            pot = state["pot"]
            market = state.get("market", [])

            if board:
                dead = [card for card in market if card not in hole]
                strength = mcc.equity(hole, board, sims=CONFIG["postflop_sims"], dead=dead)
            else:
                strength = mcc.preflop_strength(hole)

            if "raise" in legal:
                if not board:
                    # A blind or limp is not an open raise. Avoid piling chips in
                    # with a merely average hand after the opponent has raised.
                    facing_raise = state.get("opp_street_bet", 0) > 2
                    threshold = (CONFIG["three_bet_threshold"] if facing_raise
                                 else CONFIG["open_threshold"])
                    if strength >= threshold:
                        target = max(6, state.get("opp_street_bet", 0) * 3)
                        return self._raise(state, target)
                elif to_call == 0 and strength >= CONFIG["postflop_value_threshold"]:
                    target = state.get("my_street_bet", 0) + max(2, pot // 2)
                    return self._raise(state, target)

            if to_call == 0:
                return {"action": "check"} if "check" in legal else fallback

            price = mcc.pot_odds(to_call, pot)
            margin = CONFIG["call_margin"]
            # Equity against a random hand is optimistic when someone bets big.
            if board and to_call > max(4, pot // 2):
                margin += 0.12
            if not board and state.get("opp_street_bet", 0) > 12:
                margin += 0.10
            if strength >= price + margin and "call" in legal:
                return {"action": "call"}
            return {"action": "fold"} if "fold" in legal else fallback
        except Exception:
            return fallback

    @staticmethod
    def _raise(state, target):
        amount = int(max(state["min_raise"], min(target, state["max_raise"])))
        return {"action": "raise", "amount": amount}
