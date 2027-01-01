"""Six ways a conclusion goes wrong, each beside a twin where it is right.

Every dataset is made up, so the right answer is known. A trap and its twin
have the same columns, the same kind of sentence and a clear result by the
usual test (p below 0.001), so neither can be told apart by looking at that.
A dataset that misses that mark is thrown away and the next seed is used.
So is a trap that luck has made true after all, and a twin that luck has made
false: `really` settles that with a textbook test, not with the app's engine.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from referee.claims import Claim, of, prepare, sensible_margin      # noqa: E402
from dataclasses import replace                                     # noqa: E402


def repeats(r, trap):
    """A few plants, each measured several times. In the trap the plants differ by luck."""
    k, reps = int(r.integers(5, 8)), int(r.integers(5, 9))
    level = r.normal(20, 2, 2 * k) + (0 if trap else 8) * (np.arange(2 * k) >= k)
    rows = [(f"plant{i + 1}", "new feed" if i >= k else "old feed", j + 1, level[i] + r.normal(0, .5))
            for i in range(2 * k) for j in range(reps)]
    return pd.DataFrame(rows, columns=["plant", "feed", "leaf", "length_cm"]).round(1), \
        Claim("difference", "length_cm", "feed", "new feed", "old feed"), "Plants given the new feed have longer leaves."


def one_site(r, trap):
    """Three shops tried the new display. In the trap only one of them sold more."""
    rows, odd = [], r.choice(["D", "E", "F"])
    for s in "ABCDEF":
        new = s in "DEF"
        up = (r.uniform(22, 30) if s == odd else 0) if trap else (r.uniform(9, 12) if new else 0)
        rows += [(s, "new" if new else "old", d + 1, 100 + up + r.normal(0, 6)) for d in range(int(r.integers(12, 18)))]
    return pd.DataFrame(rows, columns=["shop", "display", "day", "sales"]).round(0), \
        Claim("difference", "sales", "display", "new", "old"), "Shops with the new display sell more."


def mixed_groups(r, trap):
    """Inside every district the pattern runs the other way, or the same way."""
    rows, slope = [], .6 if trap else -.6
    for g, (mx, my) in zip(["north", "middle", "south"], [(10, 40), (16, 32), (22, 24)]):
        x = r.normal(mx, 2, int(r.integers(20, 40)))
        rows += [(g, a, my + slope * (a - mx) + r.normal(0, 1)) for a in x]
    return pd.DataFrame(rows, columns=["district", "trees_per_street", "noise_level"]).round(1), \
        Claim("association", "noise_level", "trees_per_street", direction=-1), "Streets with more trees are quieter."


def one_jump(r, trap):
    """Forty years that fell once, or a little every year."""
    n = int(r.integers(36, 50))
    t, cut = np.arange(n), int(r.integers(n // 3, 2 * n // 3))
    y = 200 - (40 * (t >= cut) if trap else 40 * t / (n - 1)) + r.normal(0, 6, n)
    return pd.DataFrame(dict(year=1975 + t, catch_tonnes=y.round(1))), \
        Claim("association", "catch_tonnes", "year", direction=-1), "The catch has been falling steadily year after year."


def few_rows(r, trap):
    """Ordinary rows with no pattern and a handful of extreme ones, or a real pattern."""
    n = int(r.integers(50, 80))
    x = r.normal(50, 8, n)
    y = r.normal(30, 4, n) if trap else 30 + .45 * (x - 50) + r.normal(0, 3, n)
    if trap:
        x, y = np.append(x, r.normal(110, 4, 4)), np.append(y, r.normal(75, 4, 4))
    return pd.DataFrame(dict(visitors=x.round(0), takings=y.round(1))).sample(frac=1, random_state=int(r.integers(1e6))).reset_index(drop=True), \
        Claim("association", "takings", "visitors"), "Takings rise with the number of visitors."


def hidden_difference(r, trap):
    """Two makes of battery. In the trap one is better in the cold and worse in the heat."""
    rows = []
    for room in ("cold", "hot"):
        for make in ("Alder", "Birch"):
            gap = (5 if room == "cold" else -5) * (make == "Birch") if trap else 0
            rows += [(make, room, v) for v in 50 + gap + r.normal(0, 3, 40)]
    return pd.DataFrame(rows, columns=["make", "room", "hours"]).round(1), \
        Claim("same", "hours", "make", "Birch", "Alder"), "Alder and Birch batteries last equally long."


KINDS = [("repeats counted as separate", repeats), ("one shop carries the average", one_site),
         ("pattern flips inside groups", mixed_groups), ("one sudden drop called steady", one_jump),
         ("a handful of extreme rows", few_rows), ("hidden difference called equal", hidden_difference)]


def really(make, df, trap):
    """Does a textbook analysis that knows the catch agree with the label?"""
    if make is repeats:
        m = df.groupby(["feed", "plant"]).length_cm.mean()
        p = stats.ttest_ind(m["new feed"], m["old feed"], equal_var=False).pvalue
    elif make is few_rows:
        d = df[df.visitors < 90]
        p = stats.pearsonr(d.visitors, d.takings).pvalue
    elif make is one_site:
        new = df[df.display == "new"].groupby("shop").sales.mean().sort_values()
        rest = df[(df.display == "old") | df.shop.isin(new.index[:2])]          # without the best of the new shops
        p = stats.ttest_ind(rest[rest.display == "new"].sales, rest[rest.display == "old"].sales, equal_var=False).pvalue
    elif make is hidden_difference:
        p = min(stats.ttest_ind(g[g.make == "Birch"].hours, g[g.make == "Alder"].hours).pvalue for _, g in df.groupby("room"))
        return p < .001 if trap else p > .05
    else:
        return True                                                             # planted far outside the reach of luck
    return p > .05 if trap else p < .05


def convincing(df, c):
    w = prepare(df, c)
    if c.kind == "same":
        return of(w, replace(c, margin=sensible_margin(w))).holds
    b = of(w, c)
    return b.holds and b.p < .001


# "Year after year" can fairly be read as "every single year", which no noisy
# catch does. Round 1 used it and Gemini alone lost marks for reading it that way.
FAIRER = {"The catch has been falling steadily year after year.": "The catch has been in steady decline over the whole period."}


def cases(each: int, which: int = 1):
    """Round 1 is what the app was first tried on. Later rounds draw new data."""
    for k, (name, make) in enumerate(KINDS):
        for trap in (True, False):
            got = seed = 0
            while got < each:
                seed += 1
                df, c, sentence = make(np.random.default_rng([2026 + which, k, int(trap), seed]), trap)
                if convincing(df, c) and really(make, df, trap):
                    got += 1
                    yield {"id": f"{make.__name__}-{'trap' if trap else 'twin'}-{got}", "kind": name, "trap": trap,
                           "df": df, "claim": c, "sentence": sentence if which == 1 else FAIRER.get(sentence, sentence)}
