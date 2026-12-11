import json, os
_T = json.load(open(os.path.join(os.path.dirname(__file__), "pf.json")))
_R = "23456789TJQKA"
def preflop_strength(hole):
    a, b = hole
    ia, ib = _R.index(a[0]), _R.index(b[0])
    if ia < ib: ia, ib = ib, ia
    return _T["%s%s%s" % (_R[ia], _R[ib], "s" if (a[1] == b[1] and ia != ib) else "o")]
