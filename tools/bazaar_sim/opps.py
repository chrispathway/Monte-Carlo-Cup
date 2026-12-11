import random, engine
B = engine.REF
class Starter:  # the official starter logic (picks 0, equity vs random)
    def __init__(s, pre=0.60, post=0.70, margin=0.10, size=0.5, pick=0, aggro=0.0):
        s.pre, s.post, s.m, s.size, s.pk, s.aggro = pre, post, margin, size, pick, aggro; s.rng = random.Random()
    def on_hand_start(s, h): pass
    def on_hand_end(s, r): pass
    def pick(s, st): return s.pk if s.pk != "rand" else s.rng.randrange(3)
    def act(s, st):
        hole = st["hole"]; board = st["board"]
        if not board: e = B.preflop_strength(hole[0], hole[1])
        else: e = B.equity([B.parse_card(c) for c in hole], [B.parse_card(c) for c in board], [], [], 0.002, max_sims=100)
        legal = st["legal"]; tc = st["to_call"]; pot = st["pot"]
        thr = s.pre if not board else s.post
        if "raise" in legal and (st["opp_street_bet"] <= 2 or s.aggro) and (e > thr or s.rng.random() < s.aggro):
            amt = 6 if not board else st["opp_street_bet"] + s.size * pot
            return {"action": "raise", "amount": int(amt)}
        if tc == 0: return {"action": "check"}
        if e > tc / (pot + tc) + s.m: return {"action": "call"}
        return {"action": "fold"}
class Garbage:  # returns junk / raises exceptions to stress the engine + our parsing of odd histories
    def __init__(s): s.rng = random.Random()
    def on_hand_start(s, h): pass
    def on_hand_end(s, r): pass
    def pick(s, st): return s.rng.randrange(3)
    def act(s, st):
        r = s.rng.random(); L = st["legal"]
        if r < 0.3 and "raise" in L: return {"action": "raise", "amount": st["max_raise"] if s.rng.random() < .3 else st["min_raise"]}
        return {"action": s.rng.choice(L)}
