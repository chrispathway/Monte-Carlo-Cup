"""ETHedgehogs bot for MCC round 3: Gavel (river auction).

Plain heads-up hold'em (100 chips, blinds 1/2). After the turn card, three lots are shown; both players bid
at once. The higher bid names the river and PAYS ITS BID TO THE OPPONENT (outside the pot). Ties: random lot.
Paste this whole file into the MCC editor; standard library only.

The idea (see LEARNINGS.md, round 3):
- gavel(): exact over every opponent hand. For each lot, our win chance on that river against their range.
  Winning gives the best lot; losing gives the lot THEY would pick (each of their hands picks its own best).
  Bid half the difference times the pot: then winning (best lot minus the bid) and losing (their lot plus
  their bid, which is at least ours) are both worth at least the midpoint. No guessing their bid.
- After the auction the whole board is known on the turn. Their wanted lot is shown even when they lose:
  hands for which that lot is not their best become unlikely. Turn and river are then played as a river:
  win chance against their range (weighted by how hard they bet), value bets, calls with a margin.
- Preflop and flop: equity vs a random hand at the same percentiles as rounds 1-2; respect big bets.
- Every answer goes through a legality funnel; exceptions never escape act or gavel.
"""

import bisect
import random
import time

K = {
    # preflop, in equity-vs-random units (EQ_TABLE: about 0.29 .. 0.85; median hand 0.50)
    "SB_RAISE_BIG": 0.57, "SB_RAISE_BIG_TO": 7,
    "SB_RAISE": 0.48, "SB_RAISE_TO": 5,
    "SB_LIMP": 0.38,           # button limps the rest above this, folds below
    "BB_ISO": 0.55, "BB_ISO_TO": 7,
    "THREEBET": 0.60, "JAM_VS_RERAISE": 0.66, "CALL_VS_3BET": 0.55,
    "PF_MARGIN": 0.06,         # call a raise if equity >= price + this
    # flop (equity vs random, Monte Carlo)
    "VALUE": 0.66, "VALUE_BIG": 0.80, "BET_FRAC": 0.6, "BIG_FRAC": 0.9,
    "STAB_FREQ": 0.2, "STAB_FRAC": 0.4,   # R2 field folded to flop bets only 7%: few stabs
    "CALL_MARGIN": 0.05, "BIG_BET_MARGIN": 0.10,  # call if eq >= price + margin + this * (bet / pot)
    "RAISE_VALUE": 0.85,
    # turn + river (board known after the auction): win chance vs their weighted range
    "R_VALUE": 0.62, "R_VALUE_BIG": 0.80, "R_CALL_MARGIN": 0.04, "R_RAISE": 0.92,
    "AGGR_W": 1.0,             # each street they bet or raised: weight their hands by pct**this
    "R_BET_NARROW": 1.0,       # facing a bet: extra weight pct**this
    # the auction
    "BID_K": 1.0,              # bid = BID_K * pot * (win chance on best lot - on their lot) / 2
    "LOT_INF": True, "LOT_EPS": 0.3,  # their wanted lot: hands for which it is not their best get weight EPS
    "MAX_MS": 3.0,
    "LOG": 2,                  # 0 = errors only, 1 = summaries, 2 = + one X line per hand that reached the turn
}

RANKS = "23456789TJQKA"
SUITS = "cdhs"


def parse_card(c):
    s = str(c).strip()
    r, u = s[:-1], s[-1].lower()
    if r == "10":
        r = "T"
    return 4 * RANKS.index(r.upper()) + SUITS.index(u)


# ---------------------------------------------------------------------------
# Hand evaluator: best five of seven, bigger score = better hand (from round 1, tested)
# ---------------------------------------------------------------------------
def _top_ranks(mask, n):
    out = []
    r = 12
    while r >= 0 and len(out) < n:
        if (mask >> r) & 1:
            out.append(r)
        r -= 1
    return out


def _pack5(ranks):
    v = 0
    for i in range(5):
        v = (v << 4) | (ranks[i] if i < len(ranks) else 0)
    return v


