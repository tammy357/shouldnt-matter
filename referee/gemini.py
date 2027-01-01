"""The half that thinks.

Six jobs, all things code cannot do:
  plan       read a sentence, find the columns it is about, and invent checks
  follow_up  look at what broke and decide what to ask next
  phrases    judge, phrase by phrase, what the sentence can still claim
  verdict    write the strongest sentence the data does support
  who        say in plain words who the rows holding a pattern up are
  speak      read the verdict aloud

None of these returns a pass or a fail. Gemini sees a summary of the data
(column names, ranges, averages), never the rows.

Models: the first in MODELS that answers, through the Interactions API, for the
writing and thinking; Gemini Decision 2 through the Decisions API for the
phrases, because it can answer one yes-or-no question per phrase in a single
fast pass; Gemini 3.8 Flash TTS for the voice.
"""
from __future__ import annotations

import base64
import datetime
import json
import os
import random
import re
import sys
import time
from typing import Any

import pandas as pd

from . import cast
from .recipes import STEPS, labels

# Tried in order. The first one has to be a model that answers quickly: a
# visitor who waits a minute has already gone. Gemini Helium is last because
# it did not answer inside the timeout from the deployed server. Override the
# whole order with GEMINI_MODELS. A model that fails costs one short timeout,
# then rests for a minute and a half, so one bad moment does not demote the
# fast model for good.
MODELS = [m.strip() for m in os.environ.get(
    "GEMINI_MODELS", "gemini-3.5-flash-lite,gemini-3.8-flash,gemini-4-hydrogen,gemini-helium").split(",") if m.strip()]
MODEL = os.environ.get("GEMINI_MODEL") or MODELS[0]
FALLBACK = os.environ.get("GEMINI_FALLBACK_MODEL", MODELS[-1])
TIMEOUT_MS = int(os.environ.get("GEMINI_TIMEOUT_MS", "7000"))
_dead: dict[str, float] = {}      # model -> when it last failed
REST = 90                         # seconds before a failed model is tried again
VOICE_MODELS = os.environ.get("GEMINI_VOICE_MODELS", "gemini-3.8-flash-tts,gemini-3.8-flash-lite-tts").split(",")
# The live line, tried in order. The free tier allows about twenty calls a day.
LIVE_MODELS = [m.strip() for m in os.environ.get("GEMINI_LIVE_MODELS", "gemini-live-1,gemini-3.8-live").split(",") if m.strip()]
LIVE_MINUTES = 3
DECISION = os.environ.get("GEMINI_DECISION_MODEL", "gemini-decision-2")
FEW = 12


class GeminiError(RuntimeError):
    pass


def _client(**http: Any):
    from google import genai
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise GeminiError("GEMINI_API_KEY is not set on the server")
    options = {"timeout": TIMEOUT_MS, **http}
    if os.environ.get("GEMINI_BASE_URL"):           # used by the tests
        options["base_url"] = os.environ["GEMINI_BASE_URL"]
    return genai.Client(api_key=key, http_options=options)


def _order() -> list[str]:
    """Models to try, best first, with ones that have already failed dropped."""
    wanted = ([os.environ["GEMINI_MODEL"]] if os.environ.get("GEMINI_MODEL") else []) + MODELS
    seen, out = set(), []
    for m in wanted:
        if m not in seen:
            seen.add(m)
            out.append(m)
    alive = [m for m in out if time.time() - _dead.get(m, 0) > REST]
    return alive or out[-1:]


