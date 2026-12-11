# preflop equity vs a random hand for 169 classes (stand-in for mcc.preflop_strength)
import sys, random, json
sys.path.insert(0, ".")
import importlib.util
import os
spec = importlib.util.spec_from_file_location("bb", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "bots", "mcc_r1_bazaar.py")); B = importlib.util.module_from_spec(spec); spec.loader.exec_module(B)
R = B.RANKS; S = B.SUITS
from multiprocessing import Pool
def cls_eq(args):
    i, j, suited = args
    a = R[i] + S[0]; b = R[j] + (S[0] if suited else S[1])
    my = [B.parse_card(a), B.parse_card(b)]
    deck = [c for c in range(52) if c not in my]
    rng = random.Random(i * 100 + j * 2 + suited); w = 0.0; N = 30000
    for _ in range(N):
        s = rng.sample(deck, 7)
        x = B.score7(my + s[2:]); y = B.score7(s[:2] + s[2:])
        w += 1 if x > y else (0.5 if x == y else 0)
    return ("%s%s%s" % (R[i], R[j], "s" if suited else "o"), w / N)
if __name__ == "__main__":
  jobs = [(i, j, s) for i in range(13) for j in range(13) for s in (0, 1) if (i > j and True) or (i == j and s == 0)]
  with Pool(14) as p:
    res = dict(p.map(cls_eq, jobs))
  json.dump(res, open("pf.json", "w"))
  print(len(res), res.get("AAo"), res.get("KKo"), res.get("32o"), res.get("AKs"))
