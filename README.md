# Shouldn't Matter

**Type a conclusion. Gemini looks for the reason it might be wrong, code tests it on the data in front of you, and the words that fail get struck out.**

Live app: **https://shouldnt-matter.vercel.app** · Demo video: _add link_

"Penguins with longer bills have shallower bills." It is true of 342 real penguins, and it passes the usual test easily. Press one button. Gemini notices that the three species have very different bills. Code compares each species only with itself. The dots slide together, the line flips, and *have shallower bills* is crossed out. In its place: within each species, longer bills are **deeper**.

Before the checks run there is a game. Pip the penguin stands on the trend line. How few of the 342 penguins would you have to take away to make him fall off? You guess, then the dots that matter most leave one by one until the line lies flat and he tumbles. It takes at most 62, and 55 of those are Adelie penguins. Sixty-two penguins taken away at random never did it in 1,000 tries.

Every question gets the animal that suits it: an owl for university admissions, a mouse for the lab, a snail for house prices. Gemini picks one of eleven for a sentence it has never seen. They decide nothing. Each wobble is a result code has already worked out.

Real conclusions go wrong like this all the time, and the usual test cannot see it, because nobody asked what ought not to matter.

## Who decides what

| | |
|---|---|
| **Gemini (blue on the page)** | reads the sentence, finds the columns, invents the checks, judges which words still stand, writes the truer sentence |
| **Code (red on the page)** | runs every check, decides pass or fail, decides whether the check itself was fair, and finds the fewest rows holding the pattern up |

Gemini never returns a verdict. Code never guesses.

```mermaid
flowchart TD
    V[A sentence, typed or spoken] --> P
    D[(CSV, Google Sheet or Google Data Commons)] --> S[Code sums up the table. Rows are never sent]
    S --> P[Gemini 3.5 Flash-Lite reads the sentence and invents checks]
    P --> E{Code: does the check pass its exam on a planted effect?}
    E -- no --> X[Set aside]
    E -- yes --> R[Code runs it and decides]
    D --> R
    R --> F[Gemini sees the results and asks up to two more] --> E
    R --> K[Gemini Decision 2: which words still stand?]
    K --> W[Gemini writes the truer sentence]
    W --> C{Code: any number nobody computed? Decision 2: any fact lost?}
    C -- yes --> W
    C -- no --> O[Words struck in red, truer sentence in blue]
    O --> L[Gemini Live 1 and Flash TTS tell you about it]
```

## How a run works

1. **Read and invent.** Gemini gets the sentence and a summary of the table: column names, ranges, averages and how columns nest. Never a row. It maps the sentence to columns and proposes three to five checks.
2. **Compose, not pick.** A check is one to three small steps from twelve safe ones (average per mouse, compare within a species, leave out each plate, undo rounding, look for one sudden jump...). Gemini combines them, so it can invent a check nobody listed, while code can still validate, run and describe every step. Gemini never writes code that runs here.
3. **Sit the exam.** Before a check may count against anyone it is tested on data with a known answer. We plant a strong real effect in a copy of the table; a check that loses it is set aside as too blunt. A check that removes rows must also do more damage than removing the same number at random. A check that says a trend is really one jump must show that a steady trend of the same size would rarely look that way.
   Nor may a check hold still the very thing being tested: comparing places that spend the same on health says nothing about health spending, so code refuses it.
   If some column names a thing measured several times, such as a mouse or a shop, code always counts each one once as well, whether or not Gemini thought of it.
4. **Ask again.** Gemini sees what broke and may propose up to two follow-ups.
5. **Strike the words.** Gemini Decision 2 answers one yes-or-no question per phrase, all in one pass. It is only asked about checks code has already failed, so no word can be struck when nothing broke.
6. **Say what is true.** Gemini writes the strongest sentence the data does support. If it contains a number code did not compute, the answer is thrown away. Decision 2 then reads the new sentence without having seen anything else, and says whether a reader would learn both facts code worked out: what holds overall, and what became of it once the comparison was fair. If not, Gemini writes it again, and if that fails too, code's own plain sentence is used.

## What you can ask

| Sentence | What code tests | The classic way it goes wrong |
|---|---|---|
| "Treated mice score higher" | difference between two averages | repeats counted as separate animals |
| "Men were more likely to be admitted" | difference between two percentages | women applied to the harder departments |
| "Gentoo penguins have the longest flippers of all" | the group against whichever comes second | |
| "Longer bills are shallower" | trend between two measurements | the pattern flips inside each species |
| "The Nile has been steadily shrinking" | trend over time | one sudden drop, told as a steady fall |
| "These two species weigh the same" | equivalence: is the whole plausible gap smaller than half the usual spread? | females differ one way, males the other |
| "Growing heavier **makes** flippers longer" | cause words fall unless somebody assigned the groups | |

You can ask your own question of any built-in table, paste a CSV, or link a Google Sheet. A sentence the table cannot answer is turned away, not matched to whatever column looks nearest.

