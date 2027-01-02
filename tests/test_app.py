"""What has to be true before anyone should trust this.

No test here calls Gemini. The engine is fed recipes directly, and the Google
calls go to a stand-in server that speaks the same format.
"""
import itertools
import io
import json
import sys
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from referee import engine, gemini, recipes, weight, world  # noqa: E402
from referee.claims import Claim, measure, of, prepare, sensible_margin  # noqa: E402

DEMOS = {d["key"]: d for d in json.loads((ROOT / "data/demos.json").read_text())["demos"]}


def S(do, column, **k):
    return dict(do=do, column=column, **k)


def ready(key):
    d = DEMOS[key]
    c = Claim(**d["claim"])
    w = prepare(pd.read_csv(ROOT / "data" / d["file"]), c)
    return w, (replace(c, margin=sensible_margin(w)) if c.kind == "same" else c)


def run(key, *steps):
    w, c = ready(key)
    return engine.check(w, c, of(w, c), {"name": "t", "noticed": "t", "steps": list(steps)})


# ---- the arithmetic

def test_statistics_match_scipy():
    from scipy import stats
    r = np.random.default_rng(1)
    x, y = (r.random(60) < .4).astype(float), r.normal(size=60)
    want = stats.ttest_ind(y[x == 1], y[x == 0], equal_var=False).pvalue
    assert measure(y, x, Claim("difference", "y", "x")).p == pytest.approx(want, rel=1e-9)
    z = y * .3 + r.normal(size=60)
    got, (rr, pp) = measure(z, y, Claim("association", "z", "y")), stats.pearsonr(y, z)
    assert got.p == pytest.approx(pp, rel=1e-9) and got.effect == pytest.approx(rr)


def test_within_block_comparison_matches_least_squares_with_dummies():
    r = np.random.default_rng(2)
    b = r.integers(0, 4, 80)
    x = r.normal(size=80) + b
    y = 2 * b - .5 * x + r.normal(size=80)
    X = np.column_stack([x] + [(b == k).astype(float) for k in range(4)])
    beta, rss, *_ = np.linalg.lstsq(X, y, rcond=None)
    se = np.sqrt(rss[0] / (80 - 5) * np.linalg.inv(X.T @ X)[0, 0])
    from scipy import stats
    got = measure(y, x, Claim("association", "y", "x"), b)
    assert got.gap == pytest.approx(beta[0])
    assert got.p == pytest.approx(2 * stats.t.sf(abs(beta[0] / se), 75), rel=1e-6)


# ---- the verdicts

def test_every_example_looks_convincing_before_it_is_checked():
    for key in DEMOS:
        assert of(*ready(key)).holds, key


def test_penguins_reverse_inside_each_species():
    f = run("penguins", S("compare_within", "species"))
    assert f["verdict"] == "broke" and f["reversed"] and f["after"]["effect"] > 0.3


def test_four_wells_are_not_four_mice():
    f = run("mice", S("average_per", "mouse_id"))
    assert f["verdict"] == "broke" and f["after"]["n"] == 12


def test_one_plate_is_found_whichever_plate_anyone_suspects():
    f = run("plates", S("leave_out_each", "plate"))
    assert f["verdict"] == "broke" and "P3" in f["note"]


def test_data_that_cannot_answer_says_so():
    assert run("plates", S("compare_within", "plate"))["verdict"] == "cannot_tell"


def test_rounding_decides_the_knife_edge():
    f = run("edge", S("undo_rounding", "activity"))
    assert f["verdict"] == "broke" and 0.6 < f["held"] < 0.95


@pytest.mark.parametrize("steps", [
    [S("compare_within", "sex")], [S("compare_within", "island")], [S("leave_out_each", "year")],
    [S("leave_out_each", "island")], [S("keep_only", "island", value="Biscoe")], [S("ranks", "body_mass_g")],
    [S("trim", "body_mass_g", percent=10, side="both")], [S("shuffle_within", "sex")],
    [S("compare_within", "sex"), S("leave_out_each", "year")]])
def test_a_true_conclusion_is_left_alone(steps):
    assert run("gentoo", *steps)["verdict"] in ("held", "vanished")


def test_berkeley_disappears_inside_each_department():
    assert run("berkeley", S("compare_within", "department"))["verdict"] == "broke"


def test_the_berkeley_counts_are_the_published_ones():
    d = pd.read_csv(ROOT / "data/berkeley.csv")
    n = d.groupby(["sex", "admitted"]).size()
    assert (n["men", "yes"], n["men", "no"], n["women", "yes"], n["women", "no"]) == (1198, 1493, 557, 1278)


def test_the_nile_fell_once_not_steadily():
    f = run("nile", S("one_jump", "year"))
    assert f["verdict"] == "broke" and "1898" in f["note"] and len(f["frame"]["pieces"]) == 2


def test_steady_trends_are_not_called_jumps():
    r, c, bad = np.random.default_rng(4), Claim("association", "y", "t"), 0
    for _ in range(40):
        df = pd.DataFrame({"t": np.arange(100.0)})
        df["y"] = .02 * df.t + r.normal(size=100)
        w = prepare(df, c)
        if of(w, c).holds:
            bad += engine.check(w, c, of(w, c), {"steps": [S("one_jump", "t")]})["verdict"] == "broke"
    assert bad <= 4


