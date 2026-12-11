"""ETHedgehogs bot for MCC round 2: Seesaw.

Plain heads-up hold'em (100 chips, blinds 1/2), except at the river both players say "high" or
"low" at once. Both high: better hand wins. Both low: worse hand wins. Calls differ: split, every
chip goes back. Paste this whole file into the MCC editor; standard library only.

The idea (see LEARNINGS.md, round 2):
- A hand's worth is its SEESAW EQUITY `se`: expected share of the pot when both players later make
  the sensible call (high with a top-half hand, low with a bottom-half one) and a mismatch is a split.
  Very strong AND very weak hands are good; middling hands are the worst. Everything below uses `se`
  where round 1 used equity, so pot odds, value bets and calls keep their usual meaning.
- seesaw(): exact over every opponent hand: compare EV(high) and EV(low) against the opponent's
  range (weighted by how hard it bet) and its learned calling habit (P(high | weak), P(high | strong)).
- River after the calls: calls differ -> nothing can be lost at showdown: shove (folders give us the
  pot, callers get their chips back) and never fold. Calls match -> plain river with equity against
  the opponent's hands that would have made that call.
- Every answer goes through a legality funnel; exceptions never escape act or seesaw.
"""

import bisect
import random
import time

K = {
    # preflop, in seesaw-equity units (see SE_TABLE: about 0.44 .. 0.63)
    "SB_RAISE_BIG": 0.565, "SB_RAISE_BIG_TO": 7,
    "SB_RAISE": 0.535, "SB_RAISE_TO": 5,
    "SB_LIMP": 0.0,            # button limps everything else (a fold loses 1; se is rarely below 0.45)
    "BB_ISO": 0.55, "BB_ISO_TO": 7,
    "THREEBET": 0.575, "JAM_VS_RERAISE": 0.60, "CALL_VS_3BET": 0.54,
    "PF_MARGIN": 0.04,         # call a raise if se >= price + this
    # flop / turn
    "VALUE": 0.57, "VALUE_BIG": 0.63, "BET_FRAC": 0.6, "BIG_FRAC": 0.9,
    "STAB_FREQ": 0.5, "STAB_FRAC": 0.4,   # bet when checked to (they over-fold: their junk still has value)
    "STAB_MIN_FOLD": 0.0,      # off (sim: gate 0.35 cost 20-45 vs proxies, 42 vs old self). Only stab while they fold to our bets at least this often (FullHouse: no bluffs into callers)
    "CALL_MARGIN": 0.03, "RAISE_VALUE": 0.66,
    # river
    "R_VALUE": 0.62, "R_VALUE_BIG": 0.80, "R_CALL_MARGIN": 0.04,
    "R_BET_NARROW": 2.0,       # facing a river bet in a matched call: weight their hands by strength**this
    "AGGR_W": 1.0,             # each street they bet or raised: weight their hands by river pct**this ...
    "JUNK_PRIOR": 0.25, "JUNK_W": 4.0,  # ... mixed with (1-pct)**this: share of their bets made with junk
                               # (junk wins "both low", so smart bettors are polarized), learned at showdowns
    "MISMATCH_SHOVE": True,
    # opponent's high/low habit: P(high | weak hand), P(high | strong hand), learned at showdowns
    "A_PRIOR": 0.15, "B_PRIOR": 0.85, "HL_W": 3.0,
    "HL_BANDS": False,         # learn P(high) in 4 bands of their river pct (not 2 halves): some say high only with their top ~35%
    "FOLDER_FOLD": 0.6, "PRIOR_W": 6.0, "FOLD_PRIOR": 0.4,
    "JAM_FRACTION": 0.45, "MAX_MS": 4.0,
    "LOG": 2,                  # 0 = errors only, 1 = summaries, 2 = + one X line per river/showdown hand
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



# ---------------------------------------------------------------------------
# Seesaw equity
# ---------------------------------------------------------------------------
def _pct(srt, x, n):
    """Share of the other n hands (in sorted scores `srt`, x included once) that x beats; ties count half."""
    lo = bisect.bisect_left(srt, x)
    hi = bisect.bisect_right(srt, x)
    return (lo + 0.5 * (hi - lo - 1)) / n


def _band(p):
    return (p > 0.25) + (p > 0.5) + (p > 0.75)


def seesaw_equity(my, board, budget_s, q=(0.15, 0.15, 0.85, 0.85), k=12, max_runouts=400):
    """Expected pot share before the river. Per sampled runout, k random opponent hands; each player
    calls high with a top-half hand (the opponent: with prob b if top half, a if bottom half);
    calls differ -> 0.5, both high -> better hand wins, both low -> worse hand wins."""
    used = set(my) | set(board)
    deck = [c for c in range(52) if c not in used]
    nb = 5 - len(board)
    t_end = time.perf_counter() + budget_s
    tot = 0.0
    runs = 0
    rnd, sample = random.random, random.sample
    while runs < max_runouts:
        s = sample(deck, nb + 2 * k)
        bd = board + s[:nb]
        ms = score7(my + bd)
        os = [score7(s[nb + 2 * i:nb + 2 * i + 2] + bd) for i in range(k)]
        srt = sorted(os + [ms])
        mh = _pct(srt, ms, k) > 0.5
        for o in os:
            oh = rnd() < q[_band(_pct(srt, o, k))]
            if mh != oh or o == ms:
                tot += 0.5
            elif (ms > o) == mh:
                tot += 1.0
        runs += 1
        if runs >= 8 and time.perf_counter() > t_end:
            break
    return tot / (runs * k)


def river_info(my, board):
    """Exact on the final board: our score and pct, every opponent hand as (score, pct), sorted scores."""
    rest = [c for c in range(52) if c not in board]
    combos = [(x, y) for i, x in enumerate(rest) for y in rest[i + 1:]]
    sc = [score7([x, y] + board) for x, y in combos]
    srt = sorted(sc)
    n = len(srt) - 1
    ms = score7(my + board)
    mine = set(my)
    opp = [(s, _pct(srt, s, n)) for (x, y), s in zip(combos, sc) if x not in mine and y not in mine]
    return {"ms": ms, "mp": _pct(srt, ms, n), "opp": opp, "srt": srt, "n": n}


def river_ev(ri, q, aggr=0.0, side=None, bet_narrow=0.0, junk=0.0):
    """side None: (EV of saying high, EV of saying low), in units of half the pot.
    side 'high'/'low' (both said it): our chance to win, against the hands that would have said it."""
    ms = ri["ms"]
    evh = evl = num = den = 0.0
    for s, p in ri["opp"]:
        w = ((1 - junk) * p ** aggr + junk * (1 - p) ** aggr) if aggr else 1.0
        r = 1.0 if ms > s else (0.0 if ms < s else 0.5)   # we win a high showdown
        ph = q[_band(p)]                                    # they say high
        if side is None:
            evh += w * ph * (2 * r - 1)
            evl += w * (1 - ph) * (1 - 2 * r)
        else:
            hi = side == "high"
            wt = w * (ph if hi else 1 - ph)
            if bet_narrow:
                wt *= (p if hi else 1 - p) ** bet_narrow
            num += wt * (r if hi else 1 - r)
            den += wt
    if side is None:
        return evh, evl
    return num / den if den > 0 else 0.5


# preflop seesaw equity per starting hand (x1000), vs a random hand, both calling by the top-half rule
SE_TABLE = (
    "602536532533522528519522514513503514498510500510499511505512502511498509499577545535539531"
    "534527523516521509516505517506516509518508518505520506558549546549543537528534519527518526"
    "517523517525515524520527519537559553549544544535539531537527537526535527539530539531521563"
    "556559553552545551543549541548541546542549542507568564566558563554558551557549557551561552"
    "492575568568566571563567563568559571563483579576581571579570578570579574476585579584581583"
    "581585580477586584588584590587475592585593585481590589490")
_SE = {}
_i = 0
for _hi in range(12, -1, -1):
    for _lo in range(_hi, -1, -1):
        for _s in ((0,) if _hi == _lo else (1, 0)):
            _SE[(_hi, _lo, _s)] = int(SE_TABLE[3 * _i:3 * _i + 3]) / 1000.0 if SE_TABLE.isdigit() else 0.5
            _i += 1


def preflop_se(c1, c2):
    r1, r2 = c1 >> 2, c2 >> 2
    return _SE[(max(r1, r2), min(r1, r2), 1 if (c1 & 3) == (c2 & 3) and r1 != r2 else 0)]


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
        self.hl = [0, 0, 0, 0]  # weak showdowns, weak ones called high, strong showdowns, strong called high
        self.hb = [[0, 0] for _ in range(4)]  # per band of their river pct: [showdowns, called high]
        self.bet_sd = [0, 0]    # showdowns after they bet the flop/turn: [all, with a bottom-half hand]
        self.L = {"n": 0, "net": 0, "sd": 0, "nosd": 0, "riv": 0, "mis": 0, "mis_d": 0, "hh": 0, "hh_d": 0,
                  "ll": 0, "ll_d": 0, "max_ms": 0.0, "min_clock": None}
        self._new_hand(None)

    def _new_hand(self, hand):
        self.hand_id = hand
        self.cache = {}
        self.ri = None
        self.hist = []
        self.bet_here = False
        self.acts = []
        self.hole_s = []
        self.last_bet_street = None
        self.btn = False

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
            oh, board, side = r.get("opp_hole"), r.get("board") or [], r.get("opp_side")
            if r.get("showdown") and oh and len(board) == 5 and side in ("high", "low"):
                b = [parse_card(c) for c in board]
                srt = self.ri["srt"] if self.ri else river_info([], b)["srt"]
                p = _pct(srt, score7([parse_card(c) for c in oh] + b), len(srt) - 1)
                i = 2 if p > 0.5 else 0
                self.hl[i] += 1
                self.hl[i + 1] += side == "high"
                self.hb[_band(p)][0] += 1
                self.hb[_band(p)][1] += side == "high"
                if self._aggr() > 0:
                    self.bet_sd[0] += 1
                    self.bet_sd[1] += p < 0.5
            self._log_hand(r, d)
        except Exception as e:
            self._log("end", e)

    def _ab(self):
        """Their P(high) per band of their river pct (4 values)."""
        w = K["HL_W"]
        if K["HL_BANDS"]:
            return tuple((n1 + (K["B_PRIOR"] if i > 1 else K["A_PRIOR"]) * w) / (n0 + w)
                         for i, (n0, n1) in enumerate(self.hb))
        h = self.hl
        a, b = (h[1] + K["A_PRIOR"] * w) / (h[0] + w), (h[3] + K["B_PRIOR"] * w) / (h[2] + w)
        return (a, a, b, b)

    def _aggr(self):
        """Weight exponent for their river hand: streets (flop, turn) on which they bet or raised."""
        st = {h[0] for h in self.hist if len(h) >= 3 and h[1] == "opp" and h[2] == "raise" and h[0] in ("flop", "turn")}
        return K["AGGR_W"] * len(st)

    def _junk(self):
        return (self.bet_sd[1] + K["JUNK_PRIOR"] * K["JUNK_W"]) / (self.bet_sd[0] + K["JUNK_W"])

    def _river(self, hole, board):
        if self.ri is None:
            self.ri = river_info(hole, board)
        return self.ri

    # ----- high / low ------------------------------------------------------------
    def seesaw(self, state):
        t0 = time.perf_counter()
        side = "high"
        try:
            if state.get("hand") != self.hand_id:
                self._new_hand(state.get("hand"))
            ri = self._river([parse_card(c) for c in state["hole"]], [parse_card(c) for c in state["board"]])
            evh, evl = river_ev(ri, self._ab(), self._aggr(), junk=self._junk())
            side = "high" if evh >= evl else "low"
        except Exception as e:
            self._log("seesaw", e)
        self._time(t0, state)
        return side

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
        if len(board) == 5 and st.get("my_side") in ("high", "low") and st.get("opp_side") in ("high", "low"):
            return self._river_act(st, hole, board, to_call, pot)
        se = self.cache.get(len(board))
        if se is None:
            se = preflop_se(*hole) if not board else seesaw_equity(hole, board, self._budget(st), self._ab())
            self.cache[len(board)] = se
        if not board:
            return self._preflop(st, se, to_call, pot)
        return self._postflop(st, se, to_call, pot)

    def _folder(self):
        return self.bets_n >= 6 and (self.folds_n + K["FOLD_PRIOR"] * K["PRIOR_W"]) / (self.bets_n + K["PRIOR_W"]) > K["FOLDER_FOLD"]

    def _preflop(self, st, se, to_call, pot):
        opp_bet = st.get("opp_street_bet", 0) or 0
        my_raises = sum(1 for h in self.hist if len(h) >= 3 and h[1] == "me" and h[2] == "raise")
        if to_call == 0:  # big blind after a limp
            return ("raise", K["BB_ISO_TO"]) if se >= K["BB_ISO"] else ("check", 0)
        price = to_call / float(pot + to_call)
        if st.get("button") and opp_bet <= 2 and my_raises == 0:
            if se >= K["SB_RAISE_BIG"]:
                return "raise", K["SB_RAISE_BIG_TO"]
            if se >= K["SB_RAISE"] or self._folder():
                return "raise", K["SB_RAISE_TO"]
            return ("call", 0) if se >= K["SB_LIMP"] else ("fold", 0)
        if my_raises >= 1:  # they re-raised us
            if se >= K["JAM_VS_RERAISE"]:
                return "raise", st.get("max_raise", 0)
            return ("call", 0) if se >= max(price + K["PF_MARGIN"], K["CALL_VS_3BET"]) else ("fold", 0)
        if se >= K["THREEBET"]:
            return "raise", 3 * opp_bet
        return ("call", 0) if se >= price + K["PF_MARGIN"] else ("fold", 0)

    def _postflop(self, st, se, to_call, pot):
        if to_call == 0:
            if se >= K["VALUE_BIG"]:
                return "raise", K["BIG_FRAC"] * pot
            if se >= K["VALUE"]:
                return "raise", K["BET_FRAC"] * pot
            fold = (self.folds_n + K["FOLD_PRIOR"] * K["PRIOR_W"]) / (self.bets_n + K["PRIOR_W"])
            if fold >= K["STAB_MIN_FOLD"] and self.rng.random() < K["STAB_FREQ"] * (1.5 if self._folder() else 1.0):
                return "raise", K["STAB_FRAC"] * pot
            return "check", 0
        price = to_call / float(pot + to_call)
        if se >= K["RAISE_VALUE"]:
            return "raise", 3 * (st.get("opp_street_bet", 0) or 0)
        return ("call", 0) if se >= price + K["CALL_MARGIN"] else ("fold", 0)

    def _river_act(self, st, hole, board, to_call, pot):
        mine, theirs = st["my_side"], st["opp_side"]
        self.L["riv_side"] = (mine, theirs)
        if mine != theirs:  # a showdown is a split: calling is free, a fold by them is ours
            if K["MISMATCH_SHOVE"] and "raise" in (st.get("legal") or []):
                return "raise", st.get("max_raise", 0)
            return ("call", 0) if to_call else ("check", 0)
        e = river_ev(self._river(hole, board), self._ab(), self._aggr(), side=mine,
                     bet_narrow=K["R_BET_NARROW"] if to_call else 0.0, junk=self._junk())
        if to_call == 0:
            if e >= K["R_VALUE_BIG"]:
                return "raise", pot
            return ("raise", 0.5 * pot) if e >= K["R_VALUE"] else ("check", 0)
        if e >= 0.9:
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
                if amt >= K["JAM_FRACTION"] * hi:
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
            return 0.003
        hand = st.get("hand") or 0
        if self.deals_est is None:
            self.deals_est = max(hand + 20.0, (clock - 500.0) / 15.0 + hand)
        per = (clock - 300.0) / max(5.0, self.deals_est - hand) / 4.0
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
        ms, os_ = r.get("my_side"), r.get("opp_side")
        if ms in ("high", "low"):
            L["riv"] += 1
            key = "mis" if ms != os_ else ("hh" if ms == "high" else "ll")
            L[key] += 1
            L[key + "_d"] += d
        if K["LOG"] >= 2 and (ms or r.get("showdown")):
            oh, bd = r.get("opp_hole") or [], r.get("board") or []
            pct = "-"
            if self.ri and len(oh) == 2 and len(bd) == 5:
                o = score7([parse_card(c) for c in oh] + [parse_card(c) for c in bd])
                pct = "%.2f" % _pct(self.ri["srt"], o, self.ri["n"])
            code = {"fold": "f", "check": "x", "call": "c", "raise": "r"}
            acts = " ".join("%s:%s" % (st[:2], "".join(("m" if h[1] == "me" else "O") + code.get(h[2], "?")
                            + (str(h[3]) if h[2] == "raise" else "") for h in self.hist if h[0] == st))
                            for st in ("preflop", "flop", "turn", "river") if any(h[0] == st for h in self.hist))
            print("X h%s %s me=%s(%s) opp=%s(pct %s) b=%s side me/opp=%s/%s %s d=%+d" % (
                r.get("hand"), "btn" if self.btn else "bb", "".join(self.hole_s),
                "%.2f" % self.ri["mp"] if self.ri else "-", "".join(oh) or "??", pct, "".join(bd),
                (ms or "-")[:1], (os_ or "-")[:1], acts, d))
        if K["LOG"] >= 1 and L["n"] % 50 == 0:
            q = self._ab()
            a, b = q[0], q[3]
            print("SUM n=%d net=%+d (%.0f bb/100) sd=%+d nosd=%+d river=%d mismatch=%d/%+d high=%d/%+d low=%d/%+d "
                  "opp_high(weak)=%.2f opp_high(strong)=%.2f bands=%s junk_bets=%d/%d bets=%d folds=%d fold_by_street=%s err=%d maxms=%.1f minclock=%s" % (
                      L["n"], L["net"], L["net"] / 2.0 / L["n"] * 100, L["sd"], L["nosd"], L["riv"], L["mis"],
                      L["mis_d"], L["hh"], L["hh_d"], L["ll"], L["ll_d"], a, b, "/".join("%d:%d" % (x[1], x[0]) for x in self.hb), self.bet_sd[1], self.bet_sd[0], self.bets_n, self.folds_n,
                      " ".join("%s=%d/%d" % (k[:2], v[0], v[1]) for k, v in self.fold_by.items()),
                      self.errors, L["max_ms"], L["min_clock"]))
