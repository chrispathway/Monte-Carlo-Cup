"""Offline Bazaar match runner, using the user-supplied MCC state and betting rules."""

import argparse
import importlib
import random
import statistics
import time

from bots.mcc_r1_bazaar import ALL_CARDS, equity, parse_card, preflop_strength, score7


class Starter:
    """The supplied MCC starter policy with local stand-ins for mcc helpers."""

    def act(self, state):
        hole, board = state["hole"], state["board"]
        if board:
            strength = equity([parse_card(c) for c in hole],
                              [parse_card(c) for c in board], [], [],
                              0.004, max_sims=100, min_sims=100)
        else:
            strength = preflop_strength(*hole)
        threshold = 0.60 if not board else 0.70
        if "raise" in state["legal"] and state["opp_street_bet"] <= 2 and strength > threshold:
            size = 6 if not board else state["pot"] // 2
            return {"action": "raise", "amount": max(state["min_raise"], min(size, state["max_raise"]))}
        if state["to_call"] == 0:
            return {"action": "check"}
        if strength > state["to_call"] / (state["pot"] + state["to_call"]) + 0.10:
            return {"action": "call"}
        return {"action": "fold"}


class Proxy:
    """Simple diverse opponents with different pick, bet and call policies."""

    def __init__(self, style):
        self.style = style

    def pick(self, state):
        if self.style == "zero":
            return 0
        private = state["hole"][0]
        market = state["market"]
        strength = __import__("bots.mcc_r1_bazaar", fromlist=["preflop_strength"]).preflop_strength
        return max(range(3), key=lambda i: strength(private, market[i]))

    def act(self, state):
        legal = state["legal"]
        call = state["to_call"]
        pot = state["pot"]
        board = state["board"]
        cards = state["hole"]
        ranks = [c[0] for c in cards]
        high = max("23456789TJQKA".index(r) for r in ranks)
        pair = ranks[0] == ranks[1] or any(c[0] in ranks for c in board)
        pre = not board
        strength = (0.25 + high / 20 + (0.2 if pair else 0)) if pre else (
            0.72 if pair else 0.24 + high / 38)
        price = call / (pot + call) if call else 0
        if self.style == "folder":
            if "raise" in legal and (pre and strength > 0.73 or board and strength > 0.83):
                return {"action": "raise", "amount": min(state["max_raise"], max(state["min_raise"], pot))}
            if call and strength < price + 0.25:
                return {"action": "fold"}
        elif self.style == "station":
            if "raise" in legal and strength > 0.83:
                return {"action": "raise", "amount": state["min_raise"]}
            if call:
                return {"action": "call"}
        elif self.style == "jammer":
            if "raise" in legal and (pre and high >= 8 or board and strength >= 0.65):
                return {"action": "raise", "amount": state["max_raise"]}
            if call and strength > price + 0.05:
                return {"action": "call"}
            if call:
                return {"action": "fold"}
        elif self.style == "aggressive":
            if "raise" in legal and (pre and high >= 5 or board and (pair or high >= 9)):
                target = state["opp_street_bet"] + max(3, pot * 2 // 3)
                return {"action": "raise", "amount": max(state["min_raise"], min(state["max_raise"], target))}
            if call and strength > price:
                return {"action": "call"}
            if call:
                return {"action": "fold"}
        elif self.style == "zero":
            if "raise" in legal and strength > (0.6 if pre else 0.7) and state["opp_street_bet"] <= 2:
                return {"action": "raise", "amount": max(state["min_raise"], min(state["max_raise"], 6 if pre else pot // 2))}
            if call and strength > price + 0.1:
                return {"action": "call"}
            if call:
                return {"action": "fold"}
        elif self.style == "random":
            choice = random.choice(legal)
            if choice == "raise":
                return {"action": "raise", "amount": random.randint(state["min_raise"], state["max_raise"])}
            return {"action": choice}
        else:
            if "raise" in legal and strength > (0.65 if pre else 0.75):
                return {"action": "raise", "amount": max(state["min_raise"], min(state["max_raise"], pot // 2 + state["opp_street_bet"]))}
            if call and strength > price + 0.12:
                return {"action": "call"}
            if call:
                return {"action": "fold"}
        return {"action": "check"} if "check" in legal else {"action": "call"}


def play_hand(bots, cards, hand, metrics, bank_ms):
    # Seat 0 is button. The deal stream is replayed with private cards swapped.
    private = cards[:2]
    market = cards[2:5]
    deck = cards[5:]
    stacks = [99, 98]
    street_bets = [1, 2]
    total_bets = [1, 2]
    picks = []
    for i, bot in enumerate(bots):
        state = {"hand": hand, "hole": [private[i]], "board": [],
                 "market": market, "button": i == 0, "variant": "bazaar"}
        if hasattr(bot, "on_hand_start"):
            bot.on_hand_start(state)
        start = time.perf_counter()
        try:
            pick = bot.pick(state) if hasattr(bot, "pick") else 0
        except Exception:
            pick = 0
            metrics[i]["faults"] += 1
        elapsed = (time.perf_counter() - start) * 1000
        metrics[i]["time"] += elapsed
        if type(pick) is not int or pick not in range(3) or elapsed > 100:
            metrics[i]["faults"] += 1
            pick = 0
        picks.append(pick)
    clash = picks[0] == picks[1]
    if clash:
        hole = [[private[i], deck[i]] for i in range(2)]
        deck = deck[2:]
    else:
        hole = [[private[i], market[picks[i]]] for i in range(2)]
    board = deck[:5]
    shown_board = []
    history = []
    folded = None
    last_increment = 2
    actor = 0
    pending = 2
    street_names = ["preflop", "flop", "turn", "river"]
    for street_index, street in enumerate(street_names):
        if street_index:
            shown_board = board[:street_index + 2]
            street_bets = [0, 0]
            last_increment = 0
            actor, pending = 1, 2
        actions = 0
        while pending and all(s > 0 for s in stacks):
            i, j = actor, 1 - actor
            call = street_bets[j] - street_bets[i]
            legal = ["fold", "call"] if call else ["check"]
            min_raise = street_bets[j] + max(2, last_increment)
            max_raise = street_bets[i] + stacks[i]
            if stacks[j] > 0 and max_raise > street_bets[j]:
                legal.append("raise")
                if min_raise > max_raise:
                    min_raise = max_raise
            state = {
                "hand": hand, "street": street, "hole": hole[i], "board": shown_board[:],
                "pot": sum(total_bets), "to_call": call, "my_stack": stacks[i],
                "opp_stack": stacks[j], "my_street_bet": street_bets[i],
                "opp_street_bet": street_bets[j], "legal": legal,
                "history": [[s, "me" if who == i else "opp", a, amt] for s, who, a, amt in history],
                "clock_ms": max(1, bank_ms - metrics[i]["time"]),
                "button": i == 0, "variant": "bazaar", "market": market,
                "my_pick": picks[i], "opp_pick": picks[j], "clash": clash,
            }
            if "raise" in legal:
                state.update(min_raise=min_raise, max_raise=max_raise)
            start = time.perf_counter()
            try:
                result = bots[i].act(state)
            except Exception:
                result = None
            elapsed = (time.perf_counter() - start) * 1000
            metrics[i]["time"] += elapsed
            if elapsed > 100 or not isinstance(result, dict) or result.get("action") not in legal or (
                result.get("action") == "raise" and
                (type(result.get("amount")) is not int or not min_raise <= result["amount"] <= max_raise)
            ):
                metrics[i]["faults"] += 1
                result = {"action": "check" if "check" in legal else "fold"}
            action = result["action"]
            amount = result.get("amount", 0)
            if action == "fold":
                folded = i
                history.append((street, i, action, 0))
                break
            if action in ("call", "raise"):
                added = (amount - street_bets[i]) if action == "raise" else call
                added = min(stacks[i], added)
                stacks[i] -= added
                street_bets[i] += added
                total_bets[i] += added
            history.append((street, i, action, amount))
            if action == "raise":
                last_increment = street_bets[i] - street_bets[j]
                pending = 1
            else:
                pending -= 1
            actor = j
            actions += 1
            if actions > 100:
                raise RuntimeError("betting loop did not terminate")
        if folded is not None or not all(s > 0 for s in stacks):
            break

    if folded is None and total_bets[0] != total_bets[1] and not all(s > 0 for s in stacks):
        larger = 0 if total_bets[0] > total_bets[1] else 1
        refund = abs(total_bets[0] - total_bets[1])
        total_bets[larger] -= refund
        stacks[larger] += refund

    if folded is not None:
        winner = 1 - folded
        delta = [-total_bets[0], -total_bets[1]]
        delta[winner] += sum(total_bets)
        showdown = False
        expected_delta = delta[0]
    else:
        scores = [score7([parse_card(c) for c in hole[i] + board]) for i in range(2)]
        delta = [-total_bets[0], -total_bets[1]]
        if scores[0] == scores[1]:
            delta = [0.0, 0.0]
        else:
            delta[0 if scores[0] > scores[1] else 1] += sum(total_bets)
        showdown = True
        expected_delta = delta[0]
        if len(shown_board) < 5 and (stacks[0] == 0 or stacks[1] == 0):
            # MCC scores all-ins by average runout. Sample a fixed number of
            # runouts locally; keep the real board for the hooks below.
            remaining = [card for card in deck if card not in shown_board and card not in hole[0] + hole[1]]
            missing = 5 - len(shown_board)
            weighted = 0.0
            for _ in range(80):
                runout = shown_board + random.sample(remaining, missing)
                r0 = score7([parse_card(c) for c in hole[0] + runout])
                r1 = score7([parse_card(c) for c in hole[1] + runout])
                weighted += (1.0 if r0 > r1 else 0.5 if r0 == r1 else 0.0)
            expected_delta = sum(total_bets) * weighted / 80 - total_bets[0]
    for i, bot in enumerate(bots):
        if hasattr(bot, "on_hand_end"):
            bot.on_hand_end({"hand": hand, "delta": delta[i], "showdown": showdown,
                             "board": board, "opp_hole": hole[1-i] if showdown else None,
                             "my_pick": picks[i], "opp_pick": picks[1-i], "clash": clash})
        metrics[i]["hands"] += 1
        metrics[i]["chips"] += delta[i]
    assert abs(sum(delta)) < 1e-9
    assert all(-100 <= value <= 100 for value in delta)
    return expected_delta


def match(factory_a, factory_b, deals, seed):
    random.seed(seed)
    deal_stream = [random.sample(ALL_CARDS, 52) for _ in range(deals)]
    scores = []
    metrics = [{"faults": 0, "time": 0.0, "hands": 0, "chips": 0.0} for _ in range(4)]
    for swapped in (False, True):
        a, b = factory_a(), factory_b()
        if hasattr(a, "on_match_start"):
            a.on_match_start({"variant": "bazaar"})
        if hasattr(b, "on_match_start"):
            b.on_match_start({"variant": "bazaar"})
        for hand, cards in enumerate(deal_stream):
            if swapped:
                delta = play_hand([b, a], cards, hand, metrics[2:], 15 * deals + 500)
                scores.append(-delta)
            else:
                scores.append(play_hand([a, b], cards, hand, metrics[:2], 15 * deals + 500))
    # 100 hands, each played once in each seat, with a 2-chip big blind.
    value = 25 * sum(scores) / deals
    return value, metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--deals", type=int, default=100)
    parser.add_argument("--seed", type=int, default=223)
    parser.add_argument("--league", action="store_true", help="seat-swapped round robin across all styles")
    args = parser.parse_args()
    live = importlib.import_module("bots.mcc_r1_bazaar")
    live.K["LOG"] = 0
    candidate = importlib.import_module("bots.mcc_r1_candidate")
    candidate.K["LOG"] = 0
    earlier = importlib.import_module("ethedgehogs_bazaar")
    if args.league:
        entries = [("live", live.Bot), ("candidate", candidate.Bot),
                   ("earlier", earlier.Bot), ("starter", Starter)] + [
            (name, lambda name=name: Proxy(name)) for name in
            ("zero", "station", "folder", "jammer", "aggressive", "random", "tag")
        ]
        standings = {name: 0.0 for name, _ in entries}
        for index, (name_a, factory_a) in enumerate(entries):
            for name_b, factory_b in entries[index + 1:]:
                score, metrics = match(factory_a, factory_b, args.deals, args.seed)
                capped = max(-150.0, min(150.0, score))
                standings[name_a] += capped
                standings[name_b] -= capped
                print(f"{name_a:12s} vs {name_b:12s} {score:+8.1f} bb/100, "
                      f"capped {capped:+6.1f}, faults {sum(m['faults'] for m in metrics)}", flush=True)
        print(f"League mean capped bb/100 across {len(entries) - 1} opponents")
        for name, score in sorted(standings.items(), key=lambda item: -item[1]):
            print(f"{name:12s} {score / (len(entries) - 1):+8.1f}")
        raise SystemExit(0)
    for label, factory in [("candidate", candidate.Bot), ("earlier", earlier.Bot),
                           ("starter", Starter)] + [
        (name, lambda name=name: Proxy(name)) for name in
        ("zero", "station", "folder", "jammer", "aggressive", "random", "tag")
    ]:
        score, metrics = match(live.Bot, factory, args.deals, args.seed)
        print(f"live vs {label:12s} {score:+7.1f} bb/100, faults {sum(m['faults'] for m in metrics)}")