def test_the_same_can_hide_opposite_differences():
    f = run("same", S("inside_each", "sex"))
    assert f["verdict"] == "broke" and "female" in f["note"]
    assert run("same", S("compare_within", "sex"))["verdict"] == "held"


def test_finding_nothing_is_not_evidence_of_no_difference():
    r = np.random.default_rng(1)
    df = pd.DataFrame({"g": ["a", "b"] * 5, "y": r.normal(size=10)})
    c = Claim("same", "y", "g", high="a", low="b")
    w = prepare(df, c)
    got = of(w, replace(c, margin=sensible_margin(w)))
    assert not got.holds and not got.differs


def test_equivalence_matches_two_one_sided_tests():
    from scipy import stats
    w, c = ready("same")
    a, b = w._y[w._x == 1], w._y[w._x == 0]
    want = max(stats.ttest_ind(a + c.margin, b, equal_var=False, alternative="greater").pvalue,
               stats.ttest_ind(a - c.margin, b, equal_var=False, alternative="less").pvalue)
    assert of(w, c).p == pytest.approx(want, rel=1e-6)


# ---- the rows holding it up

@pytest.mark.parametrize("kind", ["difference", "association"])
def test_fewest_rows_agrees_with_trying_every_possibility(kind):
    """Exact for two averages. A trend search may miss a smaller set now and
    then, which is why the page says "at most", but must never claim too few."""
    r, c, tried, same = np.random.default_rng(3), Claim(kind, "y", "x"), 0, 0
    for _ in range(40):
        x = (r.random(11) < .5).astype(float) if kind == "difference" else r.normal(size=11)
        y = r.normal(size=11) + .8 * x
        if len(set(x)) < 2 or weight._flipped(y, x, c):
            continue
        got = (weight._gap(y, x) if kind == "difference" else weight._trend(y, x, 1))[0]

        def flips(s):
            keep = np.ones(11, bool)
            keep[list(s)] = False
            return len(set(x[keep])) > 1 and weight._flipped(y[keep], x[keep], c)
        best = next((m for m in range(1, 6) if any(flips(s) for s in itertools.combinations(range(11), m))), None)
        k = None if got is None else len(got)
        assert best is None or k is None or k >= best
        tried, same = tried + 1, same + (k == best)
    assert tried > 15 and same >= (1 if kind == "difference" else .9) * tried


@pytest.mark.parametrize("key", ["penguins", "berkeley", "nile", "mice"])
def test_taking_those_rows_away_really_does_it(key):
    w, c = ready(key)
    d = weight.weigh(w, c, engine.sample_rows(w))
    left = w.drop(index=d["gone"])
    assert weight._flipped(left["_y"].to_numpy(float), left["_x"].to_numpy(float), c)
    assert d["k"] == len(set(d["gone"])) and d["random"] == 0 and d["frames"][-1]["n"] == d["k"]


def test_a_pattern_that_is_partly_regional_is_not_accused():
    r = np.random.default_rng(8)
    g = np.repeat([0, 1, 2, 3], 40)
    df = pd.DataFrame({"g": [f"g{i}" for i in g], "x": g * 2 + r.normal(size=160)})
    for within, want in ((1.0, "held"), (0.0, "broke")):
        df["y"] = g * 3 + within * df.x + r.normal(size=160)
        c = Claim("association", "y", "x")
        w = prepare(df, c)
        assert engine.check(w, c, of(w, c), {"steps": [S("shuffle_within", "g")]})["verdict"] == want


def test_a_solid_conclusion_has_no_handful_to_remove():
    w, c = ready("gentoo")
    assert weight.weigh(w, c, engine.sample_rows(w))["k"] is None


# ---- the exam

def test_a_check_that_destroys_a_planted_effect_is_set_aside():
    f = run("plates", S("average_per", "plate"))
    assert f["verdict"] == "blunt" and f["exam"]["planted"] < engine.PASS_EXAM


def test_throwing_away_most_of_the_data_is_not_evidence():
    f = run("mice", S("keep_only", "replicate", value="2", side="below"))
    assert f["verdict"] == "blunt" and f["exam"]["placebo"] < engine.PASS_EXAM


@pytest.mark.parametrize("step,why", [
    (S("keep_only", "species", value="Gentoo"), "rig"), (S("ranks", "flipper_length_mm"), "not a measurement"),
    (S("average_per", "island"), "both groups"), (S("compare_within", "planet"), "no column"),
    (S("keep_only", "island", value="Atlantis"), "no rows"), (S("launch", "sex"), "not a step")])
def test_senseless_checks_are_refused_not_run(step, why):
    f = run("gentoo", step)
    assert f["verdict"] == "refused" and why in f["note"]


# ---- what Gemini may and may not do

def test_gemini_is_never_sent_a_row():
    df = pd.DataFrame({"patient": [f"name-{i}" for i in range(30)], "arm": ["a", "b"] * 15, "y": np.arange(30) * 1.01})
    assert "name-" not in gemini.summarise(df)


def test_words_can_only_be_split_out_of_the_persons_own_sentence():
    s = "Treated mice score higher."
    assert [p["text"] for p in gemini.tidy_parts(s, [{"text": "Treated mice", "role": "who"},
            {"text": "never said this", "role": "claim"}, {"text": "score higher", "role": "claim"}])] == ["Treated mice", "score higher"]
    assert gemini.tidy_parts(s, None) == [{"text": s, "role": "claim", "at": 0}]


