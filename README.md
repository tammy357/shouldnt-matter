# Shouldn't Matter

**Type a conclusion. Gemini looks for the reason it might be wrong, code tests it on the data in front of you, and the words that fail get struck out.**

Live app: **https://shouldnt-matter.vercel.app** · Demo video: _add link_

"Penguins with longer bills have shallower bills." It is true of 342 real penguins, and it passes the usual test easily. Press one button. Gemini notices that the three species have very different bills. Code compares each species only with itself. The dots slide together, the line flips, and *have shallower bills* is crossed out. In its place: within each species, longer bills are **deeper**.

Real conclusions go wrong like this all the time, and the usual test cannot see it, because nobody asked what ought not to matter.

## Who decides what

| | |
|---|---|
| **Gemini (blue on the page)** | reads the sentence, finds the columns, invents the checks, judges which words still stand, writes the truer sentence |
| **Code (red on the page)** | runs every check, decides pass or fail, and decides whether the check itself was fair |

Gemini never returns a verdict. Code never guesses.

## How a run works

1. **Read and invent.** Gemini Helium gets the sentence and a summary of the table: column names, ranges, averages and how columns nest. Never a row. It maps the sentence to columns and proposes three to five checks.
2. **Compose, not pick.** A check is one to three small steps from nine safe ones (average per mouse, compare within a species, leave out each plate, undo rounding...). Gemini combines them, so it can invent a check nobody listed, while code can still validate, run and describe every step. Gemini never writes code that runs here.
3. **Sit the exam.** Before a check may count against anyone it is tested on data with a known answer. We plant a strong real effect in a copy of the table; a check that loses it is set aside as too blunt. A check that removes rows must also do more damage than removing the same number at random.
4. **Ask again.** Gemini sees what broke and may propose up to two follow-ups.
5. **Strike the words.** Gemini Decision 2 answers one yes-or-no question per phrase, all in one pass. It is only asked about checks code has already failed, so no word can be struck when nothing broke.
6. **Say what is true.** Gemini Helium writes the strongest sentence the data does support. If it contains a number code did not compute, the answer is thrown away.

## Does the exam matter?

750 made-up datasets where the right answer is known, all convincing by the usual test, all put through the same fixed checks:

| | flagged without the exam | flagged with the exam |
|---|---|---|
| 300 good results | 18% | **9%** |
| 450 faulty results | 100% | **100%** |

The faults are the three kinds these checks were built to find, so 100% is a sanity check, not a boast. The wrongly flagged good results are almost all borderline ones: among good results that started out very convincing (p below 0.001), 1.3% were flagged, and among those only just under p = 0.05, 48% were.

Reproduce it with `python trial/exam_trial.py`. This measures the half that decides, with a fixed set of checks and no Gemini.

`python trial/gemini_trial.py` runs the whole app, and the same Gemini model asked directly, on made-up datasets with known answers, and writes `trial/RESULTS.md`.

## Google tools used

- **Gemini Helium** through the Interactions API, with structured output and a low thinking level, for steps 1, 4 and 6
- **Gemini Decision 2** through the Decisions API, for step 5
- **Gemini 3.5 Flash-Lite** as fallback
- **Google Sheets**: paste a link to any shared Sheet as your data

## Run it

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
export GEMINI_API_KEY=...            # stays on the server
.venv/bin/python -m uvicorn api.index:app
```

Open http://127.0.0.1:8000. Tests need no key: `pip install pytest httpx`, then `python -m pytest tests`.

To deploy, import the repo into Vercel and set `GEMINI_API_KEY`. Optional: `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL`, `GEMINI_DECISION_MODEL`, `LIMIT_PER_MINUTE`, `LIMIT_PER_DAY`.

## What it does not do

It tests two kinds of sentence: one group is higher than another, and two things rise or fall together. It cannot see a problem that left no trace in the table. "It stands" means nothing we tried could break it, not that it is true. It does not give medical advice. Please don't paste personal or confidential data.

## Related work and disclosures

Using an AI agent to try to falsify a hypothesis is not new: see [POPPER](https://arxiv.org/abs/2502.09858) (Huang et al., 2025). What we have not seen elsewhere is an exam each invented check must pass before it may accuse the data, and a verdict that lands on the words of the sentence.

- The idea grew out of the author's earlier preprint on machine-learned transition states, where mirror-image errors passed the standard metrics. The code here is new and was written during the hackathon. No file was carried over.
- Claude was used as an AI coding assistant. At runtime the app calls only Google's Gemini API.
- Libraries: FastAPI, uvicorn, pandas, NumPy, SciPy, pydantic, google-genai. Fonts: Besley and Atkinson Hyperlegible (SIL Open Font License). No starter template.
- `penguins.csv` is real data from Gorman, Williams and Fraser (2014), published as [palmerpenguins](https://allisonhorst.github.io/palmerpenguins/) under CC0. The three `demo_` files are made up, each with a known fault.

MIT licence.
