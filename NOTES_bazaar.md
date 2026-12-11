# Round 1: Bazaar

Rules source: user-provided round and plain rules, December 11, 2026.

- Heads-up no-limit hold'em; 100-chip stacks reset every hand; blinds 1/2.
- Each player gets one private card and simultaneously picks a market index 0..2.
- Different picks expose one opponent hole card; a clash replaces both picks with private draws.
- All market cards outside our hand are dead for postflop equity calculations.
- One `pick` and then zero or more `act` calls per hand; each answer has a 100 ms deadline.
- A bad answer defaults to check or fold and counts as a fault.
- Scoring uses duplicate deals, bb/100, capped at ±150 per opponent; round weight 0.2.
- Official runner, Python environment, package version, upload procedure, and permitted import details have not been provided locally.
- Local `smoke_test.py` checks the contract with a stub helper; it does not measure poker strength or official runtime.
