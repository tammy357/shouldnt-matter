"""Ask Gemini for its plan for every built-in example and keep the answers in
data/recorded.json. The live app always asks Gemini first. It only falls back
to these if Google does not answer, and says so on the page.

    GEMINI_API_KEY=... python trial/record_examples.py
"""
import json
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from referee import gemini  # noqa: E402

out = []
for d in json.loads((ROOT / "data/demos.json").read_text())["demos"]:
    if d.get("hidden"):
        continue
    for s in [d["sentence"], *d.get("ask", [])]:
        plan, model = gemini.plan(pd.read_csv(ROOT / "data" / d["file"]), s)
        out.append({"demo": d["key"], "sentence": s, "model": model, "plan": plan})
        print(model, "|", s, "|", "; ".join(c["name"] for c in plan["checks"]))
        time.sleep(4)
(ROOT / "data/recorded.json").write_text(json.dumps(out, indent=1) + "\n")
