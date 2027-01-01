"""No data? Find some.

Google Data Commons holds public statistics about places. This turns "Countries
where more people use the internet have fewer children" into a table, with one
row per country:

  Gemini   says what to look up, then picks the series that truly measure it
  Google   searches its catalogue and returns the numbers
  code     chooses one source per column, drops stale years, joins the table

Gemini can only pick a series that the catalogue returned, and it never types a
number. After this the table is treated like any other.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, TimeoutError as TooSlow
from typing import Any

import numpy as np
import pandas as pd

from . import cast, gemini

PLACES = {"countries": ("Earth", "Country"), "us_states": ("country/USA", "State")}
LOOK_AT = 8              # catalogue entries considered per measure
PEOPLE = "Count_Person"
# Being rich sits behind most patterns between places, so code always brings it
# along. Whether that gets tested must not hang on Gemini thinking of it.
RICHES = {"countries": ("income per person", "Amount_EconomicActivity_GrossDomesticProduction_Nominal_PerCapita", "nominal GDP per capita"),
          "us_states": ("household income", "Median_Income_Household", "Median household income")}
ABOUT_MONEY = re.compile(r"Income|GrossDomesticProduction")
ALREADY_A_RATE = re.compile(r"^(Percent|Median|Mean|Average)_|PerCapita|AsFractionOf|AsAFractionOf")
PATIENCE = 12            # seconds for one answer from the catalogue, start to finish
STALE = 12               # years older than the newest before a value is dropped
FEWEST = 20
MOST_BYTES = 30_000_000
REGIONS = {
    "Northeast": "09 23 25 33 34 36 42 44 50", "Midwest": "17 18 19 20 26 27 29 31 38 39 46 55",
    "South": "01 05 10 12 13 21 22 24 28 37 40 45 47 48 51 54", "West": "02 04 06 08 15 16 30 32 35 41 49 53 56"}
REGION = {f"geoId/{code}": name for name, codes in REGIONS.items() for code in codes.split()}

BANDS = {3: ["lowest third", "middle third", "highest third"],
         5: ["lowest fifth", "second fifth", "middle fifth", "fourth fifth", "highest fifth"]}


def owed(df: pd.DataFrame, checks: list[dict[str, Any]], about: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """Gemini asked for these columns because they could drive both sides. If it
    then forgot to use one, code runs the check anyway: "it stands" must not
    mean "nobody looked"."""
    used = {s.get("column") for c in checks for s in c.get("steps") or []}
    out = []
    for col in df.columns:
        if col.endswith("_band") and col[:-5] not in about and col not in used and set(df[col].dropna()) in [set(b) for b in BANDS.values()]:
            out.append({"name": col, "noticed": f"Places also differ in {col[:-5].replace('_', ' ')}, which could be driving both sides.",
                        "steps": [{"do": "compare_within", "column": col}]})
    return out


class NotFound(ValueError):
    """Nothing suitable. The message is written for the person who asked."""


class NotMeasured(NotFound):
    """The right thing to ask for, but the catalogue does not hold it that way."""

    def __init__(self, message: str, tried: list[str], missing: str = ""):
        super().__init__(message)
        self.missing = missing
        self.tried = tried


class Unreachable(RuntimeError):
    pass


def key() -> str:
    return (os.environ.get("DATA_COMMONS") or os.environ.get("DC_API_KEY") or "").strip()


def _call(path: str, body: dict[str, Any]) -> dict[str, Any]:
    base = os.environ.get("DATA_COMMONS_URL", "https://api.datacommons.org/v2")
    req = urllib.request.Request(f"{base}/{path}", data=json.dumps(body).encode(), method="POST",
                                 headers={"X-API-Key": key(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read(MOST_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise Unreachable(f"Data Commons answered {exc.code}") from None     # never the request, which holds the key
    except (urllib.error.URLError, TimeoutError, OSError):
        raise Unreachable("Data Commons did not answer") from None
    if len(raw) > MOST_BYTES:
        raise Unreachable("Data Commons sent more than this can hold")
    return json.loads(raw)


# ------------------------------------------------------------- what to look up

MEASURE = {"type": "object", "required": ["label", "search"], "properties": {
    "label": {"type": "string", "description": "two to four plain lower case words"},
    "search": {"type": "string", "description": "how a statistics office would name it, for example 'percent of population using the internet'"}}}
WANTED = {"type": "object", "required": ["problem", "mascot", "where", "measures", "also"], "properties": {
    "mascot": cast.CHOICE,
    "problem": {"type": "string", "description": "empty if statistics about places could test this sentence, otherwise one plain sentence saying why not"},
    "where": {"type": "string", "enum": list(PLACES)},
    "measures": {"type": "array", "minItems": 1, "maxItems": 2, "items": MEASURE},
    "also": {"type": "array", "minItems": 0, "maxItems": 2, "items": MEASURE},
    "restated": {"type": "string", "description": "only when told that something was already tried: one plain sentence, in the style of the original, claiming exactly what the measures above measure. "
                                                  "Copy the original unchanged if the measures mean the very same thing. Otherwise empty"}}}
WANTED_SYSTEM = """\
Someone has made a claim about the world. You decide which public statistics
would test it, with one row per country, or one row per US state.