def test_nothing_is_struck_when_nothing_broke():
    assert gemini.phrases("x y", [{"text": "x y", "role": "claim", "at": 0}], []) == ([], True)


def test_invented_numbers_are_caught():
    assert gemini.invented_numbers("12 mice, not 48, or 73%", "48 rows, 12 independent") == ["73"]


# ---- the whole thing, against a stand-in for Google

PLAN = {"problem": "", "kind": "association", "outcome": "bill_depth_mm", "predictor": "bill_length_mm", "direction": "falls",
        "parts": [{"text": "Penguins with longer bills", "role": "who"}, {"text": "have shallower bills", "role": "claim"}],
        "checks": [{"name": "species", "noticed": "species differ", "steps": [S("compare_within", "species")]},
                   {"name": "odd", "noticed": "x", "steps": [S("trim", "bill_depth_mm", percent=5, side="both")]}]}
TRUER = {"sentence": "Within each species, longer bills are deeper.", "why": "Species were mixed.", "next": "Compare within species."}


@pytest.fixture
def app(monkeypatch):
    calls = []

    class Google(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            b = json.loads(self.rfile.read(int(self.headers["content-length"])))
            calls.append((self.path, b))
            if "decision" in self.path:
                r = {"model": b["model"], "answers": {k: {"type": "noul", "noul": .1, "confidence": .9} for k in b["questions"]}}
            elif b.get("response_format", {}).get("type") == "audio":
                r = {"id": "1", "object": "interaction", "status": "completed", "model": b["model"],
                     "created": "2027-01-01T00:00:00Z", "updated": "2027-01-01T00:00:00Z", "steps": [{"type": "model_output",
                     "content": [{"type": "audio", "data": "UklGRg==", "mime_type": "audio/wav"}]}]}
            else:
                keys = b["response_format"]["schema"]["properties"]
                text = PLAN if "parts" in keys else TRUER if "next" in keys else {"sentence": "55 of the 62 are Adelie."} if "sentence" in keys else {"checks": [
                    {"name": "both", "noticed": "sex too", "steps": [S("compare_within", "species"), S("compare_within", "sex")]}]}
                r = {"id": "1", "object": "interaction", "status": "completed", "model": b["model"],
                     "created": "2027-01-01T00:00:00Z", "updated": "2027-01-01T00:00:00Z",
                     "steps": [{"type": "model_output", "content": [{"type": "text", "text": json.dumps(text)}]}]}
            d = json.dumps(r).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(d)))
            self.end_headers()
            self.wfile.write(d)

    srv = HTTPServer(("127.0.0.1", 0), Google)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setenv("GEMINI_BASE_URL", f"http://127.0.0.1:{srv.server_port}")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    from fastapi.testclient import TestClient
    import api.index as index
    index._recent.clear()
    index._tapes.clear()                     # most tests are about live runs
    client = TestClient(index.app)
    client.calls, client.index = calls, index
    yield client
    index._tapes.clear()
    srv.shutdown()


SAY = {"demo": "penguins", "sentence": DEMOS["penguins"]["sentence"]}


def test_a_whole_run(app):
    d = app.post("/api/plan", json=SAY).json()
    assert [f["verdict"] for f in d["findings"]] == ["broke", "held"]
    assert d["findings"][0]["strikes"] == [1] and "strikes" not in d["findings"][1]
    m = app.post("/api/followup", json={"demo": "penguins", "ticket": d["ticket"]}).json()
    assert m["findings"][0]["verdict"] == "broke"
    assert app.post("/api/followup", json={"demo": "penguins", "ticket": m["ticket"]}).status_code == 409
    v = app.post("/api/verdict", json={"ticket": m["ticket"]}).json()
    assert v["sentence"] == TRUER["sentence"] and v["failed"]
    paths = [p for p, _ in app.calls]
    assert sum("interactions" in p for p in paths) == 3 and any("decisions" in p for p in paths)
    assert all(b["store"] is False for p, b in app.calls if "interactions" in p)


def test_the_rows_holding_it_up_are_explained_without_sending_them(app):
    d = app.post("/api/weigh", json={"demo": "penguins"}).json()
    assert app.post("/api/story", json={"ticket": d["tell"]}).json()["story"] == "55 of the 62 are Adelie." and "gone" not in d and d["k"] == 62
    asked = app.calls[-1][1]["input"]
    assert "Adelie" in asked and "39.1" not in asked
    assert app.post("/api/weigh", json={"csv": "a,b\n1,2\n"}).status_code == 400


def test_only_this_servers_words_can_be_spoken(app):
    t = app.post("/api/plan", json=SAY).json()["ticket"]
    v = app.post("/api/verdict", json={"ticket": t}).json()
    r = app.post("/api/say", json={"ticket": v["voice"]})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content == b"RIFF"
    assert app.post("/api/say", json={"ticket": "aGVsbG8=.00"}).status_code == 403


def test_cause_words_fall_unless_somebody_did_the_assigning(app, monkeypatch):
    s = "Longer bills make penguins' bills shallower."
    parts = [{"text": "Longer bills", "role": "who"}, {"text": "make", "role": "cause"}, {"text": "shallower", "role": "claim"}]
    for who, n in (("no", 1), ("yes", 0), ("unknown", 0)):
        monkeypatch.setitem(PLAN, "parts", parts)
        monkeypatch.setitem(PLAN, "assigned", who)
        app.index._recent.clear()
        f = app.post("/api/plan", json={"demo": "penguins", "sentence": s}).json()["findings"]
        assert sum(x["verdict"] == "wording" for x in f) == n


