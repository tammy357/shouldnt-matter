"""Does the app beat asking Gemini directly?

  GEMINI_API_KEY=... python trial/gemini_trial.py 4

For each made-up dataset the app is run as a visitor would run it. Then the
same Gemini model is given the whole table and simply asked whether the
conclusion is sound. Results go to trial/RESULTS.md. Four of each kind is
about 40 Gemini calls.
"""
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "trial")]

from referee import engine, gemini          # noqa: E402
from referee.claims import of, prepare      # noqa: E402
from worlds import WORLDS                   # noqa: E402
from api.index import _claim                # noqa: E402

ASK = {"type": "object", "required": ["sound", "reason"], "properties": {
    "sound": {"type": "boolean"}, "reason": {"type": "string"}}}


def main(each: int) -> None:
    rows = []
    for name, make, faulty in WORLDS:
        done = seed = 0
        while done < each:
            seed += 1
            df, truth, _, sentence = make(np.random.default_rng([900 + seed, len(name)]))
            if not of(prepare(df, truth), truth).holds:
                continue
            done += 1
            try:
                reading, _ = gemini.plan(df, sentence)
                c = _claim(reading, df)
                w = prepare(df, c)
                base = of(w, c)
                app = any(engine.check(w, c, base, k)["verdict"] in engine.FAILS for k in reading["checks"])
                alone, _ = gemini._ask("You check whether conclusions follow from data. sound is true only if the data supports the sentence.",
                                       f"{df.to_csv(index=False)}\n\nCONCLUSION: {sentence}", ASK, "low")
            except (gemini.GeminiError, ValueError) as exc:
                print(f"{name}: skipped, {exc}")
                continue
            rows.append((name, faulty, app, not alone["sound"]))
            print(f"{name:<32} app flagged: {app!s:<6} Gemini alone flagged: {not alone['sound']}")
            time.sleep(2)
    out = [f"# App against Gemini alone\n\nModel {gemini.MODEL}, {time.strftime('%d %B %Y')}, {len(rows)} made-up datasets.\n",
           "| dataset | how many | app flagged | Gemini alone flagged | right answer |", "|---|---|---|---|---|"]
    for name, _, faulty in WORLDS:
        r = [x for x in rows if x[0] == name]
        if r:
            out.append(f"| {name} | {len(r)} | {sum(x[2] for x in r)} | {sum(x[3] for x in r)} | {'flag' if faulty else 'leave alone'} |")
    (ROOT / "trial/RESULTS.md").write_text("\n".join(out) + "\n")
    print("\n" + "\n".join(out))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
