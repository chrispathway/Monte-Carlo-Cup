"""ETHedgehogs Bazaar baseline transcribed from the live bot supplied in chat."""

import random
import time

try:
    import mcc
except Exception:
    mcc = None

K = {
    "PICK_PRIOR_ZERO": 0.40, "PICK_PRIOR_BEST": 0.45, "PICK_PRIOR_W": 3.0,
    "DENIAL_W": 1.0,
    "SB_RAISE_BIG": 0.62, "SB_RAISE_BIG_TO": 7,
    "SB_RAISE": 0.52, "SB_RAISE_TO": 5, "SB_LIMP": 0.42,
    "BB_ISO": 0.58, "BB_ISO_TO": 8, "THREEBET": 0.68, "JAM_VS_RERAISE": 0.70,
    "PF_CALL_MARGIN": [(6, 0.06), (12, 0.10), (30, 0.14), (999, 0.16)],
    "VALUE_BIG": 0.80, "VALUE": 0.62, "RAISE_VALUE": 0.85,
    "CBET_FREQ": 0.5, "CBET_SIZE": 0.33,
    "RIVER_BLUFF_FREQ": 0.35, "RIVER_BLUFF_MAX_EQ": 0.25, "RIVER_BLUFF_SIZE": 0.7,
    "MIN_FOLD_TO_BLUFF": 0.45,
    "CALL_MARGIN": [(0.40, 0.04), (0.75, 0.08), (1.20, 0.12), (999.0, 0.18)],
    "VS_RAISE_EXTRA": 0.05, "JAM_FRACTION": 0.45,
    "PRIOR_W": 6.0, "FOLD_PRIOR": 0.40, "AGG_PRIOR": 0.20,
    "STATION_FOLD": 0.20, "FOLDER_FOLD": 0.65, "MANIAC_AGG": 0.45, "MIN_OBS": 6,
}

RANKS = "23456789TJQKA"
SUITS = "cdhs"


def parse_card(c):
    s = str(c).strip()
    r, u = s[:-1], s[-1].lower()
    if r == "10":
        r = "T"
    return 4 * RANKS.index(r.upper()) + SUITS.index(u)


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
        if _m & 0x100F == 0x100F:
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


def equity(my, board, opp_known, dead, budget_s, max_sims=800, min_sims=24):
    used = set(my)
    used.update(board)
    used.update(opp_known)
    used.update(dead)
    deck = [c for c in range(52) if c not in used]
    need_o = 2 - len(opp_known)
    need_b = 5 - len(board)
    if need_b == 0:
        mine = score7(my + board)
        if need_o == 1:
            w = t = 0
            base = opp_known + board
            for x in deck:
                o = score7(base + [x])
                if mine > o:
                    w += 1
                elif mine == o:
                    t += 1
            return (w + 0.5 * t) / max(1, len(deck))
    k = need_o + need_b
    sample = random.sample
    t_end = time.perf_counter() + budget_s
    w = t = n = 0
    while n < max_sims:
        s = sample(deck, k)
        b = board + s[need_o:] if need_b else board
        a = score7(my + b) if need_b else mine
        o = score7(opp_known + s[:need_o] + b)
        if a > o:
            w += 1
        elif a == o:
            t += 1
        n += 1
        if n >= min_sims and (n & 7) == 0 and time.perf_counter() > t_end:
            break
    return (w + 0.5 * t) / max(1, n)


_PS_CACHE = {}


def preflop_strength(a, b):
    key = (a, b) if a <= b else (b, a)
    v = _PS_CACHE.get(key)
    if v is None:
        if mcc is not None:
            v = float(mcc.preflop_strength([key[0], key[1]]))
        else:
            ra, rb = RANKS.index(key[0][0]), RANKS.index(key[1][0])
            v = 0.32 + 0.016 * (ra + rb) + (0.18 if ra == rb else 0) + (0.03 if key[0][1] == key[1][1] else 0)
        _PS_CACHE[key] = v
    return v