def test_the_highest_of_all_must_beat_the_runner_up(app):
    d = pd.read_csv(ROOT / "data/penguins.csv")
    c = app.index._claim({"kind": "top", "outcome": "bill_length_mm", "predictor": "species", "high": "Chinstrap"}, d)
    assert (c.kind, c.low) == ("difference", "Gentoo")


def test_an_example_still_runs_when_google_is_busy(app, monkeypatch):
    assert not app.post("/api/plan", json=SAY).json()["earlier"]

    def busy(*a):
        raise gemini.GeminiError("busy")
    monkeypatch.setattr(gemini, "plan", busy)
    assert app.post("/api/plan", json=SAY).json()["earlier"]
    assert app.post("/api/plan", json={**SAY, "sentence": "Something nobody has asked before."}).status_code == 502


def test_code_has_something_worth_saying_when_gemini_does_not(app, monkeypatch):
    f = run("nile", S("one_jump", "year"))
    v = app.index._own_words({"findings": [app.index._brief(f)]})
    assert v["sentence"] == "There is one sudden drop after year 1898, and no trend on either side of it." and v["model"] is None
    v = app.index._own_words({"findings": [app.index._brief(run("penguins", S("compare_within", "species")))]})
    assert "other way" in v["sentence"]


def test_an_invented_number_gets_one_more_chance(monkeypatch):
    asked, say = [], [{"sentence": "It fell in 1752.", "why": "", "next": ""}, {"sentence": "It fell once.", "why": "", "next": ""}]
    monkeypatch.setattr(gemini, "_ask", lambda s, p, *a: (asked.append(p), (say[len(asked) - 1], "m"))[1])
    assert gemini.verdict("It falls.", [], 10)["sentence"] == "It fell once." and "1752" in asked[1]


def test_results_this_server_did_not_make_are_refused(app):
    t = app.post("/api/plan", json=SAY).json()["ticket"]
    assert app.post("/api/verdict", json={"ticket": t[:-4] + "0000"}).status_code == 403
    assert app.post("/api/verdict", json={"ticket": "nonsense"}).status_code == 400


def test_too_many_runs_are_turned_away(app, monkeypatch):
    monkeypatch.setattr(app.index, "PER_MINUTE", 1)
    assert [app.post("/api/plan", json=SAY).status_code for _ in range(2)] == [200, 429]


def test_a_sentence_about_other_columns_gets_a_plain_answer(app):
    r = app.post("/api/plan", json={"csv": "a,b\n1,2\n3,4\n5,6\n7,9\n", "sentence": "Cats are taller than dogs."})
    assert r.status_code == 422 and "no column" in r.json()["detail"]


def test_sheet_links_cannot_point_anywhere_else(app):
    r = app.post("/api/plan", json={"sheet": "http://169.254.169.254/latest", "sentence": "Cats are taller."})
    assert r.status_code == 400


def test_the_examples_and_the_page_load(app):
    assert len(app.get("/api/demos").json()["demos"]) == 6
    assert app.get("/").status_code == 200 and app.get("/web/app.js").status_code == 200


def test_the_page_is_reachable_the_way_vercel_delivers_it(app):
    """Vercel rewrites every path onto the function. Both forms must work."""
    for path in ("/", "/api/index", "/api/index/"):
        assert app.get(path).status_code == 200
    for path in ("/web/app.js", "/api/index/web/app.js"):
        assert app.get(path).status_code == 200
    assert app.get("/api/index/api/health").json()["ok"]
    assert app.get("/nonsense").status_code == 404


def test_nothing_needed_to_deploy_is_missing():
    need = (ROOT / "requirements.txt").read_text()
    assert all(k in need for k in ("fastapi", "pandas", "numpy", "scipy", "pydantic", "google-genai"))
    assert "rewrites" in json.loads((ROOT / "vercel.json").read_text())


# ---- public data, against answers shaped like the ones in Google's docs

def _commons(path, body):
    r = np.random.default_rng(5)
    if path == "resolve":
        assert body["resolver"] == "indicator"
        made = {"internet": ["Net_Percent", "Net_Old"], "births": ["Births_Rate"], "income": ["Income_Each"]}
        return {"entities": [{"node": n, "candidates": [{"dcid": d, "metadata": {"score": 0.9, "sentence": f"about {d}"},
                "typeOf": ["StatisticalVariable"]} for d in made.get(n, [])] + [{"dcid": "dc/topic/X", "typeOf": ["Topic"]}]} for n in body["nodes"]]}
    if path == "observation":
        assert body["entity"]["expression"] == "Earth<-containedInPlace+{typeOf:Country}" and body["date"] == "LATEST"
        by = {}
        for sv in body["variable"]["dcids"]:
            by[sv] = {"byEntity": {f"country/{i:03d}": {"orderedFacets": [
                {"facetId": "9", "observations": [{"date": "2024", "value": 1.0}]} if i < 5 else {"facetId": "8", "observations": []},
                {"facetId": "1", "observations": [{"date": "1990" if i == 30 else "2022-06", "value": float(i + r.normal())}]}]} for i in range(60)}}
        return {"byVariable": by, "facets": {"1": {"importName": "WorldBank", "provenanceUrl": "https://data.worldbank.org", "unit": "Percent"}, "9": {"importName": "Small"}}}
    return {"data": {p: {"arcs": {"name": {"nodes": [{"value": f"Land {p[-3:]}"}]}, "containedInPlace": {"nodes": [
        {"dcid": "Earth", "name": "World", "types": ["Place"]}, {"dcid": "asia", "name": "Asia", "types": ["Continent"]}]}}} for p in body["nodes"]}}