def _ask(system: str, prompt: str, schema: dict[str, Any], think: str, patience: float = 45) -> tuple[dict[str, Any], str]:
    """One structured answer, from the best model that will actually reply.
    No new try starts once patience, in seconds, has run out."""
    client, last, began = _client(), None, time.time()
    for model in _order():
        for attempt in range(2):
            if last and time.time() - began > patience:
                raise GeminiError(str(last)[:300])
            try:
                it = client.interactions.create(
                    model=model, input=prompt, system_instruction=system, store=False,
                    generation_config={"thinking_level": think},
                    response_format={"type": "text", "mime_type": "application/json", "schema": schema})
                answer = json.loads(it.output_text)
                return answer, model
            except Exception as exc:
                last = exc
                print(f"gemini {model}: {type(exc).__name__}: {str(exc)[:200]}", file=sys.stderr)
                code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                if code in (429, 503) and attempt == 0:
                    time.sleep(0.8 + random.random())
                    continue
                if code not in (429, 503) and not isinstance(exc, (json.JSONDecodeError, ValueError)):     # busy is not broken
                    _dead[model] = time.time()
                break
    raise GeminiError(str(last)[:300])


# --------------------------------------------------------------- what it sees

def _n(v: float) -> str:
    """Four figures, and never 1.474e+05: people get shown these."""
    r = float(f"{v:.4g}")
    return f"{r:.0f}" if abs(r) >= 10000 else f"{r:.4g}"


def summarise(df: pd.DataFrame) -> str:
    """Column names, ranges, averages and how columns nest. Never a row."""
    num = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]
    few = [c for c in df.columns if 2 <= df[c].nunique() <= FEW]
    out = [f"{len(df)} rows."]
    for c in df.columns:
        s, k, gap = df[c], df[c].nunique(), int(df[c].isna().sum())
        blank = f", {gap} blank" if gap else ""
        rep = s.value_counts()
        each = f", each appearing {rep.min()} times" if k and rep.min() == rep.max() and rep.max() > 1 else \
            f", appearing {rep.min()} to {rep.max()} times" if k and rep.max() > 1 else ", none repeated"
        if c in num and k > FEW:
            out.append(f"- {c}: numbers from {_n(s.min())} to {_n(s.max())}, middle {_n(s.median())}, "
                       f"{k} different values{blank}")
        elif k <= FEW:
            out.append(f"- {c}: {k} values ({', '.join(f'{i} x{n}' for i, n in rep.items())}){blank}")
        else:
            out.append(f"- {c}: text, {k} different values{each}{blank}")
    runs = []
    for a in num:                      # a year, a date number: what happens along it, in tenths
        if df[a].nunique() == len(df) >= 60:
            part = pd.qcut(df[a], 10, labels=False)
            for v in [n for n in num if n != a and df[n].nunique() > FEW][:4]:
                m, lo = df.groupby(part)[v].mean(), df.groupby(part)[a].min()
                runs.append(f"- average {v} along {a}: " + ", ".join(f"from {x:g}: {_n(y)}" for x, y in zip(lo, m)))
    if runs:
        out += ["", "In ten equal slices:"] + runs[:6]
    nests = []
    for a in df.columns:
        if not 2 <= df[a].nunique() < len(df):
            continue
        for b in few:
            if a != b and df[a].nunique() >= df[b].nunique() and df.groupby(labels(df[a]))[b].nunique().max() == 1:
                nests.append(f"- every {a} has a single {b}")
    if nests:
        out += ["", "How columns sit inside each other:"] + nests[:20]
    avgs = []
    for c in few[:6]:
        for v in [n for n in num if n != c and df[n].nunique() > FEW][:6]:
            m = df.groupby(labels(df[c]))[v].mean()
            avgs.append(f"- average {v} by {c}: " + ", ".join(f"{i} {_n(x)}" for i, x in m.items()))
    if avgs:
        out += ["", "Averages:"] + avgs
    return "\n".join(out)


# ----------------------------------------------------------------- the prompts

def _step_schema() -> dict[str, Any]:
    return {"type": "object", "required": ["do", "column"], "properties": {
        "do": {"type": "string", "enum": list(STEPS)},
        "column": {"type": "string"},
        "value": {"type": "string", "description": "keep_only: the value, or the number to compare with"},
        "side": {"type": "string", "enum": ["above", "below", "top", "bottom", "both"]},
        "percent": {"type": "number", "description": "trim: how much to remove, 1 to 25"}}}


