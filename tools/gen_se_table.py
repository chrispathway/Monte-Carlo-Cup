# Preflop seesaw-equity table for bots/mcc_r2_seesaw.py (169 hands, x1000, 3 digits each).
import importlib.util, os, sys, random
from multiprocessing import Pool
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("b", os.path.join(ROOT, "bots", "mcc_r2_seesaw.py"))
B = importlib.util.module_from_spec(spec); spec.loader.exec_module(B)
def job(key):
    hi, lo, s = key
    random.seed(hi * 1000 + lo * 10 + s)
    my = [4 * hi, 4 * lo + (0 if s else 1)]
    return B.seesaw_equity(my, [], 999, B.K["A_PRIOR"], B.K["B_PRIOR"], k=12, max_runouts=int(sys.argv[1]) if len(sys.argv) > 1 else 4000)
if __name__ == "__main__":
    keys = [(hi, lo, s) for hi in range(12, -1, -1) for lo in range(hi, -1, -1) for s in ((0,) if hi == lo else (1, 0))]
    with Pool(14) as p:
        v = p.map(job, keys)
    print("".join("%03d" % round(x * 1000) for x in v))
    named = {B.RANKS[k[0]] + B.RANKS[k[1]] + ("s" if k[2] else ("" if k[0] == k[1] else "o")): x for k, x in zip(keys, v)}
    sv = sorted(named.items(), key=lambda t: -t[1])
    print(" ".join("%s=%.3f" % t for t in sv[:12]), "...", " ".join("%s=%.3f" % t for t in sv[-12:]), file=sys.stderr)
    xs = sorted(v); print("pct 20/40/60/80:", [round(xs[int(len(xs) * q)], 3) for q in (0.2, 0.4, 0.6, 0.8)], file=sys.stderr)
