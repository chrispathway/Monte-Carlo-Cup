# Local Bazaar heads-up simulator: duplicate matches (same deals, seats swapped), platform-like state.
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


def play_hand(bots, hand_no, deal, btn_seat, stats=None):
    """bots[0], bots[1]; deal = dict of cards for seat 'A' (button) and 'B' (big blind).
    btn_seat: index of the bot sitting on the button. Returns chips won by bots[0]."""
    seat_of = {btn_seat: "A", 1 - btn_seat: "B"}
    rng = random.Random(deal["seed"] * 7 + hand_no)
    market = deal["market"]
    first = {i: deal["hole1_" + seat_of[i]] for i in (0, 1)}
    for i in (0, 1):
        bots[i].on_hand_start({"hand": hand_no, "button": i == btn_seat, "hole": [first[i]], "market": list(market)})
    picks = {}
    for i in (0, 1):
        try:
            p = bots[i].pick({"hand": hand_no, "hole": [first[i]], "board": [], "market": list(market),
                              "button": i == btn_seat, "variant": "bazaar", "clock_ms": 2000})
            p = p if p in (0, 1, 2) else 0
        except Exception:
            p = 0
        picks[i] = p
    clash = picks[0] == picks[1]
    hole = {}
    for i in (0, 1):
        hole[i] = [first[i], deal["extra_" + seat_of[i]] if clash else market[picks[i]]]
    board_all = deal["board"]
    stack = {0: STACK, 1: STACK}
    contrib = {0: 0, 1: 0}
    hist = []  # (street, seat, action, amount)
    bb_seat = 1 - btn_seat

    def post(i, x):
        x = min(x, stack[i]); stack[i] -= x; contrib[i] += x; return x
    folded = None
    for street, n in (("preflop", 0), ("flop", 3), ("turn", 4), ("river", 5)):
        sb = {0: 0, 1: 0}
        if street == "preflop":
            sb[btn_seat] = post(btn_seat, SB); sb[bb_seat] = post(bb_seat, BB)
            last_raise = BB
            order = [btn_seat, bb_seat]
        else:
            last_raise = BB
            order = [bb_seat, btn_seat]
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
            st = {"hand": hand_no, "street": street, "hole": list(hole[i]), "board": board_all[:n],
                  "pot": contrib[0] + contrib[1], "to_call": to_call, "my_stack": stack[i], "opp_stack": stack[j],
                  "my_street_bet": sb[i], "opp_street_bet": sb[j], "legal": legal,
                  "history": [[h[0], "me" if h[1] == i else "opp", h[2], h[3]] for h in hist],
                  "button": i == btn_seat, "variant": "bazaar", "market": list(market),
                  "my_pick": picks[i], "opp_pick": picks[j], "clash": clash}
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
                inc = amt - sb[i]
                last_raise = max(last_raise, amt - sb[j])
                post(i, inc); sb[i] = amt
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
        s0 = score(hole[0] + board_all); s1 = score(hole[1] + board_all)
        if s0 > s1: win = {0: pot, 1: 0}
        elif s1 > s0: win = {0: 0, 1: pot}
        else: win = {0: pot / 2, 1: pot / 2}
        showdown = True
    delta = {i: win[i] - contrib[i] for i in (0, 1)}
    for i in (0, 1):
        j = 1 - i
        bots[i].cur_hist_engine = hist
        res = {"hand": hand_no, "delta": delta[i], "showdown": showdown,
               "board": board_all if showdown else [], "opp_hole": list(hole[j]) if showdown else [],
               "opp_pick": picks[j], "clash": clash}
        try:
            bots[i].on_hand_end(res)
        except Exception:
            pass
    return delta[0]


def make_deal(seed):
    rng = random.Random(seed)
    d = CARDS[:]; rng.shuffle(d)
    return {"seed": seed, "hole1_A": d[0], "hole1_B": d[1], "market": d[2:5], "extra_A": d[5], "extra_B": d[6],
            "board": d[7:12]}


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
