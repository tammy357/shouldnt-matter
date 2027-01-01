"""How often does the half that decides accuse a good result?

  python trial/exam_trial.py        (about two minutes, no key needed)

150 made-up datasets of each kind, all convincing by the usual test. The same
sensible checks are run on each, no Gemini involved. "Without the exam" counts
every check the conclusion failed; "with the exam" counts only those the engine
would let through.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "trial")]

from referee import engine                  # noqa: E402
from referee.claims import of, prepare      # noqa: E402
from worlds import WORLDS                   # noqa: E402


def S(do, column, **k):
    return dict(do=do, column=column, **k)


def checks(c, cols):
    y = c.outcome
    out = [[S("ranks", y)], [S("undo_rounding", y)], [S("trim", y, percent=5, side="both")]]
    for k in cols:
        out += [[S("leave_out_each", k)], [S("compare_within", k)]]
        if k == "animal":
            out.append([S("average_per", k)])
    return out


def main(n=150):
    rows = []
    for name, make, faulty in WORLDS:
        got = seed = 0
        while got < n:
            seed += 1
            df, c, cols, _ = make(np.random.default_rng([seed, len(name)]))
            w = prepare(df, c)
            base = of(w, c)
            if not base.holds:
                continue
            got += 1
            v = [engine.check(w, c, base, {"steps": s})["verdict"] for s in checks(c, cols)]
            rows.append(dict(kind=name, faulty=faulty, p=base.p, with_exam=any(x in engine.FAILS for x in v),
                             without_exam=any(x in engine.FAILS + ("blunt",) for x in v)))
        print(name, "done", flush=True)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    res = main()
    print(res.groupby("kind", sort=False)[["without_exam", "with_exam"]].mean().round(3).to_string())
    good = res[~res.faulty]
    print("\nGood results only, by how strong they looked to begin with:")
    print(good.groupby(pd.cut(good.p, [0, .001, .01, .05]), observed=True)
          .agg(n=("p", "size"), without_exam=("without_exam", "mean"), with_exam=("with_exam", "mean")).round(3).to_string())
