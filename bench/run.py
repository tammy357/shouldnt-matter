"""Shouldn't Matter against the same Gemini model asked directly.

    GEMINI_API_KEY=... python bench/run.py          (48 datasets, about 15 minutes)

Three referees see the same table and the same sentence:

  the usual test   one significance test, no Gemini
  Gemini alone     is given the whole table, told to look hard for anything
                   misleading, and asked whether the sentence holds up
  this app         Gemini proposes checks from a summary of the table, code
                   runs them and decides, exactly as on the page

Every answer is written to bench/round2.json as it arrives. Stop whenever you
like and run the same command again: it carries on where it left off. A dataset
Google did not answer for is tried again next time and never scored.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "bench")]

from api.index import _brief, _claim, _ready               # noqa: E402
from cases import KINDS, cases                             # noqa: E402
from referee import engine, gemini, world                  # noqa: E402
from referee.claims import of                              # noqa: E402

ROUND = 2
OUT = ROOT / "bench" / f"round{ROUND}.json"
ASK = {"type": "object", "required": ["reason", "holds_up"], "properties": {
    "reason": {"type": "string", "description": "the one thing that decided it, in a sentence"},
    "holds_up": {"type": "boolean", "description": "true if this table supports the sentence as it is worded"}}}
ALONE = """\
You check whether a conclusion follows from a table. You are given every row.
Look hard for anything that would make the sentence misleading: repeated
measurements counted as separate, groups mixed together, one group or a few rows
carrying the whole result, a sudden change described as a steady one, or a
difference that cancels out. Plenty of conclusions are perfectly sound, so do not
invent a problem. Then say whether the sentence holds up."""


def app_says(df, sentence):
    """The same steps as /api/plan and /api/followup, without the wording."""
    reading, model = gemini.plan(df, sentence)
    w, c = _ready(df, _claim(reading, df))
    base = of(w, c)
    if not base.holds:
        return False, "the pattern was not there to begin with", model
    checks = reading.get("checks") or []
    found = [engine.check(w, c, base, r) for r in checks + world.owed(df, checks, (c.outcome, c.predictor)) + engine.repeats(w, c, checks)]
    more, _ = gemini.follow_up(df, sentence, [_brief(f) for f in found])
    found += [engine.check(w, c, base, r) for r in more]
    bad = [f for f in found if f["verdict"] in engine.FAILS]
    return not bad, "; ".join(f"{f['did']}: {f['note']}" for f in bad) or "nothing broke it", model


def alone_says(df, sentence):
    d, model = gemini._ask(ALONE, f"THE TABLE\n{df.to_csv(index=False)}\nTHE SENTENCE\n{sentence}", ASK, "low")
    return bool(d["holds_up"]), d["reason"], model


def table(rows: list[dict]) -> str:
    done = [r for r in rows if r.get("app") and r.get("alone")]
    pct = lambda n, d: f"{n} of {d}"                                                      # noqa: E731
    out = ["| | misleading sentences caught | sound sentences wrongly accused | right overall |", "|---|---|---|---|"]
    traps, twins = [r for r in done if r["trap"]], [r for r in done if not r["trap"]]
    for name, key in (("The usual significance test", None), ("Gemini alone, given the whole table", "alone"), ("**This app**", "app")):
        hit = sum(1 for r in traps if key and not r[key]["holds"])
        false = sum(1 for r in twins if key and not r[key]["holds"])
        out.append(f"| {name} | {pct(hit, len(traps))} | {pct(false, len(twins))} | {pct(hit + len(twins) - false, len(done))} |")
    out += ["", "| what was wrong | Gemini alone caught | app caught | Gemini alone accused the sound twin | app accused the sound twin |", "|---|---|---|---|---|"]
    for name, _ in KINDS:
        a, b = [r for r in traps if r["kind"] == name], [r for r in twins if r["kind"] == name]
        if a or b:
            n = lambda s, k: pct(sum(not r[k]["holds"] for r in s), len(s))              # noqa: E731
            out.append(f"| {name} | {n(a, 'alone')} | {n(a, 'app')} | {n(b, 'alone')} | {n(b, 'app')} |")
    return "\n".join(out)


def report(rows: list[dict]) -> None:
    done = [r for r in rows if r.get("app") and r.get("alone")]
    if not done:
        print("\nNothing finished yet.")
        return
    models = sorted({r[k]["model"] for r in done for k in ("app", "alone")})
    text = f"**Round 2, on new data.** Run on {time.strftime('%d %B %Y')}, {len(done)} datasets, models: {', '.join(models)}.\n\n{table(rows)}"
    print("\n" + text)
    (ROOT / "bench" / "RESULTS.md").write_text("# Results\n\n" + text + "\n")
    readme = ROOT / "README.md"
    s = readme.read_text()
    readme.write_text(re.sub(r"(<!-- bench -->).*?(<!-- /bench -->)", lambda m: f"{m[1]}\n{text}\n{m[2]}", s, flags=re.S))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--each", type=int, default=4, help="how many of each trap and each twin (4 makes 48 datasets)")
    p.add_argument("--pause", type=float, default=5, help="seconds between Gemini calls, to stay inside the free limit")
    a = p.parse_args()
    rows = {r["id"]: r for r in (json.loads(OUT.read_text()) if OUT.exists() else [])}
    todo = list(cases(a.each, ROUND))
    misses = 0
    for i, c in enumerate(todo, 1):
        r = rows.setdefault(c["id"], {k: c[k] for k in ("id", "kind", "trap", "sentence")})
        for key, ask, calls in (("alone", alone_says, 1), ("app", app_says, 2)):
            if r.get(key):
                continue
            try:
                holds, why, model = ask(c["df"], c["sentence"])
                r[key], misses = {"holds": bool(holds), "why": why[:400], "model": model}, 0
            except (gemini.GeminiError, ValueError, KeyError) as exc:
                misses += 1
                print(f"   no answer for {c['id']} ({key}): {str(exc)[:120]}")
            OUT.write_text(json.dumps(list(rows.values()), indent=1) + "\n")
            time.sleep(a.pause * calls)
        say = lambda k: "-" if not r.get(k) else "right" if r[k]["holds"] != r["trap"] else "WRONG"      # noqa: E731
        print(f"{i:>3}/{len(todo)}  {c['id']:<28} Gemini alone: {say('alone'):<6} app: {say('app')}", flush=True)
        if misses >= 6:
            print("\nGoogle has stopped answering, probably today's limit. Run the same command again later and it will carry on.")
            break
    report([rows[c["id"]] for c in todo if c["id"] in rows])


if __name__ == "__main__":
    main()