def _checks_schema(lo: int, hi: int) -> dict[str, Any]:
    return {"type": "array", "minItems": lo, "maxItems": hi, "items": {
        "type": "object", "required": ["name", "noticed", "steps"], "properties": {
            "name": {"type": "string", "description": "two to six plain words"},
            "noticed": {"type": "string", "description": "what in THIS data made you suspicious, one sentence, max 30 words"},
            "steps": {"type": "array", "minItems": 1, "maxItems": 3, "items": _step_schema()}}}}


PLAN = {"type": "object", "required": ["measures", "fits", "problem", "mascot", "kind", "outcome", "predictor", "parts", "checks"], "properties": {
    "measures": {"type": "string", "description": "the two things the sentence compares or relates, in its own words"},
    "fits": {"type": "string", "enum": ["yes", "no"],
             "description": "yes if this table really holds those things, under any names, even roughly. no if the sentence is about "
                            "something these columns do not measure, such as countries and chocolate when the rows are penguins. "
                            "Doubting the conclusion is never a reason for no"},
    "mascot": cast.CHOICE,
    "problem": {"type": "string", "description": "empty if the sentence can be tested with these columns, otherwise say what is missing"},
    "kind": {"type": "string", "enum": ["difference", "association", "same", "top"],
             "description": "difference: one group is higher than another, including percentages and yes/no outcomes. "
                            "association: two numbers rise or fall together, including change over years. "
                            "same: two groups do not differ. top: one group is the highest of all groups"},
    "outcome": {"type": "string", "description": "exact column name of what is measured"},
    "outcome_yes": {"type": "string", "description": "only if the outcome is a yes/no text column: the value meaning yes"},
    "predictor": {"type": "string", "description": "exact column name of the groups, or of the other measurement"},
    "high": {"type": "string", "description": "difference, same, top: a group value, for difference and top the one said to be higher"},
    "low": {"type": "string", "description": "difference: the group value it is compared with, or empty for everyone else"},
    "assigned": {"type": "string", "enum": ["yes", "no", "unknown"], "description": "yes only if somebody decided which rows got which value of the predictor, as in an experiment. no for things like species, sex, age, year, place"},
    "direction": {"type": "string", "enum": ["rises", "falls"], "description": "association: what the outcome does as the predictor rises"},
    "unit": {"type": "string", "description": "column naming the independent unit if rows are repeats of it, otherwise empty"},
    "parts": {"type": "array", "minItems": 2, "maxItems": 6, "items": {
        "type": "object", "required": ["text", "role"], "properties": {
            "text": {"type": "string", "description": "exact words copied from the sentence, in order"},
            "role": {"type": "string", "enum": ["who", "claim", "strength", "cause", "scope"]}}}},
    "checks": _checks_schema(3, 5)}}

VOCAB = "\n".join(f"- {k}: {v}" for k, v in STEPS.items())

REFEREE = f"""\
You are a careful, fair referee. Someone has drawn a conclusion from a table of
data. You invent the checks that conclusion ought to survive but might not.

You are hunting for what the usual test cannot see. Repeats of one animal
counted as separate animals. A third column that drives both sides, so the
pattern flips once like is compared with like. One site, plate or day carrying
everything. A p-value that rounding decides. For change over time: one sudden
jump being told as a steady trend, or a start year that was handpicked. For "no
difference": opposite differences in two groups cancelling out.

A check is one to three steps, run in order, built only from these:
{VOCAB}

Combine steps when the data calls for it. Column names and values must be
copied exactly. Put the check most likely to matter first. Only propose a check
when something in this data suggests it, and say what you noticed, naming the
column and the numbers. Do not guess the result. Code runs every check and
decides, and sets aside any check that would also destroy a real effect.
"""

PLAN_SYSTEM = REFEREE + """
First read the sentence and say whether this table measures what it is about. If
it does not, say no. Never borrow a column that means something else. If it does,
say which columns. Then split it into
two to six parts, copying its exact words in order, so that each part can stand
or fall alone. Role "who" is the thing being talked about, "claim" is what is
said about it, "strength" is a number or a word like significantly, "cause" is
only the verb or joining word that says one thing makes another happen (causes,
because, makes, leads to), "scope" is how widely it is
said to apply.
"""