POPCOUNT = [0] * 8192
STRAIGHT_HI = [-1] * 8192
FLUSH_VAL = [0] * 8192
for _m in range(8192):
    POPCOUNT[_m] = bin(_m).count("1")
    for _top in range(12, 3, -1):
        _need = 0x1F << (_top - 4)
        if _m & _need == _need:
            STRAIGHT_HI[_m] = _top
            break
    else:
        if _m & 0x100F == 0x100F:  # A-2-3-4-5
            STRAIGHT_HI[_m] = 3
    if POPCOUNT[_m] >= 5:
        FLUSH_VAL[_m] = _pack5(_top_ranks(_m, 5))


def score7(cards):
    rc = [0] * 13
    sm = [0, 0, 0, 0]
    for c in cards:
        r = c >> 2
        rc[r] += 1
        sm[c & 3] |= 1 << r
    for m in sm:
        if POPCOUNT[m] >= 5:
            s = STRAIGHT_HI[m]
            if s >= 0:
                return (8 << 20) | s
            return (5 << 20) | FLUSH_VAL[m]
    quad = -1
    trips = []
    pairs = []
    singles = []
    mask = 0
    for r in range(12, -1, -1):
        n = rc[r]
        if n:
            mask |= 1 << r
            if n == 1:
                singles.append(r)
            elif n == 2:
                pairs.append(r)
            elif n == 3:
                trips.append(r)
            else:
                quad = r
    if quad >= 0:
        kick = 0
        for r in range(12, -1, -1):
            if r != quad and rc[r]:
                kick = r
                break
        return (7 << 20) | (quad << 16) | (kick << 12)
    if trips:
        p = trips[1] if len(trips) > 1 else -1
        if pairs and pairs[0] > p:
            p = pairs[0]
        if p >= 0:
            return (6 << 20) | (trips[0] << 16) | (p << 12)
    s = STRAIGHT_HI[mask]
    if s >= 0:
        return (4 << 20) | s
    if trips:
        ks = singles + [0, 0]
        return (3 << 20) | (trips[0] << 16) | (ks[0] << 12) | (ks[1] << 8)
    if len(pairs) >= 2:
        k = singles[0] if singles else 0
        if len(pairs) > 2 and pairs[2] > k:
            k = pairs[2]
        return (2 << 20) | (pairs[0] << 16) | (pairs[1] << 12) | (k << 8)
    if pairs:
        ks = singles + [0, 0, 0]
        return (1 << 20) | (pairs[0] << 16) | (ks[0] << 12) | (ks[1] << 8) | (ks[2] << 4)
    ks = singles + [0, 0, 0, 0, 0]
    return (ks[0] << 16) | (ks[1] << 12) | (ks[2] << 8) | (ks[3] << 4) | ks[4]




def _pct(srt, x, n):
    """Share of the other n hands (in sorted scores `srt`, x included once) that x beats; ties count half."""
    lo = bisect.bisect_left(srt, x)
    hi = bisect.bisect_right(srt, x)
    return (lo + 0.5 * (hi - lo - 1)) / n


# preflop equity vs a random hand per starting hand (x1000), AA AKs AKo ... 22 (tools/gen_eq_table.py)
EQ_TABLE = (
    "855669657665645653636646627626612617599616592601569597576590565581557574548823633606621605"
    "618594605572583558574556564544554540552526541514528500800600584602574573547558534544520537"
    "509523502519500509481506478773580545557533536519522495506478511472486463482457474440752539"
    "517522499506484487466477445468437460420448415717505475488468477444451425438411429398422390"
    "693483448463435443411433399407378398371662454421436409416384397363377344633429399416381398"
    "363374342597413383395361381341572388347368330541357324507")
_EQ = {}
_i = 0
for _hi in range(12, -1, -1):
    for _lo in range(_hi, -1, -1):
        for _s in ((0,) if _hi == _lo else (1, 0)):
            _EQ[(_hi, _lo, _s)] = int(EQ_TABLE[3 * _i:3 * _i + 3]) / 1000.0
            _i += 1


