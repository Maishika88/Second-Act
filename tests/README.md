# Tests

## Automatic checks

Run from the project folder:

    python -m unittest discover tests

`test_rag.py` checks that the fetch script keeps only the main text word for word, that search finds the right source on sample files, that `sources/sources.csv` lists all 18 sources, and that every answer phrase in `questions.csv` really appears on its page.

## Saved test questions (measuring quality)

`questions.csv` holds realistic questions for the 3 situations. Each has:

- `expected_source`: the official page that should answer it
- `must_contain`: a short phrase copied word for word from that page, containing the answer
- `type`: `answer`, or `not_covered` for questions our sources can't answer (the app should say so, not guess)

Score the search against them:

    python -m rag.evaluate

Run it after every change to the search and compare with the last score.

| Date | Change | Right page first | Answer in top 3 | Correctly declined |
|---|---|---|---|---|
| 2026-11-08 | Baseline: BM25, 150-word passages, 17 sources | 20 of 25 | 15 of 25 | 0 of 5 |
| 2026-11-08 | 18 sources (minimum wage added) | 21 of 26 | 16 of 26 | 0 of 5 |
| 2026-11-08 | Tried passage sizes 40 to 300 words, page titles in the index, simple stemming, BM25 settings: none beat 16 (not kept) | 17 to 21 of 26 | 11 to 16 of 26 | 0 of 5 |
| 2026-11-08 | Everyday-words glossary, "On this page" fix, "Page details" dropped, MIN_SCORE 5.0 | 21 of 26 | 20 of 26 | 1 of 5 |

## Held-out questions (fair re-test)

`questions_heldout.csv` holds 10 questions Tiny wrote on Nov 8 without seeing the glossary or the pages, typos and all. Don't tune the glossary or search against them, or they stop being a fair test. A question may accept several pages (separated by `;`) and several answer phrases (separated by `|`); an empty phrase means the right page is enough.

    python -m rag.evaluate tests/questions_heldout.csv

| Date | Change | Right page first | Answer in top 3 |
|---|---|---|---|
| 2026-11-08 | Search with glossary (PR #5) | 5 of 10 | 6 of 10 |
| 2026-11-08 | Same search, glossary switched off (for comparison) | 6 of 10 | 5 of 10 |