FOLLOW = {"type": "object", "required": ["checks"], "properties": {"checks": _checks_schema(0, 2)}}
FOLLOW_SYSTEM = REFEREE + """
Your first checks have been run and you can see what happened. Propose at most
two more, only if the results raise a question the first round did not answer:
for instance, whether two problems are really one, or whether something that
held still holds inside the group that matters. Never repeat a check. An empty
list is a good answer when the matter is settled.
"""

WHO = {"type": "object", "required": ["sentence"], "properties": {
    "sentence": {"type": "string", "description": "one sentence, at most 28 words"}}}
WHO_SYSTEM = """\
Code has found the smallest set of rows it can whose removal makes a pattern in
a table disappear. You are told what those rows have in common. Say in one plain
sentence who they are and what that tells the person about their conclusion.

The counts describe only the rows that were taken away. They say nothing about
everyone else in those groups, so never write that a whole group did or was
something. Say "leans on", never "depends entirely on". Write numbers as digits.
Every count is a count of rows. One animal or person can own several rows, so
write "8 of the 11 rows are treated mice", never "8 mice". Turn column names into
ordinary words, and never write "equal to".

Do not say whether the number is large or small, and never write "just", "only",
"handful" or "few" about it. Good: "33 of the 58 rows are African countries, so
the pattern leans on that part of the world."

Everyone reading is clever and nobody is a statistician. Use only numbers you
are given. Do not say the conclusion is false: leaning on a few rows is a reason
to look harder at them, not proof of a mistake. Never use the words significant,
robust, outlier or confounded.
"""

VERDICT = {"type": "object", "required": ["sentence", "why", "next"], "properties": {
    "sentence": {"type": "string", "description": "one sentence, at most 30 words"},
    "why": {"type": "string", "description": "one or two sentences, at most 40 words"},
    "next": {"type": "string", "description": "one sentence, at most 30 words"}}}
VERDICT_SYSTEM = """\
Code has finished checking a conclusion. Write three things for the person who
drew it.

sentence: the strongest conclusion this data does support, in their own style
and subject.

When any check broke the conclusion, this sentence must be weaker than the one
they wrote. Never rescue their sentence by leaning on a check that happened to
hold: a claim that fails one fair check is not saved by passing another, and a
headline that sounds like good news when checks broke is the one mistake you
must not make here. Lead with what the broken checks show. If they mean the
data cannot establish the claim at all, say exactly that. If a check showed the
pattern reversing once like is compared with like, say that. Never claim a
cause, and never deny one either: a table that cannot show a cause has not shown
there is none. Write "this table cannot show that", never "did not make".
why: what went wrong, or what it survived, in everyday words.
next: the one new thing to collect or record that would settle it. Never suggest
a check that has already been run. When the pattern vanished or reversed among
those alike, that already explains it, so leave next empty.

(The pattern was in the raw data before the checks, so do not deny it.) Say both
halves plainly, and describe the check that was really run:
- "Compare only inside the same Y": say what is true overall, then what happens
  among those alike. If it vanished: "Towns with more cafes have more crime, but
  not when towns of a similar size are compared." For named groups say
  "inside the same department", never "of a similar kind". If it reversed: "Bigger wards
  have slower recoveries overall, but among wards of the same type the bigger ones
  recover faster." Name both things being measured, as the original sentence does.
- "Give each Y one averaged value": nothing was compared with itself. Repeats from
  one Y were being counted as if they were separate. Shape: "X across all the
  measurements, but with one value per Y the gap could easily be luck". What would
  settle it is more Ys, not more repeats of the same ones.
- "Leave out each Y in turn": the pattern leans on that one Y.
Save "cannot establish" for when there is too little data.
Turn column names into ordinary words: "mouse", not "mouse id".
If a check found one sudden jump, say there was one and when, and that there is
no steady trend.

Do not use any number, year or date that is not in the results you are given.
Copy numbers exactly, as digits. Do not repeat these instructions. Do not use
p-values, function names or the words significant, robust or confounded. Be kind
and direct. The person may have spent a year on this.
"""