**No data at all?** Type a claim about countries or US states, such as "Countries where more people use the internet have fewer children." Gemini works out what to look up and picks from the series that Google Data Commons actually returns. Code fetches the numbers, always brings income along so that it gets tested, takes each column from the single source that covers the most places, drops stale years, and adds region and income-style bands so like can be compared with like. The original source of every column is named under the chart. If nobody publishes what you asked about, Gemini finds the closest claim that can be tested and the page offers it in words that say what would really be measured. It is never swapped in quietly. Then it goes through the same checks as any other table. Results are about places, not about the people in them.

## The fewest rows

The question is [Broderick, Giordano and Meager's](https://arxiv.org/abs/2011.14999): can dropping a little data change the conclusion? For two averages the answer here is exact. For a trend it is the smallest set two searches could find, so the page says "at most" ([Freund and Hopkins](https://arxiv.org/abs/2307.16315) show why that matters).

Checked against trying every possible set of rows on 600 small made-up tables: the same answer in 300 of 300 for two averages, and 290 of 300 for trends. In the other ten it asked for one row more, or said no set below half the data would do it. It never claimed too few. Reproduce it with `python trial/weight_trial.py`.

Leaning on a few rows is a reason to look at them, not proof of a mistake, so it never strikes out a word.

## Does the exam matter?

750 made-up datasets where the right answer is known, all convincing by the usual test, all put through the same fixed checks:

| | flagged without the exam | flagged with the exam |
|---|---|---|
| 300 good results | 18% | **9%** |
| 450 faulty results | 98% | **98%** |

The faults are the three kinds these checks were built to find, so 98% is a sanity check, not a boast. The ten it let through were repeats counted as samples where, by luck, the gap was still there with one value per animal. The wrongly flagged good results are almost all borderline ones: among good results that started out very convincing (p below 0.001), 1.3% were flagged, and among those only just under p = 0.05, 48% were.

Reproduce it with `python trial/exam_trial.py`. This measures the half that decides, with a fixed set of checks and no Gemini.

## Does it beat asking Gemini directly?

Each round makes 24 misleading conclusions and 24 sound twins with the same columns and the same sentence. All 48 look convincing by the usual test. Three referees see each one: the usual significance test, Gemini given the whole table and told what kinds of trouble to look for, and this app. Gemini alone and the app use the same model, Gemini 3.5 Flash-Lite.

**Round 1.** Run on 1 January 2027, 48 datasets.

| | misleading sentences caught | sound sentences wrongly accused | right overall |
|---|---|---|---|
| The usual significance test | 0 of 24 | 0 of 24 | 24 of 48 |
| Gemini alone, given the whole table | 15 of 24 | 4 of 24 | 35 of 48 |
| **This app** | **23 of 24** | 4 of 24 | **43 of 48** |

Gemini alone never caught a pattern that flips inside groups (0 of 4). The app caught all four.

Round 1 also showed us where the app was wrong. It accused all four sound shop datasets: each shop had only one display, so no shop could be compared with itself, and the app stopped there instead of counting each shop once. It also missed one trap because Gemini did not ask whether several leaves came from one plant. Both are fixed, and code now asks about repeats itself. And all four of Gemini's wrong accusations came from one sentence, "falling steadily year after year", which can fairly be read as "every single year".

So round 1 stopped being a fair test. Round 2 uses new data that was not looked at while fixing anything, and a clearer sentence for that case.

<!-- bench -->
**Round 2, on new data.** Run on 1 and 2 January 2027, 48 datasets. Gemini 3.5 Flash-Lite throughout, except one answer from Gemini alone that came from a stand-in model while Google was busy. It was a right answer.

| | misleading sentences caught | sound sentences wrongly accused | right overall |
|---|---|---|---|
| The usual significance test | 0 of 24 | 0 of 24 | 24 of 48 |
| Gemini alone, given the whole table | 11 of 24 | 3 of 24 | 32 of 48 |
| **This app** | 23 of 24 | 0 of 24 | 47 of 48 |

| what was wrong | Gemini alone caught | app caught | Gemini alone accused the sound twin | app accused the sound twin |
|---|---|---|---|---|
| repeats counted as separate | 2 of 4 | 3 of 4 | 0 of 4 | 0 of 4 |
| one shop carries the average | 1 of 4 | 4 of 4 | 0 of 4 | 0 of 4 |
| pattern flips inside groups | 0 of 4 | 4 of 4 | 0 of 4 | 0 of 4 |
| one sudden drop called steady | 4 of 4 | 4 of 4 | 3 of 4 | 0 of 4 |
| a handful of extreme rows | 0 of 4 | 4 of 4 | 0 of 4 | 0 of 4 |
| hidden difference called equal | 4 of 4 | 4 of 4 | 0 of 4 | 0 of 4 |

There was no dataset that Gemini alone got right and the app got wrong. The app's one miss was a set of leaves counted as if each came from its own plant. Gemini asked a different question about the plants, and that stopped code from asking its own. We closed that gap after round 2. It can only add a check, but the score above is for the version before it and has not been run again.
<!-- /bench -->

What this does and does not show: the data is made up so that the right answer is known, and the six kinds of trouble are ones this app was built to find. It says how the two approaches compare on those, not how often real conclusions are wrong, and a larger model asked directly may do better than this one. Labels are settled by a textbook test that knows the catch, not by this app's own engine. Every answer, with its reason, is in `bench/round1.json` and `bench/round2.json`. Run it yourself with `python bench/run.py`.

## Google tools used

- **Gemini through the Interactions API**, with structured output and a low thinking level, for steps 1, 4 and 6 and for saying who the load-bearing rows are. The app tries a list of models in order, starting with Gemini 3.5 Flash-Lite because it answers fastest, and remembers which one replied
- **Gemini Decision 2** through the Decisions API, for step 5
- **Gemini Live 1** so you can talk to whoever is on the line. Say a conclusion and the voice starts the test, takes your guess, and tells you what code found. The browser talks to Google directly with a token that works once, for a call of up to three minutes. The instructions, voice and tools are locked inside it, and the API key stays on the server. The voice only hears results code has already worked out. If the line is busy, the page takes dictation or typing instead
- **Gemini 3.8 Flash TTS** for each animal's own voice, if you ask it to read the verdict. If it is busy, the browser's own voice is used
- **Google Data Commons** (REST v2: resolve, observation, node) for public statistics when the visitor has no data
- **Google Sheets**: paste a link to any shared Sheet as your data

## When Google is busy

A public demo on one key will meet a limit sooner or later, so nothing on the page depends on a single call.

- **Built-in examples** have a saved run in `data/recorded.json`. It holds what Gemini wrote, after the corrections code makes to any run. Code runs every check again each time. It is used when Gemini does not answer, and in "Watch three examples". The page always says whether a run is live or saved, and [anyone can read one](https://shouldnt-matter.vercel.app/api/tape?demo=penguins). The sentence about who the load-bearing rows are is read from the tape whenever the counts are the same.
- **The live voice** tries a second model, then offers dictation or typing. Calls end after three minutes, or when the tab has been out of sight for twenty seconds.
- **Reading aloud** falls back to the browser's own voice.
- **Follow-ups and wording** are extras: if they fail, code's own plain sentence is used.
- Each visitor is held to a few runs a minute and a few voice calls a day.

## Run it

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
export GEMINI_API_KEY=...            # stays on the server
.venv/bin/python -m uvicorn api.index:app
```

Open http://127.0.0.1:8000. Tests need no key: `pip install pytest httpx`, then `python -m pytest tests`.

To deploy, import the repo into Vercel and set `GEMINI_API_KEY`. Set `DATA_COMMONS` to a free [Data Commons key](https://apikeys.datacommons.org) to switch on public data; without it that part of the page stays hidden. Optional: `GEMINI_MODELS` (comma separated, tried in order), `GEMINI_TIMEOUT_MS`, `GEMINI_DECISION_MODEL`, `GEMINI_VOICE_MODELS`, `GEMINI_LIVE_MODELS`, `LIMIT_VOICE_PER_DAY`, `LIMIT_PER_MINUTE`, `LIMIT_PER_DAY`.

## What it does not do

It tests one sentence about one table at a time. Claims about several things at once, predictions and survival times are not covered. It cannot see a problem that left no trace in the table. "It stands" means nothing we tried could break it, not that it is true. It does not give medical advice. Please don't paste personal or confidential data.

## Related work and disclosures

Using an AI agent to try to falsify a hypothesis is not new: see [POPPER](https://arxiv.org/abs/2502.09858) (Huang et al., 2025). Nor is finding the few rows a result depends on: see [zaminfluence](https://github.com/rgiordan/zaminfluence), an R package for statisticians. Nor is trying many reasonable analyses of the same data: see [Boba](https://pypi.org/project/boba/), for people who write code. We do not invent new statistics. We put well-known checks within reach of someone who only has a sentence and a table. Guessing before seeing the data has been shown to help people understand it ([Kim, Reinecke and Hullman, 2017](https://idl.cs.washington.edu/files/2017-ExplainingTheGap-CHI.pdf)). We searched papers, GitHub and past hackathon entries and did not find these brought together: a plain sentence as the input, a guess before the reveal, an exam each invented check must pass before it may accuse the data, and a verdict that lands on the words of the sentence.

- The idea grew out of the author's earlier preprint on machine-learned transition states, where mirror-image errors passed the standard metrics. The code here is new and was written during the hackathon. No file was carried over.
- Claude was used as an AI coding assistant. At runtime the app calls only Google's Gemini API.
- Libraries: FastAPI, uvicorn, pandas, NumPy, SciPy, pydantic, google-genai. Fonts: Besley and Atkinson Hyperlegible (SIL Open Font License). No starter template. The eleven animals are original characters, drawn in code for this project.
- `penguins.csv` is real data from Gorman, Williams and Fraser (2014), published as [palmerpenguins](https://allisonhorst.github.io/palmerpenguins/) under CC0. `berkeley.csv` is rebuilt, one row per application, from the counts published by Bickel, Hammel and O'Connell (Science, 1975) for the six largest departments. `nile.csv` is the yearly flow of the Nile at Aswan, 1871 to 1970, public domain (Cobb, Biometrika, 1978). Public statistics are fetched live through Google Data Commons and credited to their original source on the page. The three `demo_` files are made up, each with a known fault.

MIT licence.