def _asks(problem="", pick="Net_Percent"):
    def ask(system, prompt, schema, think):
        if "where" in schema["properties"]:
            return {"problem": problem, "where": "countries", "measures": [{"label": "internet use", "search": "internet"},
                    {"label": "births", "search": "births"}], "also": [{"label": "income", "search": "income"}]}, "m"
        return {"picks": [{"thing": 1, "id": pick}, {"thing": 2, "id": "Births_Rate"}, {"thing": 3, "id": "Income_Each"}]}, "m"
    return ask


def test_a_lookup_that_trickles_is_cut_off(monkeypatch):
    import time as clock
    monkeypatch.setattr(world, "PATIENCE", 0.3)
    began = clock.monotonic()
    out = world._all([lambda: 1, lambda: clock.sleep(2)])
    assert out[0] == 1 and isinstance(out[1], world.Unreachable) and clock.monotonic() - began < 1


def test_a_slow_extra_does_not_sink_the_lookup(monkeypatch):
    def call(path, body):
        if path == "observation" and body["variable"]["dcids"] == ["Income_Each"]:
            raise world.Unreachable("Data Commons took too long")
        return _commons(path, body)
    monkeypatch.setattr(world, "_call", call)
    monkeypatch.setattr(world.gemini, "_ask", _asks())
    d = world.find("Countries with more internet have fewer births.")
    assert "income_per_person_band" in d["csv"].split("\n")[0] and not d["gap"]      # code brought its own


def test_income_that_never_arrived_is_admitted_and_not_kept(app, monkeypatch):
    monkeypatch.setenv("DATA_COMMONS", "k")
    def call(path, body):
        if path == "observation" and {"Income_Each", world.RICHES["countries"][1]} & set(body["variable"]["dcids"]):
            raise world.Unreachable("Data Commons took too long")
        return _commons(path, body)
    monkeypatch.setattr(world, "_call", call)
    monkeypatch.setattr(world.gemini, "_ask", _asks())
    got = app.get("/api/found", params={"claim": "Countries with more internet have fewer births today."})
    assert "not tested" in got.json()["gap"] and got.headers["cache-control"] == "no-store"
    monkeypatch.setattr(world, "_call", _commons)
    got = app.get("/api/found", params={"claim": "Countries with more internet have fewer births today."})
    assert not got.json()["gap"] and "s-maxage" in got.headers["cache-control"]


def test_code_states_both_halves_and_the_writer_is_held_to_them(monkeypatch):
    from referee import plain
    c = Claim("association", "bill_depth_mm", "bill_length_mm", direction=-1)
    f = run("penguins", S("compare_within", "species"))
    two = plain.facts(c, [f])
    assert two == ["Overall, bill depth is lower where bill length is higher.",
                   "But among those with the same species, bill depth is higher where bill length is higher."]
    wrote = []

    def ask(system, prompt, schema, think):
        wrote.append(prompt)
        return {"sentence": "Penguins have longer bills overall.", "why": "w", "next": "n"}, "m"
    monkeypatch.setattr(gemini, "_ask", ask)
    monkeypatch.setattr(gemini, "says", lambda s, facts: facts if s.startswith("Penguins have") else [])
    v = gemini.verdict("Penguins with longer bills have shallower bills.", [f], 342, two)
    assert len(wrote) == 2 and "could not learn this" in wrote[1]
    assert v["sentence"] == " ".join(two)                       # code's own words, not the sentence that lost a half


def test_a_missing_statistic_gets_one_other_try(monkeypatch):
    asked = []

    def ask(system, prompt, schema, think):
        asked.append(prompt)
        return _asks(pick="Net_Percent" if "ALREADY TRIED" in asked[0] + prompt or len(asked) > 2 else "")(system, prompt, schema, think)
    monkeypatch.setattr(world, "_call", _commons)
    say = {"restated": "Countries with more phones have fewer births."}
    monkeypatch.setattr(world.gemini, "_ask", lambda *k: (lambda d, m: (d | say, m))(*ask(*k)))
    got = world.find("Countries with more internet have fewer births.")
    assert got["rows"] > 20 and got["offer"] == say["restated"] and got["missing"] == "internet use"     # offered, never swapped in
    assert len(asked) == 4 and "internet use" in asked[2].split("ALREADY TRIED")[1]
    asked.clear()
    say["restated"] = "Countries with more internet have fewer births"
    assert "offer" not in world.find("Countries with more internet have fewer births.")
    asked.clear()
    say["restated"] = ""
    with pytest.raises(world.NotFound, match="internet use"):
        world.find("Countries with more internet have fewer births.")


def test_it_never_says_a_cause_was_ruled_out(monkeypatch):
    f = run("penguins", S("compare_within", "species"))
    wrote = []

    def ask(system, prompt, schema, think):
        wrote.append(prompt)
        return {"sentence": "Male penguins are heavier.", "why": "Nobody decided the sex, so one did not make the other happen.", "next": ""}, "m"
    monkeypatch.setattr(gemini, "_ask", ask)
    v = gemini.verdict("Being male makes penguins fatter.", [f], 342)
    assert len(wrote) == 2 and "has not ruled one out" in wrote[1]
    assert "cannot show whether" in v["why"] and v["sentence"] == "Male penguins are heavier."