def preflop_eq(c1, c2):
    r1, r2 = c1 >> 2, c2 >> 2
    return _EQ[(max(r1, r2), min(r1, r2), 1 if (c1 & 3) == (c2 & 3) and r1 != r2 else 0)]


def mc_equity(my, board, dead, budget_s, max_runs=600):
    """Equity vs a random hand, Monte Carlo over the missing board cards."""
    used = set(my) | set(board) | set(dead)
    deck = [c for c in range(52) if c not in used]
    nb = 5 - len(board)
    t_end = time.perf_counter() + budget_s
    tot = 0.0
    runs = 0
    sample = random.sample
    while runs < max_runs:
        s = sample(deck, nb + 2)
        bd = board + s[2:]
        a, b = score7(my + bd), score7(s[:2] + bd)
        tot += 1.0 if a > b else (0.5 if a == b else 0.0)
        runs += 1
        if runs >= 30 and time.perf_counter() > t_end:
            break
    return tot / runs


def auction_info(my, board4, lots):
    """Exact for each lot: every opponent hand's score and pct on that river; their turn pct; our scores."""
    mine = set(my)
    rest = [c for c in range(52) if c not in board4 and c not in lots and c not in mine]
    combos = [(x, y) for i, x in enumerate(rest) for y in rest[i + 1:]]
    tsc = [score7([x, y] + board4) for x, y in combos]
    tsrt = sorted(tsc + [score7(my + board4)])
    n = len(combos)
    tpct = [_pct(tsrt, s, n) for s in tsc]
    per = []
    for i, lot in enumerate(lots):
        bd = board4 + [lot]
        sc = [score7([x, y] + bd) for x, y in combos]
        ms = score7(my + bd)
        srt = sorted(sc + [ms])
        per.append({"ms": ms, "sc": sc, "pct": [_pct(srt, s, n) for s in sc]})
    best = [max(range(3), key=lambda i: per[i]["pct"][h]) for h in range(n)]
    return {"combos": combos, "tpct": tpct, "per": per, "best": best, "n": n}


def win_chance(ai, i, w):
    """Our win chance with river lots[i] against their hands weighted by w."""
    ms, sc = ai["per"][i]["ms"], ai["per"][i]["sc"]
    num = den = 0.0
    for h in range(ai["n"]):
        x = w[h]
        if x:
            s = sc[h]
            num += x * (1.0 if ms > s else (0.5 if ms == s else 0.0))
            den += x
    return num / den if den > 0 else 0.5