where: countries, unless the sentence is about places inside the United States.
measures: the one or two things the sentence is about. One is enough when it
compares regions ("people live longer in Europe than elsewhere"), because every
table comes with a region column.
also: up to two other things that could drive both sides, such as income per
person, so the claim can be tested among similar places.

Ask for rates, percentages, medians or amounts per person. Big places have more
of everything, so totals mislead. Set problem when the claim is about named
people, single events, opinions, or the future, or when it needs facts about
individuals that statistics about places cannot give.
"""
PICKED = {"type": "object", "required": ["picks"], "properties": {"picks": {"type": "array", "items": {
    "type": "object", "required": ["thing", "id", "total"], "properties": {
        "thing": {"type": "integer", "description": "the number of the thing wanted"},
        "id": {"type": "string", "description": "the id of the series that measures it, or empty if none really does"},
        "total": {"type": "boolean", "description": "true if that series is a head count or a grand total, which code must divide by population; false for a rate, percentage, median or anything already per person"}}}}}}
PICKED_SYSTEM = """\
For each thing wanted, choose the one series from its own list that measures it.
Prefer a rate, percentage, median or amount per person over a total, a series
about everyone over one about a subgroup, more places over fewer, and newer over
older. A total will do when there is no rate, as long as dividing it by
population gives what the sentence means: mark it as a total and code divides.
Leave id empty when nothing in the list truly measures it. A near miss is
worse than nothing, because people will believe the result.
"""


def _all(jobs: list[Any]) -> list[Any]:
    """Run calls side by side under one real deadline. A socket timeout only
    counts silence, so a large answer that trickles in would never trip it."""
    pool, end, out = ThreadPoolExecutor(len(jobs) or 1), time.monotonic() + PATIENCE, []
    running = [pool.submit(j) for j in jobs]
    for f in running:
        try:
            out.append(f.result(max(0.05, end - time.monotonic())))
        except (TooSlow, Unreachable) as exc:
            out.append(Unreachable("Data Commons took too long") if isinstance(exc, TooSlow) else exc)
    pool.shutdown(wait=False, cancel_futures=True)
    return out


def _search(measures: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    """Ask by the formal name and by the plain label, best matches of each in turn."""
    asked = list(dict.fromkeys(t for m in measures for t in (m["search"], m["label"])))
    got = _call("resolve", {"nodes": asked, "resolver": "indicator"}).get("entities") or []
    found: dict[str, list[dict[str, Any]]] = {}
    for k, e in enumerate(got):
        node = e.get("node")
        found[node if node in asked else asked[min(k, len(asked) - 1)]] = e.get("candidates") or []
    out = {}
    for m in measures:
        lists, rows = [found.get(m["search"], []), found.get(m["label"], [])], {}
        for k in range(max(map(len, lists))):
            for c in (x[k] for x in lists if k < len(x)):
                kinds = c.get("typeOf") or ["StatisticalVariable"]
                if c.get("dcid") and "StatisticalVariable" in kinds:
                    rows.setdefault(c["dcid"], {"id": c["dcid"], "about": str((c.get("metadata") or {}).get("sentence") or c["dcid"])[:200]})
        out[m["label"]] = list(rows.values())[:LOOK_AT]
    return out


def _year(date: Any) -> int:
    hit = re.match(r"(\d{4})", str(date))
    return int(hit[1]) if hit else 0


def _host(url: str) -> str:
    return re.sub(r"^www\.", "", urllib.parse.urlsplit(url).hostname or "") or "Data Commons"


def _numbers(ids: list[str], where: str) -> dict[str, dict[str, Any]]:
    """The latest value of each series in every place, from one source per
    series: whichever covers the most places."""
    top, kind = PLACES[where]
    got = _call("observation", {"date": "LATEST", "variable": {"dcids": ids}, "select": ["date", "value", "entity", "variable", "facet"],
                                "entity": {"expression": f"{top}<-containedInPlace+{{typeOf:{kind}}}"}})
    facets, out = got.get("facets") or {}, {}
    for sv, block in (got.get("byVariable") or {}).items():
        by: dict[str, dict[str, tuple[int, float]]] = {}
        for place, e in (block.get("byEntity") or {}).items():
            if where == "us_states" and place not in REGION:
                continue                                    # the fifty: Washington DC and Puerto Rico also answer to "State"
            for f in e.get("orderedFacets") or []:
                for o in (f.get("observations") or [])[-1:]:
                    if isinstance(o.get("value"), (int, float)) and np.isfinite(o["value"]):
                        by.setdefault(f["facetId"], {})[place] = (_year(o.get("date")), float(o["value"]))
        best = None
        for fid, vals in by.items():
            newest = max(y for y, _ in vals.values())
            fresh = {p: v for p, (y, v) in vals.items() if y >= newest - STALE}
            years = [y for y, _ in vals.values() if y >= newest - STALE]
            rank = (len(fresh), newest)
            if best is None or rank > best["rank"]:
                info = facets.get(fid) or {}
                best = {"rank": rank, "values": fresh, "from": min(years), "to": newest, "unit": str(info.get("unit") or ""),
                        "source": str(info.get("importName") or "") or _host(str(info.get("provenanceUrl") or "")), "url": str(info.get("provenanceUrl") or "")}
        if best:
            out[sv] = best
    return out


def _names(places: list[str], where: str) -> tuple[dict[str, str], dict[str, str]]:
    got = _call("node", {"nodes": places, "property": "->[name, containedInPlace]"}).get("data") or {}
    name, region = {}, {}
    for p in places:
        arcs = (got.get(p) or {}).get("arcs") or {}
        called = (arcs.get("name") or {}).get("nodes") or []
        name[p] = str(called[0].get("value") or p) if called else p
        if where == "us_states":
            region[p] = REGION.get(p, "")
        else:
            inside = (arcs.get("containedInPlace") or {}).get("nodes") or []
            region[p] = next((str(n.get("name") or n.get("dcid")) for n in inside if "Continent" in (n.get("types") or [])), "")
    return name, region


def _column(label: str, taken: list[str]) -> str:
    c = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:40] or "measure"
    return c if c not in taken and c not in ("place", "region") else f"{c}_2"


def find(sentence: str) -> dict[str, Any]:
    """One second chance, when there is time for it. If nobody publishes doctors per country, health spending
    might do, but that is a different claim. So it comes back as an offer, in words that say what would
    really be tested, and nothing is tested until the person says yes."""
    began = time.monotonic()
    try:
        return _find(sentence)
    except NotMeasured as exc:
        if time.monotonic() - began > 18:
            raise
        got = _find(sentence, "\n\nALREADY TRIED, AND NOT PUBLISHED FOR THESE PLACES\n" + "\n".join(exc.tried)
                     + "\n\nAsk for a different, commonly published statistic that tests the same words, such as a share of people "
                       "above or below an age instead of a median age. Keep whatever was not listed as tried. In restated, rewrite the sentence "
                       "so that it claims only what your new measures really measure. Never call health spending doctors.")
        offer = " ".join(str(got.get("restated") or "").split())[:200]
        if len(offer) < 8:
            raise exc from None                  # never test something else without saying so
        return got if offer.lower().rstrip(".") == sentence.lower().rstrip(".") else got | {"offer": offer, "missing": exc.missing}


def _find(sentence: str, more: str = "") -> dict[str, Any]:
    want, _ = gemini._ask(WANTED_SYSTEM, f"THE SENTENCE\n{sentence}{more}", WANTED, "low")
    if str(want.get("problem") or "").strip():
        raise NotFound(str(want["problem"]).strip()[:300])
    where = want["where"] if want.get("where") in PLACES else "countries"
    main, seen = [], set()
    extra = []
    for group, rows in ((main, want.get("measures") or []), (extra, want.get("also") or [])):
        for m in rows[:2]:
            if m["label"] not in seen:
                seen.add(m["label"])
                group.append(m)
    if not main:
        raise NotFound("I could not tell what to look up for that sentence.")

    listed = _all([lambda: _search(main + extra)])[0]
    if isinstance(listed, Unreachable):
        raise listed
    groups = [[c["id"] for c in listed[m["label"]]] for m in main + extra] + [[PEOPLE, RICHES[where][1]]]
    have: dict[str, dict[str, Any]] = {}
    for k, got in enumerate(_all([lambda g=g: _numbers(g, where) if g else {} for g in groups])):
        if isinstance(got, Unreachable):
            if k < len(main):
                raise got                                  # the claim cannot be tested without it
            print(f"data commons: skipped {(main + extra + [{'label': 'population'}])[k]['label']}: {got}", file=sys.stderr)
        else:
            have.update(got)
    if RICHES[where][1] not in have:
        again = _all([lambda: _numbers(groups[-1], where)])[0]
        have.update({} if isinstance(again, Unreachable) else again)
    text, allowed = [], {}
    for k, m in enumerate(main + extra, 1):
        rows = [c for c in listed[m["label"]] if c["id"] in have and len(have[c["id"]]["values"]) >= FEWEST]
        allowed[m["label"]] = {c["id"]: c for c in rows}
        text.append(f"Thing {k}: {m['label']} ({m['search']})")
        for c in rows:
            h = have[c["id"]]
            text.append(f"- id {c['id']}: {c['about']}" + (f", in {h['unit']}" if h["unit"] else "")
                        + f". {len(h['values'])} places, {h['from']} to {h['to']}")
        if not rows:
            text.append("- nothing found")
    picks, _ = gemini._ask(PICKED_SYSTEM, f"THE SENTENCE\n{sentence}\n\n" + "\n".join(text), PICKED, "low")
    wanted, chosen, share = [m["label"] for m in main + extra], {}, set()
    for p in picks.get("picks") or []:
        k = p.get("thing")
        if isinstance(k, int) and 1 <= k <= len(wanted) and p.get("id") in allowed[wanted[k - 1]]:
            sv = chosen[wanted[k - 1]] = p["id"]
            if p.get("total") is True and sv != PEOPLE and not ALREADY_A_RATE.search(sv) and "ercent" not in have[sv]["unit"]:
                share.add(sv)
    people = (have.get(PEOPLE) or {}).get("values") or {}
    for sv in share:
        kept = {p: 100 * v / people[p] for p, v in have[sv]["values"].items() if people.get(p)}
        have[sv] = {**have[sv], "values": kept}
    missing = [m["label"] for m in main if m["label"] not in chosen]
    if missing:
        near = [c["about"] for label in missing for c in allowed[label].values()][:2]
        raise NotMeasured(f"I could not find public numbers for {' or '.join(missing)} across "
                       f"{'US states' if where == 'us_states' else 'countries'}. "
                          + (f"The nearest it holds: {'; '.join(near)}. " if near else "") + "Try saying it another way.",
                          [f"- {m['label']} ({m['search']})" for m in main if m["label"] in missing], " or ".join(missing))
    if len({chosen[m["label"]] for m in main}) < len(main):
        raise NotFound("Both halves of that sentence led to the same numbers, so there is nothing to compare.")

    label, sv, about = RICHES[where]
    if not any(ABOUT_MONEY.search(s) for s in chosen.values()) and sv in have:
        if label not in allowed:
            extra.append({"label": label, "search": about})
        allowed.setdefault(label, {})[sv] = {"id": sv, "about": about}
        chosen[label] = sv
    rich = any(ABOUT_MONEY.search(s) for s in chosen.values())
    kept = [m for m in main + extra if m["label"] in chosen]
    places = sorted(set.intersection(*(set(have[chosen[m["label"]]]["values"]) for m in main)))
    if len(places) < FEWEST:
        raise NotFound(f"Only {len(places)} places have all the numbers that sentence needs, which is too few to test.")
    called = _all([lambda: _names(places, where)])[0]
    if isinstance(called, Unreachable):
        raise called
    name, region = called
    df = pd.DataFrame({"place": [name[p] for p in places], "region": [region[p] or "other" for p in places]})
    sources, used = [], set()
    for m in kept:
        sv = chosen[m["label"]]
        if sv in used:
            continue
        used.add(sv)
        h, col = have[sv], _column(m["label"], list(df.columns))
        df[col] = [float(f"{h['values'][p]:.5g}") if p in h["values"] else np.nan for p in places]
        if m in extra and df[col].notna().sum() >= FEWEST and df[col].nunique() >= 9:
            # a third thing becomes bands, so like can be compared with like
            names = BANDS[5] if df[col].notna().sum() >= 100 else BANDS[3]
            df[f"{col}_band"] = pd.qcut(df[col].rank(method="first"), len(names), labels=names).astype(object)
        sources.append({"column": col, "about": allowed[m["label"]][sv]["about"] + (" (per 100 people)" if sv in share else ""), "source": h["source"],
                        "url": h["url"] if h["url"].startswith("https://") or h["url"].startswith("http://") else "",
                        "from": h["from"], "to": h["to"], "id": sv, "main": m in main})
    if Counter(df["region"])["other"] == len(df):
        df = df.drop(columns="region")
    return {"csv": df.to_csv(index=False), "sources": sources, "thing": "US states" if where == "us_states" else "countries", "rows": len(df), "who": cast.pick(want.get("mascot")), "restated": want.get("restated") or "",
            "gap": "" if rich else "Income could be behind both sides of this, but the numbers for it did not arrive, so that was not tested. Try again in a minute."}
