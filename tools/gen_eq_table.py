"""Preflop equity vs a random hand for the 169 starting hands (x1000), in SE_TABLE order. usage: gen_eq_table.py <sims>"""
import sys, random, importlib.util, os
from multiprocessing import Pool
spec = importlib.util.spec_from_file_location("b", os.path.join(os.path.dirname(__file__), "..", "bots", "mcc_r3_gavel.py"))
B = importlib.util.module_from_spec(spec); spec.loader.exec_module(B)
def classes():
    out = []
    for hi in range(12, -1, -1):
        for lo in range(hi, -1, -1):
            for s in ((0,) if hi == lo else (1, 0)):
                out.append((hi, lo, s))
    return out
def eq(args):
    (hi, lo, s), n = args
    my = [4 * hi, 4 * lo + (0 if s else 1)]
    deck = [c for c in range(52) if c not in my]
    rng = random.Random(hi * 100 + lo * 2 + s); tot = 0.0
    for _ in range(n):
        x = rng.sample(deck, 7); bd = x[2:]
        a, b = B.score7(my + bd), B.score7(x[:2] + bd)
        tot += 1.0 if a > b else (0.5 if a == b else 0.0)
    return int(round(1000 * tot / n))
if __name__ == "__main__":
    n = int(sys.argv[1])
    with Pool(14) as p:
        v = p.map(eq, [(c, n) for c in classes()])
    print("".join("%03d" % x for x in v))
