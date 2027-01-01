"""How much of the data is holding the conclusion up?

Find the fewest rows whose removal makes the pattern disappear: two averages
level, or a trend flat. Then remove the same number at random, many times, to
show whether any rows would have done.

The question is Broderick, Giordano and Meager's ("Can dropping a little data
change conclusions?", arXiv 2011.14999). Two answers are possible here:

  two averages   exact. To close a gap by removing k rows, the best choice is
                 always the largest values of one group and the smallest of the
                 other, so trying every split of k between them misses nothing.
  a trend        an upper bound. Freund and Hopkins (arXiv 2307.16315) show that
                 quick searches can miss a smaller set, so the page says
                 "at most". Two different searches run and the smaller wins.

No language model is involved in any of this.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .claims import Claim, measure
from .recipes import labels

TRIES = 1000
MOST = 0.5               # past half the data there is no point in asking
FRAMES = 36
SEED = 20270102


# --------------------------------------------------------------- two averages

def _gap(y: np.ndarray, x: np.ndarray) -> tuple[np.ndarray | None, bool]:
    a, b = np.flatnonzero(x == 1), np.flatnonzero(x == 0)
    a, b = a[np.argsort(-y[a], kind="stable")], b[np.argsort(y[b], kind="stable")]
    na, nb = len(a), len(b)
    # mean of what is left after the k most helpful rows of a group have gone
    left_a = (y[a].sum() - np.r_[0, np.cumsum(y[a])][:na]) / (na - np.arange(na))
    left_b = (y[b].sum() - np.r_[0, np.cumsum(y[b])][:nb]) / (nb - np.arange(nb))
    tol = 1e-9 * (np.abs(y).max() + 1)
    lo, hi = 1, min(int(MOST * len(y)), na + nb - 2)

    def split(k: int) -> tuple[float, int]:
        ka = np.arange(max(0, k - nb + 1), min(k, na - 1) + 1)
        g = left_a[ka] - left_b[k - ka]
        j = int(np.argmin(g))
        return float(g[j]), int(ka[j])

    if hi < 1 or split(hi)[0] > tol:
        return None, True
    while lo < hi:                       # the smallest gap only shrinks as k grows
        mid = (lo + hi) // 2
        if split(mid)[0] <= tol:
            hi = mid
        else:
            lo = mid + 1
    ka = split(lo)[1]
    return np.r_[a[:ka], b[:lo - ka]], True


# -------------------------------------------------------------------- a trend

def _slope_sign(x: np.ndarray, y: np.ndarray) -> float:
    return float(np.sum((x - x.mean()) * (y - y.mean())))


def _peel(x: np.ndarray, y: np.ndarray, most: int) -> np.ndarray | None:
    """Take away whichever row props the trend up most, then look again."""
    n, alive, out = len(x), np.ones(len(x), bool), []
    batch = max(1, n // 2000)
    while len(out) < most:
        i = np.flatnonzero(alive)
        m, dx, dy = len(i), x[i] - x[i].mean(), y[i] - y[i].mean()
        s = float(dx @ dy)
        if s <= 0:
            return np.array(out)
        help_ = dx * dy * m / (m - 1)    # exactly what the total loses if this row goes
        for j in i[np.argsort(-help_)[:batch]]:
            alive[j] = False
            out.append(j)
    return np.array(out) if _slope_sign(x[alive], y[alive]) <= 0 else None


def _settle(x: np.ndarray, y: np.ndarray, k: int, seed: np.ndarray) -> np.ndarray | None:
    """For one k: guess the middle of what will be left, take the k rows that
    help most around that middle, move the middle, repeat."""
    gone = seed[:k]
    for _ in range(40):
        keep = np.ones(len(x), bool)
        keep[gone] = False
        if _slope_sign(x[keep], y[keep]) <= 0:
            return gone
        nxt = np.argpartition(-(x - x[keep].mean()) * (y - y[keep].mean()), k - 1)[:k]
        if set(nxt) == set(gone):
            return None
        gone = nxt
    return None


def _trend(y: np.ndarray, x: np.ndarray, want: int) -> tuple[np.ndarray | None, bool]:
    y = y * want
    most = min(int(MOST * len(y)), len(y) - 3)
    best = _peel(x, y, len(y) - 3)
    if best is None:                     # start the other searches from a set that is one too big
        best = np.argsort(-(x - x.mean()) * (y - y.mean()))[:most + 1]
    if len(best) == 0:
        return None, False
    lo = 1
    while lo < len(best):                # can a smaller set do it?
        k = (lo + len(best)) // 2
        found = _settle(x, y, k, best)
        if found is not None:
            best = found
        else:
            lo = k + 1
    if len(y) <= 1000:                   # small enough to also look at every size from the bottom up
        o = np.argsort(-(x - x.mean()) * (y - y.mean()))
        for k in range(1, len(best)):
            found = next((g for g in (_settle(x, y, k, s) for s in (best, o)) if g is not None), None)
            if found is not None:
                best = found
                break
    if len(best) > most:
        return None, False
    # put them in the order that tells the story: most helpful first
    keep = np.ones(len(x), bool)
    keep[best] = False
    return best[np.argsort(-(x[best] - x[keep].mean()) * (y[best] - y[keep].mean()))], False


# ----------------------------------------------------------- the whole answer

def _flipped(y: np.ndarray, x: np.ndarray, c: Claim) -> bool:
    if c.kind == "difference":
        return bool(y[x == 1].mean() - y[x == 0].mean() <= 1e-9 * (np.abs(y).max() + 1))
    return _slope_sign(x, y * c.direction) <= 0


def _random(y: np.ndarray, x: np.ndarray, c: Claim, k: int) -> float:
    rng, n, hit, done = np.random.default_rng(SEED), len(y), 0, 0
    for _ in range(TRIES):
        keep = np.ones(n, bool)
        keep[rng.choice(n, k, replace=False)] = False
        if c.kind == "difference" and len(set(x[keep])) < 2:
            continue
        done += 1
        hit += _flipped(y[keep], x[keep], c)
    return hit / max(done, 1)


def who(w: pd.DataFrame, gone: np.ndarray, c: Claim) -> list[dict[str, Any]]:
    """Groups that turn up among these rows far more often than they should.
    Counted by code, so the explanation starts from facts."""
    k, n, out = len(gone), len(w), []
    mask = np.zeros(n, bool)
    mask[gone] = True
    for col in [v for v in w.columns if not str(v).startswith("_")]:
        if col == c.outcome or (col == c.predictor and c.kind == "association"):
            continue
        if not 2 <= w[col].nunique() <= 12:
            continue
        lv = labels(w[col])
        for level, all_ in lv.value_counts().items():
            here = int((lv[mask] == level).sum())
            if here >= max(2, 0.5 * k) and here / k > 1.25 * all_ / n:
                out.append({"column": str(col), "level": str(level), "here": here,
                            "share": here / k, "usual": float(all_ / n)})
    return sorted(out, key=lambda d: d["usual"] - d["share"])[:4]


def weigh(w: pd.DataFrame, c: Claim, shown: np.ndarray) -> dict[str, Any]:
    """`shown` is which rows are drawn, so the page can remove the right dots."""
    y, x, n = w["_y"].to_numpy(float), w["_x"].to_numpy(float), len(w)
    gone, exact = _gap(y, x) if c.kind == "difference" else _trend(y, x, c.direction)
    if gone is None:
        return {"rows": n, "k": None, "exact": exact, "most": int(MOST * n)}
    k = len(gone)
    place = {int(r): i for i, r in enumerate(shown)}
    stops = np.unique(np.linspace(1, k, min(k, FRAMES)).round().astype(int))
    frames, doubt = [], None
    for s in stops:
        keep = np.ones(n, bool)
        keep[gone[:s]] = False
        r = measure(y[keep], x[keep], c)
        if doubt is None and not r.holds:
            doubt = int(s)
        if c.kind == "difference":
            line = [float(y[keep & (x == 0)].mean()), float(y[keep & (x == 1)].mean())]
        else:
            b = _slope_sign(x[keep], y[keep]) / float(np.sum((x[keep] - x[keep].mean()) ** 2))
            line = [b, float(y[keep].mean() - b * x[keep].mean())]
        frames.append({"n": int(s), "line": [float(f"{v:.6g}") for v in line]})
    at, last = [], 0
    for s in stops:
        at.append([place[int(g)] for g in gone[last:s] if int(g) in place])
        last = s
    for f, dots in zip(frames, at):
        f["dots"] = dots
    return {"rows": n, "k": k, "exact": exact, "share": k / n, "doubt": doubt, "frames": frames,
            "random": _random(y, x, c, k), "tries": TRIES, "who": who(w, gone, c),
            "gone": [int(g) for g in gone]}


def say(d: dict[str, Any], c: Claim) -> str:
    """The result in words, written by code from what it counted."""
    what = "the two averages level" if c.kind == "difference" else "the trend flat"
    if d["k"] is None:
        return (f"Even with half of the rows taken away, as unhelpfully as possible, the pattern is still there. "
                "No small handful of rows is holding this up.")
    few = "" if d["exact"] else "at most "
    rows = f"{d['k']} row{'s' if d['k'] != 1 else ''}"
    out = f"Taking away {few}{rows} of {d['rows']} ({d['share']:.1%}) leaves {what}."
    lucky = round(d["random"] * d["tries"])
    times = f"{lucky} time{'s' if lucky != 1 else ''}"
    out += (f" Taking away that many at random never did, in {d['tries']:,} tries." if lucky == 0 else
            f" Taking away that many at random did it {times} in {d['tries']:,} tries.")
    return out
