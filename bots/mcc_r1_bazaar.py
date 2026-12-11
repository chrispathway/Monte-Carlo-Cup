"""ETHedgehogs bot for MCC round 1: Bazaar.

Heads-up no-limit hold'em, 100 chips (50 bb) per hand. You are dealt one private card and
pick a second from three open market cards. Without a clash, each player knows one of the
other's two hole cards.

Paste this whole file into the MCC editor. It needs only the standard library and `mcc`.

How it plays (see NOTES_MCC.md):
- pick(): takes the market card with the best expected strength. It accounts for clashes
  (both pick the same card) and for the card it leaves the opponent, and learns during the
  half which index the opponent tends to pick.
- act(): computes equity with its own fast evaluator against the opponent's KNOWN market
  card plus one unknown card. On the river this is exact. The unused market cards are removed
  from the deck. The Monte Carlo is time-boxed from the time bank (about 15 ms per deal).
- Strategy:
  - raise-or-fold preflop;
  - value-bet big, because callers call too wide;
  - size-aware calling: big bets are honest, small river bets are bluff-heavy;
  - bluff only opponents who actually fold, and never into a visible card that pairs the board;
  - per-opponent stats within a half (station, folder, maniac).
- Every answer passes through a legality funnel, and exceptions never escape act or pick.
"""

import random
import time

try:
    import mcc
except Exception:  # local testing without the platform package
    mcc = None

