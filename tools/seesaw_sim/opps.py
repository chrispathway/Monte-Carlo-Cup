# Proxy opponents for Seesaw. Strength = equity vs a random hand (like mcc.equity), as most teams will use.
import random, engine
B = engine.REF


def strength(hole, board):
    if not board:
        return B.preflop_strength(hole[0], hole[1])
    return B.equity([B.parse_card(c) for c in hole], [B.parse_card(c) for c in board], [], [], 0.002, max_sims=200)


class Starter:
    """Starter logic. hl='example': the official seesaw example (high iff strength > 0.5; calls differ -> check/call;
    both low -> strength inverted). hl=None: no seesaw method (always high) and ignores the calls."""
    def __init__(s, pre=0.60, post=0.70, margin=0.10, size=0.5, aggro=0.0, hl="example", min_raise=False):
        s.pre, s.post, s.m, s.size, s.aggro, s.min = pre, post, margin, size, aggro, min_raise
        s.rng = random.Random()
        if hl == "example":
            s.seesaw = lambda st: "high" if strength(st["hole"], st["board"]) > 0.5 else "low"
        s.hl = hl
    def on_hand_start(s, h): pass
    def on_hand_end(s, r): pass
    def act(s, st):
        e = strength(st["hole"], st["board"])
        legal, tc, pot = st["legal"], st["to_call"], st["pot"]
        if s.hl == "example" and "my_side" in st:
            if st["my_side"] != st["opp_side"]:
                return {"action": "check" if tc == 0 else "call"}
            if st["my_side"] == "low":
                e = 1.0 - e
        thr = s.pre if not st["board"] else s.post
        if "raise" in legal and (st["opp_street_bet"] <= 2 or s.aggro) and (e > thr or s.rng.random() < s.aggro):
            amt = st["min_raise"] if s.min else (6 if not st["board"] else st["opp_street_bet"] + s.size * pot)
            return {"action": "raise", "amount": int(amt)}
        if tc == 0:
            return {"action": "check"}
        return {"action": "call" if e > tc / (pot + tc) + s.m else "fold"}


class Garbage:
    def __init__(s): s.rng = random.Random()
    def on_hand_start(s, h): pass
    def on_hand_end(s, r): pass
    def seesaw(s, st): return s.rng.choice(["high", "low"])
    def act(s, st):
        L = st["legal"]
        if s.rng.random() < 0.3 and "raise" in L:
            return {"action": "raise", "amount": st["max_raise"] if s.rng.random() < .3 else st["min_raise"]}
        return {"action": s.rng.choice(L)}
