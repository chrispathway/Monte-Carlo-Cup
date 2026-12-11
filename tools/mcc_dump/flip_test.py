"""Counterfactual for "always say high with a top-half hand" from our X log lines.

usage: python3 tools/mcc_dump/flip_test.py <mcc_dump.json or text file with X lines> [min_pct]
Reads every X line anywhere in the file (any JSON shape). For hands where we said low with our river
pct > min_pct (default 0.5):
  they said low  -> flip gives calls that differ: a split, result 0 (change = -d)
  they said high -> flip gives both high: we win/lose the pot put in before the river, by comparing
                    river pcts (same board). River betting ignored, so this is optimistic for the flip.
"""
import json
import re
import sys

RX = re.compile(r"me=\S+\(([\d.]+)\) opp=(\S+)\(pct ([\d.-]+)\).*?side me/opp=(\w)/(\w) (.*?) d=([+-]\d+)")


def lines_from(obj):
    if isinstance(obj, str):
        yield from obj.splitlines()
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from lines_from(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from lines_from(v)


def stake(acts):
    """Chips each player had in before the river: per street the last raise-to (preflop at least 2)."""
    tot = 0
    for st in ("pr", "fl", "tu"):
        m = re.search(st + r":(\S+)", acts)
        amts = [int(x) for x in re.findall(r"r(\d+)", m.group(1))] if m else []
        tot += max(amts) if amts else (2 if st == "pr" else 0)
    return min(tot, 100)


def main():
    path = sys.argv[1]
    thr = float(sys.argv[2]) if len(sys.argv) > 2 else 0.5
    raw = open(path).read()
    try:
        lines = list(lines_from(json.loads(raw)))
    except ValueError:
        lines = raw.splitlines()
    xs = [RX.search(l) for l in lines if "side me/opp=" in l]
    xs = [m for m in xs if m]
    print("X lines:", len(xs))
    ll = [0, 0, 0]       # hands, actual chips, flip chips
    lh = [0, 0, 0, 0]    # hands, actual chips, flip chips, hands with unknown opp cards
    for m in xs:
        mp, opct, ms, os_, acts, d = float(m[1]), m[3], m[4], m[5], m[6], int(m[7])
        if ms != "l" or mp <= thr:
            continue
        if os_ == "l":
            ll[0] += 1
            ll[1] += d
        else:
            lh[0] += 1
            lh[1] += d
            if opct == "-":
                lh[3] += 1
                lh[2] += d
                continue
            op = float(opct)
            s = stake(acts)
            lh[2] += s if mp > op else (-s if mp < op else 0)
    print("we said low with pct > %.2f:" % thr)
    print("  they said low : %4d hands  actual %+6d  flip 0       -> change %+d" % (ll[0], ll[1], -ll[1]))
    print("  they said high: %4d hands  actual %+6d  flip %+6d  -> change %+d   (%d hands without their cards, counted as no change)"
          % (lh[0], lh[1], lh[2], lh[2] - (lh[1] - 0), lh[3]))
    net = -ll[1] + lh[2] - lh[1]
    n = len(xs)
    print("NET change of the flip: %+d chips over %d river hands (%+.1f bb/100 of river hands)" % (net, n, net / 2.0 / max(1, n) * 100))


if __name__ == "__main__":
    main()