def plan(df: pd.DataFrame, sentence: str, **how: Any) -> tuple[dict[str, Any], str]:
    return _ask(PLAN_SYSTEM, f"THE DATA\n{summarise(df)}\n\nTHE SENTENCE\n{sentence}", PLAN, "low", **how)


def _results(findings: list[dict[str, Any]]) -> str:
    rows = []
    for i, f in enumerate(findings, 1):
        a = f.get("after") or {}
        stat = f" (p went to {a['p']:.3g}, {a['n']} rows)" if a.get("p") is not None else ""
        rows.append(f"{i}. {f.get('did') or f['name']}. Verdict from code: {f['verdict']}. {f['note']}{stat}")
    return "\n".join(rows)


def follow_up(df: pd.DataFrame, sentence: str, findings: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str]:
    d, m = _ask(FOLLOW_SYSTEM, f"THE DATA\n{summarise(df)}\n\nTHE SENTENCE\n{sentence}\n\n"
                f"WHAT HAPPENED\n{_results(findings)}", FOLLOW, "low")
    return d.get("checks", [])[:2], m


def about_the_gone(text: str, said: str) -> str:
    """Gemini likes to write "548 of the 4526 rows are men". It is only told who
    the rows taken away are, so that is all the sentence may be about."""
    m = re.search(r"(\d+) rows of (\d+)", said)
    if not m:
        return text
    k, total = m[1], m[2]
    def mend(hit: re.Match) -> str:
        return f"The {k} rows taken away" if hit[1] == k else f"{hit[1]} of the {k} rows taken away"
    return re.sub(rf"\b(\d+) of (?:the |all )?{total} rows\b(?: taken away)?", mend, text)


def who(sentence: str, said: str, facts: list[dict[str, Any]], averages: list[str]) -> str:
    """One sentence about the rows that matter most, from counts code made."""
    lines = [f"- {f['here']} of them have {f['column']} = {f['level']} ({f['share']:.0%} of them, against "
             f"{f['usual']:.0%} of the whole table)" for f in facts]
    seen = f"THE SENTENCE\n{sentence}\n\nWHAT CODE FOUND\n{said}\n\nTHOSE ROWS\n" + "\n".join(lines + averages)
    d, _ = _ask(WHO_SYSTEM, seen, WHO, "low")
    d["sentence"] = about_the_gone(d["sentence"], said)
    bad = invented_numbers(d["sentence"], seen)
    if bad:
        raise GeminiError(f"it used numbers nobody computed: {bad}")
    if facts:                       # right numbers can still be joined up wrongly
        f = facts[0]
        what = f"{f['here']} of the {round(f['here'] / f['share'])} rows taken away have {str(f['column']).replace('_', ' ')} {f['level']}"
        text, told = d["sentence"], re.findall(r"\d+", d["sentence"].replace(",", ""))
        unpaired = [g for i, g in enumerate(facts) if str(g["here"]) not in told
                    and (i == 0 or re.search(rf"\b{re.escape(str(g['level']))}\b", text, re.I))]      # a group named without its own count
        if unpaired or says(text, [what]):
            return f"{what}, against {f['usual']:.0%} of the whole table."
    return d["sentence"].strip()