# ---------------------------------------------------------------------------
# The bot
# ---------------------------------------------------------------------------
class Bot:
    def __init__(self):
        self.rng = random.Random()
        self.hand_id = None
        self.deals_est = None
        self.errors = 0
        self.bets_n = self.folds_n = 0
        self.fold_by = {}       # street of our last bet -> [their folds, our bets]
        self.L = {"n": 0, "net": 0, "sd": 0, "nosd": 0, "auc": [0, 0, 0], "paid": 0, "got": 0,
                  "max_ms": 0.0, "min_clock": None}
        self._new_hand(None)

    def _new_hand(self, hand):
        self.hand_id = hand
        self.cache = {}
        self.ai = None
        self.gv = None
        self.hist = []
        self.bet_here = False
        self.hole_s = []
        self.last_bet_street = None
        self.btn = False
        self.e_last = None

    # ----- hooks ---------------------------------------------------------------
    def on_hand_start(self, hand):
        try:
            self._new_hand(hand.get("hand"))
        except Exception:
            pass

    def on_hand_end(self, r):
        try:
            d = r.get("delta") or 0
            if not r.get("showdown") and d > 0 and self.bet_here:
                self.folds_n += 1
                if self.last_bet_street:
                    self.fold_by.setdefault(self.last_bet_street, [0, 0])[0] += 1
            self._log_hand(r, d)
        except Exception as e:
            self._log("end", e)

    def _aggr_streets(self, upto):
        """Streets (from flop on, among `upto`) on which they bet or raised."""
        return {h[0] for h in self.hist if len(h) >= 3 and h[1] == "opp" and h[2] == "raise" and h[0] in upto}

    def _weights(self, river_idx=None, facing=False):
        """Their range: turn pct ** (aggression before the turn); after the auction also their wanted lot,
        their turn/river aggression and (facing a bet) extra narrowing, on the final board."""
        ai = self.ai
        a_pre = K["AGGR_W"] * len(self._aggr_streets(("flop",)))
        w = [p ** a_pre if a_pre else 1.0 for p in ai["tpct"]]
        if river_idx is None:
            return w
        pct = ai["per"][river_idx]["pct"]
        a_post = K["AGGR_W"] * len(self._aggr_streets(("turn", "river"))) + (K["R_BET_NARROW"] if facing else 0.0)
        ol = self.gv.get("opp_lot") if self.gv else None
        lot_inf = K["LOT_INF"] and ol in (0, 1, 2) and (self.gv.get("opp_bid") or 0) > 0
        best = ai["best"]
        for h in range(ai["n"]):
            x = w[h]
            if a_post:
                x *= pct[h] ** a_post
            if lot_inf and best[h] != ol:
                x *= K["LOT_EPS"]
            w[h] = x
        return w

    # ----- the auction -------------------------------------------------------------
    def gavel(self, state):
        t0 = time.perf_counter()
        out = [0, 0]
        try:
            if state.get("hand") != self.hand_id:
                self._new_hand(state.get("hand"))
            hole = [parse_card(c) for c in state["hole"]]
            board = [parse_card(c) for c in state["board"]]
            lots = [parse_card(c) for c in state["lots"]]
            self.ai = auction_info(hole, board, lots)
            w = self._weights()
            win = [win_chance(self.ai, i, w) for i in range(3)]
            mine = max(range(3), key=lambda i: win[i])
            # if they win, each of their hands picks its own best lot
            ai = self.ai
            num = den = 0.0
            for h in range(ai["n"]):
                x = w[h]
                if x:
                    j = ai["best"][h]
                    ms, s = ai["per"][j]["ms"], ai["per"][j]["sc"][h]
                    num += x * (1.0 if ms > s else (0.5 if ms == s else 0.0))
                    den += x
            theirs = num / den if den > 0 else sum(win) / 3
            pot = int(state.get("pot") or 0)
            bid = int(K["BID_K"] * pot * max(0.0, win[mine] - theirs) / 2.0)
            out = [max(0, min(pot, bid)), int(mine)]
            self.L["gv_win"] = (win, theirs)
        except Exception as e:
            self._log("gavel", e)
            out = [0, 0]
        self._time(t0, state)
        return out

    # ----- betting ---------------------------------------------------------------
    def act(self, state):
        t0 = time.perf_counter()
        try:
            kind, amount = self._decide(state)
        except Exception as e:
            self._log("act", e)
            kind, amount = "check", 0
        try:
            out = self._legal(state, kind, amount)
        except Exception as e:
            self._log("legal", e)
            out = {"action": "check"} if "check" in (state.get("legal") or []) else {"action": "fold"}
        try:
            street = state.get("street") or "?"
            if out["action"] == "raise":
                self.bets_n += 1
                self.bet_here = True
                self.last_bet_street = street
                self.fold_by.setdefault(street, [0, 0])[1] += 1
            self.hist = list(state.get("history") or []) + [[street, "me", out["action"], out.get("amount", 0)]]
        except Exception:
            pass
        self._time(t0, state)
        return out

    def _decide(self, st):
        if st.get("hand") != self.hand_id:
            self._new_hand(st.get("hand"))
        self.hist = list(st.get("history") or [])
        self.hole_s = list(st.get("hole") or [])
        self.btn = bool(st.get("button"))
        hole = [parse_card(c) for c in self.hole_s]
        board = [parse_card(c) for c in st.get("board") or []]
        to_call = st.get("to_call", 0) or 0
        pot = st.get("pot", 0) or 0
        if len(board) >= 4 and st.get("river"):
            return self._late(st, hole, board, to_call, pot)
        e = self.cache.get(len(board))
        if e is None:
            if not board:
                e = preflop_eq(*hole)
            else:
                dead = [parse_card(c) for c in st.get("lots") or [] if c not in (st.get("board") or [])]
                e = mc_equity(hole, board, dead, self._budget(st))
            self.cache[len(board)] = e
        if not board:
            return self._preflop(st, e, to_call, pot)
        return self._flop(st, e, to_call, pot)

    def _preflop(self, st, e, to_call, pot):
        opp_bet = st.get("opp_street_bet", 0) or 0
        my_raises = sum(1 for h in self.hist if len(h) >= 3 and h[1] == "me" and h[2] == "raise")
        if to_call == 0:  # big blind after a limp
            return ("raise", K["BB_ISO_TO"]) if e >= K["BB_ISO"] else ("check", 0)
        price = to_call / float(pot + to_call)
        if st.get("button") and opp_bet <= 2 and my_raises == 0:
            if e >= K["SB_RAISE_BIG"]:
                return "raise", K["SB_RAISE_BIG_TO"]
            if e >= K["SB_RAISE"]:
                return "raise", K["SB_RAISE_TO"]
            return ("call", 0) if e >= K["SB_LIMP"] else ("fold", 0)
        if my_raises >= 1:  # they re-raised us
            if e >= K["JAM_VS_RERAISE"]:
                return "raise", st.get("max_raise", 0)
            return ("call", 0) if e >= max(price + K["PF_MARGIN"], K["CALL_VS_3BET"]) else ("fold", 0)
        if e >= K["THREEBET"]:
            return "raise", 3 * opp_bet
        return ("call", 0) if e >= price + K["PF_MARGIN"] else ("fold", 0)

    def _flop(self, st, e, to_call, pot):
        if to_call == 0:
            if e >= K["VALUE_BIG"]:
                return "raise", K["BIG_FRAC"] * pot
            if e >= K["VALUE"]:
                return "raise", K["BET_FRAC"] * pot
            if self.rng.random() < K["STAB_FREQ"]:
                return "raise", K["STAB_FRAC"] * pot
            return "check", 0
        price = to_call / float(pot + to_call)
        if e >= K["RAISE_VALUE"]:
            return "raise", 3 * (st.get("opp_street_bet", 0) or 0)
        frac = to_call / float(max(1, pot - to_call))
        return ("call", 0) if e >= price + K["CALL_MARGIN"] + K["BIG_BET_MARGIN"] * frac else ("fold", 0)

    def _late(self, st, hole, board, to_call, pot):
        """Turn and river: the river is known, so play both as a river against their weighted range."""
        lots = [parse_card(c) for c in st.get("lots") or []]
        river = parse_card(st["river"])
        self.gv = {k: st.get(k) for k in ("my_bid", "opp_bid", "my_lot", "opp_lot")}
        if self.ai is None or len(lots) != 3:
            if len(lots) != 3:
                lots = [river] + [c for c in range(52) if c not in hole and c not in board and c != river][:2]
            self.ai = auction_info(hole, board[:4], lots)
        ri = lots.index(river) if river in lots else 0
        e = win_chance(self.ai, ri, self._weights(ri, facing=to_call > 0))
        self.e_last = e
        if to_call == 0:
            if e >= K["R_VALUE_BIG"]:
                return "raise", pot
            return ("raise", 0.5 * pot) if e >= K["R_VALUE"] else ("check", 0)
        if e >= K["R_RAISE"]:
            return "raise", 3 * (st.get("opp_street_bet", 0) or 0)
        price = to_call / float(pot + to_call)
        return ("call", 0) if e >= price + K["R_CALL_MARGIN"] else ("fold", 0)

    # ----- legality funnel, timing, logging ---------------------------------------
    def _legal(self, st, kind, amount):
        legal = st.get("legal") or []
        if kind == "raise":
            if "raise" in legal and "min_raise" in st and "max_raise" in st:
                lo, hi = int(st["min_raise"]), int(st["max_raise"])
                amt = int(round(amount or 0))
                if amt >= 0.45 * hi:
                    amt = hi
                return {"action": "raise", "amount": max(lo, min(hi, amt))}
            kind = "call"
        if kind == "call" and "call" not in legal:
            kind = "check"
        if kind == "check" and "check" not in legal:
            kind = "fold"
        if kind == "fold" and "fold" not in legal:
            kind = "check" if "check" in legal else (legal[0] if legal else "check")
        if kind not in ("fold", "check", "call"):
            kind = "check" if "check" in legal else "fold"
        return {"action": kind}

    def _budget(self, st):
        clock = st.get("clock_ms")
        if not isinstance(clock, (int, float)):
            return 0.002
        hand = st.get("hand") or 0
        if self.deals_est is None:
            self.deals_est = max(hand + 20.0, (clock - 500.0) / 15.0 + hand)
        per = (clock - 300.0) / max(5.0, self.deals_est - hand) / 5.0
        return max(0.0003, min(K["MAX_MS"], per) / 1000.0)

    def _time(self, t0, st):
        ms = (time.perf_counter() - t0) * 1000.0
        self.L["max_ms"] = max(self.L["max_ms"], ms)
        c = st.get("clock_ms")
        if isinstance(c, (int, float)) and (self.L["min_clock"] is None or c < self.L["min_clock"]):
            self.L["min_clock"] = c

    def _log(self, where, err):
        self.errors += 1
        if self.errors <= 5:
            print("ERR %s: %r" % (where, err))

    def _log_hand(self, r, d):
        L = self.L
        L["n"] += 1
        L["net"] += d
        L["sd" if r.get("showdown") else "nosd"] += d
        mb, ob = r.get("my_bid"), r.get("opp_bid")
        if isinstance(mb, int) and isinstance(ob, int):
            L["auc"][0 if mb > ob else (1 if mb < ob else 2)] += 1
            if mb > ob:
                L["paid"] += mb
            elif ob > mb:
                L["got"] += ob
        if K["LOG"] >= 2 and r.get("lots"):
            code = {"fold": "f", "check": "x", "call": "c", "raise": "r"}
            acts = " ".join("%s:%s" % (s[:2], "".join(("m" if h[1] == "me" else "O") + code.get(h[2], "?")
                            + (str(h[3]) if h[2] == "raise" else "") for h in self.hist if h[0] == s))
                            for s in ("preflop", "flop", "turn", "river") if any(h[0] == s for h in self.hist))
            gw = L.get("gv_win")
            print("X h%s %s me=%s opp=%s b=%s lots=%s bid me/opp=%s/%s lot me/opp=%s/%s river=%s win=%s e=%s %s d=%+d" % (
                r.get("hand"), "btn" if self.btn else "bb", "".join(self.hole_s), "".join(r.get("opp_hole") or []) or "??",
                "".join(r.get("board") or []), "".join(r.get("lots") or []), mb, ob, r.get("my_lot"), r.get("opp_lot"),
                r.get("river"), ("%.2f/%.2f/%.2f>%.2f" % (gw[0][0], gw[0][1], gw[0][2], gw[1])) if gw else "-",
                "%.2f" % self.e_last if self.e_last is not None else "-", acts, d))
            L["gv_win"] = None
        if K["LOG"] >= 1 and L["n"] % 10 == 0:
            print("S SUM n=%d net=%+d (%.0f bb/100) sd=%+d nosd=%+d auction won/lost/tie=%d/%d/%d paid=%d got=%d "
                  "bets=%d folds=%d fold_by_street=%s err=%d maxms=%.1f minclock=%s" % (
                      L["n"], L["net"], L["net"] / 2.0 / L["n"] * 100, L["sd"], L["nosd"], L["auc"][0], L["auc"][1],
                      L["auc"][2], L["paid"], L["got"], self.bets_n, self.folds_n,
                      " ".join("%s=%d/%d" % (k[:2], v[0], v[1]) for k, v in self.fold_by.items()),
                      self.errors, L["max_ms"], L["min_clock"]))
