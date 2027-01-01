"""What has to be true before anyone should trust this.

No test here calls Gemini. The engine is fed recipes directly, and the Google
calls go to a stand-in server that speaks the same format.
"""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from referee import engine, gemini, recipes             # noqa: E402
from referee.claims import Claim, measure, of, prepare  # noqa: E402

DEMOS = {d["key"]: d for d in json.loads((ROOT / "data/demos.json").read_text())["demos"]}


def S(do, column, **k):
    return dict(do=do, column=column, **k)


def run(key, *steps):
    d = DEMOS[key]
    c = Claim(**d["claim"])
    w = prepare(pd.read_csv(ROOT / "data" / d["file"]), c)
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
    for d in DEMOS.values():
        c = Claim(**d["claim"])
        assert of(prepare(pd.read_csv(ROOT / "data" / d["file"]), c), c).holds, d["key"]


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
            else:
                keys = b["response_format"]["schema"]["properties"]
                text = PLAN if "parts" in keys else TRUER if "sentence" in keys else {"checks": [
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
    client = TestClient(index.app)
    client.calls, client.index = calls, index
    yield client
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
    assert len(app.get("/api/demos").json()["demos"]) == 5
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