def speak(text: str, who: str = "heron") -> tuple[bytes, str]:
    """One referee's voice: sound bytes and their type."""
    client, last = _client(timeout=20_000, api_version="v1beta"), None      # v1 answers 404 for voices
    for model in VOICE_MODELS:
        try:
            it = client.interactions.create(
                model=model, store=False, response_format={"type": "audio"},
                input=[{"type": "user_input", "content": [{"type": "text", "text": text, "annotations": [
                    {"type": "speech_metadata", "style": cast.CAST[who]["style"]}]}]}],
                generation_config={"speech_config": [{"voice": cast.CAST[who]["voice"]}]})
            return base64.b64decode(it.output_audio.data), it.output_audio.mime_type or "audio/wav"
        except Exception as exc:                      # noqa: BLE001 - try the next voice
            print(f"voice {model}: {type(exc).__name__}: {str(exc)[:300]}", file=sys.stderr)
            last = exc
    raise GeminiError(reason(last))


def live_line(who: str, model: str) -> dict[str, str]:
    """A token that opens one conversation, as one referee, for a few minutes.

    The browser talks to Google directly, so sound never passes through this
    server, and the real key never reaches the browser. The instructions, the
    voice and the tools are locked inside the token."""
    now = datetime.datetime.now(datetime.timezone.utc)
    last: Exception | None = None
    for version in ("v1beta", "v1alpha"):
        try:
            client = _client(api_version=version)     # keep hold of it: it closes when let go
            token = client.auth_tokens.create(config={
                "uses": 1, "new_session_expire_time": now + datetime.timedelta(minutes=1),
                "expire_time": now + datetime.timedelta(minutes=LIVE_MINUTES + 1),
                "live_connect_constraints": {"model": model, "config": {
                    "response_modalities": ["AUDIO"], "system_instruction": cast.brief(who), "tools": cast.TOOLS,
                    "speech_config": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": cast.CAST[who]["voice"]}}},
                    "input_audio_transcription": {}, "output_audio_transcription": {}}}})
            return {"token": token.name, "model": model, "version": version}
        except Exception as exc:                      # noqa: BLE001 - try the other version
            print(f"live {model} {version}: {type(exc).__name__}: {str(exc)[:300]}", file=sys.stderr)
            last = exc
    raise GeminiError(reason(last))


def reason(exc: Any) -> str:
    """Enough to fix a problem by, and nothing that could hold a key."""
    return f"{getattr(exc, 'status_code', None) or getattr(exc, 'code', None) or ''} {type(exc).__name__}".strip()


# ------------------------------------------------------- judging the phrases

def tidy_parts(sentence: str, parts: Any) -> list[dict[str, str]]:
    """Gemini's split, accepted only if it is the person's own words in order."""
    out, at = [], 0
    for p in parts if isinstance(parts, list) else []:
        t = str(p.get("text") or "").strip()
        k = sentence.find(t, at) if t else -1
        if k < 0:
            continue
        out.append({"text": t, "role": p.get("role") or "claim", "at": k})
        at = k + len(t)
    if not any(p["role"] != "who" for p in out):
        return [{"text": sentence, "role": "claim", "at": 0}]
    return out


def phrases(sentence: str, parts: list[dict[str, Any]], failed: list[dict[str, Any]]) -> tuple[list[list[int]], bool]:
    """For each failed check, which phrases no longer stand.

    Only called with checks that code has already failed, and only phrases that
    claim something can be struck. So Gemini can choose which words fall, but
    it cannot strike a word when nothing broke.
    """
    able = [j for j, p in enumerate(parts) if p["role"] != "who"]
    plain = [[j for j in able if parts[j]["role"] in ("claim", "strength")] or able for _ in failed]
    if not failed:
        return [], True
    questions = {f"c{i}_p{j}": {
        "type": "noul",
        "instructions": f"Result {i + 1} only. Given that result, does this data still support the words "
                        f"\"{parts[j]['text']}\" as they are used in the sentence?",
        "criteria": {"true_description": "The result leaves these words standing.",
                     "false_description": "The result means the data no longer supports these words."}}
        for i in range(len(failed)) for j in able}
    try:
        client = _client(api_version="v1beta")
        res = client.decisions.create(
            model=DECISION, questions=questions,
            input=f"SENTENCE\n{sentence}\n\nRESULTS OF CHECKS RUN BY CODE\n{_results(failed)}")
        out = []
        for i in range(len(failed)):
            yes = {j: float(res.answers[f"c{i}_p{j}"].noul) for j in able}
            hit = [j for j in able if yes[j] < 0.5]
            out.append(hit or [min(able, key=yes.get)])
        return out, True
    except Exception as exc:
        print(f"decision model: {type(exc).__name__}: {str(exc)[:300]}", file=sys.stderr)
        return plain, False