def test_a_head_count_is_divided_by_population(monkeypatch):
    def call(path, body):
        if path != "observation":
            return _commons(path, body)
        sizes = {"Count_Person": 1000, "Net_Percent": 250, "Births_Rate": 7}
        return {"facets": {"1": {"importName": "Census"}, "2": {"importName": "Census", "unit": "Percent"}}, "byVariable": {sv: {"byEntity": {f"country/{i:03d}": {"orderedFacets": [
            {"facetId": "2" if sv == "Net_Percent" else "1", "observations": [{"date": "2023", "value": sizes[sv] * (i + 1)}]}]} for i in range(30)}}
            for sv in body["variable"]["dcids"] if sv in sizes}}

    def ask(system, prompt, schema, think):
        d, m = _asks()(system, prompt, schema, think)
        for p in d.get("picks", []):
            p["total"] = True
        return d, m
    monkeypatch.setattr(world, "_call", call)
    monkeypatch.setattr(world.gemini, "_ask", ask)
    d = world.find("Countries with more internet have fewer births.")
    t = pd.read_csv(io.StringIO(d["csv"]))
    assert np.allclose(t["births"], 0.7)                                # a count becomes a share
    assert "per 100 people" in d["sources"][1]["about"]
    assert t["internet_use"].nunique() == 30 and "per 100" not in d["sources"][0]["about"]   # a percentage is left alone


def test_a_claim_about_the_world_becomes_a_table(app, monkeypatch):
    monkeypatch.setenv("DATA_COMMONS", "k")
    monkeypatch.setattr(world, "_call", _commons)
    monkeypatch.setattr(world.gemini, "_ask", _asks())
    d = app.post("/api/find", json={"sentence": "Countries with more internet have fewer births."}).json()
    t = pd.read_csv(__import__("io").StringIO(d["csv"]))
    assert list(t.columns) == ["place", "region", "internet_use", "births", "income", "income_band"]
    assert len(t) == 59 and "Land 030" not in set(t.place) and set(t.region) == {"Asia"}      # the 1990 value was too old
    assert {s["source"] for s in d["sources"]} == {"WorldBank"}                                # the source with most places wins
    assert t.income_band.nunique() == 3 and app.get("/api/demos").json()["public_data"]


def test_a_reason_gemini_asked_about_is_always_checked():
    t = pd.DataFrame({"a": range(9), "income_band": world.BANDS[3] * 3, "my_band": list("xyz") * 3})
    plain = [{"steps": [S("ranks", "a")]}]
    assert [c["name"] for c in world.owed(t, plain)] == ["income_band"]
    assert world.owed(t, [{"steps": [S("compare_within", "income_band")]}]) == []


def test_gemini_cannot_pick_a_series_the_catalogue_did_not_return(monkeypatch):
    monkeypatch.setattr(world, "_call", _commons)
    monkeypatch.setattr(world.gemini, "_ask", _asks(pick="Made_Up"))
    with pytest.raises(world.NotFound, match="internet use"):
        world.find("Countries with more internet have fewer births.")


def test_claims_public_data_cannot_test_get_a_plain_answer(app, monkeypatch):
    monkeypatch.setenv("DATA_COMMONS", "k")
    monkeypatch.setattr(world.gemini, "_ask", _asks(problem="Statistics about places cannot say who is the best singer."))
    r = app.post("/api/find", json={"sentence": "She is the best singer alive."})
    assert r.status_code == 422 and "singer" in r.json()["detail"]
    monkeypatch.delenv("DATA_COMMONS")
    monkeypatch.delenv("DC_API_KEY", raising=False)
    assert app.post("/api/find", json={"sentence": "Another sentence here."}).status_code == 503


def test_the_data_key_travels_in_a_header_and_never_in_an_error(monkeypatch):
    seen = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            seen.append((self.path, self.headers["X-API-Key"]))
            self.send_response(403)
            self.end_headers()
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("DATA_COMMONS", " sesame ")
    monkeypatch.setenv("DATA_COMMONS_URL", f"http://127.0.0.1:{srv.server_port}")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    with pytest.raises(world.Unreachable) as e:
        world._call("node", {})
    srv.shutdown()
    assert seen == [("/node", "sesame")] and "sesame" not in str(e.value)


def test_every_question_has_an_animal_and_every_animal_is_drawn():
    import re
    from referee import cast
    js = (ROOT / "web" / "cast.js").read_text()
    drawn = dict(re.findall(r'^  (\w+): \{ name: "(\w+)"', js, re.M))
    assert drawn == {k: v["name"] for k, v in cast.CAST.items()}
    assert all(d["who"] in cast.CAST for d in DEMOS.values())
    assert cast.pick("dragon") == cast.pick(None) == "heron"


def test_the_plan_names_the_animal_and_a_stranger_is_ignored(app):
    assert app.post("/api/plan", json=SAY).json()["who"] == "penguin"
    assert app.post("/api/plan", json=SAY | {"who": "dragon"}).json()["who"] == "penguin"


