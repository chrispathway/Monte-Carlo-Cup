import json, os
_T = json.load(open(os.path.join(os.path.dirname(__file__), "pf.json")))
_R = "23456789TJQKA"
def preflop_strength(hole):
    a, b = hole
    ia, ib = _R.index(a[0]), _R.index(b[0])
    if ia < ib: ia, ib = ib, ia
    return _T["%s%s%s" % (_R[ia], _R[ib], "s" if (a[1] == b[1] and ia != ib) else "o")]


# --- round 2 helpers (stand-ins for the platform's mcc.equity / mcc.pot_odds) ---
import random as _rnd
_E = None
def _ev():
    global _E
    if _E is None:
        import engine
        _E = engine.REF
    return _E
def equity(hole, board, sims=200, dead=()):
    E = _ev(); my = [E.parse_card(c) for c in hole]; bd = [E.parse_card(c) for c in board]
    return E.equity(my, bd, [], [E.parse_card(c) for c in dead], 1.0, max_sims=sims, min_sims=sims)
def pot_odds(to_call, pot):
    return to_call / float(pot + to_call) if to_call > 0 else 0.0
