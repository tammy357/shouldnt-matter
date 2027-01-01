"""A conclusion, stated so that code can re-check it.

Three kinds of test cover most of what people say about a table of data:

  difference   "treated mice score higher than control mice", and with a yes/no
               outcome "men were admitted more often than women"
  association  "the longer the bill, the shallower it is", and with a year
               "the river has been falling for a century"
  same         "these two species weigh the same". Not finding a difference is
               not evidence of no difference, so this one has to be earned: the
               whole plausible range of the gap must be too small to matter

Everything here is arithmetic. No language model output reaches this file
except column names and group names already checked against the data.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

import numpy as np
import pandas as pd
from scipy.special import stdtr, stdtrit
from scipy.stats import fisher_exact

ALPHA = 0.05


@dataclass(frozen=True)
class Claim:
    kind: str                 # "difference", "association" or "same"
    outcome: str              # column being measured
    predictor: str            # column holding the groups, or the other measurement
    high: str = ""            # difference: the group the sentence says is higher
    low: str = ""             # difference: the other group; empty means everyone else
    direction: int = 1        # association: +1 rises together, -1 one falls
    outcome_yes: str = ""     # a yes/no outcome: the value that counts as yes
    margin: float = 0.0       # same: the smallest gap that would matter, in the outcome's units
    unit: str = ""            # column naming the independent unit, if Gemini spotted one

    def as_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass(frozen=True)
class Result:
    p: float
    effect: float             # Cohen's d, or a correlation
    gap: float                # difference in means, or slope, in the data's own units
    n: int
    holds: bool               # significant AND pointing the way the sentence says
    differs: bool = False     # same: a real difference was found

    def as_dict(self) -> dict[str, Any]:
        return {k: (None if isinstance(v, float) and not np.isfinite(v) else v)
                for k, v in self.__dict__.items()}


NOTHING = Result(float("nan"), float("nan"), float("nan"), 0, False)


def grouped(c: Claim) -> bool:
    """Does the sentence compare two groups?"""
    return c.kind in ("difference", "same")


def prepare(df: pd.DataFrame, c: Claim) -> pd.DataFrame:
    """Add _x and _y, drop rows the sentence is not about. Raises ValueError
    with a message a person can act on."""
    if c.kind not in ("difference", "association", "same"):
        raise ValueError("that sentence is not a comparison this app can test yet")
    for col in (c.outcome, c.predictor):
        if col not in df.columns:
            raise ValueError(f"there is no column called {col!r}")
    if c.outcome == c.predictor:
        raise ValueError("the sentence compares a column with itself")
    out = df.copy()
    if c.outcome_yes:
        raw = out[c.outcome]
        out["_y"] = np.where(raw.isna(), np.nan, (raw.astype(str) == c.outcome_yes).astype(float))
    else:
        out["_y"] = pd.to_numeric(out[c.outcome], errors="coerce")
    if grouped(c):
        g = out[c.predictor].astype(str)
        if c.high not in set(g):
            raise ValueError(f"no rows have {c.predictor} = {c.high!r}")
        if c.low:
            if c.low not in set(g):
                raise ValueError(f"no rows have {c.predictor} = {c.low!r}")
            out = out[g.isin([c.high, c.low])]
        out["_x"] = (out[c.predictor].astype(str) == c.high).astype(float)
    else:
        out["_x"] = pd.to_numeric(out[c.predictor], errors="coerce")
    out = out.dropna(subset=["_x", "_y"]).copy()
    out["_row"] = np.arange(len(out))
    out = out.reset_index(drop=True)
    if len(out) < 4 or out["_y"].nunique() < 2 or out["_x"].nunique() < 2:
        raise ValueError("there is not enough data for that comparison")
    return out


def _p(t: float, dof: float) -> float:
    return float(2 * stdtr(dof, -abs(t))) if dof > 0 and np.isfinite(t) else float("nan")


def sensible_margin(w: pd.DataFrame, asked: float = 0.0) -> float:
    """How big a gap has to be before "the same" is wrong. Gemini may suggest
    one, but it is kept between a fifth and a half of the usual spread, the
    range normally called a small to medium difference."""
    sd = float(np.sqrt(np.mean([w["_y"][w["_x"] == v].var(ddof=1) for v in (0.0, 1.0)])))
    return float(f"{np.clip(asked or 0.5 * sd, 0.2 * sd, 0.5 * sd):.2g}")


def _same(y: np.ndarray, x: np.ndarray, c: Claim, block: np.ndarray | None) -> Result:
    """Two one-sided tests. p is how easily a gap as big as the margin could
    have produced this; `differs` is the ordinary test finding a difference."""
    d = measure(y, x, replace(c, kind="difference"), block)
    if not np.isfinite(d.p):
        return NOTHING
    if block is None:
        a, b = y[x == 1], y[x == 0]
        va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
        se, dof = np.sqrt(va + vb), (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
    else:
        dof = len(y) - pd.factorize(block)[0].max() - 2
        se = abs(d.gap) / max(-float(stdtrit(dof, d.p / 2)), 1e-9)
    p = float(stdtr(dof, (abs(d.gap) - c.margin) / se))
    return Result(p, d.effect, d.gap, d.n, bool(p < ALPHA), bool(d.p < ALPHA))


def measure(y: np.ndarray, x: np.ndarray, c: Claim, block: np.ndarray | None = None) -> Result:
    """Welch's t-test or a Pearson correlation. With `block`, the same question
    asked only inside each block (ordinary least squares with one intercept per
    block), which is what "compared like with like" means."""
    if c.kind == "same":
        return _same(y, x, c, block)
    n = len(y)
    want = 1 if c.kind == "difference" else c.direction
    if n < 4:
        return NOTHING
    if block is not None:
        code, _ = pd.factorize(block)
        b = code.max() + 1
        cnt = np.bincount(code)
        xr = x - (np.bincount(code, x) / cnt)[code]
        yr = y - (np.bincount(code, y) / cnt)[code]
        sxx, syy = float(xr @ xr), float(yr @ yr)
        dof = n - b - 1
        if sxx <= 1e-12 or syy <= 1e-12 or dof < 1:
            return NOTHING
        beta = float(xr @ yr) / sxx
        r = float(xr @ yr) / np.sqrt(sxx * syy)
        p = _p(r * np.sqrt(dof / max(1 - r * r, 1e-15)), dof)
        sd = np.sqrt(max(syy - beta * beta * sxx, 1e-15) / dof)
        eff = beta / sd if c.kind == "difference" else r
        return Result(p, float(eff), beta, n, bool(p < ALPHA and np.sign(beta) == want))
    if c.kind == "difference":
        a, b = y[x == 1], y[x == 0]
        if len(a) < 2 or len(b) < 2:
            return NOTHING
        va, vb = a.var(ddof=1), b.var(ddof=1)
        gap = float(a.mean() - b.mean())
        se2 = va / len(a) + vb / len(b)
        if se2 <= 0:
            return NOTHING
        dof = se2 ** 2 / ((va / len(a)) ** 2 / (len(a) - 1) + (vb / len(b)) ** 2 / (len(b) - 1))
        p = _p(gap / np.sqrt(se2), dof)
        if c.outcome_yes and set(np.unique(y)) <= {0.0, 1.0} and min(a.sum(), b.sum(), len(a) - a.sum(), len(b) - b.sum()) < 10:
            # small counts of yes and no: count the possibilities exactly
            p = float(fisher_exact([[a.sum(), len(a) - a.sum()], [b.sum(), len(b) - b.sum()]])[1])
        return Result(p, gap / float(np.sqrt((va + vb) / 2)), gap, n, bool(p < ALPHA and gap > 0))
    sx, sy = x.std(), y.std()
    if sx <= 0 or sy <= 0:
        return NOTHING
    r = float(np.clip(np.mean((x - x.mean()) * (y - y.mean())) / (sx * sy), -1, 1))
    p = _p(r * np.sqrt((n - 2) / max(1 - r * r, 1e-15)), n - 2)
    return Result(p, r, r * sy / sx, n, bool(p < ALPHA and np.sign(r) == want))


def of(w: pd.DataFrame, c: Claim, block: np.ndarray | None = None) -> Result:
    return measure(w["_y"].to_numpy(float), w["_x"].to_numpy(float), c, block)
