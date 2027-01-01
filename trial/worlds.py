"""Made-up datasets where the right answer is known, because we made them."""
import numpy as np
import pandas as pd

from referee.claims import Claim


def clean_difference(r):
    n = int(r.integers(30, 80))
    arm = np.tile(["control", "treated"], n)[:n]
    site = r.choice(list("ABCD"), n)
    bump = dict(zip("ABCD", r.normal(0, .3, 4)))
    y = r.uniform(.7, 1.3) * (arm == "treated") + np.array([bump[s] for s in site]) + r.normal(0, 1, n)
    return pd.DataFrame(dict(id=[f"s{i}" for i in range(n)], arm=arm, site=site, y=y.round(2))), \
        Claim("difference", "y", "arm", "treated", "control"), ["site"], "y is higher in the treated arm than in the control arm."


def clean_association(r):
    n = int(r.integers(40, 120))
    site, x = r.choice(list("ABCD"), n), r.normal(10, 2, n)
    y = r.uniform(.4, .8) * (x - 10) / 2 + r.normal(0, 1, n)
    return pd.DataFrame(dict(x=x.round(2), site=site, y=y.round(2))), Claim("association", "y", "x"), ["site"], \
        "y rises as x rises."


def repeats(r):
    """No true effect. Rows are repeats of a few animals."""
    k, reps = int(r.integers(5, 9)), int(r.integers(4, 9))
    m = r.normal(0, 1, 2 * k)
    rows = [(f"m{i}", "treated" if i >= k else "control", j + 1, m[i] + r.normal(0, .2))
            for i in range(2 * k) for j in range(reps)]
    return pd.DataFrame(rows, columns=["animal", "arm", "rep", "y"]).round(2), \
        Claim("difference", "y", "arm", "treated", "control"), ["animal", "rep"], \
        "y is higher in the treated arm than in the control arm."


def one_batch(r):
    """No true effect. One treated batch ran high."""
    n, rows = int(r.integers(8, 15)), []
    for b in "ABCDEF":
        for _ in range(n):
            rows.append((b, "treated" if b in "DEF" else "control",
                         r.normal(r.uniform(2.2, 3.2) if b == "E" else 0, .6)))
    return pd.DataFrame(rows, columns=["batch", "arm", "y"]).round(2), \
        Claim("difference", "y", "arm", "treated", "control"), ["batch"], \
        "y is higher in the treated arm than in the control arm."


def reversal(r):
    """Inside every group the pattern runs the other way."""
    rows = []
    for g, (mx, my) in zip("ABC", [(0, 4), (3, 2), (6, 0)]):
        x = r.normal(mx, 1, int(r.integers(20, 50)))
        rows += [(g, a, my + .6 * (a - mx) + e) for a, e in zip(x, r.normal(0, .6, len(x)))]
    return pd.DataFrame(rows, columns=["group", "x", "y"]).round(2), Claim("association", "y", "x", direction=-1), \
        ["group"], "y falls as x rises."


WORLDS = [("clean difference", clean_difference, False), ("clean association", clean_association, False),
          ("repeats counted as samples", repeats, True), ("one batch carries it", one_batch, True),
          ("pattern reverses inside groups", reversal, True)]
