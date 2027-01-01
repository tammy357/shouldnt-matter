"""Is "the fewest rows" really the fewest? Compare the fast search with trying
every possible set of rows, on small made-up tables where that is feasible.

    python trial/weight_trial.py
"""
import itertools
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from referee import weight              # noqa: E402
from referee.claims import Claim        # noqa: E402

N, TABLES = 12, 300
r = np.random.default_rng(20270101)
for kind in ("difference", "association"):
    c, done, same, over = Claim(kind, "y", "x"), 0, 0, []
    while done < TABLES:
        x = np.r_[np.ones(6), np.zeros(6)] if kind == "difference" else r.normal(size=N)
        y = r.normal(size=N) + 0.8 * x
        if weight._flipped(y, x, c):
            continue
        got = (weight._gap(y, x) if kind == "difference" else weight._trend(y, x, 1))[0]
        best = None
        for m in range(1, N // 2 + 1):
            for s in itertools.combinations(range(N), m):
                keep = np.ones(N, bool)
                keep[list(s)] = False
                if (kind == "association" or len(set(x[keep])) > 1) and weight._flipped(y[keep], x[keep], c):
                    best = m
                    break
            if best:
                break
        k = None if got is None else len(got)
        done, same = done + 1, same + (k == best)
        if k != best:
            over.append((best, k))
    print(f"{kind}: {TABLES} tables, same answer as brute force in {same} ({same / TABLES:.1%}). Otherwise (best, ours): {over}")
