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
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from referee import engine, gemini                      # noqa: E402
from referee.claims import Claim, of, prepare           # noqa: E402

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
_day = {"date": "", "n": 0}


def _brake(request: Request) -> None:
    who = request.headers.get("x-real-ip") or (request.client.host if request.client else "?")
    now, today = time.time(), time.strftime("%Y-%m-%d", time.gmtime())
    if _day["date"] != today:
        _day.update(date=today, n=0)
        _recent.clear()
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


class NextRequest(Source):
    ticket: str = Field(max_length=200_000)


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


def _claim(reading: dict[str, Any], df: pd.DataFrame) -> Claim:
    if str(reading.get("problem") or "").strip() and reading.get("outcome") not in df.columns:
        raise ValueError(str(reading["problem"])[:300])
    unit = reading.get("unit") or ""
    return Claim(kind=reading.get("kind", ""), outcome=reading.get("outcome", ""),
                 predictor=reading.get("predictor", ""), high=str(reading.get("high") or ""),
                 low=str(reading.get("low") or ""), direction=-1 if reading.get("direction") == "falls" else 1,
                 outcome_yes=str(reading.get("outcome_yes") or ""), unit=unit if unit in df.columns else "")


def _brief(f: dict[str, Any]) -> dict[str, Any]:
    return {k: f.get(k) for k in ("name", "did", "verdict", "note", "after", "strikes", "reversed")}


def _judge(raw: list[dict[str, Any]], w, c, base, sentence, parts, seen: set[str]) -> tuple[list[dict[str, Any]], bool]:
    out = []
    for r in raw:
        f = engine.check(w, c, base, r)
        key = json.dumps(f.get("steps"), sort_keys=True)
        if f["steps"] and key in seen:
            continue
        seen.add(key)
        out.append(f)
    failed = [f for f in out if f["verdict"] in engine.FAILS]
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
            "key_present": bool(os.environ.get("GEMINI_API_KEY"))}


@app.get("/api/selftest")
def selftest():
    """Which exact call shapes work from here, and how fast. No secrets: only
    the kind of error and its first line, with anything key-shaped removed."""
    from google import genai

    def safe(exc: Exception) -> str:
        return re.sub(r"AIza[\w-]+", "[key]", f"{type(exc).__name__}: {exc}")[:300]

    tiny = {"type": "object", "required": ["word"], "properties": {"word": {"type": "string"}}}
    key = os.environ.get("GEMINI_API_KEY", "")
    client = genai.Client(api_key=key, http_options={"timeout": 9000})
    json_format = {"type": "text", "mime_type": "application/json", "schema": tiny}

    def shapes():
        for model in ("gemini-helium", "gemini-3.5-flash-lite", "gemini-4-hydrogen", "gemini-3.8-flash"):
            yield f"{model} plain", lambda m=model: client.interactions.create(
                model=m, input="Say hello.", store=False).output_text
            yield f"{model} json", lambda m=model: client.interactions.create(
                model=m, input="Say hello in JSON.", store=False, response_format=json_format).output_text
            yield f"{model} json+thinking", lambda m=model: client.interactions.create(
                model=m, input="Say hello in JSON.", store=False, response_format=json_format,
                generation_config={"thinking_level": "low"}).output_text
        yield "gemini-helium generate_content", lambda: client.models.generate_content(
            model="gemini-helium", contents="Say hello.").text

    out: dict[str, Any] = {"key_present": bool(key), "timeout_ms": 9000}
    for label, call in shapes():
        started = time.time()
        try:
            out[label] = {"ok": True, "got": str(call())[:80], "s": round(time.time() - started, 1)}
        except Exception as exc:                      # noqa: BLE001 - this endpoint exists to report them
            out[label] = {"ok": False, "error": safe(exc), "s": round(time.time() - started, 1)}
    return out


@app.get("/api/demos")
def demos():
    out = []
    for d in DEMOS.values():
        c = Claim(**d["claim"])
        w = prepare(pd.read_csv(DATA / d["file"]), c)
        out.append({k: d[k] for k in ("key", "sentence", "about", "real")}
                   | {"plot": engine.base_plot(w, c), "base": of(w, c).as_dict()})
    return {"demos": out}


@app.post("/api/plan")
def make_plan(req: PlanRequest, request: Request):
    """Gemini reads the sentence and invents checks. Code runs all of them."""
    df, sentence = _load(req), " ".join(req.sentence.split())
    _brake(request)
    try:
        reading, model = gemini.plan(df, sentence)
    except gemini.GeminiError as exc:
        raise _busy(exc) from None
    except Exception as exc:                          # noqa: BLE001 - never a blank page
        raise _busy(exc) from None
    try:
        c = _claim(reading, df)
        w = prepare(df, c)
    except ValueError as exc:
        raise HTTPException(422, f"I could not match that sentence to this table: {exc}.") from None
    base = of(w, c)
    parts = gemini.tidy_parts(sentence, reading.get("parts"))
    out = {"claim": c.as_dict(), "parts": parts, "base": base.as_dict(), "plot": engine.base_plot(w, c),
           "model": model, "findings": [], "stands": base.holds}
    if not base.holds:
        return out | {"ticket": None}
    seen: set[str] = set()
    out["findings"], out["decision_model_used"] = _judge(reading.get("checks") or [], w, c, base, sentence, parts, seen)
    out["ticket"] = _ticket({"sentence": sentence, "claim": c.as_dict(), "parts": parts, "seen": sorted(seen),
                             "rows": len(w), "findings": [_brief(f) for f in out["findings"]]})
    return out


@app.post("/api/followup")
def followup(req: NextRequest):
    """Gemini sees what happened and may ask up to two more questions."""
    t, df = _open(req.ticket), _load(req)
    if t.get("done"):
        raise HTTPException(409, "The follow-up for this run has already been done.")
    c = Claim(**t["claim"])
    w = prepare(df, c)
    try:
        raw, _ = gemini.follow_up(df, t["sentence"], t["findings"])
    except gemini.GeminiError as exc:
        print(f"no follow-up: {exc}", file=sys.stderr)
        raw = []
    more, _ = _judge(raw, w, c, of(w, c), t["sentence"], t["parts"], set(t["seen"]))
    more = [f for f in more if f["verdict"] != "refused"]
    t["findings"] += [_brief(f) for f in more]
    t["done"] = True
    return {"findings": more, "ticket": _ticket(t)}


@app.post("/api/verdict")
def last_word(req: NextRequest):
    """The sentence this data does support."""
    t = _open(req.ticket)
    failed = any(f["verdict"] in engine.FAILS for f in t["findings"])
    try:
        v = gemini.verdict(t["sentence"], t["findings"], t["rows"])
    except gemini.GeminiError as exc:
        print(f"plain verdict used: {exc}", file=sys.stderr)
        v = {"sentence": "This data does not settle it." if failed else t["sentence"],
             "why": next((f["note"] for f in t["findings"] if f["verdict"] in engine.FAILS),
                         "Nothing that was tried could break it."), "next": "", "model": None}
    if not failed:
        v["sentence"] = t["sentence"]          # nothing broke, so nobody gets to reword it
    return v | {"failed": failed}


@app.get("/")
def index():
    return FileResponse(ROOT / "web" / "index.html")


app.mount("/web", StaticFiles(directory=ROOT / "web"), name="web")
