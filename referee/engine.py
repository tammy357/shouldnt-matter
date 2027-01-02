"""The half that decides.

Gemini proposes a recipe. Before its result can count against anyone, the
recipe sits an exam on data where the right answer is known:

  1. Planted truth. The outcome is replaced by one carrying a strong, real
     effect, with every other column left alone. A recipe that loses an effect
     we planted ourselves is too blunt to accuse anybody.
  2. Placebo. If a recipe removes rows, the same number of rows is removed at
     random instead. If that does just as much damage, the column Gemini
     pointed at was not the reason.
  3. Steady trend. If a recipe says a trend is really one jump, or depends on
     where you start, it is tried on made-up data with a steady trend of the
     same size. If that often looks just as bad, the recipe proves nothing.

Only then does a broken result count. Every verdict below is computed.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import pandas as pd

from . import recipes
from .claims import Claim, Result, NOTHING, grouped, measure, of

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


def survives(r: Result, c: Claim) -> bool:
    """Is the sentence still standing? For "these are the same", too little data
    to be sure is not a contradiction; only finding a difference is."""
    return bool(np.isfinite(r.p) and not r.differs) if c.kind == "same" else r.holds


# ------------------------------------------------------------------ the exam

def plant(w: pd.DataFrame, c: Claim, rng: np.random.Generator) -> pd.DataFrame:
    """Same rows, same columns, new outcome: a strong real effect, one draw of
    noise per independent unit, a little per row."""
    x = w["_x"].to_numpy(float)
    lo, hi = (0.0, 1.0) if grouped(c) else (x.mean(), x.mean() + x.std())
    size = {"difference": 2.0, "association": 2.0 * c.direction, "same": 0.0}[c.kind]
    signal = size * (x - lo) / (hi - lo)
    code = pd.factorize(recipes.labels(w[c.unit]))[0] if c.unit in w.columns else np.arange(len(w))
    noise = rng.normal(0, 1, code.max() + 1)[code] + rng.normal(0, 0.15, len(w))
    y = w["_y"]
    z = signal + noise
    return w.assign(_y=y.mean() + (z - z.mean()) / z.std() * (y.std() or 1.0))


def _sweep(s: recipes.State, step: dict[str, Any], c: Claim) -> list[dict[str, Any]]:
    """Every version of a check that has several: one level left out at a time,
    one level alone at a time, or one shorter stretch of time at a time."""
    y, x = s.w["_y"].to_numpy(float), s.w["_x"].to_numpy(float)
    b, do = s.block(), step["do"]
    if do == "move_window":
        masks = recipes.windows(x)
    else:
        lv = recipes.labels(s.w[step["column"]]).to_numpy()
        masks = [(str(v), lv == v if do == "inside_each" else lv != v) for v in pd.unique(lv)]
    out = []
    for name, k in masks:
        r = measure(y[k], x[k], c, None if b is None else b[k])
        if not np.isfinite(r.p):
            continue
        if do == "inside_each":      # several looks, so each one has to be more convincing
            d = measure(y[k], x[k], replace(c, kind="difference"), None if b is None else b[k])
            r = replace(r, differs=bool(d.p < 0.05 / len(masks)))
        out.append({"level": name, "removed": int((~k).sum()), "r": r, "keep": k, "ok": survives(r, c)})
    return out


def exam(w: pd.DataFrame, c: Claim, steps: list[dict[str, Any]]) -> float:
    """Share of planted worlds in which the recipe keeps the planted effect."""
    sweep = steps[-1]["do"] in recipes.SWEEPS
    held = []
    for k in range(8 if sweep else WORLDS):
        s = recipes.run(recipes.start(plant(w, c, _rng(k))), steps, c, _rng(1000 + k))
        if sweep:
            rows = _sweep(s, steps[-1], c)
            held += [r["ok"] for r in rows] or [False]
        else:
            held.append(survives(of(s.w, c, s.block()), c))
    return float(np.mean(held))


def placebo(s: recipes.State, c: Claim, drop: np.ndarray) -> float:
    """Remove as many random rows from each group as the recipe removed."""
    y, x = s.w["_y"].to_numpy(float), s.w["_x"].to_numpy(float)
    b, rng = s.block(), _rng(5)
    strata = [x == v for v in (0.0, 1.0)] if grouped(c) else [np.ones(len(x), bool)]
    held = []
    for _ in range(REPEATS):
        keep = np.ones(len(x), bool)
        for m in strata:
            idx = np.flatnonzero(m)
            keep[rng.choice(idx, int((drop & m).sum()), replace=False)] = False
        held.append(survives(measure(y[keep], x[keep], c, None if b is None else b[keep]), c))
    return float(np.mean(held))


def steady(w: pd.DataFrame, c: Claim, looks_bad) -> float:
    """How often does a perfectly steady trend of this size, with this much
    scatter, look as bad as the real data did?"""
    x, y, rng = w["_x"].to_numpy(float), w["_y"].to_numpy(float), _rng(6)
    b, a = np.polyfit(x, y, 1)
    left = y - a - b * x
    return float(np.mean([looks_bad(x, a + b * x + rng.permutation(left)) for _ in range(REPEATS)]))


def _jumpiness(x: np.ndarray, y: np.ndarray) -> float:
    """How much better one jump explains the data than a straight line does."""
    early = x <= recipes.biggest_jump(x, y)
    flat = np.where(early, y[early].mean(), y[~early].mean())
    line = np.polyval(np.polyfit(x, y, 1), x)
    return float((np.sum((y - line) ** 2) - np.sum((y - flat) ** 2)) / np.sum((y - y.mean()) ** 2))


# --------------------------------------------------------------- what to draw

def sample_rows(w: pd.DataFrame) -> np.ndarray:
    n = len(w)
    return np.arange(n) if n <= MAX_POINTS else np.sort(_rng(9).choice(n, MAX_POINTS, replace=False))


def _line(y: np.ndarray, x: np.ndarray, c: Claim) -> list[float | None]:
    if grouped(c):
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
            "groups": [c.low or "everyone else", c.high] if grouped(c) else None,
            "margin": c.margin or None, "binary": bool(c.outcome_yes), "shown": len(idx), "rows": len(w)}


def _frame(w: pd.DataFrame, s: recipes.State, c: Claim, steps: list[dict[str, Any]],
           gone: np.ndarray | None = None) -> dict[str, Any]:
    """Where every original dot ends up once the recipe has run."""
    x, y = s.w["_x"].to_numpy(float).copy(), s.w["_y"].to_numpy(float).copy()
    b = s.block()
    alive = np.ones(len(x), bool) if gone is None else ~gone
    names, tag = None, None
    pieces = None
    if s.blocks == [recipes.JUMP]:          # leave the dots alone and draw a trend on each side
        code, lab = pd.factorize(b)
        names, tag, pieces = [str(v) for v in lab], code, []
        for k in range(len(lab)):
            m = code == k
            g, i0 = np.polyfit(x[m], y[m], 1)
            pieces.append([_sig(v) for v in (x[m].min(), i0 + g * x[m].min(), x[m].max(), i0 + g * x[m].max())])
    elif b is not None:
        code, lab = pd.factorize(b)
        cnt = np.bincount(code)
        mx, my = (np.bincount(code, x) / cnt)[code], (np.bincount(code, y) / cnt)[code]
        gx, gy = x.mean(), y.mean()
        if not grouped(c):
            x, y = x - mx + gx, y - my + gy
        else:
            beta = measure(y, x, replace(c, kind="difference"), b).gap
            if np.isfinite(beta):
                y = y - (my - beta * mx) + (gy - beta * gx)
        if len(lab) <= MAX_COLOURS:
            names, tag = [str(v).replace("\x1f", ", ") for v in lab], code
    seen = s.w["_y"].to_numpy(float) if c.outcome_yes and b is not None else y     # a yes stays a yes; only the line moves
    idx, pts, tags = sample_rows(w), [], []
    for i in idx:
        o = s.owner[i]
        ok = o >= 0 and alive[o]
        pts.append([_sig(x[o]), _sig(seen[o])] if ok else None)
        tags.append(int(tag[o]) if tag is not None and o >= 0 else None)
    return {"points": pts, "line": _line(y[alive], x[alive], c),
            "tags": tags if names else None, "names": names, "pieces": pieces,
            "rescaled": any(t["do"] == "ranks" for t in steps),
            "merged": any(t["do"] == "average_per" for t in steps)}


# ---------------------------------------------------------------- the verdict

def _pct(v: float) -> str:
    return f"{v:.0%}"


def repeats(w: pd.DataFrame, c: Claim, checks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Leaves from one plant are not separate plants. If some column names a
    thing measured several times, always on the same side of the comparison, and
    Gemini did not ask about it, code does. The widest such thing counts."""
    if c.kind != "difference":
        return []
    asked = {r["steps"][0].get("column") for r in checks                 # only these two, on their own, settle it
             if len(r.get("steps") or []) == 1 and r["steps"][0].get("do") in ("average_per", "compare_within")}
    best = None
    for col in w.columns:
        if str(col).startswith("_") or col in (c.outcome, c.predictor) or pd.api.types.is_float_dtype(w[col]):
            continue
        g = w.groupby(recipes.labels(w[col]))["_x"]
        size, side = g.size(), g.first()
        if g.nunique().max() == 1 and size.min() >= 2 and side.value_counts().reindex([0.0, 1.0]).fillna(0).min() >= 3:
            if best is None or len(size) < best[1]:
                best = (col, len(size))
    if best is None or best[0] in asked:
        return []
    name = str(best[0]).replace("_", " ")
    return [{"name": "repeats", "noticed": f"Each {name} appears in several rows, which could be counted as if they were separate.",
             "steps": [{"do": "average_per", "column": best[0]}]}]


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
                # Nothing to compare inside a shop that only ever had one display. But
                # there is still a fair question left: with one value per shop, is the
                # gap between the shops themselves bigger than luck?
                once = check(w, c, base, {**raw, "steps": [{"do": "average_per", "column": col}]}) if c.kind == "difference" else {}
                if once.get("verdict") == "held":
                    return {**once, "note": f"Every {col} is entirely on one side, so none can be compared with itself. "
                            f"Counting each {col} once instead, the conclusion still holds."}
                if once.get("verdict") == "broke":
                    return once
                return {**out, "verdict": "cannot_tell", "after": None, "exam": None,
                        "note": f"Every {col} is entirely on one side of the comparison, so nothing here can tell "
                                f"{c.predictor} apart from {col}. If {c.predictor} was decided per {col}, there "
                                f"are {k} samples, not {len(w)}.",
                        "frame": {**_frame(w, s0, c, []), **_tags(w, st["column"])}}

    if kinds[-1] in recipes.SWEEPS:
        if len(steps) > 1:
            before = check(w, c, base, {**raw, "steps": steps[:-1]})
            if before["verdict"] in FAILS + ("blunt",):
                return before          # it had already failed before anything was left out
        return {**out, **_try_all(w, c, steps)}

    vanish = "shuffle_within" in kinds
    loops = REPEATS if set(kinds) & recipes.RANDOM else 1
    first, res = None, []
    for k in range(loops):
        s = recipes.run(s0, steps, c, _rng(2000 + k))
        r = of(s.w, c, s.block())
        res.append(r)
        first = first or (s, r)
    s, r = first
    rate = float(np.mean([survives(q, c) for q in res]))
    if loops > 1:
        r = sorted(res, key=lambda q: q.p if np.isfinite(q.p) else 2)[len(res) // 2]
    out.update(after=r.as_dict(), held=rate if loops > 1 else None, frame=_frame(w, s, c, steps), exam=None)

    if vanish:
        if rate > 0.2:
            # Some of the pattern lives between the groups. That only sinks the
            # sentence if nothing is left inside them, so look there directly.
            inside = [{**t, "do": "compare_within"} if t["do"] == "shuffle_within" else t for t in steps]
            if check(w, c, base, {"steps": inside})["verdict"] not in FAILS:
                return {**out, "verdict": "held", "note": "Part of this pattern comes from differences between the groups, "
                        "but it is still there inside them."}
            return {**out, "verdict": "broke", "note": f"The effect is still there in {_pct(rate)} of shuffles. "
                    "It comes from differences between the groups, not from the comparison in the sentence."}
        return {**out, "verdict": "vanished", "note": f"Shuffled {loops} times, the effect disappeared, as a real one should."}

    removed = s.owner < 0
    unchanged = (kinds == ["undo_rounding"] and np.isfinite(r.effect)
                 and abs(r.effect - base.effect) < 0.01 * abs(base.effect))
    if unchanged and rate == 1.0:
        return {**out, "verdict": "idle", "note": "This changes nothing here, so it says nothing either way."}
    grade = exam(w, c, steps)
    out["exam"] = {"planted": grade}
    need = PASS_RANDOM if loops > 1 else 1.0
    if c.kind == "same" and rate >= need and not r.holds:
        return {**out, "verdict": "blunt", "note": "Set aside. No difference shows up, but this leaves too little data to "
                f"rule out one that matters ({r.n} independent values)."}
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
    if c.kind == "same":
        return {**out, "verdict": "broke", "note": "There is a real difference once the comparison is made this way."}
    if kinds == ["one_jump"]:
        seen = _jumpiness(w["_x"].to_numpy(float), w["_y"].to_numpy(float))
        lucky = out["exam"]["steady"] = steady(w, c, lambda a, b: _jumpiness(a, b) >= seen)
        if lucky > 0.05:
            return {**out, "verdict": "blunt", "note": f"Set aside. A perfectly steady trend of this size would look "
                    f"this jumpy {_pct(lucky)} of the time."}
        cut = recipes.biggest_jump(w["_x"].to_numpy(float), w["_y"].to_numpy(float))
        return {**out, "verdict": "broke", "note": f"It is not a steady trend. There is one sudden "
                f"{'rise' if c.direction > 0 else 'drop'} after {c.predictor} {cut:g}, and no trend on either side of it."}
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


def _try_all(w: pd.DataFrame, c: Claim, steps: list[dict[str, Any]]) -> dict[str, Any]:
    do, col = steps[-1]["do"], steps[-1]["column"]
    s = recipes.run(recipes.start(w), steps[:-1], c, _rng(2000))
    rows = _sweep(s, steps[-1], c)
    if not rows or (do == "inside_each" and len(rows) < 2):
        return {"verdict": "blunt", "after": None, "exam": None, "frame": None,
                "note": f"There is nothing left to compare when {col} is taken apart."}
    size = lambda r: abs(r.effect) if c.kind == "same" else r.p      # noqa: E731
    worst = max(rows, key=lambda q: (not q["ok"], size(q["r"])))
    gone = ~worst["keep"]
    bad = [q for q in rows if not q["ok"]]
    tags = {} if do == "move_window" else _tags(w, col)
    out = {"after": worst["r"].as_dict(), "frame": {**_frame(w, s, c, steps, gone), **tags},
           "sweep": [{"level": q["level"], "p": _sig(q["r"].p), "holds": q["ok"]} for q in rows], "sweep_kind": do,
           "exam": {"planted": exam(w, c, steps)}}
    if not bad:
        if c.kind == "same" and not any(q["r"].holds for q in rows):
            return {**out, "verdict": "blunt", "note": "Set aside. No difference shows up, but the pieces are too small to be sure."}
        return {**out, "verdict": "held", "note": {
            "leave_out_each": f"It holds whichever {col} is left out ({len(rows)} tried).",
            "inside_each": f"No {col} shows a clear difference on its own ({len(rows)} looked at).",
            "move_window": f"It holds wherever you start or stop ({len(rows)} tried)."}[do]}
    if out["exam"]["planted"] < PASS_EXAM:
        return {**out, "verdict": "blunt", "note": "Set aside. This check also goes wrong on an answer we planted ourselves, "
                "so there is too little data for it to mean anything."}
    if do == "inside_each":
        who = " and ".join(q["level"] for q in bad)
        return {**out, "verdict": "broke", "note": f"Look only where {col} is {who} and there is a real difference. "
                "Mixing the groups together had hidden it."}
    if do == "move_window":
        k = next(i for i, q in enumerate(rows) if q is worst)

        def lost(x, y):
            q = _sweep(recipes.start(s.w.assign(_x=x, _y=y)), steps[-1], c)
            return k < len(q) and not q[k]["ok"]
        lucky = out["exam"]["steady"] = steady(s.w, c, lost)
        if lucky > 1 - PASS_EXAM:
            return {**out, "verdict": "blunt", "note": f"Set aside. Even a perfectly steady trend of this size would be lost "
                    f"{_pct(lucky)} of the time with that much data gone."}
        return {**out, "verdict": "broke", "note": f"The trend depends on where you look. {worst['level'].capitalize()}, it is gone."}
    lucky = out["exam"]["placebo"] = placebo(s, c, gone)
    if lucky < PASS_EXAM:
        return {**out, **_not_special(lucky, int(gone.sum()), len(s.w))}
    if len(bad) == 1:
        note = f"Leave out {col} {bad[0]['level']} and the conclusion is gone."
    else:
        note = f"Leaving out any one of {len(bad)} of the {len(rows)} levels of {col} is enough to lose the conclusion."
    return {**out, "verdict": "broke", "note": note}


FAILS = ("broke", "cannot_tell", "wording")
