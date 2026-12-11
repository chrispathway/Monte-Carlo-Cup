# Proxy opponents for Gavel. Strength = equity vs a random hand (like mcc.equity), as most teams will use.
import random, engine, mcc
B = engine.REF


def strength(st):
    board = list(st["board"])
    if len(board) == 4 and "river" in st:
        board = board + [st["river"]]
    if not board:
        return B.preflop_strength(st["hole"][0], st["hole"][1])
    dead = [c for c in st.get("lots", []) if c not in board]
    return mcc.equity(st["hole"], board, sims=150, dead=dead)


class Starter:
    """Official gavel example (bid = (best - mean equity) * pot / 2, lot = best) + starter-like betting.
    bid_mult scales the bid; bid_mult=None: no gavel method (bids 0 for lot 0)."""
    def __init__(s, pre=0.60, post=0.70, margin=0.10, size=0.5, aggro=0.0, bid_mult=1.0):
        s.pre, s.post, s.m, s.size, s.aggro, s.bm = pre, post, margin, size, aggro, bid_mult
        s.rng = random.Random()
        if bid_mult is not None:
            s.gavel = s._gavel
    def _gavel(s, st):
        hole, board, lots = st["hole"], st["board"], st["lots"]
        v = [mcc.equity(hole, board + [l], sims=100, dead=[c for c in lots if c != l]) for l in lots]
        best = max(range(3), key=lambda i: v[i])
        return [int(s.bm * (v[best] - sum(v) / 3) * st["pot"] / 2), best]
    def on_hand_start(s, h): pass
    def on_hand_end(s, r): pass
    def act(s, st):
        e = strength(st)
        legal, tc, pot = st["legal"], st["to_call"], st["pot"]
        thr = s.pre if not st["board"] else s.post
        if "raise" in legal and (st["opp_street_bet"] <= 2 or s.aggro) and (e > thr or s.rng.random() < s.aggro):
            amt = 6 if not st["board"] else st["opp_street_bet"] + s.size * pot
            return {"action": "raise", "amount": int(max(st["min_raise"], min(st["max_raise"], amt)))}
        if tc == 0:
            return {"action": "check"}
        return {"action": "call" if e > tc / (pot + tc) + s.m else "fold"}


class Garbage:
    def __init__(s): s.rng = random.Random()
    def on_hand_start(s, h): pass
    def on_hand_end(s, r): pass
    def gavel(s, st): return [s.rng.randint(0, st["pot"]), s.rng.randint(0, 2)]
    def act(s, st):
        L = st["legal"]
        if s.rng.random() < 0.3 and "raise" in L:
            return {"action": "raise", "amount": st["max_raise"] if s.rng.random() < .3 else st["min_raise"]}
        return {"action": s.rng.choice(L)}
