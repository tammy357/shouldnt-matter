"""HTTP layer. The Gemini key lives here and never reaches the browser."""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict, deque
from dataclasses import replace
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from referee import cast, engine, gemini, plain, weight, world        # noqa: E402
from referee.claims import Claim, of, prepare, sensible_margin   # noqa: E402

DATA = ROOT / "data"
MAX_ROWS, MAX_COLS, MAX_BYTES = 20_000, 60, 2_000_000
DEMOS = {d["key"]: d for d in json.loads((DATA / "demos.json").read_text())["demos"]}

app = FastAPI(title="Shouldn't Matter", docs_url=None, redoc_url=None, openapi_url=None)


class VercelPath:
    """Vercel hands the function the rewritten path, so a visitor asking for
    /web/style.css arrives as /api/index/web/style.css. Put their own path
    back before anything is routed. Harmless when running locally."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            here = scope.get("path", "")
            for prefix in ("/api/index.py", "/api/index"):
                if here == prefix or here.startswith(prefix + "/"):
                    scope = dict(scope, path=here[len(prefix):] or "/")
                    scope.pop("raw_path", None)
                    break
        await self.app(scope, receive, send)


app.add_middleware(VercelPath)

# A public page on a personal key needs a brake. These counts live in memory, so
# they apply per running server: a brake on loops and refreshes, not a wall.
PER_MINUTE = int(os.environ.get("LIMIT_PER_MINUTE", "6"))
PER_DAY = int(os.environ.get("LIMIT_PER_DAY", "400"))
_recent: dict[str, deque] = defaultdict(deque)
_small: dict[str, deque] = defaultdict(deque)     # the cheaper calls that follow a run

# Gemini's most recent plan for each built-in example, for when Google is busy.
_plans: dict[tuple[str, str], dict[str, Any]] = {}

# A tape is one whole run of an example: everything Gemini wrote, and nothing
# code worked out. Playing one costs no Gemini calls. Code still runs every
# check fresh, and the page says it is a saved run.
_tapes: dict[tuple[str, str], dict[str, Any]] = {}
if (DATA / "recorded.json").exists():
    _tapes = {(t["demo"], t["sentence"]): t for t in json.loads((DATA / "recorded.json").read_text())}
_sounds: dict[tuple[str, str], tuple[bytes, str]] = {}
_calls: dict[str, Any] = {"date": "", "n": 0, "by": defaultdict(int)}
VOICE_PER_DAY = int(os.environ.get("LIMIT_VOICE_PER_DAY", "60"))
VOICE_PER_PERSON = int(os.environ.get("LIMIT_VOICE_PER_PERSON", "6"))
_day = {"date": "", "n": 0}


def _who(request: Request) -> str:
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "?")


def _ease(request: Request) -> None:
    """A looser brake on the calls that only ever follow a run."""
    q, now = _small[_who(request)], time.time()
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= PER_MINUTE * 5:
        raise HTTPException(429, "That is a lot in one minute. Wait a moment, then try again.")
    q.append(now)


def _brake(request: Request) -> None:
    who = _who(request)
    now, today = time.time(), time.strftime("%Y-%m-%d", time.gmtime())
    if _day["date"] != today:
        _day.update(date=today, n=0)
        _recent.clear()
        _small.clear()
    q = _recent[who]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= PER_MINUTE:
        raise HTTPException(429, "That is a lot of runs in one minute. Wait a moment, then try again.")
    if _day["n"] >= PER_DAY:
        raise HTTPException(429, "Today's limit for this free demo is used up. It resets at midnight UTC.")
    q.append(now)
    _day["n"] += 1


def _sign(body: bytes) -> str:
    secret = hashlib.sha256(("ticket:" + os.environ.get("GEMINI_API_KEY", "")).encode()).digest()
    return hmac.new(secret, body, hashlib.sha256).hexdigest()


def _ticket(d: dict[str, Any]) -> str:
    """What one step tells the next. Signed, so the later steps only ever work
    on results this server computed and cannot be used as a free chatbot."""
    body = json.dumps(d).encode()
    return base64.b64encode(body).decode() + "." + _sign(body)


def _open(ticket: str) -> dict[str, Any]:
    try:
        b64, sig = ticket.rsplit(".", 1)
        body = base64.b64decode(b64, validate=True)
    except ValueError:
        raise HTTPException(400, "That ticket is damaged. Run the check again.") from None
    if not hmac.compare_digest(_sign(body), sig):
        raise HTTPException(403, "Those results did not come from this server.")
    return json.loads(body)


class Source(BaseModel):
    demo: str | None = None
    csv: str | None = None
    sheet: str | None = None


class PlanRequest(Source):
    sentence: str = Field(min_length=8, max_length=300)
    who: str = Field(default="", max_length=20)          # the animal already on the line, if the data has one
    saved: bool = False                                  # the tour plays saved runs on purpose


class FindRequest(BaseModel):
    sentence: str = Field(min_length=8, max_length=300)


class NextRequest(Source):
    ticket: str = Field(max_length=200_000)


class WeighRequest(Source):
    ticket: str | None = Field(default=None, max_length=200_000)


class SayRequest(BaseModel):
    ticket: str = Field(max_length=4_000)


def _sheet(url: str) -> str:
    """A public Google Sheet. Only the ID is taken from what was typed, so this
    can never be pointed at any other address."""
    m = re.search(r"docs\.google\.com/spreadsheets/d/([A-Za-z0-9_-]{20,80})", url)
    if not m:
        raise HTTPException(400, "That does not look like a Google Sheets link.")
    gid = re.search(r"[#&?]gid=(\d+)", url)
    link = f"https://docs.google.com/spreadsheets/d/{m[1]}/export?format=csv" + (f"&gid={gid[1]}" if gid else "")
    try:
        with urllib.request.urlopen(link, timeout=10) as r:
            body = r.read(MAX_BYTES + 1)
            if "text/csv" not in r.headers.get("content-type", ""):
                raise urllib.error.URLError("not shared")
    except (urllib.error.URLError, TimeoutError):
        raise HTTPException(400, "That Sheet could not be opened. In Sheets, choose Share, then "
                            "\"Anyone with the link\", and try again.") from None
    return body.decode("utf-8", "replace")


def _load(s: Source) -> pd.DataFrame:
    if s.demo:
        if s.demo not in DEMOS:
            raise HTTPException(404, "There is no example with that name.")
        return pd.read_csv(DATA / DEMOS[s.demo]["file"])
    text = _sheet(s.sheet) if s.sheet else (s.csv or "")
    if not text.strip():
        raise HTTPException(400, "Add some data first: paste a table, choose a CSV file or link a Google Sheet.")
    if len(text.encode()) > MAX_BYTES:
        raise HTTPException(413, "That file is larger than 2 MB, the most this demo takes.")
    try:
        df = pd.read_csv(io.StringIO(text), sep=None, engine="python")
    except Exception:
        raise HTTPException(400, "That could not be read as a table. The first line should be column names.") from None
    df.columns = [str(c).strip() for c in df.columns]
    if len(df) > MAX_ROWS or len(df.columns) > MAX_COLS:
        raise HTTPException(413, f"This demo takes up to {MAX_ROWS:,} rows and {MAX_COLS} columns.")
    if len(df.columns) < 2 or any(c.startswith("_") for c in df.columns) or df.columns.duplicated().any():
        raise HTTPException(400, "The table needs at least two columns, with different names in the first line.")
    return df


def _runner_up(reading: dict[str, Any], df: pd.DataFrame) -> str:
    try:
        c = Claim("difference", reading["outcome"], reading["predictor"], high=str(reading.get("high") or ""),
                  outcome_yes=str(reading.get("outcome_yes") or ""))
        w = prepare(df, c)
    except (KeyError, ValueError):
        return ""
    g = w[w["_x"] == 0].groupby(w[c.predictor].astype(str))["_y"].agg(["mean", "size"])
    g = g[g["size"] >= 3]
    return str(g["mean"].idxmax()) if len(g) else ""


def _ready(df: pd.DataFrame, c: Claim) -> tuple[pd.DataFrame, Claim]:
    w = prepare(df, c)
    return w, (replace(c, margin=sensible_margin(w)) if c.kind == "same" else c)


_CAUSE = re.compile(r"\b(caus\w*|because|mak(?:es?|ing)|made|due|leads?|led|drives?|drove|results?|thanks|responsible|"
                    r"rais(?:es?|ed)|lowers?|lowered|boost\w*|improv\w*|reduc\w*|increas\w*|decreas\w*|helps?|hurts?|prevent\w*|effect)\b", re.I)


def _cause(reading: dict[str, Any], parts: list[dict[str, Any]], c: Claim) -> list[dict[str, Any]]:
    """A table nobody randomised cannot show that one thing makes another
    happen, however strong the pattern. Gemini says whether anyone assigned the
    groups and which words claim a cause; code checks that those words do."""
    hit = [i for i, p in enumerate(parts) if p["role"] == "cause" and _CAUSE.search(p["text"])]
    if not hit or reading.get("assigned") != "no":
        return []
    said = " and ".join(f"\u201c{parts[i]['text']}\u201d" for i in hit)
    return [{"name": "cause", "noticed": f"{said} says one thing makes the other happen.", "verdict": "wording",
             "did": "", "steps": [], "after": None, "exam": None, "frame": None, "strikes": hit,
             "note": f"Nobody decided the {c.predictor} of each row, so this table can show that two things go together, "
                     "not that one makes the other happen."}]


def _claim(reading: dict[str, Any], df: pd.DataFrame) -> Claim:
    if reading.get("fits") == "no":          # a real column that means something else is no answer
        raise ValueError(str(reading.get("problem") or "").strip().rstrip(".")[:300] or "it does not measure what the sentence is about")
    if str(reading.get("problem") or "").strip() and reading.get("outcome") not in df.columns:
        raise ValueError(str(reading["problem"])[:300])
    unit = reading.get("unit") or ""
    kind, low = reading.get("kind", ""), str(reading.get("low") or "")
    if kind == "top":                # the highest of all has to beat whoever comes second
        kind, low = "difference", _runner_up(reading, df)
    return Claim(kind=kind, outcome=reading.get("outcome", ""),
                 predictor=reading.get("predictor", ""), high=str(reading.get("high") or ""),
                 low=low, direction=-1 if reading.get("direction") == "falls" else 1,
                 outcome_yes=str(reading.get("outcome_yes") or ""), unit=unit if unit in df.columns else "")


def _brief(f: dict[str, Any]) -> dict[str, Any]:
    return {k: f.get(k) for k in ("name", "did", "verdict", "note", "after", "strikes", "reversed", "steps")}


def _judge(raw: list[dict[str, Any]], w, c, base, sentence, parts, seen: set[str],
           taped: list[list[int]] | None = None) -> tuple[list[dict[str, Any]], bool]:
    out = []
    for r in raw:
        f = engine.check(w, c, base, r)
        key = json.dumps(f.get("steps"), sort_keys=True)
        if f["steps"] and key in seen:
            continue
        seen.add(key)
        out.append(f)
    failed = [f for f in out if f["verdict"] in engine.FAILS]
    if taped is not None and len(taped) == len(failed):
        strikes, fast = taped, True
    else:
        strikes, fast = gemini.phrases(sentence, parts, failed)
    for f, s in zip(failed, strikes):
        f["strikes"] = s
    return out, fast


def _busy(exc: Exception) -> HTTPException:
    print(f"gemini gave up: {exc}", file=sys.stderr)
    return HTTPException(502, "Gemini did not answer just now. Wait a few seconds, then try again.")


@app.get("/api/health")
def health():
    return {"ok": True, "model": gemini.MODEL, "decision_model": gemini.DECISION,
            "key_present": bool(os.environ.get("GEMINI_API_KEY")), "public_data": bool(world.key())}


@app.get("/api/demos")
def demos():
    out = []
    for d in DEMOS.values():
        if d.get("hidden"):
            continue
        w, c = _ready(pd.read_csv(DATA / d["file"]), Claim(**d["claim"]))
        out.append({k: d.get(k) for k in ("key", "sentence", "about", "real", "thing", "ask", "who")}
                   | {"kind": c.kind, "plot": engine.base_plot(w, c), "base": of(w, c).as_dict()})
    return {"demos": out, "public_data": bool(world.key())}


_found: dict[str, dict[str, Any]] = {}


@app.get("/api/found")
def found(request: Request, response: Response, claim: str = Query(min_length=8, max_length=300)):
    """The same lookup for the claims printed on the page. It is a GET, so the
    edge keeps the answer and the first visitor of the day pays for the rest."""
    got = find(FindRequest(sentence=claim), request)
    response.headers["Cache-Control"] = "no-store" if got.get("gap") else "public, max-age=0, s-maxage=86400, stale-while-revalidate=604800"
    return got


@app.post("/api/find")
def find(req: FindRequest, request: Request):
    """No table of their own: look for public numbers that could test the claim."""
    sentence = " ".join(req.sentence.split())
    if not world.key():
        raise HTTPException(503, "Looking up public data is not switched on here. You can still paste your own table.")
    spot = sentence.lower()
    if spot not in _found:
        _brake(request)
        try:
            got = world.find(sentence)
        except world.NotFound as exc:
            raise HTTPException(422, str(exc)) from None
        except world.Unreachable as exc:
            print(f"data commons: {exc}", file=sys.stderr)
            raise HTTPException(502, f"{exc} just now. Wait a few seconds, then try again.") from None
        except Exception as exc:                      # noqa: BLE001 - never a blank page
            raise _busy(exc) from None
        if len(_found) > 100:
            _found.clear()
        if got.get("gap"):
            return got                                # worth showing, not worth keeping
        _found[spot] = got
    return _found[spot]


@app.post("/api/plan")
def make_plan(req: PlanRequest, request: Request):
    """Gemini reads the sentence and invents checks. Code runs all of them."""
    df, sentence = _load(req), " ".join(req.sentence.split())
    earlier, spot = False, (req.demo or "", sentence)
    tape, playing = _tapes.get(spot), None
    if req.saved and tape:
        _ease(request)
        reading, model, earlier, playing = tape["plan"], None, True, tape
    else:
        _brake(request)
        try:
            reading, model = gemini.plan(df, sentence, **({"patience": 8} if tape else {}))
        except Exception as exc:                      # noqa: BLE001 - never a blank page
            if not tape and spot not in _plans:
                raise _busy(exc) from None
            print(f"using an earlier plan: {exc}", file=sys.stderr)
            reading, model, earlier, playing = tape["plan"] if tape else _plans[spot], None, True, tape
    try:
        w, c = _ready(df, _claim(reading, df))
    except ValueError as exc:
        raise HTTPException(422, f"I could not match that sentence to this table: {exc}.") from None
    if req.demo and not earlier and len(_plans) < 200:
        _plans[spot] = reading
    base = of(w, c)
    parts = gemini.tidy_parts(sentence, reading.get("parts"))
    out = {"claim": c.as_dict(), "parts": parts, "base": base.as_dict(), "plot": engine.base_plot(w, c),
           "model": model, "earlier": earlier, "saved_on": playing["when"] if playing else None, "findings": [], "stands": base.holds,
           "who": DEMOS[req.demo].get("who", "heron") if req.demo else cast.pick(req.who or reading.get("mascot"))}
    if not base.holds:
        return out | {"ticket": None}
    seen: set[str] = set()
    checks = reading.get("checks") or []
    out["findings"], out["decision_model_used"] = _judge(checks + world.owed(df, checks, (c.outcome, c.predictor)) + engine.repeats(w, c, checks), w, c, base, sentence, parts, seen,
                                                          playing and playing["strikes"])
    out["findings"] += _cause(reading, parts, c)
    out["ticket"] = _ticket({"tape": list(spot) if playing else None, "who": out["who"], "sentence": sentence, "claim": c.as_dict(), "parts": parts, "seen": sorted(seen),
                             "rows": len(w), "findings": [_brief(f) for f in out["findings"]]})
    return out


@app.post("/api/followup")
def followup(req: NextRequest, request: Request):
    """Gemini sees what happened and may ask up to two more questions."""
    t, df = _open(req.ticket), _load(req)
    _ease(request)
    if t.get("done"):
        raise HTTPException(409, "The follow-up for this run has already been done.")
    c = Claim(**t["claim"])
    w = prepare(df, c)
    tape = _tapes.get(tuple(t.get("tape") or ()))
    try:
        raw = tape["follow"] if tape else gemini.follow_up(df, t["sentence"], t["findings"])[0]
    except Exception as exc:                          # noqa: BLE001 - a follow-up is a bonus
        print(f"no follow-up: {exc}", file=sys.stderr)
        raw = []
    more, _ = _judge(raw, w, c, of(w, c), t["sentence"], t["parts"], set(t["seen"]), tape and tape["follow_strikes"])
    more = [f for f in more if f["verdict"] != "refused"]
    t["findings"] += [_brief(f) for f in more]
    t["done"] = True
    return {"findings": more, "ticket": _ticket(t)}


@app.post("/api/weigh")
def weigh(req: WeighRequest, request: Request):
    """How few rows is this resting on, and who are they? An example's own
    sentence needs no ticket, so this can run while Gemini is still reading."""
    _ease(request)
    if req.ticket:
        t = _open(req.ticket)
        if "claim" not in t:
            raise HTTPException(400, "That ticket is for something else.")
        sentence, c, df = t["sentence"], Claim(**t["claim"]), _load(req)
    elif req.demo in DEMOS:
        sentence, c, df = DEMOS[req.demo]["sentence"], Claim(**DEMOS[req.demo]["claim"]), _load(req)
    else:
        raise HTTPException(400, "Run a check first.")
    w, c = _ready(df, c)
    if c.kind == "same":
        raise HTTPException(422, "There is no pattern here to hold up.")
    d, told = _about_rows(df, w, c, sentence)
    d["tell"] = _ticket({"tell": told}) if told else None
    return d


def _about_rows(df: pd.DataFrame, w: pd.DataFrame, c: Claim, sentence: str) -> tuple[dict[str, Any], list[Any] | None]:
    told = None
    d = weight.weigh(w, c, engine.sample_rows(w))
    gone = d.pop("gone", None)
    d["note"] = weight.say(d, c)
    if gone and "place" in w.columns:      # their own table, told back to them: which places these are
        d["places"] = [str(p) for p in w["place"].iloc[gone[:12]]]
    if gone and len(gone) >= 5:          # the average of one or two rows would be the rows themselves
        mask, avgs = w.index.isin(gone), []
        if c.outcome_yes:
            avgs.append(f"- of the rows taken away, {w.loc[mask, '_y'].mean():.0%} have {c.outcome} = {c.outcome_yes}; "
                        f"of the rows left, {w.loc[~mask, '_y'].mean():.0%} do")
        for name, k in ((c.outcome, "_y"), (c.predictor, "_x")):
            if (k == "_y" and not c.outcome_yes) or (k == "_x" and c.kind == "association"):
                avgs.append(f"- average {name}: {w.loc[mask, k].mean():.4g} in the rows taken away, "
                            f"{w.loc[~mask, k].mean():.4g} in the rows left")
        told = [sentence, d["note"], d["who"], avgs]
    return d, told


@app.post("/api/story")
def story(req: SayRequest, request: Request):
    """Gemini says who those rows are. Separate, so the numbers never wait for it."""
    told = _open(req.ticket).get("tell")
    if not told:
        raise HTTPException(400, "There is nothing to explain.")
    _ease(request)
    for tape in _tapes.values():                      # the same sentence and the same counts have one answer
        if tape["sentence"] == told[0] and tape["story_of"] == told[1]:
            return {"story": tape["story"]}
    try:
        return {"story": gemini.who(*told)}
    except Exception as exc:                          # noqa: BLE001 - the numbers stand without it
        print(f"no story: {exc}", file=sys.stderr)
        return {"story": None}


@app.post("/api/say")
def say(req: SayRequest, request: Request):
    """The verdict, read aloud. Only text this server wrote can be spoken."""
    told = _open(req.ticket)
    text, who = told.get("say"), cast.pick(told.get("who"))
    if not text:
        raise HTTPException(400, "There is nothing to read out.")
    if (who, text) not in _sounds:
        _ease(request)
        try:
            sound = gemini.speak(text, who)
        except Exception as exc:                      # noqa: BLE001 - the page falls back to the browser's voice
            raise HTTPException(502, str(exc) if isinstance(exc, gemini.GeminiError) else gemini.reason(exc)) from None
        if len(_sounds) > 40:
            _sounds.clear()
        _sounds[who, text] = sound
    body, kind = _sounds[who, text]
    return Response(body, media_type=kind)


class VoiceRequest(BaseModel):
    who: str = "heron"
    attempt: int = Field(default=0, ge=0, le=5)


@app.post("/api/voice")
def voice(req: VoiceRequest, request: Request):
    """Open the live line: one short conversation with one referee."""
    _ease(request)
    if req.attempt >= len(gemini.LIVE_MODELS):
        raise HTTPException(503, "The live line is not answering just now.")
    today, who = time.strftime("%Y-%m-%d", time.gmtime()), _who(request)
    if _calls["date"] != today:
        _calls.update(date=today, n=0, by=defaultdict(int))
    if req.attempt == 0:
        if _calls["by"][who] >= VOICE_PER_PERSON or _calls["n"] >= VOICE_PER_DAY:
            raise HTTPException(429, "The live line has had all the calls it can take today.")
        _calls["n"] += 1
        _calls["by"][who] += 1
    try:
        return gemini.live_line(cast.pick(req.who), gemini.LIVE_MODELS[req.attempt]) | {"minutes": gemini.LIVE_MINUTES}
    except Exception as exc:                          # noqa: BLE001 - the page offers dictation instead
        raise HTTPException(503, "The live line is not answering just now.") from exc


def _facts(t: dict[str, Any], failed: bool) -> list[str]:
    return plain.facts(Claim(**t["claim"]), t["findings"]) if failed and t.get("claim") else []


def record(demo: str, sentence: str) -> dict[str, Any]:
    """Run one example with Gemini and keep what Gemini wrote. Any step that
    Google does not answer raises, so a tape is never half a run."""
    df = pd.read_csv(DATA / DEMOS[demo]["file"])
    reading, model = gemini.plan(df, sentence)
    w, c = _ready(df, _claim(reading, df))
    base, parts, seen = of(w, c), gemini.tidy_parts(sentence, reading.get("parts")), set()
    tape = {"demo": demo, "sentence": sentence, "when": time.strftime("%Y-%m-%d", time.gmtime()), "model": model, "plan": reading,
            "strikes": [], "follow": [], "follow_strikes": [], "story_of": None, "story": None, "verdict": None}
    if not base.holds:
        return tape
    checks = reading.get("checks") or []
    found, ok = _judge(checks + world.owed(df, checks, (c.outcome, c.predictor)) + engine.repeats(w, c, checks), w, c, base, sentence, parts, seen)
    tape["strikes"] = [f["strikes"] for f in found if f["verdict"] in engine.FAILS]
    t = {"sentence": sentence, "claim": c.as_dict(), "rows": len(w), "findings": [_brief(f) for f in found + _cause(reading, parts, c)]}
    tape["follow"], _ = gemini.follow_up(df, sentence, t["findings"])
    more, ok2 = _judge(tape["follow"], w, c, base, sentence, parts, seen)
    tape["follow_strikes"] = [f["strikes"] for f in more if f["verdict"] in engine.FAILS]
    if not (ok and ok2):
        raise gemini.GeminiError("the decision model did not answer")
    t["findings"] += [_brief(f) for f in more if f["verdict"] != "refused"]
    if c.kind != "same":
        told = _about_rows(df, w, c, sentence)[1]
        if told:
            tape["story_of"], tape["story"] = told[1], gemini.who(*told)
    v = gemini.verdict(sentence, t["findings"], t["rows"], _facts(t, any(f["verdict"] in engine.FAILS for f in t["findings"])))
    tape["verdict"] = {k: v[k] for k in ("sentence", "why", "next")}
    return tape


@app.get("/api/tape")
def tape(request: Request, response: Response, demo: str = Query(max_length=20)):
    """The saved run of an example, exactly as it is kept: what Gemini wrote,
    so anybody can read it. If none is kept yet, one is made and the edge holds it."""
    if demo not in DEMOS:
        raise HTTPException(404, "There is no example with that name.")
    spot = (demo, DEMOS[demo]["sentence"])
    if spot not in _tapes:
        _brake(request)
        try:
            got = record(*spot)
        except Exception as exc:                      # noqa: BLE001
            response.headers["Cache-Control"] = "no-store"
            raise _busy(exc) from None
        response.headers["Cache-Control"] = "public, max-age=0, s-maxage=86400"
        return got
    return _tapes[spot]


def _own_words(t: dict[str, Any]) -> dict[str, Any]:
    """What code can say by itself, led by the check that explains the most."""
    bad = [f for f in t["findings"] if f["verdict"] in engine.FAILS]
    does = lambda f, step: any(s["do"] == step for s in f.get("steps") or [])       # noqa: E731
    jump, back = [f for f in bad if does(f, "one_jump")], [f for f in bad if f.get("reversed")]
    if jump:
        say, f = jump[0]["note"].split("trend. ")[-1], None
    elif back:
        f, say = back[0], "Compared like with like, this pattern runs the other way."
    else:
        f, say = bad[0], "This data does not show it once the comparison is fair."
    return {"sentence": say, "why": f"{f['did']}. {f['note']}".lstrip(". ") if f else "A straight line through it hides that.",
            "next": "", "model": None}


@app.post("/api/verdict")
def last_word(req: NextRequest, request: Request):
    """The sentence this data does support."""
    t = _open(req.ticket)
    _ease(request)
    failed = any(f["verdict"] in engine.FAILS for f in t["findings"])
    tape = _tapes.get(tuple(t.get("tape") or ()))
    try:
        v = dict(tape["verdict"], model=tape["model"]) if tape else gemini.verdict(t["sentence"], t["findings"], t["rows"], _facts(t, failed))
    except Exception as exc:                          # noqa: BLE001 - code's own words will do
        print(f"plain verdict used: {exc}", file=sys.stderr)
        v = _own_words(t) if failed else {"sentence": t["sentence"], "why": "Nothing that was tried could break it.",
                                          "next": "", "model": None}
    if not failed:
        v["sentence"] = t["sentence"]          # nothing broke, so nobody gets to reword it
    aloud = f"{v['sentence']} {v['why']}" if failed else f"It stands. {v['why']}"
    return v | {"failed": failed, "voice": _ticket({"say": aloud[:600], "who": t.get("who")})}


@app.get("/")
def index():
    return FileResponse(ROOT / "web" / "index.html")


app.mount("/web", StaticFiles(directory=ROOT / "web"), name="web")