def test_the_live_line_is_rationed_and_never_shows_the_key(app, monkeypatch):
    index, asked = app.index, []
    def line(who, model):
        asked.append((who, model))
        return {"token": "short-lived", "model": model, "version": "v1beta"}
    monkeypatch.setattr(index.gemini, "live_line", line)
    monkeypatch.setattr(index, "VOICE_PER_PERSON", 2)
    monkeypatch.setitem(index._calls, "date", "")
    first = app.post("/api/voice", json={"who": "owl"}).json()
    assert first["token"] == "short-lived" and "test" not in json.dumps(first).split()
    assert app.post("/api/voice", json={"who": "dragon", "attempt": 1}).status_code == 200      # a second try is the same call
    assert app.post("/api/voice", json={"who": "owl"}).status_code == 200
    assert app.post("/api/voice", json={"who": "owl"}).status_code == 429
    assert asked[0][0] == "owl" and asked[1] == ("heron", index.gemini.LIVE_MODELS[1])


def test_the_token_locks_the_instructions_the_voice_and_the_tools(monkeypatch):
    from referee import cast, gemini
    kept = {}
    class Tokens:
        def create(self, config):
            kept.update(config)
            return type("T", (), {"name": "auth_tokens/x"})()
    monkeypatch.setattr(gemini, "_client", lambda **_: type("C", (), {"auth_tokens": Tokens()})())
    assert gemini.live_line("mouse", "gemini-live-1")["token"] == "auth_tokens/x"
    held = kept["live_connect_constraints"]["config"]
    assert kept["uses"] == 1 and held["tools"] == cast.TOOLS and "You are Moss" in held["system_instruction"]
    assert "You decide nothing" in held["system_instruction"]


def test_a_group_named_with_another_groups_count_is_rewritten(monkeypatch):
    from referee import gemini
    rows = [{"column": "department", "level": "A", "here": 512, "share": 512 / 548, "usual": .206},
            {"column": "sex", "level": "men", "here": 548, "share": 1.0, "usual": .595}]
    wrong = "548 of the 4526 rows are admitted men in department A, so the pattern leans on them."
    monkeypatch.setattr(gemini, "_ask", lambda *a, **k: ({"sentence": wrong}, "m"))
    monkeypatch.setattr(gemini, "says", lambda *a: [])
    assert gemini.who("s", "548 of 4526 rows", rows, []).startswith("512 of the 548 rows taken away have department A")


def _tape(app, monkeypatch):
    """One run recorded against the stand-in, then put where the server looks."""
    t = app.get("/api/tape?demo=penguins").json()
    spot = (t["demo"], t["sentence"])
    monkeypatch.setitem(app.index._tapes, spot, t)
    app.calls.clear()
    return t


def test_a_saved_run_plays_whole_without_asking_gemini(app, monkeypatch):
    t = _tape(app, monkeypatch)
    assert t["verdict"]["sentence"] == TRUER["sentence"] and t["strikes"] == [[1]] and "55 of the 62" in t["story"]
    d = app.post("/api/plan", json=SAY | {"saved": True}).json()
    assert d["earlier"] and d["saved_on"] == t["when"] and d["findings"][0]["verdict"] == "broke" and d["findings"][0]["strikes"] == [1]
    w = app.post("/api/weigh", json={"demo": "penguins"}).json()
    assert app.post("/api/story", json={"ticket": w["tell"]}).json()["story"] == t["story"]
    m = app.post("/api/followup", json={"demo": "penguins", "ticket": d["ticket"]}).json()
    assert m["findings"][0]["verdict"] == "broke"
    v = app.post("/api/verdict", json={"ticket": m["ticket"]}).json()
    assert v["sentence"] == TRUER["sentence"] and v["failed"] and v["voice"] and v["model"]      # blue: Gemini wrote it
    assert app.get("/api/tape?demo=penguins").json() == t and app.calls == []


def test_a_saved_run_steps_in_when_google_is_busy(app, monkeypatch):
    t = _tape(app, monkeypatch)
    def busy(*a, **k):
        raise app.index.gemini.GeminiError("busy")
    monkeypatch.setattr(app.index.gemini, "plan", busy)
    d = app.post("/api/plan", json=SAY).json()
    assert d["earlier"] and d["saved_on"] == t["when"]
    assert app.post("/api/plan", json={"demo": "penguins", "sentence": "Something nobody has asked."}).status_code == 502


def test_every_saved_run_in_the_repo_still_plays(app, monkeypatch):
    """The engine may change after a tape was made. Its words must still fit."""
    kept = {(t["demo"], t["sentence"]): t for t in json.loads((ROOT / "data/recorded.json").read_text())}
    assert {k for k, _ in kept} == {k for k, d in DEMOS.items() if not d.get("hidden")}
    app.index._tapes.update(kept)
    for (demo, sentence), t in kept.items():
        app.index._small.clear()
        d = app.post("/api/plan", json={"demo": demo, "sentence": sentence, "saved": True}).json()
        fails = [f for f in d["findings"] if f["verdict"] in app.index.engine.FAILS and f["name"] != "cause"]
        assert len(fails) == len(t["strikes"]), sentence
        m = app.post("/api/followup", json={"demo": demo, "ticket": d["ticket"]}).json()
        assert len([f for f in m["findings"] if f["verdict"] in app.index.engine.FAILS]) == len(t["follow_strikes"]), sentence
        if t["story_of"]:
            assert app.post("/api/weigh", json={"demo": demo, "ticket": d["ticket"]}).json()["note"] == t["story_of"]
    assert app.calls == []