ALL_CARDS = [r + s for r in RANKS for s in SUITS]
_AVG_CACHE = {}


def avg_strength(card):
    v = _AVG_CACHE.get(card)
    if v is None:
        vals = [preflop_strength(card, x) for x in ALL_CARDS if x != card]
        v = sum(vals) / len(vals)
        _AVG_CACHE[card] = v
    return v


def margin_for(table, x):
    for limit, m in table:
        if x <= limit:
            return m
    return table[-1][1]


class Bot:
    def __init__(self):
        self.rng = random.Random()
        self.hand_id = None
        self.cur_opp_pick = None
        self.cur_hist = []
        self.cur_market = []
        self.eq_cache = {}
        self.deals_est = None
        self.picks_recorded = set()
        self.bets_n = 0
        self.folds_n = 0
        self.opp_actions = 0
        self.opp_raises = 0
        self.pk_n = 0
        self.pk_zero = 0
        self.pk_best = 0
        self.errors = 0

    def on_match_start(self, info):
        pass

    def on_hand_start(self, hand):
        try:
            self._new_hand(hand.get("hand"))
            self.cur_market = list(hand.get("market") or [])
        except Exception:
            pass

    def on_hand_end(self, result):
        try:
            for h in self.cur_hist:
                if len(h) >= 3 and h[1] == "opp" and h[2] in ("fold", "check", "call", "raise"):
                    self.opp_actions += 1
                    if h[2] == "raise":
                        self.opp_raises += 1
            if not result.get("showdown") and (result.get("delta") or 0) > 0:
                self.folds_n += 1
            op = result.get("opp_pick", self.cur_opp_pick)
            self._record_pick(result.get("hand", self.hand_id), self.cur_market, op, result.get("clash"))
        except Exception:
            pass
        self.cur_hist = []

    def pick(self, state):
        try:
            return self._pick(state)
        except Exception as e:
            self._log("pick", e)
            return 0

    def _pick(self, state):
        hole = state.get("hole") or []
        market = list(state.get("market") or [])
        self.cur_market = market
        if state.get("hand") is not None and state.get("hand") != self.hand_id:
            self._new_hand(state.get("hand"))
            self.cur_market = market
        if len(market) != 3 or not hole:
            return 0
        h = hole[0]
        s = [preflop_strength(h, m) for m in market]
        o = [avg_strength(m) for m in market]
        clash_val = avg_strength(h)
        best = max(range(3), key=lambda j: o[j])
        p = self._opp_pick_probs(best)
        vals = []
        for i in range(3):
            po = sum(p[j] for j in range(3) if j != i)
            opp_str = sum(p[j] * o[j] for j in range(3) if j != i) / po if po > 0 else 0.5
            v = p[i] * clash_val + (1 - p[i]) * (s[i] - K["DENIAL_W"] * (opp_str - 0.5))
            vals.append(v)
        return int(max(range(3), key=lambda i: vals[i]))

    def _opp_pick_probs(self, best):
        w = K["PICK_PRIOR_W"]
        a = (self.pk_zero + K["PICK_PRIOR_ZERO"] * w) / (self.pk_n + w)
        b = (self.pk_best + K["PICK_PRIOR_BEST"] * w) / (self.pk_n + w)
        rest = max(0.05, 1.0 - a - b)
        p = [rest / 3.0] * 3
        p[0] += a
        p[best] += b
        tot = sum(p)
        return [x / tot for x in p]

    def _record_pick(self, hand, market, opp_pick, clash):
        if hand in self.picks_recorded or not market or len(market) != 3:
            return
        if not isinstance(opp_pick, int) or not 0 <= opp_pick <= 2:
            return
        self.picks_recorded.add(hand)
        o = [avg_strength(m) for m in market]
        best = max(range(3), key=lambda j: o[j])
        if best == 0:
            return
        self.pk_n += 1
        if opp_pick == 0:
            self.pk_zero += 1
        elif opp_pick == best:
            self.pk_best += 1

    def act(self, state):
        try:
            kind, amount = self._decide(state)
        except Exception as e:
            self._log("act", e)
            kind, amount = "check", 0
        try:
            return self._legal(state, kind, amount)
        except Exception as e:
            self._log("legal", e)
            legal = state.get("legal") or []
            return {"action": "check"} if "check" in legal else {"action": "fold"}

    def _decide(self, st):
        hand = st.get("hand")
        if hand != self.hand_id:
            self._new_hand(hand)
        self.cur_hist = list(st.get("history") or [])
        hole_s = list(st.get("hole") or [])
        board_s = list(st.get("board") or [])
        market_s = list(st.get("market") or [])
        if market_s:
            self.cur_market = market_s
        hole = [parse_card(c) for c in hole_s]
        board = [parse_card(c) for c in board_s]
        market = [parse_card(c) for c in market_s]
        opp_known, dead = [], []
        opp_pick, clash = st.get("opp_pick"), bool(st.get("clash", False))
        self.cur_opp_pick = opp_pick
        if len(market) == 3:
            if not clash and isinstance(opp_pick, int) and 0 <= opp_pick <= 2 and market[opp_pick] not in hole:
                opp_known = [market[opp_pick]]
            dead = [c for c in market if c not in hole and c not in opp_known]
        street = st.get("street") or {0: "preflop", 3: "flop", 4: "turn", 5: "river"}.get(len(board), "river")

        key = (hand, len(board))
        e = self.eq_cache.get(key)
        if e is None:
            e = equity(hole, board, opp_known, dead, self._budget(st), min_sims=self._min_sims(st))
            self.eq_cache[key] = e

        ctx = {
            "opp_known": opp_known,
            "board_ranks": {c >> 2 for c in board},
            "street": street,
        }
        if street == "preflop":
            kind, amount = self._preflop(st, e)
        else:
            kind, amount = self._postflop(st, e, ctx)
        if kind == "raise":
            self.bets_n += 1
        return kind, amount

    def _stats(self):
        w = K["PRIOR_W"]
        fold = (self.folds_n + K["FOLD_PRIOR"] * w) / (self.bets_n + w)
        agg = (self.opp_raises + K["AGG_PRIOR"] * w) / (self.opp_actions + w)
        enough = self.bets_n >= K["MIN_OBS"]
        return {
            "fold": fold,
            "agg": agg,
            "station": enough and fold < K["STATION_FOLD"],
            "folder": enough and fold > K["FOLDER_FOLD"],
            "maniac": self.opp_actions >= 10 and agg > K["MANIAC_AGG"],
        }

    def _street_actions(self, st, street):
        return [h for h in (st.get("history") or []) if len(h) >= 3 and h[0] == street]

    def _preflop(self, st, e):
        to_call = st.get("to_call", 0) or 0
        pot = st.get("pot", 0) or 0
        opp_bet = st.get("opp_street_bet", 0) or 0
        acts = self._street_actions(st, "preflop")
        my_raises = sum(1 for h in acts if h[1] == "me" and h[2] == "raise")
        S = self._stats()

        if to_call == 0:
            if e >= K["BB_ISO"] or (S["folder"] and e >= 0.40):
                return "raise", K["BB_ISO_TO"]
            return "check", 0

        price = to_call / float(pot + to_call)
        if opp_bet <= 2 and my_raises == 0 and st.get("button"):
            if S["folder"]:
                return "raise", K["SB_RAISE_TO"] if e >= K["SB_RAISE"] else 4
            if e >= K["SB_RAISE_BIG"]:
                return "raise", K["SB_RAISE_BIG_TO"]
            if e >= K["SB_RAISE"]:
                return "raise", K["SB_RAISE_TO"]
            if e >= K["SB_LIMP"]:
                return "call", 0
            return "fold", 0

        if my_raises >= 1:
            if e >= K["JAM_VS_RERAISE"]:
                return "raise", st.get("max_raise", 0)
            if e >= price + 0.08:
                return "call", 0
            return "fold", 0

        if e >= K["THREEBET"]:
            return "raise", 3 * opp_bet
        m = margin_for(K["PF_CALL_MARGIN"], opp_bet)
        if S["maniac"]:
            m -= 0.05
        if e >= price + m:
            return "call", 0
        return "fold", 0

    def _postflop(self, st, e, ctx):
        street = ctx["street"]
        to_call = st.get("to_call", 0) or 0
        pot = st.get("pot", 0) or 0
        opp_bet = st.get("opp_street_bet", 0) or 0
        my_stack = st.get("my_stack", 0) or 0
        S = self._stats()
        acts = self._street_actions(st, street)
        opp_vis_pairs = any((c >> 2) in ctx["board_ranks"] for c in ctx["opp_known"])

        if to_call == 0:
            value = K["VALUE"] - (0.05 if S["station"] else 0.0)
            frac = None
            if e >= K["VALUE_BIG"]:
                frac = 1.0 if street == "river" else 0.75
            elif e >= value:
                frac = 0.5 if street == "river" else 0.55
            if frac is not None:
                if S["station"]:
                    frac *= 1.3
                return "raise", opp_bet + frac * pot
            if S["station"] or opp_vis_pairs or S["maniac"]:
                return "check", 0
            pf = self._street_actions(st, "preflop")
            pf_raises = [h for h in pf if h[2] == "raise"]
            we_aggressor = bool(pf_raises) and pf_raises[-1][1] == "me"
            freq_boost = 1.5 if S["folder"] else 1.0
            if street == "flop" and we_aggressor and self.rng.random() < K["CBET_FREQ"] * freq_boost:
                return "raise", K["CBET_SIZE"] * pot
            opp_checked = any(h[1] == "opp" and h[2] == "check" for h in acts)
            if (street == "river" and st.get("button") and opp_checked
                    and e < K["RIVER_BLUFF_MAX_EQ"] and S["fold"] >= K["MIN_FOLD_TO_BLUFF"]
                    and self.rng.random() < K["RIVER_BLUFF_FREQ"] * freq_boost):
                return "raise", K["RIVER_BLUFF_SIZE"] * pot
            return "check", 0

        price = to_call / float(pot + to_call)
        ratio = to_call / float(max(1, pot - to_call))
        m = margin_for(K["CALL_MARGIN"], ratio)
        we_bet_this_street = any(h[1] == "me" and h[2] == "raise" for h in acts)
        if we_bet_this_street:
            m += K["VS_RAISE_EXTRA"]
        if street == "river" and ratio <= 0.4:
            m = 0.0
        if S["maniac"]:
            m -= 0.05
        if to_call >= 0.5 * my_stack and e < 0.72 and not S["maniac"]:
            m += 0.06
        if e >= K["RAISE_VALUE"]:
            return "raise", 3 * opp_bet
        if e >= price + m:
            return "call", 0
        return "fold", 0

    def _legal(self, st, kind, amount):
        legal = st.get("legal") or []
        if kind == "raise":
            if "raise" in legal and "min_raise" in st and "max_raise" in st:
                lo, hi = int(st["min_raise"]), int(st["max_raise"])
                amt = int(round(amount or 0))
                if amt >= K["JAM_FRACTION"] * hi:
                    amt = hi
                amt = max(lo, min(hi, amt))
                return {"action": "raise", "amount": amt}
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
        remaining = max(5.0, self.deals_est - hand)
        per_decision_ms = (clock - 200.0) / remaining / 3.0
        return max(0.0003, min(0.006, per_decision_ms / 1000.0))

    def _min_sims(self, st):
        clock = st.get("clock_ms")
        if isinstance(clock, (int, float)) and clock < 60:
            return 8
        return 24

    def _new_hand(self, hand):
        self.hand_id = hand
        self.cur_opp_pick = None
        self.eq_cache = {}
        self.cur_hist = []

    def _log(self, where, err):
        self.errors += 1
        if self.errors <= 5:
            print("ERR %s: %r" % (where, err))
