# Local Gavel heads-up simulator (round 3: river auction): duplicate matches (same deals, seats swapped), platform-like state.
import sys, os, random, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

_MODS = {}


def load(path, overrides=None, tag=None):
    """Import a bot file as its own module (own K dict), apply K overrides."""
    key = (path, tag or repr(sorted((overrides or {}).items())))
    if key in _MODS:
        return _MODS[key]
    name = "botmod_%d" % len(_MODS)
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, path))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    if overrides:
        m.K.update(overrides)
    _MODS[key] = m
    return m


ROOT = os.path.dirname(os.path.dirname(HERE))
REF = load(os.path.join(ROOT, "bots", "mcc_r1_bazaar.py"), tag="ref")  # evaluator / card helpers
CARDS = [r + s for r in REF.RANKS for s in REF.SUITS]
SB, BB, STACK = 1, 2, 100


def score(cards):
    return REF.score7([REF.parse_card(c) for c in cards])


class Quiet:
    def write(self, *a): pass
    def flush(self): pass


def _gavel(bot, hand_no, hole, board4, lots, pot, button, stats):
    f = getattr(bot, "gavel", None)
    if f is None:
        return 0, 0
    try:
        r = f({"hand": hand_no, "hole": list(hole), "board": list(board4), "lots": list(lots), "pot": pot,
               "button": button, "variant": "gavel"})
        ok = (isinstance(r, (list, tuple)) and len(r) == 2 and all(type(x) is int for x in r)
              and r[0] >= 0 and 0 <= r[1] <= 2)
    except Exception:
        ok = False
    if not ok:
        if stats is not None: stats["gavel_fault"] = stats.get("gavel_fault", 0) + 1
        return 0, 0
    return r[0], r[1]