# ------------------------------------------------------------ the last word

_NUM = re.compile(r"\d+(?:\.\d+)?")


def invented_numbers(text: str, evidence: str) -> list[str]:
    known = {float(x) for x in _NUM.findall(evidence)}
    return [x for x in _NUM.findall(text) if float(x) not in known]


_DENIES = re.compile(r"\b(?:did|does|do)(?:\s+not|n['\u2019]t)\s+(?:actually |itself |really |directly )?(?:make|cause|drive|create|lead to)\b", re.I)


def says(sentence: str, facts: list[str]) -> list[str]:
    """Which of code's facts the new sentence fails to say. A second model reads
    it cold, because the writer is the worst judge of its own sentence."""
    if not facts:
        return []
    try:
        res = _client(api_version="v1beta").decisions.create(
            model=DECISION, input=f"SENTENCE\n{sentence}",
            questions={f"f{i}": {"type": "noul", "instructions": "Would somebody who reads only this SENTENCE come away knowing the "
                       f"following, in whatever words? \"{f}\"",
                       "criteria": {"true_description": "The sentence says this, or plainly means it.",
                                    "false_description": "The sentence leaves it out, blurs it, or says something else."}}
                       for i, f in enumerate(facts)})
        return [f for i, f in enumerate(facts) if float(res.answers[f"f{i}"].noul) < 0.5]
    except Exception as exc:
        print(f"decision model, reading the verdict: {type(exc).__name__}: {str(exc)[:200]}", file=sys.stderr)
        return []


def verdict(sentence: str, findings: list[dict[str, Any]], rows: int, facts: list[str] | None = None) -> dict[str, Any]:
    """The sentence the data does support. Any number code did not produce
    means the whole answer is thrown away."""
    seen = f"The sentence: {sentence}\nRows of data: {rows}\n\n{_results(findings)}"
    ask = seen
    for last in (False, True):
        d, model = _ask(VERDICT_SYSTEM, ask, VERDICT, "low")
        text = " ".join(str(d.get(k, "")) for k in ("sentence", "why", "next"))
        bad = invented_numbers(text, seen)
        lost = [] if bad else says(d["sentence"], facts or [])
        denies = _DENIES.search(text)
        if not bad and not lost and not denies:
            break
        if last and denies and not bad:          # "nobody assigned it, so it is not the cause" does not follow
            for k in ("sentence", "why", "next"):
                if _DENIES.search(d[k]):
                    d[k] = {"sentence": " ".join(facts or []) or d[k], "why": "This table can show that two things go together. It cannot show whether one makes the other happen."}.get(k, "")
        if last and bad:
            raise GeminiError(f"it used numbers nobody computed: {bad}")
        if last:
            if lost:
                print(f"verdict replaced, it never said: {lost}", file=sys.stderr)
                d["sentence"] = " ".join(facts or [])
            break
        if not bad and not lost:
            ask = seen + f"\n\nYour last answer said \u201c{denies[0]}\u201d. This table cannot show a cause, but it has not ruled one out. Write it again without denying a cause."
            continue
        ask = seen + (f"\n\nYour last answer used numbers that are not in these results: {', '.join(bad)}. Write it again without them." if bad else
                      f"\n\nYour last sentence was: {d['sentence']}\nA reader could not learn this from it: {' '.join(lost)} Write it again so they can. Do not copy that stiff wording: "
                      "say it the way the person would, reusing the words of their own sentence, in at most 26 words.")
    return {**{k: re.sub(r"(?<=[a-z])_(?=[a-z])", " ", d[k].strip()) for k in ("sentence", "why", "next")}, "model": model}
