"""What happened, in sentences that code can stand behind.

A rewritten conclusion has to carry two things: what is true of all the rows,
and what became of it once the comparison was fair. Both are known to code, so
both are written here, and Gemini's sentence is checked against them.
"""
from __future__ import annotations

import re
from typing import Any

from .claims import Claim

_UNITS = re.compile(r"[ _](mm|cm|m|km|g|kg|usd|pct)$", re.I)


def words(name: str) -> str:
    name = _UNITS.sub("", str(name))
    return re.sub(r"\s+", " ", re.sub(r"_(band|id)$", "", name).replace("_", " ")).strip().lower()


def facts(c: Claim, findings: list[dict[str, Any]]) -> list[str]:
    """Empty when no broken check lends itself to a plain statement."""
    if c.kind not in ("difference", "association"):
        return []
    y, x = words(c.outcome), words(c.predictor)
    if c.outcome_yes:
        y = f"the share with {y} {words(c.outcome_yes)}" if words(c.outcome_yes) not in ("yes", "true", "1") else f"the share {y}"
    other = str(c.low) if c.low else "everyone else"
    way = {True: "higher", False: "lower"}
    up = c.direction > 0 if c.kind == "association" else True
    if c.kind == "association":
        whole, turned = f"Overall, {y} is {way[up]} where {x} is higher.", f"{y} is {way[not up]} where {x} is higher"
        none = f"{x} makes no clear difference to {y}"
    else:
        whole, turned = f"Overall, {y} is higher for {c.high} than for {other}.", f"{y} is lower for {c.high} than for {other}"
        none = f"there is no clear difference in {y} between {c.high} and {other}"
    best: tuple[int, str] | None = None
    for f in findings:
        steps = f.get("steps") or []
        if f.get("verdict") != "broke" or len(steps) != 1:
            continue
        do, col = steps[0].get("do"), words(steps[0].get("column") or "")
        alike = f"But among those with {'a similar' if str(steps[0].get('column')).endswith('_band') else 'the same'} {col}, "
        if do in ("compare_within", "shuffle_within") and f.get("reversed"):
            found = (0, alike + turned + ".")
        elif do == "compare_within":
            found = (1, alike + none + ".")
        elif do == "average_per":
            found = (2, f"But with one averaged value for each {col}, that could easily be luck.")
        else:
            continue
        if best is None or found[0] < best[0]:
            best = found
    return [whole, best[1]] if best else []
