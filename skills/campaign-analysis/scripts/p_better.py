"""P(B truly better than A) for two reply rates, using Beta posteriors.
Usage: python p_better.py A_replied A_people B_replied B_people [draws]
Unit = people, not sends. Call a winner only at 0.95 or more."""
import random
import sys


def p_better(a_r, a_n, b_r, b_n, draws=100_000, seed=1):
    rng = random.Random(seed)
    wins = 0
    for _ in range(draws):
        a = rng.betavariate(1 + a_r, 1 + a_n - a_r)
        b = rng.betavariate(1 + b_r, 1 + b_n - b_r)
        wins += b > a
    return wins / draws


if __name__ == "__main__":
    if len(sys.argv) < 5:
        sys.exit(__doc__)
    a_r, a_n, b_r, b_n = map(int, sys.argv[1:5])
    draws = int(sys.argv[5]) if len(sys.argv) > 5 else 100_000
    p = p_better(a_r, a_n, b_r, b_n, draws)
    print(f"A: {a_r}/{a_n} = {a_r / a_n:.1%}   B: {b_r}/{b_n} = {b_r / b_n:.1%}   P(B better than A) = {p:.1%}")
    print("WINNER" if p >= 0.95 or p <= 0.05 else "NOT A WINNER: keep both running")