def test_the_benchmark_labels_are_true_and_the_score_sheet_adds_up():
    sys.path.insert(0, str(ROOT / "bench"))
    import cases
    import run
    got = list(cases.cases(1))
    assert len(got) == 12 and sum(c["trap"] for c in got) == 6 and len({c["id"] for c in got}) == 12
    for a, b in zip(got[::2], got[1::2]):
        assert a["sentence"] == b["sentence"] and list(a["df"]) == list(b["df"])
    rows = [{"kind": c["kind"], "trap": c["trap"], "alone": {"holds": True}, "app": {"holds": not c["trap"]}} for c in got]
    sheet = run.table(rows)
    assert "| **This app** | 6 of 6 | 0 of 6 | 12 of 12 |" in sheet and "| 0 of 6 | 0 of 6 | 6 of 12 |" in sheet


def test_a_count_of_the_removed_rows_is_never_passed_off_as_the_whole_table():
    from referee.gemini import about_the_gone as mend
    said = "Taking away 548 rows of 4526 (12.1%) leaves the two averages level."
    assert mend("548 of the 4526 rows are men and 512 are department A.", said) == "The 548 rows taken away are men and 512 are department A."
    assert mend("512 of the 4526 rows are in department A.", said) == "512 of the 548 rows taken away are in department A."
    assert mend("55 of the 62 rows are Adelie.", "Taking away at most 62 rows of 342 (18.1%)") == "55 of the 62 rows are Adelie."


def test_a_sentence_about_something_else_is_turned_away(app, monkeypatch):
    """Seen live: chocolate and Nobel prizes were tested on flippers and body mass."""
    wrong = {**PLAN, "fits": "no", "problem": "The table is about penguins, not countries.", "outcome": "body_mass_g", "predictor": "flipper_length_mm"}
    monkeypatch.setattr(gemini, "plan", lambda df, s, **k: (wrong, "m"))
    r = app.post("/api/plan", json={"demo": "penguins", "sentence": "Countries that eat more chocolate win more Nobel prizes."})
    assert r.status_code == 422 and "not countries" in r.json()["detail"]


def test_a_claim_is_never_tested_against_itself():
    """Seen live: health spending was "explained away" by comparing countries that spend the same on health."""
    r = np.random.default_rng(3)
    spend = np.exp(r.normal(6.5, 1.3, 190))
    t = pd.DataFrame({"life": 50 + 4 * np.log(spend) + r.normal(0, 4, 190), "spending": spend, "site": r.choice(list("ABCD"), 190)})
    t["spending_band"] = pd.qcut(t.spending, 5, labels=world.BANDS[5]).astype(object)
    t["life_band"] = pd.qcut(t.life, 3, labels=world.BANDS[3]).astype(object)
    c = Claim("association", "life", "spending")
    w = prepare(t, c)
    for col in ("spending_band", "life_band"):
        f = engine.check(w, c, of(w, c), {"steps": [S("compare_within", col)]})
        assert f["verdict"] == "refused" and "being tested" in f["note"]
    assert engine.check(w, c, of(w, c), {"steps": [S("compare_within", "site")]})["verdict"] == "held"
    assert [x["name"] for x in world.owed(t, [], ("life", "spending"))] == []
    far = pd.DataFrame({"_x": np.r_[np.arange(20.), 100 + np.arange(20.)], "_y": r.normal(size=40), "kind": ["a"] * 20 + ["b"] * 20})
    assert not recipes.retells(far, "kind", Claim("association", "kind_y", "kind_x"))              # groups that sit far apart are groups, not bands


def test_shops_that_cannot_be_compared_with_themselves_are_counted_once():
    """Round 1 of the benchmark: four sound sentences were accused because no shop had both displays."""
    r = np.random.default_rng(5)
    def shops(up):
        t = pd.DataFrame([(s, "new" if s in "DEF" else "old", 100 + up.get(s, 0) + r.normal(0, 6)) for s in "ABCDEF" for _ in range(14)],
                         columns=["shop", "display", "sales"])
        c = Claim("difference", "sales", "display", "new", "old")
        w = prepare(t, c)
        return w, c, of(w, c)
    sound, odd = shops(dict(D=10, E=11, F=9)), shops(dict(D=28))
    f = engine.check(*sound, {"steps": [S("compare_within", "shop")]})
    assert f["verdict"] == "held" and "once" in f["note"]
    assert engine.check(*odd, {"steps": [S("compare_within", "shop")]})["verdict"] == "broke"
    owed = engine.repeats(sound[0], sound[1], [])
    assert owed[0]["steps"] == [S("average_per", "shop")]                    # asked even if Gemini forgets
    assert engine.repeats(sound[0], sound[1], owed) == []


def test_another_question_about_the_plants_does_not_stop_code_counting_them():
    """Round 2's one miss: Gemini shuffled inside each plant, so nobody counted each plant once."""
    r = np.random.default_rng(1)
    t = pd.DataFrame([(f"p{i}", "new" if i > 4 else "old", 20 + (i > 4) * 2 + r.normal()) for i in range(10) for _ in range(6)], columns=["plant", "feed", "cm"])
    c = Claim("difference", "cm", "feed", "new", "old")
    w = prepare(t, c)
    for do, still in (("shuffle_within", 1), ("first_per", 1), ("average_per", 0), ("compare_within", 0)):
        assert len(engine.repeats(w, c, [{"steps": [S(do, "plant")]}])) == still
