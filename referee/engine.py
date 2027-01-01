"""The half that decides.

Gemini proposes a recipe. Before its result can count against anyone, the
recipe sits an exam on data where the right answer is known:

  1. Planted truth. The outcome is replaced by one carrying a strong, real
     effect, with every other column left alone. A recipe that loses an effect
     we planted ourselves is too blunt to accuse anybody.
  2. Placebo. If a recipe removes rows, the same number of rows is removed at
     random instead. If that does just as much damage, the column Gemini
     pointed at was not the reason.

Only then does a broken result count. Every verdict below is computed.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from . import recipes
from .claims import Claim, Result, NOTHING, measure, of

SEED = 20270101
REPEATS = 200
WORLDS = 40
PASS_EXAM = 0.8          # a fair check keeps a planted effect at least this often
PASS_RANDOM = 0.95       # a harmless random change should almost never flip the answer
FRAGILE_SHARE = 0.10     # losing this few random rows should not matter
MAX_POINTS = 600
MAX_COLOURS = 6


def _rng(k: int = 0) -> np.random.Generator:
    return np.random.default_rng(SEED + 7919 * k)


def _sig(v: float) -> float | None:
    return float(f"{v:.5g}") if np.isfinite(v) else None


# ------------------------------------------------------------------ the exam

def plant(w: pd.DataFrame, c: Claim, rng: np.random.Generator) -> pd.DataFrame:
    """Same rows, same columns, new outcome: a strong real effect, one draw of
    noise per independent unit, a little per row."""
    x = w["_x"].to_numpy(float)
    lo, hi = (0.0, 1.0) if c.kind == "difference" else (x.mean(), x.mean() + x.std())
    signal = 2.0 * (x - lo) / (hi - lo) * (1 if c.kind == "difference" else c.direction)
    code = pd.factorize(recipes.labels(w[c.unit]))[0] if c.unit in w.columns else np.arange(len(w))
    noise = rng.normal(0, 1, code.max() + 1)[code] + rng.normal(0, 0.15, len(w))
    y = w["_y"]
    z = signal + noise
    return w.assign(_y=y.mean() + (z - z.mean()) / z.std() * (y.std() or 1.0))


def _sweep(s: recipes.State, col: str, c: Claim) -> list[dict[str, Any]]:
    y, x = s.w["_y"].to_numpy(float), s.w["_x"].to_numpy(float)
    b, lv = s.block(), recipes.labels(s.w[col]).to_numpy()
    out = []
    for level in pd.unique(lv):
        k = lv != level
        r = measure(y[k], x[k], c, None if b is None else b[k])
        if np.isfinite(r.p):
            out.append({"level": str(level), "removed": int((~k).sum()), "r": r})
    return out


def exam(w: pd.DataFrame, c: Claim, steps: list[dict[str, Any]]) -> float:
    """Share of planted worlds in which the recipe keeps the planted effect."""
    sweep = steps[-1]["do"] == "leave_out_each"
    held = []
    for k in range(8 if sweep else WORLDS):
        s = recipes.run(recipes.start(plant(w, c, _rng(k))), steps, c, _rng(1000 + k))
        if sweep:
            rows = _sweep(s, steps[-1]["column"], c)
            held += [r["r"].holds for r in rows] or [False]
        else:
            held.append(of(s.w, c, s.block()).holds)
    return float(np.mean(held))


def placebo(s: recipes.State, c: Claim, drop: np.ndarray) -> float:
    """Remove as many random rows from each group as the recipe removed."""
    y, x = s.w["_y"].to_numpy(float), s.w["_x"].to_numpy(float)
    b, rng = s.block(), _rng(5)
    strata = [x == v for v in (0.0, 1.0)] if c.kind == "difference" else [np.ones(len(x), bool)]
    held = []
    for _ in range(REPEATS):
        keep = np.ones(len(x), bool)
        for m in strata:
            idx = np.flatnonzero(m)
            keep[rng.choice(idx, int((drop & m).sum()), replace=False)] = False
        held.append(measure(y[keep], x[keep], c, None if b is None else b[keep]).holds)
    return float(np.mean(held))


# --------------------------------------------------------------- what to draw

def sample_rows(w: pd.DataFrame) -> np.ndarray:
    n = len(w)
    return np.arange(n) if n <= MAX_POINTS else np.sort(_rng(9).choice(n, MAX_POINTS, replace=False))


def _line(y: np.ndarray, x: np.ndarray, c: Claim) -> list[float | None]:
    if c.kind == "difference":
        return [_sig(y[x == 0].mean()) if (x == 0).any() else None,
                _sig(y[x == 1].mean()) if (x == 1).any() else None]
    sx = x.var()
    slope = np.mean((x - x.mean()) * (y - y.mean())) / sx if sx > 0 else 0.0
    return [_sig(slope), _sig(y.mean() - slope * x.mean())]


def base_plot(w: pd.DataFrame, c: Claim) -> dict[str, Any]:
    idx = sample_rows(w)
    x, y = w["_x"].to_numpy(float), w["_y"].to_numpy(float)
    return {"kind": c.kind, "points": [[_sig(x[i]), _sig(y[i])] for i in idx],
            "line": _line(y, x, c), "xlabel": c.predictor,
            "ylabel": f"{c.outcome} = {c.outcome_yes}" if c.outcome_yes else c.outcome,
            "groups": [c.low or "everyone else", c.high] if c.kind == "difference" else None,
            "binary": bool(c.outcome_yes), "shown": len(idx), "rows": len(w)}


def _frame(w: pd.DataFrame, s: recipes.State, c: Claim, steps: list[dict[str, Any]],
           gone: np.ndarray | None = None) -> dict[str, Any]:
    """Where every original dot ends up once the recipe has run."""
    x, y = s.w["_x"].to_numpy(float).copy(), s.w["_y"].to_numpy(float).copy()
    b = s.block()
    alive = np.ones(len(x), bool) if gone is None else ~gone
    names, tag = None, None
    if b is not None:
        code, lab = pd.factorize(b)
        cnt = np.bincount(code)
        mx, my = (np.bincount(code, x) / cnt)[code], (np.bincount(code, y) / cnt)[code]
        gx, gy = x.mean(), y.mean()
        if c.kind == "association":
            x, y = x - mx + gx, y - my + gy
        else:
            beta = measure(y, x, c, b).gap
            if np.isfinite(beta):
                y = y - (my - beta * mx) + (gy - beta * gx)
        if len(lab) <= MAX_COLOURS:
            names, tag = [str(v).replace("\x1f", ", ") for v in lab], code
    idx, pts, tags = sample_rows(w), [], []
    for i in idx:
        o = s.owner[i]
        ok = o >= 0 and alive[o]
        pts.append([_sig(x[o]), _sig(y[o])] if ok else None)
        tags.append(int(tag[o]) if tag is not None and o >= 0 else None)
    return {"points": pts, "line": _line(y[alive], x[alive], c),
            "tags": tags if names else None, "names": names,
            "rescaled": any(t["do"] == "ranks" for t in steps),
            "merged": any(t["do"] == "average_per" for t in steps)}


# ---------------------------------------------------------------- the verdict

def _pct(v: float) -> str:
    return f"{v:.0%}"


def check(w: pd.DataFrame, c: Claim, base: Result, raw: dict[str, Any]) -> dict[str, Any]:
    """Run one proposed recipe and return its verdict, or why it was set aside."""
    out: dict[str, Any] = {"name": str(raw.get("name") or "")[:80], "noticed": str(raw.get("noticed") or "")[:400]}
    try:
        steps = recipes.clean(raw.get("steps") or [], w, c)
    except ValueError as exc:
        return {**out, "verdict": "refused", "did": "", "note": f"Not run: {exc}.", "steps": []}
    kinds = [s["do"] for s in steps]
    out.update(steps=steps, did=recipes.describe(steps))
    s0 = recipes.start(w)

    # Is there anything to compare once we insist on like with like?
    for st in steps:
        if st["do"] in ("compare_within", "shuffle_within"):
            g = w.groupby(recipes.labels(w[st["column"]]))["_x"]
            if g.nunique().max() == 1 and g.size().max() > 1:
                col, k = st["column"], w[st["column"]].nunique()
                return {**out, "verdict": "cannot_tell", "after": None, "exam": None,
                        "note": f"Every {col} is entirely on one side of the comparison, so nothing here can tell "
                                f"{c.predictor} apart from {col}. If {c.predictor} was decided per {col}, there "
                                f"are {k} samples, not {len(w)}.",
                        "frame": {**_frame(w, s0, c, []), **_tags(w, st["column"])}}

    if kinds[-1] == "leave_out_each":
        if len(steps) > 1:
            before = check(w, c, base, {**raw, "steps": steps[:-1]})
            if before["verdict"] in FAILS + ("blunt",):
                return before          # it had already failed before anything was left out
        return {**out, **_leave_out(w, c, steps)}

    vanish = "shuffle_within" in kinds
    loops = REPEATS if set(kinds) & recipes.RANDOM else 1
    first, res = None, []
    for k in range(loops):
        s = recipes.run(s0, steps, c, _rng(2000 + k))
        r = of(s.w, c, s.block())
        res.append(r)
        first = first or (s, r)
    s, r = first
    rate = float(np.mean([q.holds for q in res]))
    if loops > 1:
        r = sorted(res, key=lambda q: q.p if np.isfinite(q.p) else 2)[len(res) // 2]
    out.update(after=r.as_dict(), held=rate if loops > 1 else None, frame=_frame(w, s, c, steps), exam=None)

    if vanish:
        if rate > 0.2:
            return {**out, "verdict": "broke", "note": f"The effect is still there in {_pct(rate)} of shuffles. "
                    "It comes from differences between the blocks, not from the comparison in the sentence."}
        return {**out, "verdict": "vanished", "note": f"Shuffled {loops} times, the effect disappeared, as a real one should."}

    removed = s.owner < 0
    unchanged = (kinds == ["undo_rounding"] and np.isfinite(r.effect)
                 and abs(r.effect - base.effect) < 0.01 * abs(base.effect))
    if unchanged and rate == 1.0:
        return {**out, "verdict": "idle", "note": "This changes nothing here, so it says nothing either way."}
    grade = exam(w, c, steps)
    out["exam"] = {"planted": grade}
    need = PASS_RANDOM if loops > 1 else 1.0
    if rate >= need:
        return {**out, "verdict": "held", "note": "The conclusion holds."}
    if grade < PASS_EXAM:
        return {**out, "verdict": "blunt", "note": f"Set aside. This check also loses a strong effect we planted "
                f"ourselves (it kept it {_pct(grade)} of the time), so failing it proves nothing. Usually "
                f"that means too little data is left: {len(s.w)} rows here."}
    if removed.any() and kinds[0] in recipes.REMOVES_ROWS and "average_per" not in kinds:
        rest = [t for t in steps if t["do"] not in recipes.REMOVES_ROWS]
        full = recipes.run(s0, rest, c, _rng(2000))
        if len(full.w) == len(w):
            lucky = placebo(full, c, removed)
            out["exam"]["placebo"] = lucky
            if lucky < PASS_EXAM:
                return {**out, **_not_special(lucky, int(removed.sum()), len(w))}
    want = 1 if c.kind == "difference" else c.direction
    if np.isfinite(r.p) and r.p < 0.05 and np.sign(r.gap) == -want:
        return {**out, "verdict": "broke", "reversed": True, "note": "It does not just disappear. It reverses."}
    if loops > 1:
        return {**out, "verdict": "broke", "note": f"The conclusion survives only {_pct(rate)} of the time. "
                "Digits nobody wrote down are deciding the answer."}
    tail = f" There are {r.n} independent values here, not {len(w)}." if "average_per" in kinds else ""
    return {**out, "verdict": "broke", "note": "The conclusion is gone." + tail}


def _not_special(lucky: float, k: int, n: int) -> dict[str, Any]:
    rows = f"{k} random row{'s' if k != 1 else ''}"
    if k / n <= FRAGILE_SHARE:
        return {"verdict": "broke", "note": f"It is not about which rows go. Losing any {rows} out of {n} "
                f"undoes the conclusion {_pct(1 - lucky)} of the time, so it is balanced on a knife edge."}
    return {"verdict": "blunt", "note": f"Set aside. Removing {rows} does the same damage "
            f"{_pct(1 - lucky)} of the time, so this column is not the reason."}


def _tags(w: pd.DataFrame, col: str) -> dict[str, Any]:
    code, lab = pd.factorize(recipes.labels(w[col]))
    if len(lab) > MAX_COLOURS:
        return {"tags": None, "names": None}
    return {"tags": [int(code[i]) for i in sample_rows(w)], "names": [str(v) for v in lab]}


def _leave_out(w: pd.DataFrame, c: Claim, steps: list[dict[str, Any]]) -> dict[str, Any]:
    col = steps[-1]["column"]
    s = recipes.run(recipes.start(w), steps[:-1], c, _rng(2000))
    rows = _sweep(s, col, c)
    if not rows:
        return {"verdict": "blunt", "after": None, "exam": None, "frame": None,
                "note": f"Leaving out a {col} leaves nothing to compare."}
    worst = max(rows, key=lambda q: (not q["r"].holds, q["r"].p))
    gone = (recipes.labels(s.w[col]) == worst["level"]).to_numpy()
    bad = [q for q in rows if not q["r"].holds]
    out = {"after": worst["r"].as_dict(), "frame": {**_frame(w, s, c, steps, gone), **_tags(w, col)},
           "sweep": [{"level": q["level"], "p": _sig(q["r"].p), "holds": q["r"].holds} for q in rows],
           "exam": {"planted": exam(w, c, steps)}}
    if not bad:
        return {**out, "verdict": "held", "note": f"It holds whichever {col} is left out ({len(rows)} tried)."}
    if out["exam"]["planted"] < PASS_EXAM:
        return {**out, "verdict": "blunt", "note": f"Set aside. Leaving out one {col} also loses an effect we planted "
                f"ourselves, so there is too little data for this check to mean anything."}
    lucky = out["exam"]["placebo"] = placebo(s, c, gone)
    if lucky < PASS_EXAM:
        return {**out, **_not_special(lucky, int(gone.sum()), len(s.w))}
    if len(bad) == 1:
        note = f"Leave out {col} {bad[0]['level']} and the conclusion is gone."
    else:
        note = f"Leaving out any one of {len(bad)} of the {len(rows)} levels of {col} is enough to lose the conclusion."
    return {**out, "verdict": "broke", "note": note}


FAILS = ("broke", "cannot_tell")