# ---------------------------------------------------------------------------
# Constants: tune here (one change at a time, test against our live version)
# ---------------------------------------------------------------------------
K = {
    # pick: priors on how opponents pick (the starter has no pick(), so it always picks 0)
    "PICK_PRIOR_ZERO": 0.40,
    "PICK_PRIOR_BEST": 0.45,
    "PICK_PRIOR_W": 3.0,
    "DENIAL_W": 1.0,           # weight of "the card we leave to the opponent"
    # preflop thresholds: equity vs the opponent's known card + a random card
    "SB_RAISE_BIG": 0.62, "SB_RAISE_BIG_TO": 7,
    "SB_RAISE": 0.52, "SB_RAISE_TO": 5,
    "SB_LIMP": 0.42,
    "BB_ISO": 0.58, "BB_ISO_TO": 8,
    "THREEBET": 0.68,
    "JAM_VS_RERAISE": 0.70,
    "CALL_VS_3BET": 0.66,      # we raised, they re-raised: call only with this (respect re-raises)
    "LIMP_CALL_MARGIN": 0.20,  # we limped, they raised: raise-or-fold, so mostly fold
    "PF_CALL_MARGIN": [(6, 0.06), (12, 0.10), (30, 0.14), (999, 0.16)],  # (raise-to <=, margin)
    # postflop
    "VALUE_BIG": 0.80, "VALUE": 0.62, "RAISE_VALUE": 0.85,
    "CBET_FREQ": 0.5, "CBET_SIZE": 0.33,
    "RIVER_BLUFF_FREQ": 0.35, "RIVER_BLUFF_MAX_EQ": 0.25, "RIVER_BLUFF_SIZE": 0.7,
    "MIN_FOLD_TO_BLUFF": 0.45,
    "CALL_MARGIN": [(0.40, 0.04), (0.75, 0.08), (1.20, 0.12), (999.0, 0.18)],  # (bet/pot <=, margin)
    "VS_RAISE_EXTRA": 0.05,
    "JAM_FRACTION": 0.45,      # a raise-to above this share of our chips becomes all-in
    # opponent stats (shrunk to priors)
    "PRIOR_W": 6.0, "FOLD_PRIOR": 0.40, "AGG_PRIOR": 0.20,
    "STATION_FOLD": 0.20, "FOLDER_FOLD": 0.65, "MANIAC_AGG": 0.60, "MIN_OBS": 6,
    # range narrowing when facing a postflop bet: opponent's hand must use its hole cards
    # (level 1), or be second pair or better / two-category jump (level 2: barrels, raises)
    "NARROW": True, "NARROW_MIX": {"flop": 0.45, "turn": 0.65, "river": 0.75}, "NARROW_L2_ADD": 0.10,
    "BLUFF_PRIOR": 0.20, "BLUFF_PRIOR_W": 5.0,  # learned: how often their postflop bets were air at showdown
    "CALL_MARGIN_N": [(0.40, 0.00), (0.75, 0.02), (1.20, 0.04), (999.0, 0.06)],
    # v5: once they have called/raised a postflop bet, our own bets also use the narrowed range
    "NARROW_BET": True, "VALUE_N": 0.55, "VALUE_BIG_N": 0.72,
    # logging: 0 = errors only, 1 = summaries, 2 = summaries + one line per hand
    "LOG": 2, "LOG_SUMMARY_EVERY": 50,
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
# Hand evaluator: best five of seven, bigger score = better hand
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


def _board_info(board):
    if len(board) < 3:
        return -1, 0
    bcat = score7(board) >> 20
    rs = sorted({c >> 2 for c in board}, reverse=True)
    return bcat, (rs[1] if len(rs) > 1 else rs[0])


def _opp_ok(sc, bcat, btop2, level):
    """Would a value-betting opponent hold this hand (score `sc` on the current board)?"""
    cat = sc >> 20
    if cat <= bcat:
        return False
    if level <= 1 or cat >= bcat + 2 or cat >= 3:
        return True
    if cat == 1:
        return ((sc >> 16) & 15) >= btop2
    return True


def equity(my, board, opp_known, dead, budget_s, max_sims=800, min_sims=24, narrow=0, mix=0.0):
    """P(win) + P(tie)/2 for `my` vs an opponent holding `opp_known` + unknown card(s).
    narrow>0: blend (weight `mix`) with equity vs only the hands that connect with the board."""
    if narrow and len(board) >= 3:
        bcat, btop2 = _board_info(board)
    else:
        narrow = 0
        bcat = btop2 = 0
    used = set(my)
    used.update(board)
    used.update(opp_known)
    used.update(dead)
    deck = [c for c in range(52) if c not in used]
    need_o = 2 - len(opp_known)
    need_b = 5 - len(board)
    if need_b == 0:
        mine = score7(my + board)
        if need_o == 1:  # exact over the opponent's unknown card
            w = t = wr = tr = nr = 0
            base = opp_known + board
            for x in deck:
                o = score7(base + [x])
                r = 1.0 if mine > o else (0.5 if mine == o else 0.0)
                if r == 1.0:
                    w += 1
                elif r == 0.5:
                    t += 1
                if narrow and _opp_ok(o, bcat, btop2, narrow):
                    nr += 1
                    wr += r
            e_all = (w + 0.5 * t) / max(1, len(deck))
            if narrow and nr >= 3:
                return mix * wr / nr + (1 - mix) * e_all
            return e_all
    k = need_o + need_b
    sample = random.sample
    t_end = time.perf_counter() + budget_s
    w = t = n = 0
    wr = nr = 0.0
    while n < max_sims:
        s = sample(deck, k)
        oh = opp_known + s[:need_o]
        b = board + s[need_o:] if need_b else board
        a = score7(my + b) if need_b else mine
        o = score7(oh + b)
        r = 1.0 if a > o else (0.5 if a == o else 0.0)
        if r == 1.0:
            w += 1
        elif r == 0.5:
            t += 1
        if narrow and _opp_ok(score7(oh + board) if need_b else o, bcat, btop2, narrow):
            nr += 1
            wr += r
        n += 1
        if n >= min_sims and (n & 7) == 0 and time.perf_counter() > t_end:
            break
    e_all = (w + 0.5 * t) / max(1, n)
    if narrow and nr >= 8:
        return mix * wr / nr + (1 - mix) * e_all
    return e_all


# ---------------------------------------------------------------------------
# Preflop strength helpers (mcc table lookups, cached)
# ---------------------------------------------------------------------------
_PS_CACHE = {}


def preflop_strength(a, b):
    key = (a, b) if a <= b else (b, a)
    v = _PS_CACHE.get(key)
    if v is None:
        if mcc is not None:
            v = float(mcc.preflop_strength([key[0], key[1]]))
        else:  # crude local stand-in
            ra, rb = RANKS.index(key[0][0]), RANKS.index(key[1][0])
            v = 0.32 + 0.016 * (ra + rb) + (0.18 if ra == rb else 0) + (0.03 if key[0][1] == key[1][1] else 0)
        _PS_CACHE[key] = v
    return v


ALL_CARDS = [r + s for r in RANKS for s in SUITS]
_AVG_CACHE = {}


def avg_strength(card):
    """Mean preflop strength of a hand that contains `card` (second card random)."""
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


# ---------------------------------------------------------------------------
# The bot
# ---------------------------------------------------------------------------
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
        # opponent stats (this half only)
        self.bets_n = 0        # times we bet/raised (chances for them to fold)
        self.folds_n = 0       # times they folded
        self.opp_actions = 0
        self.opp_raises = 0
        self.pk_n = 0
        self.pk_zero = 0
        self.pk_best = 0
        self.sd_bets = 0       # showdowns where the opponent bet postflop
        self.sd_air = 0        # ... with a hand that did not use its hole cards
        self.errors = 0
        # logging state
        self.hl = {"acts": [], "hist": []}
        self._last_e = None
        self.L = {"n": 0, "net": 0, "btn": 0, "bb": 0, "sd": 0, "sd_n": 0, "nosd": 0,
                  "vpip": 0, "pfr": 0, "faced": 0, "folded": 0, "clash": 0,
                  "my_pk": [0, 0, 0], "op_pk": [0, 0, 0], "max_ms": 0.0, "min_clock": None}

    # ----- optional hooks ---------------------------------------------------
    def on_match_start(self, info):
        pass

    def on_hand_start(self, hand):
        try:
            self._new_hand(hand.get("hand"))
            self.cur_market = list(hand.get("market") or [])
            self.hl["button"] = hand.get("button")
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
                self.folds_n += 1  # they folded to our bet or raise
            try:
                self._learn_bluffs(result)
            except Exception:
                pass
            op = result.get("opp_pick", self.cur_opp_pick)
            self._record_pick(result.get("hand", self.hand_id), self.cur_market, op, result.get("clash"))
        except Exception:
            pass
        try:
            self._log_hand(result)
        except Exception as e:
            self._log("loghand", e)
        self.cur_hist = []

    # ----- market pick ------------------------------------------------------
    def pick(self, state):
        t0 = time.perf_counter()
        try:
            choice = self._pick(state)
        except Exception as e:
            self._log("pick", e)
            choice = 0
        try:
            self.hl["pick"] = choice
            self.hl["hole1"] = (state.get("hole") or ["?"])[0]
            self.hl["market"] = list(state.get("market") or [])
            self.hl["button"] = state.get("button")
            self._time(t0, state)
        except Exception:
            pass
        return choice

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
        choice = max(range(3), key=lambda i: vals[i])
        return int(choice)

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
            return  # can't tell "always 0" from "best" here
        self.pk_n += 1
        if opp_pick == 0:
            self.pk_zero += 1
        elif opp_pick == best:
            self.pk_best += 1

    # ----- betting ------------------------------------------------------------
    def act(self, state):
        t0 = time.perf_counter()
        self._last_e = None
        self._narrowed = 0
        try:
            kind, amount = self._decide(state)
        except Exception as e:
            self._log("act", e)
            kind, amount = "check", 0
        try:
            out = self._legal(state, kind, amount)
        except Exception as e:
            self._log("legal", e)
            legal = state.get("legal") or []
            out = {"action": "check"} if "check" in legal else {"action": "fold"}
        try:
            self._record_act(state, out)
            self._time(t0, state)
        except Exception:
            pass
        return out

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

        level = self._narrow_level(st, street, board)
        key = (hand, len(board), level)
        e = self.eq_cache.get(key)
        if e is None:
            e = equity(hole, board, opp_known, dead, self._budget(st), min_sims=self._min_sims(st),
                       narrow=level, mix=self._narrow_mix(street, level))
            self.eq_cache[key] = e
        self._narrowed = level
        self._last_e = e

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

    def _narrow_mix(self, street, level):
        if not level:
            return 0.0
        mix = K["NARROW_MIX"].get(street, 0.6) + (K["NARROW_L2_ADD"] if level >= 2 else 0.0)
        w = K["BLUFF_PRIOR_W"]
        bluff = (self.sd_air + K["BLUFF_PRIOR"] * w) / (self.sd_bets + w)
        scale = max(0.0, min(1.0, (0.5 - bluff) / 0.3))  # 0.2 -> full narrowing, 0.5+ -> none
        return mix * scale

    def _learn_bluffs(self, result):
        """At showdown: did the opponent bet postflop with a hand that did not use its hole cards?"""
        opp_hole = result.get("opp_hole") or []
        board_s = result.get("board") or []
        if len(opp_hole) != 2 or len(board_s) < 3:
            return
        hist = list(self.cur_hist) + ([[self.hl["last"][0], "me", self.hl["last"][1], 0]] if self.hl.get("last") else [])
        nb = {"flop": 3, "turn": 4, "river": 5}
        bet_streets = [h[0] for h in hist if len(h) >= 3 and h[1] == "opp" and h[2] == "raise" and h[0] in nb]
        if not bet_streets:
            return
        oh = [parse_card(c) for c in opp_hole]
        board = [parse_card(c) for c in board_s]
        last = bet_streets[-1]
        b = board[:nb[last]]
        bcat, btop2 = _board_info(b)
        self.sd_bets += 1
        if not _opp_ok(score7(oh + b), bcat, btop2, 1):
            self.sd_air += 1

    def _narrow_level(self, st, street, board):
        if not K["NARROW"] or street == "preflop" or len(board) < 3:
            return 0
        S = self._stats()
        if S["maniac"]:
            return 0
        hist = [h for h in (st.get("history") or []) if len(h) >= 3 and h[0] != "preflop"]
        if not (st.get("to_call") or 0):  # our betting decision
            if not K["NARROW_BET"] or S["station"]:
                return 0
            commit = {h[0] for h in hist if h[1] == "opp" and h[2] in ("call", "raise")}
            if not commit:
                return 0
            opp_raised = any(h[1] == "opp" and h[2] == "raise" for h in hist)
            return 2 if (len(commit) >= 2 or opp_raised) else 1
        opp_streets = {h[0] for h in hist if h[1] == "opp" and h[2] == "raise"}
        we_bet_here = any(h[0] == street and h[1] == "me" and h[2] == "raise" for h in hist)
        if len(opp_streets) >= 2 or we_bet_here:
            return 2
        return 1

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

        if to_call == 0:  # big blind facing a limp
            if e >= K["BB_ISO"] or (S["folder"] and e >= 0.40):
                return "raise", K["BB_ISO_TO"]
            return "check", 0

        price = to_call / float(pot + to_call)
        if opp_bet <= 2 and my_raises == 0 and st.get("button"):  # button, first decision
            if S["folder"]:
                return "raise", K["SB_RAISE_TO"] if e >= K["SB_RAISE"] else 4
            if e >= K["SB_RAISE_BIG"]:
                return "raise", K["SB_RAISE_BIG_TO"]
            if e >= K["SB_RAISE"]:
                return "raise", K["SB_RAISE_TO"]
            if e >= K["SB_LIMP"]:
                return "call", 0
            return "fold", 0

        if my_raises >= 1:  # we raised and they re-raised
            if e >= K["JAM_VS_RERAISE"]:
                return "raise", st.get("max_raise", 0)
            need = price + 0.08 if S["maniac"] else max(price + 0.08, K["CALL_VS_3BET"])
            if e >= need:
                return "call", 0
            return "fold", 0

        # facing a first raise
        if e >= K["THREEBET"]:
            return "raise", 3 * opp_bet
        m = margin_for(K["PF_CALL_MARGIN"], opp_bet)
        we_limped = st.get("button") and any(h[1] == "me" and h[2] == "call" for h in acts)
        if we_limped and not S["maniac"]:
            m = max(m, K["LIMP_CALL_MARGIN"])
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
            nb = getattr(self, "_narrowed", 0)
            value = (K["VALUE_N"] if nb else K["VALUE"]) - (0.05 if S["station"] else 0.0)
            frac = None
            if e >= (K["VALUE_BIG_N"] if nb else K["VALUE_BIG"]):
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

        # facing a bet or raise
        price = to_call / float(pot + to_call)
        ratio = to_call / float(max(1, pot - to_call))
        narrowed = getattr(self, "_narrowed", 0)
        m = margin_for(K["CALL_MARGIN_N"] if narrowed else K["CALL_MARGIN"], ratio)
        we_bet_this_street = any(h[1] == "me" and h[2] == "raise" for h in acts)
        if we_bet_this_street and not narrowed:
            m += K["VS_RAISE_EXTRA"]
        if street == "river" and ratio <= 0.4:
            m = 0.0  # small river bets are bluff-heavy: call wider
        if S["maniac"]:
            m -= 0.05
        if to_call >= 0.5 * my_stack and e < 0.72 and not S["maniac"] and not narrowed:
            m += 0.06  # stack-off guard against big bets and raises
        if e >= K["RAISE_VALUE"]:
            return "raise", 3 * opp_bet
        if e >= price + m:
            return "call", 0
        return "fold", 0

    # ----- legality funnel, timing, misc -------------------------------------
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
        self.hl = {"hand": hand, "acts": [], "hist": []}
        self.hand_id = hand
        self.cur_opp_pick = None
        self.eq_cache = {}
        self.cur_hist = []

    def _log(self, where, err):
        self.errors += 1
        if self.errors <= 5:
            print("ERR %s: %r" % (where, err))

    # ----- logging (copy the Bot log to analyse; never affects play) ---------
    def _time(self, t0, st):
        ms = (time.perf_counter() - t0) * 1000.0
        if ms > self.L["max_ms"]:
            self.L["max_ms"] = ms
        c = st.get("clock_ms")
        if isinstance(c, (int, float)) and (self.L["min_clock"] is None or c < self.L["min_clock"]):
            self.L["min_clock"] = c

    def _record_act(self, st, out):
        hl = self.hl
        hl["hole"] = list(st.get("hole") or [])
        hl["hist"] = list(st.get("history") or [])
        hl["button"] = st.get("button")
        hl["opp_pick"] = st.get("opp_pick")
        hl["clash"] = bool(st.get("clash", False))
        if st.get("market"):
            hl["market"] = list(st.get("market"))
        to_call = st.get("to_call", 0) or 0
        pot = st.get("pot", 0) or 0
        street = st.get("street") or "?"
        a = out.get("action")
        hl.setdefault("acts", []).append((street, a, out.get("amount"), self._last_e, to_call, pot))
        hl["last"] = (street, a, out.get("amount"))

    def _hist_str(self):
        hl = self.hl
        hist = list(hl.get("hist") or [])
        last = hl.get("last")
        if last:
            hist.append([last[0], "me", last[1], last[2] or 0])
        code = {"fold": "f", "check": "x", "call": "c", "raise": "r"}
        parts, cur = [], None
        for h in hist:
            if len(h) < 3:
                continue
            st = str(h[0])[:1]
            if st != cur:
                parts.append(st + ":")
                cur = st
            c = code.get(h[2], str(h[2])[:1])
            if h[1] == "me":
                c = c.upper()
            if h[2] == "raise" and len(h) > 3:
                c += str(h[3])
            parts[-1] += c + " "
        return "|".join(p.strip() for p in parts)

    def _log_hand(self, result):
        hl, L = self.hl, self.L
        d = result.get("delta") or 0
        sd = bool(result.get("showdown"))
        btn = hl.get("button")
        L["n"] += 1
        L["net"] += d
        L["btn" if btn else "bb"] += d
        if sd:
            L["sd"] += d
            L["sd_n"] += 1
        else:
            L["nosd"] += d
        acts = hl.get("acts", [])
        pf = [a for a in acts if a[0] == "preflop"]
        if any(a[1] in ("call", "raise") for a in pf):
            L["vpip"] += 1
        if any(a[1] == "raise" for a in pf):
            L["pfr"] += 1
        for a in acts:
            if a[0] != "preflop" and a[4] > 0:
                L["faced"] += 1
                if a[1] == "fold":
                    L["folded"] += 1
        pk, op = hl.get("pick"), hl.get("opp_pick")
        if isinstance(pk, int) and 0 <= pk <= 2:
            L["my_pk"][pk] += 1
        if isinstance(op, int) and 0 <= op <= 2:
            L["op_pk"][op] += 1
        if hl.get("clash"):
            L["clash"] += 1
        if K["LOG"] >= 2:
            dec = " ".join(
                "%s%s%s@%s%s" % (a[0][:1], {"fold": "F", "check": "X", "call": "C", "raise": "R"}.get(a[1], "?"),
                                 a[2] if a[1] == "raise" else "",
                                 ("%.2f" % a[3]) if a[3] is not None else "-",
                                 ("/p%.2f" % (a[4] / float(a[5] + a[4]))) if a[4] else "")
                for a in acts)
            opp_hole = result.get("opp_hole") or []
            board = result.get("board") or []
            print("H%s %s %s mk=%s pk=%s/%s%s | %s | %s | d=%+d %s%s%s" % (
                hl.get("hand", result.get("hand")), "BTN" if btn else "BB",
                "".join(hl.get("hole") or [hl.get("hole1", "?")]),
                "".join(hl.get("market") or []), pk, op, " CLASH" if hl.get("clash") else "",
                self._hist_str(), dec, d, "SD" if sd else "nosd",
                (" opp=" + "".join(opp_hole)) if opp_hole else "",
                (" b=" + "".join(board)) if board else ""))
        if K["LOG"] >= 1 and L["n"] % K["LOG_SUMMARY_EVERY"] == 0:
            self._log_summary()

    def _log_summary(self):
        L = self.L
        n = max(1, L["n"])
        st = self._stats()
        print("SUM n=%d net=%+d (%.0f bb/100) btn=%+d bb=%+d sd=%+d(%d) nosd=%+d vpip=%.0f%% pfr=%.0f%% "
              "fold2bet=%d/%d oppfold=%d/%d (%.2f) oppagg=%.2f station=%s folder=%s maniac=%s "
              "mypk=%s opppk=%s clash=%d err=%d maxms=%.1f minclock=%s air=%d/%d" % (
                  L["n"], L["net"], L["net"] / 2.0 / n * 100, L["btn"], L["bb"], L["sd"], L["sd_n"], L["nosd"],
                  100.0 * L["vpip"] / n, 100.0 * L["pfr"] / n, L["folded"], L["faced"],
                  self.folds_n, self.bets_n, st["fold"], st["agg"], st["station"], st["folder"], st["maniac"],
                  L["my_pk"], L["op_pk"], L["clash"], self.errors, L["max_ms"], L["min_clock"], self.sd_air, self.sd_bets))
