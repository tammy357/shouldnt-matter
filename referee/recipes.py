"""Checks are recipes: one to three small, safe steps.

Gemini does not pick from a list of finished checks and it does not write code
that runs here. It composes these steps, so it can invent a check nobody
listed ("only the first visit of each patient, compared inside each clinic")
while the steps themselves stay something code can validate, run and explain.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from .claims import Claim, grouped

STEPS = {
    "average_per": "give each level of `column` a single averaged value. Use when rows are repeats of one animal, person, sample or plate",
    "first_per": "keep only the first row of each level of `column`",
    "compare_within": "compare only rows that share the same level of `column`, like with like. Use when `column` could drive both sides",
    "keep_only": "keep rows where `column` is `value` (text), or is above/below `value` (numbers, set `side`)",
    "trim": "remove the `percent` most extreme rows of a numeric `column`; `side` is top, bottom or both",
    "ranks": "replace a measurement `column` by ranks, so a few huge values stop dominating",
    "undo_rounding": "give back the digits rounding removed from a measurement `column`",
    "shuffle_within": "shuffle the outcome among rows sharing the same level of `column`. A real effect must VANISH",
    "leave_out_each": "leave out every level of `column`, one at a time. Must be the last step",
    "one_jump": "only when two measurements rise or fall together and `column` is the one that comes first, such as a year: is it a steady trend, or one sudden jump with nothing going on either side of it?",
    "move_window": "only for change over time, `column` is the year or date number: start later or stop earlier and see if the trend is still there. Catches a handpicked start or end. Must be the last step",
    "inside_each": "only for a claim that two groups are THE SAME: look inside each level of `column` separately, because opposite differences can cancel out. Must be the last step",
}
MEASUREMENT_ONLY = {"ranks", "undo_rounding"}
REMOVES_ROWS = {"first_per", "keep_only", "trim", "leave_out_each"}
SWEEPS = {"leave_out_each", "move_window", "inside_each"}
RANDOM = {"undo_rounding", "shuffle_within"}
MAX_STEPS, MAX_LEVELS = 3, 200


def labels(col: pd.Series) -> pd.Series:
    """Any column as text, with blanks kept as a level of their own."""
    return col.astype(object).where(col.notna(), "(blank)").astype(str)


JUMP = "_side"            # which side of the biggest jump a row falls on


@dataclass
class State:
    w: pd.DataFrame
    owner: np.ndarray                       # original row -> current row, -1 if gone
    blocks: list[str] = field(default_factory=list)

    def block(self) -> np.ndarray | None:
        if not self.blocks:
            return None
        out = labels(self.w[self.blocks[0]])
        for col in self.blocks[1:]:
            out = out + "\x1f" + labels(self.w[col])
        return out.to_numpy()


def retells(w: pd.DataFrame, col: str, c: Claim) -> bool:
    """Is this column one of the two things in the sentence, cut into bands?
    Then comparing inside it holds still the very thing being tested. Spending
    never seems to matter among places that spend the same. Bands follow one
    another with no overlap and no more of a gap than there is inside them,
    which is what tells them from groups that merely sit far apart. A few real
    groups can fall like that by luck, so their name has to agree as well."""
    g, word = labels(w[col]), lambda s: {p for p in re.split(r"[^a-z]+", str(s).lower()) if len(p) > 2}
    for v, called in (("_x", c.predictor), ("_y", c.outcome)):
        if g.nunique() < 5 and not word(col) & word(called):
            continue
        x = w[v] if v in w else None
        if x is None or not pd.api.types.is_numeric_dtype(x) or x.nunique() < 12 or x.nunique() <= g.nunique():
            continue
        ok = x.notna() & w[col].notna()
        if ok.sum() < 20 or g[ok].nunique() < 2:
            continue
        t = pd.DataFrame({"g": g[ok], "x": x[ok].astype(float)}).sort_values("x", kind="stable")
        ends = t.groupby("g")["x"].agg(["min", "max"]).sort_values(["min", "max"])
        gaps = ends["min"].to_numpy()[1:] - ends["max"].to_numpy()[:-1]
        inside = t.groupby("g")["x"].diff().max()
        if (gaps >= 0).all() and (gaps <= inside).all():
            return True
    return False


def clean(raw: list[dict[str, Any]], w: pd.DataFrame, c: Claim) -> list[dict[str, Any]]:
    """Return usable steps or raise ValueError saying, in plain words, why not."""
    if not raw:
        raise ValueError("it has no steps")
    if len(raw) > MAX_STEPS:
        raise ValueError("it has too many steps")
    out = []
    for i, s in enumerate(raw):
        do, col = s.get("do"), s.get("column")
        if do not in STEPS:
            raise ValueError(f"{do!r} is not a step this app knows")
        if col not in w.columns or str(col).startswith("_"):
            raise ValueError(f"there is no column called {col!r}")
        step = {"do": do, "column": col}
        claimed = col in (c.outcome, c.predictor)
        levels = w[col].nunique(dropna=True)
        if do in MEASUREMENT_ONLY:
            if not (col == c.outcome or (col == c.predictor and c.kind == "association")) or c.outcome_yes:
                raise ValueError(f"{col} is not a measurement this sentence uses")
            if do == "ranks" and c.kind == "same":
                raise ValueError("ranks have no units, so there is no way to say how small a gap is small enough")
        elif do == "trim":
            if not pd.api.types.is_numeric_dtype(w[col]):
                raise ValueError(f"{col} is not a number")
            step["percent"] = float(np.clip(float(s.get("percent") or 5), 1, 25))
            step["side"] = s.get("side") if s.get("side") in ("top", "bottom", "both") else "both"
        elif do == "keep_only":
            if claimed:
                raise ValueError(f"picking rows by {col} would rig the comparison itself")
            val = str(s.get("value") or "")
            if s.get("side") in ("above", "below"):
                try:
                    step["value"] = float(val)
                except ValueError:
                    raise ValueError(f"{val!r} is not a number") from None
                if not pd.api.types.is_numeric_dtype(w[col]):
                    raise ValueError(f"{col} is not a number")
                step["side"] = s["side"]
            else:
                if val not in set(labels(w[col])):
                    raise ValueError(f"no rows have {col} = {val!r}")
                step["value"] = val
        elif do in ("one_jump", "move_window"):
            if c.kind != "association" or col != c.predictor:
                raise ValueError(f"{do.replace('_', ' ')} only makes sense for the measurement a trend runs along")
            if w["_x"].nunique() < 12:
                raise ValueError(f"{col} has too few different values to look for that")
        else:
            if claimed:
                raise ValueError(f"{col} is part of the sentence itself")
            if do in ("compare_within", "shuffle_within", "inside_each") and retells(w, col, c):
                raise ValueError(f"{col.replace('_', ' ')} is one of the two things in the sentence cut into bands, so comparing inside it would hold still the very thing being tested")
            if do == "inside_each":
                if c.kind != "same":
                    raise ValueError("looking inside each group separately is for sentences that say two things are the same")
                if not 2 <= levels <= 12:
                    raise ValueError(f"{col} has {levels} levels, which cannot be looked at one by one")
            if do == "shuffle_within" and c.kind == "same":
                raise ValueError("there is no effect to shuffle away")
            if do == "leave_out_each":
                if levels > MAX_LEVELS or levels < 2:
                    raise ValueError(f"{col} has {levels} levels, which cannot be left out one at a time")
            if do == "average_per" and grouped(c):
                if w.groupby(labels(w[col]))["_x"].nunique().max() > 1:
                    raise ValueError(f"each {col} contains both groups, so averaging over it would mix them")
        if do in SWEEPS and i != len(raw) - 1:
            raise ValueError("a check that tries every version of something has to come last")
        out.append(step)
    return out


def biggest_jump(x: np.ndarray, y: np.ndarray) -> float:
    """The single cut that best splits y into two flat levels. Anything up to
    and including the returned x is before it. Each side keeps a tenth of the
    rows, so one odd point at the end cannot be called a jump."""
    o = np.argsort(x, kind="stable")
    xs, ys, n = x[o], y[o], len(x)
    k = np.arange(1, n)
    left = np.cumsum(ys)[:-1]
    gain = left ** 2 / k + (ys.sum() - left) ** 2 / (n - k)
    ok = (xs[1:] > xs[:-1]) & (k >= max(4, n // 10)) & (n - k >= max(4, n // 10))
    return float(xs[int(np.argmax(np.where(ok, gain, -np.inf)))])


def windows(x: np.ndarray) -> list[tuple[str, np.ndarray]]:
    """Start a tenth, a fifth, three tenths later, or stop that much earlier."""
    out = []
    for q in (0.1, 0.2, 0.3):
        lo, hi = np.quantile(x, q), np.quantile(x, 1 - q)
        out += [(f"starting at {x[x >= lo].min():g}", x >= lo), (f"stopping at {x[x <= hi].max():g}", x <= hi)]
    return out


def recorded_step(x: np.ndarray) -> float:
    x = x[np.isfinite(x)]
    for d in range(0, 9):
        if np.allclose(x, np.round(x, d), rtol=0, atol=1e-9):
            return 10.0 ** -d
    return 0.0


def _take(s: State, keep: np.ndarray) -> State:
    new = np.full(len(s.w), -1)
    new[keep] = np.arange(int(keep.sum()))
    owner = np.where(s.owner >= 0, new[s.owner], -1)
    return State(s.w[keep].reset_index(drop=True), owner, list(s.blocks))


def start(w: pd.DataFrame) -> State:
    return State(w, np.arange(len(w)))


def run(state: State, steps: list[dict[str, Any]], c: Claim, rng: np.random.Generator) -> State:
    """Apply every step except the sweeps, which the engine tries one by one."""
    s = state
    for st in steps:
        do, col = st["do"], st["column"]
        w = s.w
        target = "_y" if col == c.outcome else "_x" if col == c.predictor else col
        if do == "average_per":
            code, _ = pd.factorize(labels(w[col]))
            agg = {k: ("mean" if k in ("_x", "_y") else "first") for k in w.columns if k != col}
            g = w.assign(_u=code).groupby("_u", sort=True).agg({**agg, col: "first"}).reset_index(drop=True)
            s = State(g[w.columns], np.where(s.owner >= 0, code[s.owner], -1), list(s.blocks))
        elif do == "first_per":
            s = _take(s, ~labels(w[col]).duplicated().to_numpy())
        elif do == "compare_within":
            s = State(w, s.owner, s.blocks + [col])
        elif do == "one_jump":
            cut = biggest_jump(w["_x"].to_numpy(float), w["_y"].to_numpy(float))
            side = np.where(w["_x"] <= cut, f"up to {cut:g}", f"after {cut:g}")
            s = State(w.assign(**{JUMP: side}), s.owner, s.blocks + [JUMP])
        elif do == "keep_only":
            if "side" in st:
                v = pd.to_numeric(w[col], errors="coerce")
                keep = (v > st["value"]) if st["side"] == "above" else (v < st["value"])
            else:
                keep = labels(w[col]) == st["value"]
            s = _take(s, keep.to_numpy())
        elif do == "trim":
            r = pd.to_numeric(w[target], errors="coerce").rank(pct=True, method="first").to_numpy()
            q = st["percent"] / 100
            lo = {"top": 0.0, "bottom": q, "both": q / 2}[st["side"]]
            hi = {"top": 1 - q, "bottom": 1.0, "both": 1 - q / 2}[st["side"]]
            s = _take(s, (r > lo) & (r <= hi))
        elif do == "ranks":
            s = State(w.assign(**{target: w[target].rank()}), s.owner, list(s.blocks))
        elif do == "undo_rounding":
            v = w[target].to_numpy(float)
            h = recorded_step(v) / 2
            s = State(w.assign(**{target: v + rng.uniform(-h, h, len(v))}), s.owner, list(s.blocks))
        elif do == "shuffle_within":
            y = w["_y"].to_numpy(float).copy()
            code, _ = pd.factorize(labels(w[col]))
            order = np.argsort(code, kind="stable")
            mixed = np.lexsort((rng.random(len(y)), code))
            y[order] = y[mixed]
            s = State(w.assign(_y=y), s.owner, list(s.blocks))
    return s


def describe(steps: list[dict[str, Any]]) -> str:
    """Written by code from the steps that actually ran, so the description can
    never drift from what was done."""
    say = []
    for st in steps:
        c, do = st["column"], st["do"]
        if do == "keep_only":
            say.append(f"keep only rows where {c} is " + (f"{st['side']} {st['value']:g}" if "side" in st else st["value"]))
        elif do == "trim":
            side = "most extreme" if st["side"] == "both" else st["side"]
            say.append(f"remove the {side} {st['percent']:g}% of {c}")
        else:
            say.append({
                "average_per": f"give each {c} one averaged value",
                "first_per": f"keep only the first row for each {c}",
                "compare_within": f"compare only inside the same {c}",
                "ranks": f"use ranks instead of raw {c}",
                "undo_rounding": f"give {c} back the digits that rounding removed",
                "shuffle_within": f"shuffle the outcome inside each {c}",
                "leave_out_each": f"leave out each {c} in turn",
                "one_jump": f"find the biggest single jump along {c}, then look for a trend on each side of it",
                "move_window": f"start at a later {c}, or stop at an earlier one",
                "inside_each": f"look inside each {c} separately",
            }[do])
    text = ", then ".join(say)
    return text[0].upper() + text[1:]
