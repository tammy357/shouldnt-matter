"""Keep one whole run of every built-in example in data/recorded.json.

    GEMINI_API_KEY=... python trial/record_examples.py

A tape holds only what Gemini wrote: its checks, which words it struck, its
sentences. Code always runs the checks again. Tapes are played when Google is
busy and in the "Watch three examples" tour, and the page says so both times.
Sentences already on tape are left alone; delete one from the file to redo it.
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from api import index  # noqa: E402

OUT = ROOT / "data" / "recorded.json"
tapes = json.loads(OUT.read_text()) if OUT.exists() else []
have = {(t["demo"], t["sentence"]) for t in tapes}
for d in index.DEMOS.values():
    for s in [] if d.get("hidden") else [d["sentence"], *d.get("ask", [])]:
        if (d["key"], s) in have:
            continue
        try:
            tapes.append(index.record(d["key"], s))
        except Exception as exc:  # noqa: BLE001
            print(f"not this time: {s} ({str(exc)[:100]})")
            continue
        OUT.write_text(json.dumps(tapes, indent=1, ensure_ascii=False) + "\n")
        print("kept:", s)
        time.sleep(20)
