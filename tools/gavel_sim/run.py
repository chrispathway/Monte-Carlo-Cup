import sys, os, time, statistics as S
from multiprocessing import Pool
import engine, opps
def mk(name):
    """Built-in proxies by name; anything else is a path to a bot file (relative to the repo root)."""
    P = {"example": lambda: opps.Starter(),                                  # official gavel example + starter
         "nobid": lambda: opps.Starter(bid_mult=None),                       # no gavel method: bids 0
         "bigbid": lambda: opps.Starter(bid_mult=3.0),                       # overbids x3
         "tight": lambda: opps.Starter(pre=0.55, post=0.65, margin=0.15, size=0.75),
         "maniac": lambda: opps.Starter(pre=0.45, post=0.55, margin=0.0, size=1.0, aggro=0.35),
         "random": lambda: opps.Garbage()}
    if name in P:
        return P[name]
    path, _, q = name.partition("?")  # bots/x.py?KEY=value&KEY2=value: K overrides
    ov = {k: eval(v) for k, v in (kv.split("=", 1) for kv in q.split("&") if kv)}
    return engine.load(os.path.join(engine.ROOT, path), ov).Bot
def job(a):
    x, y, seed = a
    t = time.perf_counter(); chips, st = engine.match(mk(x), mk(y), seed)
    return chips / 400.0 * 100, st, time.perf_counter() - t   # bb/100 over 200 hands
if __name__ == "__main__":
    pairs = [p.split(":") for p in sys.argv[2:]]  # X:Y, each a proxy name or a bot path
    n = int(sys.argv[1])
    with Pool(14) as pool:
        for x, y in pairs:
            r = pool.map(job, [(x, y, s) for s in range(n)])
            v = [a for a, _, _ in r]; exc = sum(b.get("exc", 0) for _, b, _ in r); ill = sum(b.get("illegal", 0) for _, b, _ in r)
            print("%s vs %s: %+.1f bb/100 (se %.1f, %d matches) exc=%d illegal=%d gavel_faults=%d boterr=%d maxms=%.1f auction=%s  %.1fs/match" % (x, y, S.mean(v), S.stdev(v)/len(v)**.5, n, exc, ill, sum(b.get("gavel_fault",0) for _,b,_ in r), sum(b.get("boterr",0) for _,b,_ in r), max(b.get("maxms",0) for _,b,_ in r), {k: sum(b.get(k,0) for _,b,_ in r) for k in ("auc_won","auc_lost","auc_tie","pay")}, S.mean(c for *_, c in r)), flush=True)