def play_hand(bots, hand_no, deal, btn_seat, stats=None):
    """Seesaw rules. bots[0], bots[1]; seat 'A' = button cards. Returns chips won by bots[0]."""
    seat_of = {btn_seat: "A", 1 - btn_seat: "B"}
    hole = {i: deal["hole_" + seat_of[i]] for i in (0, 1)}
    for i in (0, 1):
        if hasattr(bots[i], "on_hand_start"):  # hooks are optional
            bots[i].on_hand_start({"hand": hand_no, "button": i == btn_seat, "hole": list(hole[i])})
    board4, lots = deal["board4"], deal["lots"]
    board_all = None
    pay = {0: 0, 1: 0}
    gv = None
    stack = {0: STACK, 1: STACK}
    contrib = {0: 0, 1: 0}
    hist = []
    bb_seat = 1 - btn_seat

    def post(i, x):
        x = min(x, stack[i]); stack[i] -= x; contrib[i] += x; return x
    folded = None
    for street, n in (("preflop", 0), ("flop", 3), ("turn", 4), ("river", 5)):
        if street == "turn":  # the auction: bids are paid winner -> loser, outside the pot
            pot0 = contrib[0] + contrib[1]
            g = {i: _gavel(bots[i], hand_no, hole[i], board4, lots, pot0, i == btn_seat, stats) for i in (0, 1)}
            bid = {i: min(g[i][0], pot0) for i in (0, 1)}
            if bid[0] != bid[1]:
                w = 0 if bid[0] > bid[1] else 1
                pay[w] -= bid[w]; pay[1 - w] += bid[w]
                river = lots[g[w][1]]
            else:
                river = lots[deal["tie"]]
            board_all = board4 + [river]
            gv = {i: {"lots": list(lots), "river": river, "my_bid": bid[i], "opp_bid": bid[1 - i],
                      "my_lot": g[i][1], "opp_lot": g[1 - i][1]} for i in (0, 1)}
            if stats is not None:
                k = "tie" if bid[0] == bid[1] else ("won" if bid[0] > bid[1] else "lost")
                stats["auc_" + k] = stats.get("auc_" + k, 0) + 1
                stats["pay"] = stats.get("pay", 0) + pay[0]
        bd = board4[:min(n, 4)]
        sb = {0: 0, 1: 0}
        if street == "preflop":
            sb[btn_seat] = post(btn_seat, SB); sb[bb_seat] = post(bb_seat, BB)
            order = [btn_seat, bb_seat]
        else:
            order = [bb_seat, btn_seat]
        last_raise = BB
        if stack[0] == 0 or stack[1] == 0:
            continue
        acted = {0: False, 1: False}
        turn = 0
        while True:
            i = order[turn % 2]; j = 1 - i
            if acted[i] and acted[j] and sb[i] == sb[j]:
                break
            if stack[i] == 0:
                break
            to_call = min(sb[j] - sb[i], stack[i])
            can_raise = stack[j] > 0 and stack[i] > to_call
            legal = (["fold", "call"] if to_call > 0 else ["check"]) + (["raise"] if can_raise else [])
            st = {"hand": hand_no, "street": street, "hole": list(hole[i]), "board": list(bd[:4]),
                  "pot": contrib[0] + contrib[1], "to_call": to_call, "my_stack": stack[i], "opp_stack": stack[j],
                  "my_street_bet": sb[i], "opp_street_bet": sb[j], "legal": legal,
                  "history": [[h[0], "me" if h[1] == i else "opp", h[2], h[3]] for h in hist],
                  "button": i == btn_seat, "variant": "gavel", "clock_ms": 2000}
            if gv is not None:
                st.update(gv[i])
                if n == 5:
                    st["board"] = list(board_all)
            if can_raise:
                st["min_raise"] = min(sb[j] + max(last_raise, BB), sb[i] + stack[i])
                st["max_raise"] = sb[i] + stack[i]
            try:
                a = bots[i].act(st) or {}
            except Exception:
                a = {}
                if stats is not None: stats["exc"] = stats.get("exc", 0) + 1
            kind = a.get("action")
            if kind not in legal:
                if stats is not None: stats["illegal"] = stats.get("illegal", 0) + 1
                kind = "check" if "check" in legal else "fold"
            acted[i] = True
            if kind == "fold":
                hist.append((street, i, "fold", 0)); folded = i; break
            if kind == "check":
                hist.append((street, i, "check", 0))
            elif kind == "call":
                post(i, to_call); sb[i] += to_call; hist.append((street, i, "call", to_call))
            else:
                amt = int(a.get("amount", 0))
                amt = max(st["min_raise"], min(st["max_raise"], amt))
                last_raise = max(last_raise, amt - sb[j])
                post(i, amt - sb[i]); sb[i] = amt
                hist.append((street, i, "raise", amt))
                acted[j] = False
            turn += 1
        if folded is not None:
            break
    pot = contrib[0] + contrib[1]
    if folded is not None:
        win = {1 - folded: pot, folded: 0}
        showdown = False
    else:
        showdown = True
        s0 = score(hole[0] + board_all); s1 = score(hole[1] + board_all)
        win = {0: pot, 1: 0} if s0 > s1 else ({0: 0, 1: pot} if s1 > s0 else {0: contrib[0], 1: contrib[1]})
    delta = {i: win[i] - contrib[i] + pay[i] for i in (0, 1)}
    for i in (0, 1):
        j = 1 - i
        res = {"hand": hand_no, "delta": delta[i], "showdown": showdown,
               "board": board_all if showdown else [], "opp_hole": list(hole[j]) if showdown else None}
        if gv is not None:
            res.update(gv[i])
        try:
            if hasattr(bots[i], "on_hand_end"):
                bots[i].on_hand_end(res)
        except Exception:
            pass
    return delta[0]


def make_deal(seed):
    rng = random.Random(seed)
    d = CARDS[:]; rng.shuffle(d)
    return {"seed": seed, "hole_A": d[0:2], "hole_B": d[2:4], "board4": d[4:8], "lots": d[8:11],
            "tie": rng.randrange(3)}


def match(make_x, make_y, seed, deals=100):
    """Duplicate match: half 1 X on seat A of odd hands... returns X's chips won over both halves."""
    total = 0.0
    stats = {}
    old = sys.stdout; sys.stdout = Quiet()
    try:
        for half in (0, 1):
            x, y = make_x(), make_y()
            for h in range(deals):
                deal = make_deal(seed * 1000 + h)
                btn = (h + half) % 2  # 0 -> X on button
                total += play_hand([x, y], h, deal, 0 if btn == 0 else 1, stats)
            stats["boterr"] = stats.get("boterr", 0) + getattr(x, "errors", 0)
            if hasattr(x, "L"): stats["maxms"] = max(stats.get("maxms", 0), x.L["max_ms"])
    finally:
        sys.stdout = old
    return total, stats
