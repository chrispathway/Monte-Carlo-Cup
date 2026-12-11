"""Exercise the two Bazaar fixes and time a seeded batch of offline decisions."""

import random
from time import perf_counter

import ethedgehogs_bazaar as candidate
from baselines import ethedgehogs_bazaar as baseline


def river_raise_regression():
    # Big blind has second pair and faces a bet of 21 into 24.
    state = {
        "hand": 0, "hole": ["Kc", "9h"], "board": ["As", "Kd", "Qs", "7h", "2c"],
        "market": ["9h", "Qc", "Td"], "my_pick": 0, "opp_pick": 1, "clash": False,
        "street": "river", "button": False, "pot": 24, "to_call": 0,
        "my_stack": 88, "opp_stack": 88, "my_street_bet": 0, "opp_street_bet": 0,
        "legal": ["check", "raise"], "min_raise": 2, "max_raise": 88,
        "history": [], "clock_ms": 10000,
    }
    facing_bet = {
        **state, "pot": 45, "to_call": 21, "opp_stack": 67, "opp_street_bet": 21,
        "legal": ["fold", "call", "raise"], "min_raise": 42,
        "history": [["river", "opp", "raise", 21]],
    }
    old, new = baseline.Bot(), candidate.Bot()
    assert old.act(facing_bet) == {"action": "call"}
    assert new.act(facing_bet) == {"action": "fold"}

    # Revisit the same board after betting and getting raised. The earlier
    # uniform estimate must not carry over to the new decision.
    new = candidate.Bot()
    assert new.act(state) == {"action": "raise", "amount": 12}
    facing_raise = {
        **facing_bet, "pot": 69, "my_stack": 76, "opp_stack": 55,
        "my_street_bet": 12, "opp_street_bet": 33, "min_raise": 54,
        "history": [["river", "me", "raise", 12], ["river", "opp", "raise", 33]],
    }
    assert new.act(facing_raise) == {"action": "fold"}
    assert new.eq_cache[(0, 5, 1.0)] < new.eq_cache[(0, 5, 0.0)]
    assert new._range_pressure({**facing_bet, "pot": 29, "to_call": 5}, "river") == 0
    print("Large river bet with second pair: call → fold")

    # Give the bot the royal flush. A range adjustment should still allow a call
    # against a shove, even though the engine offers no raise in that state.
    all_in = {
        **facing_bet, "hand": 1, "hole": ["As", "Ks"],
        "board": ["Qs", "Js", "Ts", "2d", "3d"], "market": ["Ks", "Qd", "Td"],
        "pot": 112, "to_call": 88, "opp_stack": 0, "opp_street_bet": 88,
        "legal": ["fold", "call"], "history": [["river", "opp", "raise", 88]],
    }
    assert new.act(all_in) == {"action": "call"}
    assert new.errors == 0


def raise_size_regression():
    state = {
        "hand": 0, "hole": ["As", "Ks"], "board": ["Qs", "Js", "Ts", "2c"],
        "market": ["Ks", "Qd", "Td"], "my_pick": 0, "opp_pick": 1, "clash": False,
        "street": "turn", "pot": 60, "to_call": 0, "my_stack": 70, "opp_stack": 70,
        "my_street_bet": 0, "opp_street_bet": 0, "legal": ["check", "raise"],
        "min_raise": 2, "max_raise": 70, "history": [], "clock_ms": 10000,
    }
    assert baseline.Bot().act(state) == {"action": "raise", "amount": 70}
    assert candidate.Bot().act(state) == {"action": "raise", "amount": 45}
    assert candidate.Bot().act({**state, "min_raise": 30, "max_raise": 30}) == {
        "action": "raise", "amount": 30,
    }
    print("Strong turn hand: shove to 70 → raise to the requested 45")


def verify_decisions(n_deals=300):
    rng = random.Random(223)
    random.seed(223)
    bot = candidate.Bot()
    bot.rng.seed(223)
    clock = 15 * n_deals + 500
    times = []
    counts = {"shown": 0, "clash": 0, "plain": 0}
    streets = [("preflop", 0), ("flop", 3), ("turn", 4), ("river", 5)]

    def timed(method, state):
        nonlocal clock
        start = perf_counter()
        result = method(state)
        elapsed = (perf_counter() - start) * 1000
        clock -= elapsed
        times.append(elapsed)
        assert elapsed < 100
        assert clock > 0
        return result

    for hand in range(n_deals):
        cards = rng.sample(candidate.ALL_CARDS, 11)
        private, replacement = cards[:2]
        market, runout = cards[2:5], cards[5:10]
        button = hand % 2 == 0
        pre = {"hand": hand, "button": button, "hole": [private], "board": []}

        if hand % 5 == 0:
            bot.on_hand_start({**pre, "hole": [private, replacement]})
            fields = {"variant": "plain", "hole": [private, replacement]}
            counts["plain"] += 1
        else:
            pick_state = {**pre, "market": market, "variant": "bazaar"}
            bot.on_hand_start(pick_state)
            pick = timed(bot.pick, pick_state)
            assert type(pick) is int and 0 <= pick <= 2
            clash = hand % 5 == 1
            opponent_pick = pick if clash else (pick + 1) % 3
            fields = {
                "variant": "bazaar", "market": market, "clash": clash,
                "my_pick": pick, "opp_pick": opponent_pick,
                "hole": [private, replacement if clash else market[pick]],
            }
            counts["clash" if clash else "shown"] += 1

        for street, size in streets:
            # Script check, moderate bet, and large bet states for each street.
            to_call = (0, 1, 4, 14)[hand % 4] if not size else (0, 6, 21, 36)[hand % 4]
            my_bet = (1 if button else 2) if not size else 0
            pot_before = 2 * my_bet if not size else 24
            stack = 100 - pot_before // 2
            state = {
                **pre, **fields, "street": street, "board": runout[:size],
                "pot": pot_before + to_call, "to_call": to_call, "my_stack": stack,
                "my_street_bet": my_bet, "opp_street_bet": my_bet + to_call,
                "opp_stack": stack - to_call,
                "legal": ["fold", "call", "raise"] if to_call else ["check", "raise"],
                "min_raise": my_bet + to_call + max(2, to_call),
                "max_raise": my_bet + stack, "clock_ms": clock,
                "history": [[street, "opp", "raise", my_bet + to_call]] if to_call else [],
            }
            result = timed(bot.act, state)
            assert result["action"] in state["legal"], (state, result)
            if result["action"] == "raise":
                amount = result["amount"]
                assert type(amount) is int and state["min_raise"] <= amount <= state["max_raise"]

        bot.on_hand_end({**fields, "hand": hand, "delta": 0, "showdown": True})

    assert bot.errors == 0
    p99_ms = sorted(times)[int(0.99 * len(times))]
    print(f"{len(times):,} legal answers, zero exceptions, across {counts}")
    print(f"Local p99 {p99_ms:.2f} ms, max {max(times):.2f} ms, "
          f"simulated bank remaining {clock:.0f} ms")


if __name__ == "__main__":
    river_raise_regression()
    raise_size_regression()
    verify_decisions()
